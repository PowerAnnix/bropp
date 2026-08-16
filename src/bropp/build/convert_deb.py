"""convert-deb 流水线：把 .deb 包转成 pacman 包并安装。

deb→arch 是机械活：`ar x` + `tar xf` 解包 → 从 control 确定性提取
包名/版本/描述/依赖 → 生成 `.BROPBUILD`（与 PKGBUILD 同构）→ `makepkg -p`。
LLM 只用在「deb 依赖名 → Arch 包名」的映射（并须经 pacman 核对）。

纯函数（parse_control / parse_depends_field / builtin_map / split_deb_version /
render_bropbuild）无副作用、可单测；run() 是编排层。
"""

from __future__ import annotations

import json
import re
import shutil
import tempfile
import time
from pathlib import Path

from ..config import load
from ..execute import confirm, run_live
from ..llm import llm_from_config
from ..models import PackageRecord, Source
from ..paths import BROPBUILD, cache_home
from ..render import detail, error, phase, warn
from ..skills import load as load_skill
from ..sources import official
from ..state import StateStore
from ..util import run


def parse_control(text: str) -> dict[str, str]:
    """解析 Debian control 文件，返回 {字段: 值}（续行合并）。"""
    fields: dict[str, str] = {}
    current: str | None = None
    for line in text.splitlines():
        if line.startswith(" ") or line.startswith("\t"):
            if current:
                fields[current] += "\n" + line.strip()
        elif ":" in line:
            key, _, val = line.partition(":")
            current = key.strip()
            fields[current] = val.strip()
    return fields


def parse_depends_field(text: str) -> list[str]:
    """解析 Depends 字段，返回纯净包名（去版本约束、去架构限定、去重）。

    `libc6 (>= 2.34), libssl3, foo | bar` → ["libc6", "libssl3", "foo"]
    「|」或关系取第一项（简化）。
    """
    names: list[str] = []
    for item in text.split(","):
        item = item.split("|")[0].strip()
        item = re.sub(r"\([^)]*\)", "", item).strip()  # 去版本约束
        item = item.split(":")[0].strip()              # 去架构限定（foo:any）
        if item and item not in names:
            names.append(item)
    return names


# 常见 deb 依赖名 → Arch 包名（确定性映射，覆盖高频项；其余交给 LLM + pacman 核对）
_DEB_TO_ARCH: dict[str, str] = {
    "libc6": "glibc",
    "libssl3": "openssl",
    "libssl1.1": "openssl-1.1",
    "zlib1g": "zlib",
    "libstdc++6": "gcc-libs",
    "libgcc-s1": "gcc-libs",
    "libgtk-3-0": "gtk3",
    "libgtk2.0-0": "gtk2",
    "libcairo2": "cairo",
    "libglib2.0-0": "glib2",
    "libpango-1.0-0": "pango",
    "libgdk-pixbuf-2.0-0": "gdk-pixbuf2",
    "libx11-6": "libx11",
    "libxext6": "libxext",
    "libfreetype6": "freetype2",
    "libfontconfig1": "fontconfig",
    "libpng16-16": "libpng",
    "libjpeg62-turbo": "libjpeg-turbo",
}


def builtin_map(deps: list[str]) -> dict[str, str]:
    """用内置表确定性映射，返回 {deb 名: arch 名}（只含命中的）。"""
    return {d: a for d in deps if (a := _DEB_TO_ARCH.get(d))}


def _llm_map_deps(llm, deps: list[str]) -> dict[str, str]:
    """用 LLM 批量映射未命中的依赖，返回 {deb 名: arch 名}（解析失败/为空则跳过）。"""
    system = load_skill("map_deps")
    user = (
        "以下 Debian 依赖名，请映射到对应的 Arch 包名（pacman 包名）。\n"
        + json.dumps(deps, ensure_ascii=False)
    )
    try:
        out = llm.complete(system, user)
    except Exception as e:
        warn(f"依赖映射 LLM 调用失败：{e}")
        return {}
    from ..agent import parse_agent_output

    data = parse_agent_output(out) or {}
    result: dict[str, str] = {}
    for d in deps:
        v = data.get(d)
        if isinstance(v, str) and v.strip():
            result[d] = v.strip()
    return result


def split_deb_version(v: str) -> tuple[str | None, str, str]:
    """拆分 deb 版本 `[epoch:]pkgver[-pkgrel]`，返回 (epoch, pkgver, pkgrel)。

    `1:2.0-1` → ("1", "2.0", "1")；`2.0-1` → (None, "2.0", "1")；`2.0` → (None, "2.0", "1")。
    pkgrel 缺失时默认 "1"。
    """
    epoch = None
    rest = v
    if ":" in v:
        epoch, rest = v.split(":", 1)
    pkgver, _, pkgrel = rest.partition("-")
    return epoch, pkgver, pkgrel or "1"


def _sanitize_pkgver(v: str) -> str:
    """把 pkgver 中的非法字符（makepkg 不允许 - : / 空格 ~）替换为 `_`。"""
    return re.sub(r"[^a-zA-Z0-9._+]", "_", v)


