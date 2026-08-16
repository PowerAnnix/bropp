#!/usr/bin/env python3
"""wine 探测与实机验证脚本（独立于 bropp，用于开发阶段把 wine 能力跑通）。

用途：在真正把 wine 支持固化进 bropp 的 build/wine.py 之前，先用这个独立
脚本在真实环境验证「exe → 探测依赖 → 建 prefix → 装依赖 → 静默安装 → 卸载」
的完整链条。跑通的逻辑再搬进 bropp（纯函数部分几乎可原样复用）。

子命令：
  probe    <exe>    静态探测：PE 依赖 + 打包器类型
  install  <exe>    真实安装：建 prefix → mono/gecko 检查 → 静默安装到 prefix
  uninstall <name>  清理：删除该应用对应的 prefix（对应 bropp 的 .BROREMOVE）
  dpi      <scale>  设置指定 prefix 的 DPI 缩放（4K 屏必备）

依赖：系统 wine / winetricks / binutils(objdump) / strings
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

# 探测/安装用的 prefix 统一放这里（与 bropp 的 cache_home 一致的习惯）
PREFIX_BASE = Path.home() / ".cache" / "bropp" / "wine-probe"


def run(cmd: list[str], *, timeout: int = 120, env: dict | None = None, drop_stderr: bool = False) -> tuple[int, str, str]:
    """跑外部命令，返回 (returncode, stdout, stderr)，不抛异常。

    drop_stderr=True 时把 stderr 直接丢弃（wine 的 fixme 日志会刷爆 pipe 缓冲区
    导致卡死，wineboot/install 这类命令应丢弃 stderr）。
    """
    full_env = dict(os.environ)
    if env:
        full_env.update(env)
    try:
        # wine 的中文输出常是 GBK，text=True 会抛 UnicodeDecodeError；
        # 用 bytes 抓取 + errors="replace" 容错解码，避免编码问题炸掉。
        p = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL if drop_stderr else subprocess.PIPE,
            timeout=timeout,
            env=full_env,
        )
        stdout = p.stdout.decode("utf-8", errors="replace") if p.stdout else ""
        stderr = p.stderr.decode("utf-8", errors="replace") if p.stderr else ""
        return p.returncode, stdout, stderr
    except FileNotFoundError:
        return 127, "", f"command not found: {cmd[0]}"
    except subprocess.TimeoutExpired:
        return 124, "", f"timeout: {' '.join(cmd)}"


# --------------------------------------------------------------------------
# 纯函数（可单测，将来搬进 bropp/build/wine.py）
# --------------------------------------------------------------------------

def pe_imports(exe: str) -> list[str]:
    """读 PE 的 import 表，返回依赖的 DLL 名列表（去重、排序）。

    用 objdump -p 解析；非 PE 或解析失败返回空列表。
    这是判断「是否需要 .NET(mscoree.dll) / VC++(vcruntime*.dll) / DirectX(d3d*.dll)」
    的确定性依据。
    """
    rc, out, _ = run(["objdump", "-p", exe], timeout=30)
    if rc != 0:
        return []
    dlls: set[str] = set()
    for line in out.splitlines():
        if "DLL Name:" in line:
            name = line.split("DLL Name:", 1)[1].strip()
            if name:
                dlls.add(name.lower())
    return sorted(dlls)


def detect_installer(exe: str) -> str | None:
    """判断安装包类型，返回 'nsis' / 'inno' / 'msi' / None（未识别）。

    基于 strings 扫到的打包器特征字符串（确定性、不靠 AI）。
    """
    rc, out, _ = run(["strings", "-n", "8", exe], timeout=30)
    if rc != 0:
        return None
    low = out.lower()
    if "nullsoft" in low or "nsis" in low or "narchive" in low:
        return "nsis"
    if "inno setup" in low or "innosetup" in low or "wizardimage" in low:
        return "inno"
    if "windows installer" in low and exe.lower().endswith(".msi"):
        return "msi"
    return None


def silent_args(installer: str | None) -> list[str]:
    """按打包器返回静默安装参数。"""
    if installer == "nsis":
        return ["/S"]
    if installer == "inno":
        return ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"]
    if installer == "msi":
        return ["/qn"]
    return ["/S"]  # 兜底按 NSIS 试


def classify_deps(dlls: list[str]) -> dict[str, list[str]]:
    """把 DLL 依赖分类成「需要什么 wine 组件」的信号。

    返回 {component: [命中的 dll, ...]}，component 取值：
    - dotnet：mscoree.dll 等 .NET 运行时
    - vcrun：vcruntime*.dll / msvcp*.dll 等 VC++ 运行库
    - d3dx：d3d9/d3d10/d3d11 等 DirectX
    - mono：System.* / mscorlib 等（wine-mono 可覆盖的 .NET）
    """
    result: dict[str, list[str]] = {}
    rules = {
        "dotnet": ("mscoree.dll", "clr.dll", "mscorwks.dll"),
        "vcrun": ("vcruntime", "msvcp", "msvcr"),
        "d3dx": ("d3d9.dll", "d3d10.dll", "d3d11.dll", "d3dx9", "d3dx10", "d3dx11"),
        "mono": ("mscorlib", "system.dll", "system.core.dll"),
    }
    for dll in dlls:
        for component, needles in rules.items():
            if any(n in dll for n in needles):
                result.setdefault(component, []).append(dll)
    return result


# --------------------------------------------------------------------------
# prefix 管理（实机验证，逻辑将来搬进 bropp/build/wine.py）
# --------------------------------------------------------------------------

def wine_env(prefix: Path) -> dict:
    """构造带 WINEPREFIX 的环境变量。"""
    return {"WINEPREFIX": str(prefix)}


def create_prefix(prefix: Path, arch: str = "win64") -> tuple[bool, str]:
    """创建并初始化一个 wine prefix；返回 (成功, 简述)。"""
    if arch == "win32":
        env = {"WINEPREFIX": str(prefix), "WINEARCH": "win32"}
    else:
        env = wine_env(prefix)
    prefix.mkdir(parents=True, exist_ok=True)
    # wineboot 首次初始化会刷大量 fixme 日志，丢弃 stderr 防 pipe 卡死
    rc, _, err = run(["wineboot", "--init"], timeout=180, env=env, drop_stderr=True)
    if rc != 0:
        return False, err.strip()[-300:]
    return True, ""


def set_dpi(prefix: Path, scale: int = 144) -> tuple[bool, str]:
    """写 DPI 缩放到 prefix 注册表（4K 屏必备）。

    LogPixels：96=100%，120=125%，144=150%，192=200%。
    """
    rc, _, err = run(
        ["wine", "reg", "add", r"HKCU\Control Panel\Desktop", "/v", "LogPixels",
         "/t", "REG_DWORD", "/d", str(scale), "/f"],
        timeout=60, env=wine_env(prefix),
    )
    if rc != 0:
        return False, err.strip()[-300:]
    return True, ""


def has_mono_gecko(prefix: Path) -> tuple[bool, bool]:
    """检查 prefix 里是否已装 mono / gecko。"""
    mono_dir = prefix / "drive_c" / "windows" / "mono"
    gecko_dir = prefix / "drive_c" / "windows" / "gecko"
    gecko32 = prefix / "drive_c" / "windows" / "syswow64" / "gecko"
    return (mono_dir.exists(), (gecko_dir.exists() or gecko32.exists()))


# --------------------------------------------------------------------------
# 子命令
# --------------------------------------------------------------------------

def cmd_probe(exe: str) -> int:
    exe_path = Path(exe)
    if not exe_path.is_file():
        print(f"文件不存在：{exe}")
        return 1
    print(f":: 探测 {exe_path.name}")
    print(f"  -> 大小 {exe_path.stat().st_size} 字节")

    dlls = pe_imports(exe)
    installer = detect_installer(exe)

    print(f"  -> 打包器：{installer or '未识别'}")
    print(f"  -> 静默参数：{' '.join(silent_args(installer))}")
    print(f"  -> PE 依赖 DLL（{len(dlls)} 个）：")
    for d in dlls:
        print(f"      {d}")
    deps = classify_deps(dlls)
    if deps:
        print("  -> 需要的 wine 组件信号：")
        for component, hits in deps.items():
            print(f"      {component}: {', '.join(hits)}")
    else:
        print("  -> 无特殊 .NET/VC++/DirectX 依赖信号（仅系统 DLL）")
    return 0


def cmd_install(exe: str, name: str | None, dpi: int = 192, prepare_only: bool = False) -> int:
    exe_path = Path(exe)
    if not exe_path.is_file():
        print(f"文件不存在：{exe}")
        return 1
    app_name = name or exe_path.stem
    prefix = PREFIX_BASE / app_name

    print(f":: 安装 {exe_path.name} 到 prefix {prefix}")

    # 1. 建 prefix
    ok, err = create_prefix(prefix)
    if not ok:
        print(f"error: 创建 prefix 失败：{err}")
        return 1

    # 2. DPI（4K 屏）
    ok, err = set_dpi(prefix, dpi)
    if ok:
        print(f"  -> 已设置 DPI 缩放 {dpi}（{(dpi / 96 * 100):.0f}%）")
    else:
        print(f"warning: 设置 DPI 失败：{err}")

    # 3. mono/gecko 检查
    mono, gecko = has_mono_gecko(prefix)
    print(f"  -> mono: {'已装' if mono else '未装（.NET 应用需 wine-mono）'}")
    print(f"  -> gecko: {'已装' if gecko else '未装（HTML/Electron 应用需 wine-gecko）'}")

    # 4. 可选：只准备 prefix，不真正静默安装（更可控的分步验证）
    if prepare_only:
        print("  -> （--prepare-only）已就绪，未执行静默安装")
        print(f"  -> prefix 位置：{prefix}")
        print(f"  -> 下一步手动静默安装：WINEPREFIX={prefix} wine {exe_path} /S")
        return 0

    # 5. 静默安装
    installer = detect_installer(exe)
    args = silent_args(installer)
    print(f"  -> 静默安装：wine {exe_path.name} {' '.join(args)}")
    rc, out, err = run(
        ["wine", str(exe_path), *args], timeout=600, env=wine_env(prefix), drop_stderr=True
    )
    if rc != 0:
        print(f"error: 安装失败（返回码 {rc}）：{err.strip()[-500:]}")
        return 1

    # 6. 列出装进去的东西
    pf = prefix / "drive_c" / "Program Files"
    if pf.exists():
        print("  -> 安装后 Program Files 内容：")
        for p in sorted(pf.iterdir()):
            print(f"      {p.name}")
    return 0


def cmd_uninstall(name: str) -> int:
    prefix = PREFIX_BASE / name
    if not prefix.exists():
        print(f"prefix 不存在：{prefix}")
        return 1
    print(f":: 卸载 {name}（删除 prefix {prefix}）")
    shutil.rmtree(prefix)
    print("  -> 已删除")
    return 0


def cmd_dpi(name: str, scale: int) -> int:
    prefix = PREFIX_BASE / name
    if not prefix.exists():
        print(f"prefix 不存在：{prefix}")
        return 1
    ok, err = set_dpi(prefix, scale)
    if ok:
        print(f":: 已设置 {name} 的 DPI 为 {scale}")
        return 0
    print(f"error: {err}")
    return 1


def main() -> int:
    parser = argparse.ArgumentParser(description="wine 探测与实机验证脚本")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_probe = sub.add_parser("probe", help="静态探测 PE 依赖 + 打包器")
    p_probe.add_argument("exe")

    p_install = sub.add_parser("install", help="真实安装到独立 prefix")
    p_install.add_argument("exe")
    p_install.add_argument("--name", help="应用名（决定 prefix 目录名）")
    p_install.add_argument("--dpi", type=int, default=192, help="DPI 缩放（96=100%% 144=150%% 192=200%%）")
    p_install.add_argument("--prepare-only", action="store_true", help="只准备 prefix + DPI，不执行静默安装")

    p_uninstall = sub.add_parser("uninstall", help="删除指定应用的 prefix")
    p_uninstall.add_argument("name")

    p_dpi = sub.add_parser("dpi", help="设置指定 prefix 的 DPI")
    p_dpi.add_argument("name")
    p_dpi.add_argument("scale", type=int)

    args = parser.parse_args()

    if args.cmd == "probe":
        return cmd_probe(args.exe)
    if args.cmd == "install":
        return cmd_install(args.exe, args.name, args.dpi, args.prepare_only)
    if args.cmd == "uninstall":
        return cmd_uninstall(args.name)
    if args.cmd == "dpi":
        return cmd_dpi(args.name, args.scale)
    return 1


if __name__ == "__main__":
    sys.exit(main())
