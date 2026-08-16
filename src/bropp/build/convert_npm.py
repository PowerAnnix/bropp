"""convert-npm 流水线：把 npm 包（.tgz）转成 pacman 包并安装。

与 convert-deb 同构，但依赖处理不同：deb 依赖可映射到 Arch（libc6→glibc），
npm 依赖（lodash/express…）在 Arch 几乎无对应包，故**不做依赖映射**，只装
包本体到 /usr/lib/node_modules、`depends=('nodejs')`，依赖缺口在安装时显式警告。

纯函数（parse_package_json / npm_to_pkgname / sanitize_npm_version /
render_bropbuild）无副作用、可单测；run_pipeline 是编排层。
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
from ..models import PackageRecord, Source
from ..paths import BROPBUILD, cache_home
from ..render import detail, error, phase, warn
from ..state import StateStore
from ..util import run


def parse_package_json(text: str) -> dict:
    """解析 package.json，返回 dict；解析失败返回空 dict。"""
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def npm_to_pkgname(name: str) -> str:
    """npm 包名 → Arch 包名：加 nodejs- 前缀，非法字符（@ / 大写等）转 `-`。"""
    cleaned = re.sub(r"[^a-z0-9._+-]", "-", name.lower())
    cleaned = re.sub(r"-+", "-", cleaned).strip("-")
    return f"nodejs-{cleaned}"


def sanitize_npm_version(v: str) -> str:
    """npm 版本 → makepkg pkgver：`-`（prerelease 分隔）转 `_`（makepkg 用 `-` 分 pkgrel）。"""
    return v.replace("-", "_")


def render_bropbuild(
    name: str,
    version: str,
    desc: str,
    tarball_filename: str,
) -> str:
    """生成 .BROPBUILD：把 npm 包解包复制到 /usr/lib/node_modules。"""
    pkgver = sanitize_npm_version(version)
    desc = desc.replace('"', "'").replace("\n", " ")
    lines = [
        f"pkgname={name}",
        f"pkgver={pkgver}",
        "pkgrel=1",
        f'pkgdesc="{desc}"',
        "arch=('any')",
        "depends=('nodejs')",
        "options=(!strip)",
        f'source=("{tarball_filename}")',
        "sha256sums=('SKIP')",
        "",
        "package() {",
        '    install -d "$pkgdir/usr/lib/node_modules"',
        f'    cp -r "$srcdir/package" "$pkgdir/usr/lib/node_modules/{name}"',
        "}",
    ]
    return "\n".join(lines) + "\n"


def read_package_json(tarball_path: Path) -> dict:
    """解包 .tgz 读 package.json；失败返回空 dict。"""
    with tempfile.TemporaryDirectory() as tmp:
        if not run(["tar", "-xzf", str(tarball_path)], cwd=tmp).ok:
            return {}
        pkg_json = Path(tmp) / "package" / "package.json"
        if not pkg_json.exists():
            return {}
        return parse_package_json(pkg_json.read_text(encoding="utf-8", errors="replace"))


def run_pipeline(target) -> None:
    """convert-npm 完整流水线：解包 → 读 package.json → 生成 .BROPBUILD → 确认 → makepkg → 记状态库。"""
    cfg = load()
    tarball = Path(target.asset_url)
    if not tarball.is_file():
        error(f"npm 包不存在：{tarball}")
        return

    phase(f"转换 npm 包：{tarball.name}")
    data = read_package_json(tarball)
    if not data.get("name"):
        error("无法读取 npm 包的 package.json")
        return
    raw_name = data["name"]
    name = npm_to_pkgname(raw_name)
    version = str(data.get("version", "1.0.0"))
    desc = str(data.get("description", "") or "").strip()

    # 生成 .BROPBUILD（tgz 拷贝到包缓存目录）
    workdir = cache_home() / name
    workdir.mkdir(parents=True, exist_ok=True)
    tarball_filename = f"{raw_name.replace('@', '').replace('/', '-')}.tgz"
    shutil.copy2(tarball, workdir / tarball_filename)
    (workdir / BROPBUILD).write_text(
        render_bropbuild(name, version, desc, tarball_filename), encoding="utf-8"
    )

    # 展示 + 确认闸门
    detail(f"包名 {name} · 版本 {version}")
    detail(f"npm 原始名 {raw_name}")
    if data.get("dependencies"):
        deps = ", ".join(data["dependencies"].keys())
        warn(f"npm 依赖未打包到 pacman 包，运行前需自行安装：{deps}")
    warn("该包来自第三方（npm registry），未做内容审查，安装存在风险，请自行确认来源可信")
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
