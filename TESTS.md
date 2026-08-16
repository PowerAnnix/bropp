# Testing Checklist

> Records technical details that are not yet verified, or are implemented but not fully validated in a real environment. Grouped by "type", with status annotations.

## I. Implemented but Not Verified in a Real Environment

### 1. LLM Direct Connection (Real Provider Calls)
- Status: `LLM.complete` only tests request construction using `httpx.MockTransport`; `DirectReviewer` only tests mocks and the unconfigured fallback.
- To verify:
  - Run a real review with a real API key and a real provider (DeepSeek / OpenAI / Ollama, etc.), confirming the request format, authentication headers, and response parsing (`extract_json` against real output).
  - Non-OpenAI-compatible providers (Anthropic) are currently **not supported**; confirm whether an adapter needs to be added.
  - Fallback behavior on timeout / rate limiting / error responses (`DirectReviewer.review`'s `except Exception`).

### 2. Network Proxy
- Status: `net.py` only tests return values via `monkeypatch`; **real-world testing confirmed that `git clone` of aur.archlinux.org fails with SSL when no proxy is configured** (local Manjaro + domestic network).
- To verify:
  - After configuring `[network] proxy`, `httpx` (AUR RPC, LLM) actually routes through the proxy.
  - Whether the `flatpak search` subprocess actually inherits the proxy environment variables.
  - Whether `git clone` routes through the proxy (`git`'s compatibility with `all_proxy`).

### 3. Loading of skills After Installation
- Status: Confirmed that `bropp/skills/review_pkgbuild.md` is bundled into the wheel; `load_skill` works in dev mode.
- To verify: After a real `pip`/`uv` install (non-editable), whether `importlib.resources.files("bropp.skills")` can read the `.md`.

### 4. AUR RPC
- Status: `search`/`info` run, but SSL EOF / sporadic failures have been observed; `info` fields and exceptions are implemented.
- To verify: Behavior under rate limiting (RPC has rate limits); whether a retry strategy needs to be added.

### 5. Real Installation via `install` (Non-dry-run)
- Status: All three channels only went through `--dry-run` verification; real installation (`sudo pacman` / `makepkg -si` / `flatpak install`) has not been executed.
- To verify: Confirm gate interaction, `run_live` passthrough, and post-install state store writes.

### 6. Real Installation of the Three `adinstall` Platforms
- Status: The pure functions of convert-deb / convert-npm / build-source and "unpack & read metadata" have been verified end-to-end (constructing real deb / tgz / tarball), but **real `makepkg -p .BROPBUILD -si` has not been executed** (requires sudo + real machine).
- To verify (real machine at beta release):
  - convert-deb: converting a real .deb to a pacman package, `ar`/`tar` unpacking, dependency mapping + `pacman -Si` cross-check, and whether `.BROPBUILD` can be built and installed by `makepkg`.
  - convert-npm: unpacking a real .tgz, the `/usr/lib/node_modules` layout, the `nodejs` runtime dependency.
  - build-source: quality of the LLM-generated `.BROPBUILD`, `makepkg -s` dependency installation + `makepkg -Cf` build + bounded retry's real convergence (`build.max_retries`), `makepkg -i` installation.

### 6c. Git Upstream for build-source (Compiling from a Shallow Clone)
- Status: `is_git_url` (heuristic detection of a git repository) / `clone_source` (`git clone --depth` through proxy) / `git_version` (version fallback chain) are implemented with unit tests (`tests/test_build.py`); `_acquire_source` has converged three source types — shallow-cloning a git repo into the workdir, copying a local directory, and copying a tarball — into one unified pipeline ("detect build system + list directory → LLM generates .BROPBUILD"). `.BROPBUILD` generation already distinguishes `source_mode` (tarball / dir). But **not yet verified with a real git repository + LLM + makepkg**.
- To verify (real network + LLM + makepkg environment):
  - A real git project (e.g. lazygit, a Go project with no release tarball): `bropp adinstall` via the git branch can clone, detect the go build system, and the LLM-generated `.BROPBUILD` (source=() left empty, build() cd into directory and compile) can be built and installed normally by `makepkg`.
  - The latency / success rate of `git clone --depth 1` shallow clone against real GitHub (with proxy); `git_version`'s behavior falling back to the commit short hash for repos without tags, and for shallow clones that cannot retrieve tags.
  - `is_git_url` misjudgment risk: a normal GitHub release direct link (containing `/releases/download/`) should not be misjudged as git; whether the `asset_url` produced by real `adsearch` would be wrongly routed to the git branch.
  - Whether the `build.git_depth` config actually takes effect on `git clone` depth; whether scenarios requiring full history (`git describe` to get tags) need a larger depth.
  - `.BROPUPDATE` generation: after installing a built package from a git upstream, `~/.cache/bropp/<name>/.BROPUPDATE` should be generated (`git ls-remote` compares commit short hashes, and only when there is a new version runs `bropp adinstall <repo>` to rebuild); the `update` command's `_update_managed` should be able to find and execute it. Verify on a real machine "idempotent exit when no update, trigger rebuild when there is an update".

### 6d. aur-extract (Survival Strategy After AUR Source Compromise)
- Status: `extract_source_sums` (reuses `parse_arrays` to extract source/sums), `check_blocked_source` (poisoned-repo blacklist detection) are implemented with unit tests (`tests/test_aur_extract.py`); the full pipeline in `build/aur_extract.py` (pull PKGBUILD → poisoned-repo detection → LLM translates .BROPBUILD → confirm → makepkg → record to state store) is in place; the `adinstall --from aur <pkg>` entry point is wired up. But **not yet verified with a real AUR package + LLM + makepkg**.
- To verify (real network + LLM + makepkg environment):
  - A real AUR package (pick one with standard structure): whether `adinstall --from aur <pkg>` can pull the PKGBUILD, extract source/sums, and the LLM-generated .BROPBUILD (reusing source+sums, rewriting build/package) can be built and installed normally by `makepkg`.
  - AUR packages containing local patch files: whether .BROPBUILD correctly references the local patch (without re-downloading it from the network).
  - `sources.blocked_sources` blacklist: after filling in a real poisoned-repo domain, whether a matching source is correctly rejected with a hint to "abandon AUR and obtain it from git/other channels".
  - Updates after extraction: whether `.BROPUPDATE` queries the upstream directly (without pulling the original AUR); whether the hint when the upstream source is unavailable matches expectations (prompting a re-run of adsearch).
  - Whether structurally complex PKGBUILDs (source with variable concatenation / command substitution) are correctly fail-open under `parse_arrays` (returns empty → falls back to a hint "unable to auto-extract" rather than crashing).

### 6e. Wine Platform (Installing Windows Applications via Wine)
- Status: **Already landed in bropp** (`build/wine.py`: pure functions `pe_imports`/`detect_installer`/`classify_deps`/`compat_risks` + prefix management + `run_pipeline`; `adinstall --from local /path/x.exe` or `adinstall /path/x.exe` routes through wine). Config items `wine.dpi_scale` (default 96) / `wine.arch` / `wine.timeout`. Real-machine verification was done with a standalone script `tools/wine_probe.py`. Environment: wine-11.14 + winetricks 20260125 + Wayland + 4K display.
- Conclusions verified on a real machine (important, directly driving wine module design):
  - **wine general capabilities work**: prefix initialization, mono/gecko installation, GUI program (notepad) launch, and DPI registry (`HKCU\Control Panel\Desktop\LogPixels`) settings all verified.
  - **Two-step DPI approach** (key experience, verified with NetEase CloudMusic): on a 4K display 192 (200%) gives the best appearance, but **some applications (e.g. NetEase CloudMusic) do not enable high-DPI support by default**, and directly setting 192 causes "the window is drawn large but content is only rendered in the bottom-left 1x area" misalignment. Correct approach: **first set 96 (100%) → enable high DPI inside the application → then adjust back to 192**. The wine module needs to support "DPI can be changed at any time" + prompt the user for the two-step operation.
  - **Encoding pitfall**: wine command Chinese output is GBK, `subprocess` needs `errors="replace"` tolerant decoding, otherwise `UnicodeDecodeError`.
  - **stderr flooding pitfall**: wine's fixme logs can flood the pipe buffer and cause `subprocess` to hang; wineboot/install-type commands should discard stderr (`stderr=DEVNULL`).
  - **mono/gecko first-time initialization**: `wineboot --init` pops up a mono/gecko install prompt, which may hang headless; need `WINEDLLOVERRIDES="mscoree,mshtml="` to disable, or pre-install wine-mono/wine-gecko.
- **Doubao (ByteDance AI client) failure case** (2026-08-16, real machine):
  - Symptom: the online installer (NSIS, project name SamanDownloader, a 6.9MB pure downloader) crashes with a deadlock (`Unhandled page fault` + `heap.c` deadlock) after clicking "Install now".
  - Root cause (confirmed by logs): ① the installer calls **PowerShell** (`powershell -Command "(Get-WmiObject Win32_ComputerSystemProduct).UUID"`) to read a hardware fingerprint for device risk control, but wine's powershell is a **stub (unimplemented)**; ② the client is an **Electron/Chromium** app, and wine's EGL/GPU acceleration initialization failed (`libEGL failed to create dri2 screen`).
  - Conclusion: apps like Doubao that combine "Electron + PowerShell/WMI risk control + online installer" are **basically impossible to run under wine** (a fundamental limitation, not something code can work around). But user feedback indicates that Doubao's **older full installer** "runs roughly normally" under wine — meaning "online downloader" is a higher-risk signal than "Electron".
- **Compatibility prediction signals (written into wine module's deterministic checks)**:
  - Detecting `powershell` / `WMI` calls (`strings` or PE imports) → high risk: wine has no PowerShell.
  - Detecting Electron/Chromium traits (`libEGL`, `electron`, `chromium`) → high risk.
  - NSIS "online downloader" (small size + SamanDownloader/UrlDownloader traits + no embedded payload) → high risk: network dependency + dynamic download URLs.
- **NetEase CloudMusic success case** (2026-08-16, real machine, the wine module's first complete success):
  - Installer: 150MB full NSIS (not an online downloader), `/S` silent install succeeded; files land in `Program Files (x86)\NetEase\CloudMusic\`.
  - Dependencies: CEF kernel (`libcef.dll` 132MB) + ffmpeg audio/video libraries + **bundled `msvcp120.dll`/`msvcr120.dll` (VC++2013)**, no extra .NET/VC++ needed.
  - Running: `cloudmusic.exe` launches successfully, can play music and show the login window. **Only blemish**: `regsvr32 Orpheus_shell_ext.dll` failed (right-click menu integration, does not affect running).
  - Conclusion: NetEase CloudMusic is a wine-friendly application (CEF-based, has an official Linux version so the Windows version is relatively "honest"). The "install → run → remove" success case for the wine module is achieved.
- To verify (real machine at beta release, `bropp adinstall` via wine rather than `tools/wine_probe.py`):
  - Whether `bropp adinstall /path/to/NeteaseCloudMusic.exe` (wine platform) can reproduce the real-machine success: create prefix → DPI → silent install → cloudmusic.exe launch and playback.
  - Whether `.BROREMOVE` (delete prefix) really uninstalls cleanly; wine packages are **not auto-updated** (consistent with converted, a design decision: manually `adinstall` the new installer to overwrite), no `.BROPUPDATE`.
  - Whether the compatibility prediction (`compat_risks`) correctly gives a high-risk warning before installation for "online downloader" apps like Doubao.
  - The actual user experience of the `wine.dpi_scale` two-step approach (96 → enable high DPI inside the app → 192).

### 6b. adsearch → adinstall Download Closed Loop (Network Direct Links)
- Status: `fetch.download_to_cache` (unified download: SSRF public-IP validation + size cap + proxy) is implemented with unit tests (`tests/test_fetch.py`, using `httpx.MockTransport`); `build._ensure_local` already uniformly downloads http(s) direct links to local files before `dispatch`. But **not yet verified with real network + real direct links**.
- To verify (real network + LLM + makepkg environment):
  - `bropp adsearch code` (VS Code, pattern-store hit → official API direct link) → `bropp adinstall code` can really download the .deb and go through the convert-deb pipeline.
  - Downloading under proxy: after configuring `[network] proxy`, `download_to_cache`'s httpx requests actually route through the proxy (blocked direct links like GitHub releases).
  - Size cap: adinstall downloads use `build.download_max_bytes` (default 512MB, for larger source/installer packages); agent reconnaissance uses `agent.download_max_bytes` (default 50MB). The two are separate; verify on a real machine whether extreme packages over 512MB still need further increase.
  - SSRF validation under real DNS does not falsely block normal public direct links, and does block internal/local addresses.
  - On download failure (404 / network disconnect), `_ensure_local` returns None, `adinstall` aborts cleanly without entering the pipeline, and no partial files are left behind.

### 7. Agent Reconnaissance in adsearch (Definite Tier / Fuzzy Tier)
- Status: `build_recon_prompt` has been reworked to "asset_url nullable + definite/fuzzy boundary", but **agent reconnaissance has not been run with a real LLM** (existing tests only mock the prompt structure).
- To verify (real LLM):
  - Definite tier (e.g. VS Code / lazygit): whether the agent can provide a direct link + correct platform.
  - Fuzzy tier (e.g. WeCom / dynamic CDN official sites): whether the agent can restrain itself to give "channel + suggestion" and leave asset_url empty, rather than hard-guessing a direct link.
  - Dependency mapping (convert-deb's `_llm_map_deps`): whether real LLM output can be correctly parsed by `parse_agent_output`.

## II. Edge Cases to Cover

- `parse_pacman_search`: epoch (`1:xxx`), `[installed: ...]` annotations, missing description line, overly long description, same-named packages across multiple repos, `(group)` suffix.
- `parse_qm`: behavior under special package names from `pacman -Qm`.
- Chinese localization: Chinese annotations in pacman output (`[已安装]`, `名字 :`, etc.) must not break parsing.
- `render`'s markup escaping: whether package names/descriptions containing `[` `]`, `*`, `[bold]`, etc. render safely.
- `extract_json`: nested JSON, multiple JSON blocks, Chinese summaries in AI output.
- `checks.git_checks.committed_binaries`: real ELF / binary disguised as text / multi-file performance.

## III. State Store Tests (Implemented, Remaining Edge Cases to Add)

- Covered (`tests/test_state.py`): upsert/get/remove/list_all, corrupted-JSON tolerance.
- To add: atomic writes (a mid-write failure must not corrupt the original file), state store version migration.

## IV. Implemented but Requiring Real-Machine End-to-End Verification (All Former "To Implement" Items Have Landed)

The following features are implemented (code + unit tests in place); what remains is **real-environment end-to-end verification**, itemized in Section I: `agent` (bounded agent + whitelist tools), `adsearch` (agent reconnaissance + install-target documentation), `adinstall` (platform dispatch + `.BROP*` generation + bounded retry), `AUR extraction` (PKGBUILD → `.BROPBUILD`), `wine` (wine install + removal script), `report` (review history).

## V. Interactive / UX Manual Verification

- Confirmation gate: `y/N` interaction, default values, behavior in non-tty (pipe/CI) environments (install/remove/update all use `confirm()`, not yet tested live).
- Live output: whether `makepkg`/`pacman`/`flatpak` progress is transmitted in real time (`run_live` not yet tested live).
- Flag translation boundaries: `-Syu`, `-Ss <word>`, `-S <pkg>`, `-Rs <pkg>`, `--version`/`-V`, `bropp` with no arguments (help).
- `bropp config`: whether the `--dump` example config can be directly `cp`'d to config.toml and take effect.
- `update` real run: AUR batch query (102 packages) timeout/rate-limiting; whether skipping "no PKGBUILD" on cloning an empty repo (renamed package) is reasonable; installing packages one by one via `makepkg -si`.
- `status` drift detection: after uninstalling a package, whether `status` correctly marks it red as "system uninstalled".
