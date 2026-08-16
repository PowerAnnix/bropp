"""wine pipeline: install a Windows application (.exe installer) into an isolated wine prefix.

Positioning and boundaries (conclusions from real-machine verification, see TESTS.md 6e):
- wine suits "wine-friendly" Windows applications (e.g. NetEase Cloud Music, full
  CEF-based installer packages);
- it does not suit "Electron + PowerShell/WMI risk control + online downloader"
  applications (e.g. Doubao), which basically cannot run under wine, so a
  **compatibility pre-check** is performed before install and the user is warned on high risk.

Security boundary: wine applications are closed-source Windows binaries, no content
review is done, only "warn + confirm gate". The prefix is not tracked by pacman;
uninstall relies on `.BROREMOVE` to delete the prefix + remnants.

Key pitfalls (all encountered on real machines and avoided):
- wine's Chinese output is GBK, subprocess needs errors="replace";
- wine fixme logs flooding the pipe will hang, wineboot/install should drop stderr;
- wineboot shows a mono/gecko prompt on first run, headless will hang;
- DPI two-step: first 96 to enable high DPI in the app, then adjust to 192.

Pure functions (pe_imports / detect_installer / silent_args / classify_deps /
compat_risks) have no side effects and are unit-testable; run_pipeline is the orchestration layer.
"""

from __future__ import annotations

import time
from pathlib import Path

from ..config import load
from ..execute import confirm
from ..i18n import T
from ..models import PackageRecord, Source
from ..paths import BROREMOVE, cache_home
from ..render import detail, error, phase, warn
from ..state import StateStore
from ..util import run


# --------------------------------------------------------------------------
# Pure functions (unit-testable, verified on real machines from tools/wine_probe.py)
# --------------------------------------------------------------------------

def pe_imports(exe: str) -> list[str]:
    """Read the PE import table, returning the list of dependent DLL names (deduplicated, sorted).

    Parse with objdump -p; return an empty list for non-PE or failure. This is the
    deterministic basis for judging "whether .NET(mscoree) / VC++(vcruntime) /
    DirectX(d3d*) is needed".
    """
    result = run(["objdump", "-p", exe], timeout=30)
    if not result.ok:
        return []
    dlls: set[str] = set()
    for line in result.stdout.splitlines():
        if "DLL Name:" in line:
            name = line.split("DLL Name:", 1)[1].strip()
            if name:
                dlls.add(name.lower())
    return sorted(dlls)


def detect_installer(exe: str) -> str | None:
    """Determine the installer type: 'nsis' / 'inno' / 'msi' / None (unrecognized)."""
    result = run(["strings", "-n", "8", exe], timeout=30)
    if not result.ok:
        return None
    low = result.stdout.lower()
    if "nullsoft" in low or "nsis" in low or "narchive" in low:
        return "nsis"
    if "inno setup" in low or "innosetup" in low or "wizardimage" in low:
        return "inno"
    if "windows installer" in low and exe.lower().endswith(".msi"):
        return "msi"
    return None


def silent_args(installer: str | None) -> list[str]:
    """Return silent install arguments based on the packager."""
    if installer == "nsis":
        return ["/S"]
    if installer == "inno":
        return ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"]
    if installer == "msi":
        return ["/qn"]
    return ["/S"]


