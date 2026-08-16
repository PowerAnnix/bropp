"""wine 流水线：把 Windows 应用（.exe 安装包）装进隔离的 wine prefix。

定位与边界（实机验证结论，见 TESTS.md 6e）：
- wine 适合「wine 友好」的 Windows 应用（如网易云，CEF 系全量安装包）；
- 不适合「Electron + PowerShell/WMI 风控 + 在线下载器」类应用（如豆包），
  这类 wine 基本跑不了，故安装前做**兼容性预判**，高风险时警告用户。

安全边界：wine 应用是闭源 Windows 二进制，不做内容审查，只「警告 + 确认闸门」。
prefix 是 pacman 追踪不到的，卸载靠 `.BROREMOVE` 删 prefix + 残留。

关键坑（均已实机踩过并规避）：
- wine 中文输出是 GBK，subprocess 需 errors="replace"；
- wine fixme 日志刷爆 pipe 会卡死，wineboot/install 应丢 stderr；
- wineboot 首次弹 mono/gecko 提示，headless 会卡；
- DPI 两步法：先 96 在软件内开高 DPI，再调 192。

纯函数（pe_imports / detect_installer / silent_args / classify_deps /
compat_risks）无副作用、可单测；run_pipeline 是编排层。
"""

from __future__ import annotations

import subprocess
import time
from pathlib import Path

from ..config import load
from ..execute import confirm
from ..models import PackageRecord, Source
from ..paths import BROREMOVE, cache_home
from ..render import detail, error, phase, warn
from ..state import StateStore


def run(cmd: list[str], *, timeout: int = 120, env: dict | None = None, drop_stderr: bool = False) -> tuple[int, str, str]:
    """跑外部命令，返回 (returncode, stdout, stderr)，不抛异常。

    drop_stderr=True 时丢弃 stderr（wine fixme 日志刷爆 pipe 会卡死）。
    wine 中文输出是 GBK，用 errors="replace" 容错解码避免 UnicodeDecodeError。
    """
    import os

    full_env = dict(os.environ)
    if env:
        full_env.update(env)
    try:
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
# 纯函数（可单测，来自 tools/wine_probe.py 的实机验证）
# --------------------------------------------------------------------------

def pe_imports(exe: str) -> list[str]:
    """读 PE 的 import 表，返回依赖的 DLL 名列表（去重、排序）。

    用 objdump -p 解析；非 PE 或失败返回空列表。这是判断「是否需要
    .NET(mscoree) / VC++(vcruntime) / DirectX(d3d*)」的确定性依据。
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
    """判断安装包类型：'nsis' / 'inno' / 'msi' / None（未识别）。"""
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
    return ["/S"]


def classify_deps(dlls: list[str]) -> dict[str, list[str]]:
    """把 DLL 依赖分类成 wine 组件信号。

    返回 {component: [命中的 dll]}：dotnet / vcrun / d3dx / mono。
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


def compat_risks(dlls: list[str], installer: str | None, exe_size: int) -> list[str]:
    """兼容性预判：返回高风险信号的人话列表（空列表 = 未发现高风险）。

    依据实机结论（TESTS.md 6e）：
    - Electron/Chromium 特征 → wine 的 EGL/GPU 常崩；
    - PowerShell/WMI 调用 → wine 无 PowerShell（stub）；
    - NSIS「在线下载器」（体积小 + 无嵌入 payload）→ 联网依赖 + 下载地址动态。
    """
    risks: list[str] = []
    joined = " ".join(dlls)
    if any(k in joined for k in ("libegl", "libgles", "electron", "chromium", "libcef")):
        risks.append("检测到 Electron/Chromium/CEF 内核，wine 的 GPU 渲染可能异常（可尝试软渲染）")
    # PowerShell 特征只能从安装包字符串/行为判断，这里从体积 + 无 payload 推断在线下载器
    if installer == "nsis" and exe_size < 15_000_000:
        risks.append("疑似 NSIS「在线下载器」（体积小，可能安装时联网下载 + 调 PowerShell/WMI 风控），wine 大概率失败")
    return risks


# --------------------------------------------------------------------------
# prefix 管理（接 bropp 缓存目录）
# --------------------------------------------------------------------------

def _wine_env(prefix: Path) -> dict:
    return {"WINEPREFIX": str(prefix)}


