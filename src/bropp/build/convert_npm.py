"""convert-npm pipeline: convert an npm package (.tgz) into a pacman package and install it.

Isomorphic to convert-deb, but dependency handling differs: deb dependencies can be
mapped to Arch (libc6→glibc), while npm dependencies (lodash/express…) have almost
no corresponding packages on Arch, so **no dependency mapping is done** — only the
package itself is installed to /usr/lib/node_modules with `depends=('nodejs')`, and
dependency gaps are explicitly warned about at install time.

Pure functions (parse_package_json / npm_to_pkgname / sanitize_npm_version /
render_bropbuild) have no side effects and are unit-testable; run_pipeline is the orchestration layer.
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
from ..i18n import T
from ..models import PackageRecord, Source
from ..paths import BROPBUILD, cache_home
from ..render import detail, error, phase, warn
from ..state import StateStore
from ..util import run


def parse_package_json(text: str) -> dict:
    """Parse package.json, returning a dict; return an empty dict on parse failure."""
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def npm_to_pkgname(name: str) -> str:
    """npm package name → Arch package name: prepend the nodejs- prefix, convert illegal characters (@ / uppercase, etc.) to `-`."""
    cleaned = re.sub(r"[^a-z0-9._+-]", "-", name.lower())
    cleaned = re.sub(r"-+", "-", cleaned).strip("-")
    return f"nodejs-{cleaned}"


def sanitize_npm_version(v: str) -> str:
    """npm version → makepkg pkgver: convert `-` (prerelease separator) to `_` (makepkg uses `-` to split pkgrel)."""
    return v.replace("-", "_")


def render_bropbuild(
    name: str,
    version: str,
    desc: str,
    tarball_filename: str,
) -> str:
    """Generate .BROPBUILD: unpack the npm package and copy it to /usr/lib/node_modules."""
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
    """Unpack a .tgz and read package.json; return an empty dict on failure."""
    with tempfile.TemporaryDirectory() as tmp:
        if not run(["tar", "-xzf", str(tarball_path)], cwd=tmp).ok:
            return {}
        pkg_json = Path(tmp) / "package" / "package.json"
        if not pkg_json.exists():
            return {}
        return parse_package_json(pkg_json.read_text(encoding="utf-8", errors="replace"))


def run_pipeline(target) -> None:
    """convert-npm full pipeline: unpack → read package.json → generate .BROPBUILD → confirm → makepkg → record to state store."""
    cfg = load()
    tarball = Path(target.asset_url)
    if not tarball.is_file():
        error(T("convert.npm_not_found", path=tarball))
        return

    phase(T("convert.npm_title", name=tarball.name))
    data = read_package_json(tarball)
    if not data.get("name"):
        error(T("convert.npm_no_pkgjson"))
        return
    raw_name = data["name"]
    name = npm_to_pkgname(raw_name)
    version = str(data.get("version", "1.0.0"))
    desc = str(data.get("description", "") or "").strip()

    # Generate .BROPBUILD (copy the tgz into the package cache dir)
    workdir = cache_home() / name
    workdir.mkdir(parents=True, exist_ok=True)
    tarball_filename = f"{raw_name.replace('@', '').replace('/', '-')}.tgz"
    shutil.copy2(tarball, workdir / tarball_filename)
    (workdir / BROPBUILD).write_text(
        render_bropbuild(name, version, desc, tarball_filename), encoding="utf-8"
    )

    # Display + confirm gate
    detail(T("convert.pkg_version", name=name, version=version))
    detail(T("convert.npm_raw_name", name=raw_name))
    if data.get("dependencies"):
        deps = ", ".join(data["dependencies"].keys())
        warn(T("convert.npm_deps_warn", deps=deps))
    warn(T("convert.third_party_npm_warn"))
    detail(T("convert.build_script", path=workdir / BROPBUILD))

    if not confirm(T("common.confirm_install")):
        warn(T("common.cancelled"))
        return

    build_timeout = (cfg.get("build") or {}).get("timeout", 1800.0)
    rc = run_live(["makepkg", "-p", BROPBUILD, "-si"], cwd=workdir, timeout=build_timeout)
    if rc != 0:
        error(T("convert.makepkg_failed", rc=rc))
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
    phase(T("install.done", name=name))
    detail(T("install.state_saved"))