def classify_deps(dlls: list[str]) -> dict[str, list[str]]:
    """Classify DLL dependencies into wine component signals.

    Returns {component: [matched dlls]}: dotnet / vcrun / d3dx / mono.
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
    """Compatibility pre-check: return a plain-language list of high-risk signals (empty list = no high risk found).

    Based on real-machine conclusions (TESTS.md 6e):
    - Electron/Chromium characteristics → wine's EGL/GPU often crashes;
    - PowerShell/WMI calls → wine has no PowerShell (stub);
    - NSIS "online downloader" (small size + no embedded payload) → network dependency + dynamic download URL.
    """
    risks: list[str] = []
    joined = " ".join(dlls)
    if any(k in joined for k in ("libegl", "libgles", "electron", "chromium", "libcef")):
        risks.append(T("wine.risk_electron"))
    # PowerShell characteristics can only be judged from installer strings/behavior; here infer an online downloader from size + no payload
    if installer == "nsis" and exe_size < 15_000_000:
        risks.append(T("wine.risk_online_installer"))
    return risks


# --------------------------------------------------------------------------
# prefix management (connected to the bropp cache directory)
# --------------------------------------------------------------------------

def _wine_env(prefix: Path) -> dict:
    return {"WINEPREFIX": str(prefix)}


def create_prefix(prefix: Path, arch: str = "win64") -> tuple[bool, str]:
    """Create and initialize a wine prefix; return (success, brief description)."""
    env = _wine_env(prefix)
    if arch == "win32":
        env["WINEARCH"] = "win32"
    prefix.mkdir(parents=True, exist_ok=True)
    result = run(["wineboot", "--init"], timeout=180, env=env, drop_stderr=True)
    if not result.ok:
        return False, result.stderr.strip()[-300:]
    return True, ""


def set_dpi(prefix: Path, scale: int) -> tuple[bool, str]:
    """Write DPI scaling (LogPixels) to the prefix registry."""
    result = run(
        ["wine", "reg", "add", r"HKCU\Control Panel\Desktop", "/v", "LogPixels",
         "/t", "REG_DWORD", "/d", str(scale), "/f"],
        timeout=60, env=_wine_env(prefix), drop_stderr=True,
    )
    if not result.ok:
        return False, result.stderr.strip()[-300:]
    return True, ""


def has_mono_gecko(prefix: Path) -> tuple[bool, bool]:
    """Check whether mono / gecko are already installed in the prefix."""
    mono_dir = prefix / "drive_c" / "windows" / "mono"
    gecko_dir = prefix / "drive_c" / "windows" / "gecko"
    gecko32 = prefix / "drive_c" / "windows" / "syswow64" / "gecko"
    return (mono_dir.exists(), (gecko_dir.exists() or gecko32.exists()))


# --------------------------------------------------------------------------
# pipeline
# --------------------------------------------------------------------------

def run_pipeline(target) -> None:
    """wine pipeline: compatibility pre-check → create prefix → DPI → mono/gecko check → silent install → record to state store."""
    cfg = load()
    exe = target.asset_url or ""
    exe_path = Path(exe)
    if not exe_path.is_file():
        error(T("wine.installer_not_found", exe=exe))
        return

    name = target.name or exe_path.stem
    prefix = cache_home() / "wine" / name

    # 1. Compatibility pre-check
    dlls = pe_imports(exe)
    installer = detect_installer(exe)
    risks = compat_risks(dlls, installer, exe_path.stat().st_size)
    phase(T("wine.title", name=name))
    detail(T("wine.pkg_info", name=exe_path.name, installer=installer or T("wine.unrecognized")))

    # 2. Create prefix + DPI + mono/gecko
    wine_cfg = cfg.get("wine") or {}
    arch = wine_cfg.get("arch", "win64")
    dpi = int(wine_cfg.get("dpi_scale", 96))

    ok, err = create_prefix(prefix, arch)
    if not ok:
        error(T("wine.prefix_failed", err=err))
        return
    ok, err = set_dpi(prefix, dpi)
    if ok:
        detail(T("wine.dpi_scale", dpi=dpi, pct=(dpi / 96 * 100)))
    else:
        warn(T("wine.dpi_failed", err=err))

    mono, gecko = has_mono_gecko(prefix)
    mono_s = T("wine.installed") if mono else T("wine.mono_missing")
    gecko_s = T("wine.installed") if gecko else T("wine.gecko_missing")
    detail(T("wine.mono_gecko", mono=mono_s, gecko=gecko_s))

    # 3. Compatibility risk prompt + confirm gate
    if risks:
        warn(T("wine.risk_header"))
        for r in risks:
            warn(f"  - {r}")
    warn(T("wine.binary_warn"))

    if not confirm(T("common.confirm_install")):
        warn(T("common.cancelled"))
        return

    # 4. Silent install
    args = silent_args(installer)
    timeout = int(wine_cfg.get("timeout", 600))
    detail(T("wine.silent_install", name=exe_path.name, args=" ".join(args)))
    result = run(["wine", str(exe_path), *args], timeout=timeout, env=_wine_env(prefix), drop_stderr=True)
    if not result.ok:
        error(T("wine.install_failed", rc=result.returncode, err=result.stderr.strip()[-500:]))
        return

    # 5. Record to state store (source=wine) + generate .BROREMOVE (deletes the prefix)
    StateStore().upsert(
        PackageRecord(
            name=name,
            source=Source.WINE,
            version=target.version or "",
            notes=T("wine.notes", prefix=prefix),
            last_reviewed_at=time.strftime("%Y-%m-%d %H:%M:%S"),
        )
    )
    # .BROREMOVE: delete the whole prefix on uninstall (not tracked by pacman)
    remove_script = prefix / BROREMOVE
    remove_script.write_text(
        f"#!/bin/bash\n# wine prefix 清理脚本（由 bropp 生成）\nrm -rf \"{prefix}\"\n",
        encoding="utf-8",
    )
    phase(T("install.done", name=name))
    detail(T("wine.done_note"))
    detail(T("wine.dpi_hint"))