def create_prefix(prefix: Path, arch: str = "win64") -> tuple[bool, str]:
    """创建并初始化 wine prefix；返回 (成功, 简述)。"""
    env = _wine_env(prefix)
    if arch == "win32":
        env["WINEARCH"] = "win32"
    prefix.mkdir(parents=True, exist_ok=True)
    rc, _, err = run(["wineboot", "--init"], timeout=180, env=env, drop_stderr=True)
    if rc != 0:
        return False, err.strip()[-300:]
    return True, ""


def set_dpi(prefix: Path, scale: int) -> tuple[bool, str]:
    """写 DPI 缩放（LogPixels）到 prefix 注册表。"""
    rc, _, err = run(
        ["wine", "reg", "add", r"HKCU\Control Panel\Desktop", "/v", "LogPixels",
         "/t", "REG_DWORD", "/d", str(scale), "/f"],
        timeout=60, env=_wine_env(prefix), drop_stderr=True,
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
# pipeline
# --------------------------------------------------------------------------

def run_pipeline(target) -> None:
    """wine 流水线：兼容性预判 → 建 prefix → DPI → mono/gecko 检查 → 静默安装 → 记状态库。"""
    cfg = load()
    exe = target.asset_url or ""
    exe_path = Path(exe)
    if not exe_path.is_file():
        error(f"安装包不存在：{exe}")
        return

    name = target.name or exe_path.stem
    prefix = cache_home() / "wine" / name

    # 1. 兼容性预判
    dlls = pe_imports(exe)
    installer = detect_installer(exe)
    risks = compat_risks(dlls, installer, exe_path.stat().st_size)
    phase(f"wine 安装：{name}")
    detail(f"安装包 {exe_path.name} · 打包器 {installer or '未识别'}")

    # 2. 建 prefix + DPI + mono/gecko
    wine_cfg = cfg.get("wine") or {}
    arch = wine_cfg.get("arch", "win64")
    dpi = int(wine_cfg.get("dpi_scale", 96))

    ok, err = create_prefix(prefix, arch)
    if not ok:
        error(f"创建 wine prefix 失败：{err}")
        return
    ok, err = set_dpi(prefix, dpi)
    if ok:
        detail(f"DPI 缩放 {dpi}（{(dpi / 96 * 100):.0f}%）")
    else:
        warn(f"设置 DPI 失败：{err}")

    mono, gecko = has_mono_gecko(prefix)
    detail(f"mono: {'已装' if mono else '未装（.NET 应用需 wine-mono）'} · gecko: {'已装' if gecko else '未装（HTML/CEF 应用需 wine-gecko）'}")

    # 3. 兼容性风险提示 + 确认闸门
    if risks:
        warn("兼容性预判发现高风险信号：")
        for r in risks:
            warn(f"  - {r}")
    warn("该包是 Windows 二进制（wine），未做内容审查，安装存在风险，请自行确认来源可信")

    if not confirm("确认安装？"):
        warn("已取消")
        return

    # 4. 静默安装
    args = silent_args(installer)
    timeout = int(wine_cfg.get("timeout", 600))
    detail(f"静默安装：wine {exe_path.name} {' '.join(args)}")
    rc, _, err = run(["wine", str(exe_path), *args], timeout=timeout, env=_wine_env(prefix), drop_stderr=True)
    if rc != 0:
        error(f"wine 安装失败（返回码 {rc}）：{err.strip()[-500:]}")
        return

    # 5. 记状态库（source=wine）+ 生成 .BROREMOVE（删 prefix）
    StateStore().upsert(
        PackageRecord(
            name=name,
            source=Source.WINE,
            version=target.version or "",
            notes=f"wine 安装（prefix: {prefix}）",
            last_reviewed_at=time.strftime("%Y-%m-%d %H:%M:%S"),
        )
    )
    # .BROREMOVE：卸载时删掉整个 prefix（pacman 追踪不到）
    remove_script = prefix / BROREMOVE
    remove_script.write_text(
        f"#!/bin/bash\n# wine prefix 清理脚本（由 bropp 生成）\nrm -rf \"{prefix}\"\n",
        encoding="utf-8",
    )
    phase(f"已安装 {name}")
    detail("已写入状态库（来源：wine）")
    detail("提示：部分应用需先在软件内开启高 DPI，再调 wine.dpi_scale 到 192 获得最佳观感")