def render_bropbuild(
    name: str,
    version: str,
    desc: str,
    depends: list[str],
    deb_filename: str,
    arch: str = "x86_64",
) -> str:
    """生成 .BROPBUILD 文本（与 PKGBUILD 同构，用 `makepkg -p .BROPBUILD` 执行）。"""
    epoch, pkgver, pkgrel = split_deb_version(version)
    pkgver = _sanitize_pkgver(pkgver)
    desc = desc.replace('"', "'").replace("\n", " ")
    deps_str = " ".join(f"'{d}'" for d in depends)
    lines = [
        f"pkgname={name}",
        f"pkgver={pkgver}",
        f"pkgrel={pkgrel}",
    ]
    if epoch is not None and epoch != "0":
        lines.append(f"epoch={epoch}")
    lines += [
        f'pkgdesc="{desc}"',
        f"arch=('{arch}')",
        f"depends=({deps_str})",
        "options=(!strip)",  # 二进制包，不 strip
        f'source=("{deb_filename}")',
        "sha256sums=('SKIP')",  # 本地二进制，不校验（审查不必要，闸门兜底）
        "",
        "package() {",
        f'    ar x "${{srcdir}}/{deb_filename}"',
        '    tar -xf data.tar.* -C "${{pkgdir}}"',
        "}",
    ]
    return "\n".join(lines) + "\n"


def read_deb_control(deb_path: Path) -> dict[str, str]:
    """解包 deb 读 control（只用 ar/tar，不解 data.tar），返回解析字段；失败返回空 dict。"""
    with tempfile.TemporaryDirectory() as tmp:
        lst = run(["ar", "t", str(deb_path)])
        members = [m.strip() for m in lst.stdout.splitlines()] if lst.ok else []
        control_member = next((m for m in members if m.startswith("control.tar")), None)
        if not control_member:
            return {}
        if not run(["ar", "x", str(deb_path), control_member], cwd=tmp).ok:
            return {}
        control_tar = Path(tmp) / control_member
        if not control_tar.exists() or not run(["tar", "xf", str(control_tar)], cwd=tmp).ok:
            return {}
        control_file = next(Path(tmp).glob("**/control"), None)
        if control_file is None:
            return {}
        return parse_control(control_file.read_text(encoding="utf-8", errors="replace"))


def run_pipeline(target) -> None:
    """convert-deb 完整流水线：解包 → 依赖映射 → 生成 .BROPBUILD → 确认 → makepkg → 记状态库。"""
    cfg = load()
    deb_path = Path(target.asset_url)
    if not deb_path.is_file():
        error(f"deb 文件不存在：{deb_path}")
        return

    phase(f"转换 deb 包：{deb_path.name}")
    meta = read_deb_control(deb_path)
    if not meta.get("Package"):
        error("无法读取 deb 包的 control 元数据")
        return
    name = meta["Package"].lower()
    version = meta.get("Version", "1.0")
    desc = (meta.get("Description", "") or "").split("\n")[0]

    # 依赖映射：内置表 → LLM（未命中）→ pacman 核对
    deps = parse_depends_field(meta.get("Depends", ""))
    mapped = builtin_map(deps)
    remaining = [d for d in deps if d not in mapped]
    if remaining:
        llm = llm_from_config(cfg)
        if llm is not None:
            mapped.update(_llm_map_deps(llm, remaining))
    final_deps: list[str] = []
    unmapped: list[str] = []
    for d in deps:
        arch = mapped.get(d)
        if arch and official.is_available(arch):
            final_deps.append(arch)
        else:
            unmapped.append(d)

    # 生成 .BROPBUILD（deb 拷贝到包缓存目录，makepkg 的 source 在 startdir 找）
    workdir = cache_home() / name
    workdir.mkdir(parents=True, exist_ok=True)
    deb_filename = f"{name}.deb"
    shutil.copy2(deb_path, workdir / deb_filename)
    (workdir / BROPBUILD).write_text(
        render_bropbuild(name, version, desc, final_deps, deb_filename), encoding="utf-8"
    )

    # 展示 + 确认闸门（二进制不审查，只警告）
    detail(f"包名 {name} · 版本 {version}")
    detail(f"依赖（映射后） {' '.join(final_deps) if final_deps else '（无）'}")
    if unmapped:
        warn(f"以下依赖未能映射到 Arch 包，请人工检查：{', '.join(unmapped)}")
    warn("该包来自第三方二进制（deb），未做内容审查，安装存在风险，请自行确认来源可信")
    detail(f"构建脚本：{workdir / BROPBUILD}")

    if not confirm("确认安装？"):
        warn("已取消")
        return

    build_timeout = (cfg.get("build") or {}).get("timeout", 1800.0)
    rc = run_live(["makepkg", "-p", BROPBUILD, "-si"], cwd=workdir, timeout=build_timeout)
    if rc != 0:
        error(f"makepkg 失败（返回码 {rc}）")
        return

    StateStore().upsert(
        PackageRecord(
            name=name,
            source=Source.CONVERTED,
            version=version,
            notes=desc,
            last_reviewed_at=time.strftime("%Y-%m-%d %H:%M:%S"),
        )
    )
    phase(f"已安装 {name}")
    detail("已写入状态库")
