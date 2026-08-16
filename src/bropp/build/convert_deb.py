"""convert-deb pipeline: convert a .deb package into a pacman package and install it.

deb→arch is mechanical work: `ar x` + `tar xf` unpack → deterministically extract
package name/version/description/dependencies from control → generate
`.BROPBUILD` (isomorphic to PKGBUILD) → `makepkg -p`. The LLM is used only for
the "deb dependency name → Arch package name" mapping (and must be verified via pacman).

Pure functions (parse_control / parse_depends_field / builtin_map / split_deb_version /
render_bropbuild) have no side effects and are unit-testable; run() is the orchestration layer.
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
from ..llm import llm_from_config
from ..models import PackageRecord, Source
from ..paths import BROPBUILD, cache_home
from ..render import detail, error, phase, warn
from ..skills import load as load_skill
from ..sources import official
from ..state import StateStore
from ..util import run


def parse_control(text: str) -> dict[str, str]:
    """Parse a Debian control file, returning {field: value} (continuation lines merged)."""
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
    """Parse the Depends field, returning clean package names (version constraints removed, arch qualifiers removed, deduplicated).

    `libc6 (>= 2.34), libssl3, foo | bar` → ["libc6", "libssl3", "foo"]
    For the "|" (or) relationship, take the first item (simplified).
    """
    names: list[str] = []
    for item in text.split(","):
        item = item.split("|")[0].strip()
        item = re.sub(r"\([^)]*\)", "", item).strip()  # strip version constraint
        item = item.split(":")[0].strip()              # strip arch qualifier (foo:any)
        if item and item not in names:
            names.append(item)
    return names


# Common deb dependency name → Arch package name (deterministic mapping covering high-frequency entries; the rest go to LLM + pacman verification)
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
    """Map deterministically using the built-in table, returning {deb name: arch name} (only hits included)."""
    return {d: a for d in deps if (a := _DEB_TO_ARCH.get(d))}


def _llm_map_deps(llm, deps: list[str]) -> dict[str, str]:
    """Map unmatched dependencies in batch using the LLM, returning {deb name: arch name} (skipped on parse failure/empty)."""
    system = load_skill("map_deps")
    user = (
        "以下 Debian 依赖名，请映射到对应的 Arch 包名（pacman 包名）。\n"
        + json.dumps(deps, ensure_ascii=False)
    )
    try:
        out = llm.complete(system, user)
    except Exception as e:
        warn(T("convert.deb_dep_map_failed", e=e))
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
    """Split a deb version `[epoch:]pkgver[-pkgrel]`, returning (epoch, pkgver, pkgrel).

    `1:2.0-1` → ("1", "2.0", "1"); `2.0-1` → (None, "2.0", "1"); `2.0` → (None, "2.0", "1").
    Default pkgrel to "1" when missing.
    """
    epoch = None
    rest = v
    if ":" in v:
        epoch, rest = v.split(":", 1)
    pkgver, _, pkgrel = rest.partition("-")
    return epoch, pkgver, pkgrel or "1"


def _sanitize_pkgver(v: str) -> str:
    """Replace illegal characters in pkgver (makepkg forbids - : / space ~) with `_`."""
    return re.sub(r"[^a-zA-Z0-9._+]", "_", v)


def render_bropbuild(
    name: str,
    version: str,
    desc: str,
    depends: list[str],
    deb_filename: str,
    arch: str = "x86_64",
) -> str:
    """Generate .BROPBUILD text (isomorphic to PKGBUILD, executed via `makepkg -p .BROPBUILD`)."""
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
        "options=(!strip)",  # binary package, don't strip
        f'source=("{deb_filename}")',
        "sha256sums=('SKIP')",  # local binary, not verified (review unnecessary, the gate is the backstop)
        "",
        "package() {",
        f'    ar x "${{srcdir}}/{deb_filename}"',
        '    tar -xf data.tar.* -C "${{pkgdir}}"',
        "}",
    ]
    return "\n".join(lines) + "\n"


def read_deb_control(deb_path: Path) -> dict[str, str]:
    """Unpack a deb and read its control (using only ar/tar, without unpacking data.tar), returning parsed fields; return an empty dict on failure."""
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
    """convert-deb full pipeline: unpack → dependency mapping → generate .BROPBUILD → confirm → makepkg → record to state store."""
    cfg = load()
    deb_path = Path(target.asset_url)
    if not deb_path.is_file():
        error(T("convert.deb_not_found", path=deb_path))
        return

    phase(T("convert.deb_title", name=deb_path.name))
    meta = read_deb_control(deb_path)
    if not meta.get("Package"):
        error(T("convert.deb_no_control"))
        return
    name = meta["Package"].lower()
    version = meta.get("Version", "1.0")
    desc = (meta.get("Description", "") or "").split("\n")[0]

    # Dependency mapping: built-in table → LLM (for misses) → pacman verification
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

    # Generate .BROPBUILD (copy the deb into the package cache dir; makepkg looks for source in startdir)
    workdir = cache_home() / name
    workdir.mkdir(parents=True, exist_ok=True)
    deb_filename = f"{name}.deb"
    shutil.copy2(deb_path, workdir / deb_filename)
    (workdir / BROPBUILD).write_text(
        render_bropbuild(name, version, desc, final_deps, deb_filename), encoding="utf-8"
    )

    # Display + confirm gate (binaries are not reviewed, only warned)
    detail(T("convert.pkg_version", name=name, version=version))
    detail(T("convert.deps_mapped", deps=" ".join(final_deps) if final_deps else T("convert.none")))
    if unmapped:
        warn(T("convert.deps_unmapped", deps=", ".join(unmapped)))
    warn(T("convert.third_party_deb_warn"))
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
