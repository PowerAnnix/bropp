# bropp — Better Replacement Of Paru

> A multi-source, guardrailed auxiliary package management tool for Arch Linux.
> One set of commands to manage the official repository / Flatpak / AUR / self-built packages — lowers the barrier for newcomers, and keeps a fallback ready for the day AUR goes down.
> Core goal: replace conventional AUR helpers like paru / yay.

> **Languages:** English | [简体中文](README.zh-CN.md)

---

## Installation

Requirements: Arch Linux (or a derivative), Python ≥ 3.12, [uv](https://docs.astral.sh/uv/), plus the system tools listed in [Dependencies](#dependencies-runtime-environment).

```bash
sudo pacman -S uv          # install uv first if you don't have it
uv tool install git+https://github.com/PowerAnnix/bropp
bropp --version
```

> Prefer a release wheel? Download `bropp-0.2.0b0-py3-none-any.whl` from [Releases](https://github.com/PowerAnnix/bropp/releases), then `uv tool install ./bropp-0.2.0b0-py3-none-any.whl`.

---

## Developer Foreword: What Problem We're Solving

### Background

Arch Linux's official repository has limited coverage, and a large amount of software relies on the AUR (Arch User Repository). But the AUR is a community-uploaded repository; the official maintainers explicitly do not vouch for its content safety, so users must review every package's PKGBUILD themselves.

### The Spur of Recent Security Incidents

- **August 2025**: Arch infrastructure (website, AUR, forums) suffered sustained DDoS denial-of-service attacks, and the AUR had two separate service outages.
- **June 2026 to present**: The AUR experienced a large-scale malicious package supply-chain attack. Attackers bulk-adopted unmaintained orphan packages, pushed malicious updates, and injected binary backdoors into package repositories (a typical example being the 43KB `optimizer` ELF hidden in `storageexplorer-bin`, suspected to be the first stage of a "two-stage attack plan"). The maintainers temporarily suspended new account registration and restricted package adoption and pushes.

### Pain Points of Existing Tools

Existing AUR helpers (paru / yay) essentially do only two things: **download + build**. They completely offload the responsibility of "reviewing the PKGBUILD" onto the user.

This leaves users in a dilemma:

- Blindly updating → high risk of getting infected;
- Manually reading PKGBUILD and git diff line by line → requires a lot of effort and expertise, an unaffordable cost for newcomers.

### What We're Building

bropp's goal is not "yet another downloader" but a **multi-source, guardrailed auxiliary package management tool**, focused on three directions:

1. **Multi-source unification, lowered barrier**: official repository, Flatpak, AUR, and "non-Arch-ecosystem" software like deb / npm / source / wine are all managed through the same set of `search` / `install` / `update` / `remove`. Newcomers don't need to separately learn pacman, flatpak, AUR helpers, and apt / npm / wine each on their own; a single state store manages all sources, reducing maintenance hassle.

2. **Necessary review, not perfect defense**: The AUR is a community repository whose safety is not guaranteed by the maintainers, and the 2026 supply-chain attacks show you can't update with your eyes closed. bropp uses "deterministic checks (source switching / checksums / dangerous patterns) + metadata signals + AI review" to assign each package an **aggregate trust score**, leaving the decision to the user — the AI only makes recommendations, never executes. (This is "reducing probability," not "mathematical proof"; see "Remaining Problems" at the end.)

3. **A fallback when the AUR is unavailable**: The AUR has a record of DDoS outages, malicious attacks, and registration suspensions. When the AUR goes down, or when a package isn't in the AUR or fails its score, `adinstall` / `adsearch` can build from deb / npm / source / wine and other sources; the three "self-built package" types `converted` / `built` / `wine` maintain a complete build / update / remove lifecycle through the `.BROPBUILD` / `.BROREMOVE` / `.BROPUPDATE` trio.

### Current State and Vision (Honest Account)

- **Implemented**: search, install, update, and uninstall for the official repository / Flatpak / AUR; AUR review (deterministic checks + AI review + aggregate score); state store provenance; incremental git updates; recursive dependency resolution; version semantic comparison; `adinstall` cross-platform conversion installation for local deb / npm / source (build-source) / wine / AppImage / git repos / AUR extraction (aur-extract); `adsearch` reconnaissance producing "install target documents" and wiring up direct network downloads; `.BROPUPDATE` automatic updates (git upstream + GitHub tarball); cache cleanup (`clean`); pacman flag mapping; zh/en bilingual.
- **In progress**: `M15 packaging & release` — write the PKGBUILD, publish to the AUR, bump to 0.2.0 stable.

> The wine platform has been verified on real hardware (Netease Cloud Music succeeded, Doubao failed); see TESTS.md "6e" and the compatibility pre-judgment in build/wine.py.

---

## Development Approach

### One-Sentence Positioning

> bropp is not a "chatty agent," but a set of **AI-engine-powered, guardrailed package management commands**.
> Multi-source unification lowers the barrier, necessary review preserves safety, adinstall serves as the survival fallback; the AI only makes recommendations, and decisions and actions always remain in the user's hands.

### Core Principles

1. **Predictability > conversational feel**: subcommands are primary; the AI is invoked on demand as an engine inside commands, not as a free-form chat REPL.
2. **State persisted to disk**: all conclusions are written to a local JSON state store (with a version number); the tool never relies on any AI "memory."
3. **AI only recommends, never executes**: the AI can only "read + generate" (produce reports and scripts); the actual install/update/migration is performed by the main program, and always goes through user confirmation.
4. **Bounded agent + whitelisted tools**: exploratory tasks (finding download links, judging build types) allow agent loops, but the tools are whitelisted (search / fetch / download / read-only commands / script generation), have a step limit, can be aborted, and write access is restricted to the cache directory; the execution domain (makepkg / wine / pacman) is never among the agent's tools.
5. **Pluggable**: channels (sources), security checks (checks), and AI review (review) are all replaceable interfaces; adding a channel or check or swapping in another agent doesn't touch the command layer.

### Multi-Channel Decision

Fixed priority: **official repository > Flatpak > AUR > converted/built (adinstall fallback)**.

- Official repository: safest, first choice;
- Flatpak: sandbox isolation + signatures, the preferred home for GUI applications;
- AUR: **handle with care** — don't blindly trust, but don't throw the baby out with the bathwater. Each package gets an **aggregate score** (see next section), from which a "recommended / caution / not recommended" install suggestion is derived, leaving the decision to the user;
- converted / built: last resort (when the Arch ecosystem truly lacks it, or the AUR score fails but it's still needed, go through `adinstall` to build it yourself).

> The AUR is a community repository whose content safety is not guaranteed by the maintainers, but it is irreplaceable in "coverage breadth" and "convenience." bropp's approach is not to abandon the AUR, but to assign it an **aggregate trust score** via "deterministic checks + metadata signals + AI review," letting users decide on an informed basis — "score + suggestion" and converted/built's "build it yourself" are complementary rather than substitutes: the former is effortless but requires caution, the latter is laborious but more controllable.

Correspondence between sources and level labels (`PackageRecord.source`):

| `source` field | Level label | Authoritative registry |
|---------------|----------|--------------|
| `official`    | `[pool]` | `pacman -Q` |
| `flatpak`     | `[pool]` | `flatpak list` |
| `aur`         | `[AUR]`  | bropp (`pacman -Qm` only knows it's a "foreign package"; only bropp records its provenance) |
| `converted`   | `[converted]` | bropp |
| `built`       | `[built]` | bropp |
| `wine`        | `[wine]`  | bropp (Windows applications installed via wine; only bropp records their provenance) |
| `appimage`    | `[appimage]` | bropp (single-file executable, deployed directly to appimage.dir) |

> For official repository and Flatpak packages, bropp's record is only a "mirror" (re-aligned on every `update`/`status`); only the five types `aur`/`converted`/`built`/`wine`/`appimage` make bropp's record an irreplaceable source of provenance.

### AUR Review and Aggregate Scoring

bropp aggregates three layers of signals for each AUR package into an **aggregate trust score**, mapped to a suggestion level (recommended / caution / not recommended):

1. **Deterministic checks (no AI involved, score-reducing)**: dangerous patterns (`curl|sh`, `rm -rf`, base64/eval), committed binary ELFs, force-push / single commit, maintainer changes, etc. **These signals are the main defense against the current wave of attacks.**
2. **Metadata signals (weighted)**: vote count, popularity, orphan packages, **recently adopted orphan packages** (high risk), out_of_date, first commit time.
3. **AI review (direct LLM call)**: passes changed PKGBUILD / diffs to an LLM (OpenAI-compatible interface) to produce a plain-language conclusion with a confidence level. Review is a "read-only" scenario; the model has no tools. Only the exploration steps of adsearch/adinstall use whitelisted tools.

Aggregate score → suggestion level; install / update displays the score and suggestion before installing, and the user ultimately confirms. The purpose of the score is to give the user "an informed suggestion," not to make the decision for them.

### Command Family

| Command | Description | AI involvement |
|------|------|-----------|
| `search`   | keyword → exact package name + acquisition path (deterministic search + relevance ranking) | none |
| `install`  | install an exact package from a specified source (deterministic, no selection AI; AUR still runs review) | medium |
| `adinstall`| high-risk command: convert local deb / npm / source / wine / AppImage / git repos into pacman packages and install; `--from aur` extracts AUR upstream and builds it yourself | high |
| `adsearch` | search for software "not in Arch" (npm/GitHub/deb/wine), agent reconnaissance + ranking, produces install targets (direct-link downloadable) | high |
| `update`   | official `pacman -Syu` + Flatpak + AUR review updates (diff-only review) + `.BROPUPDATE` self-built package updates | medium |
| `remove`   | uninstall a package and clean up the state store (converted/built/wine run `.BROREMOVE` first) | none |
| `clean`    | clean caches (`-Scc`): pacman package cache + download cache; `--all` also deletes stateful caches | none |
| `inventory`| inventory all AUR packages and produce a migration suggestion list | none |
| `status`   | read the state store and show what's installed and via which channel | none |
| `report`   | view a package's historical review conclusions | none |

All commands simultaneously provide pacman-style short flags (`-S`, `-Ss`, `-Syu`, `-Rs`, `-Q`, `-U`, `-Sc`, `-Scc`, etc.), equivalent across both tracks. See "flag mapping" below for the flag mapping table.

### Build / Update / Remove Scripts (`.BROP*`)

The three package types converted / built / wine are not native to pacman / AUR — they have no AUR repo to `git pull` and no standard PKGBUILD to trace. To let these "self-installed packages" be managed by the build / update / remove trio just like AUR packages, adinstall generates scripts for each package under `~/.cache/bropp/<name>/`, forming its complete lifecycle (appimage is a single-file direct deployment and needs no `.BROPBUILD`):

| Script | Purpose | Generated by | Executed by | When |
|------|------|--------|--------|------|
| `.BROPBUILD` | build script (isomorphic with PKGBUILD, containing `source=`, `build()`, dependencies) | adinstall (LLM-generated) | `makepkg -p .BROPBUILD` | at install / build time |
| `.BROREMOVE` | remove script (cleans up side effects pacman can't track, e.g. wine prefix) | adinstall (LLM-generated) | `remove` command | at uninstall time |
| `.BROPUPDATE` | update script (idempotently determines "whether there's a new version" and updates) | adinstall (LLM-generated) | `update` command | at update time |

Key points:

- **The three scripts are the lifecycle contract of "bropp self-built packages"**, replacing the AUR's PKGBUILD + git repo; only converted / built / wine use them, while AUR packages go through PKGBUILD + `git pull` and are unrelated to them.
- **The LLM only generates, never executes**: the scripts are written by adinstall's agent into the cache directory (write access restricted to the cache), and actual execution is always done by the main program in `makepkg` / `bash`, behind a human-confirmation gate.
- Script names are centrally defined as constants in `paths.py` (`BROPBUILD` / `BROREMOVE` / `BROPUPDATE`), uniformly referenced everywhere without hardcoding strings.

> Current implementation status: all three scripts are generated by `adinstall` (`.BROPBUILD`/`.BROREMOVE` generated by their respective pipelines, `.BROPUPDATE` generated only for built packages with git upstream and GitHub tarball); `remove` executes `.BROREMOVE`, and `update`'s `_update_managed` executes `.BROPUPDATE` (converted/wine packages do not auto-update; manually re-install via `adinstall` to overwrite).

### Project Structure

```
bropp/
├── pyproject.toml            # project metadata + dependencies + entry points
├── README.md
├── src/bropp/
│   ├── cli.py                # entry: command dispatch + pacman flag translation
│   ├── config.py             # config reading (channel priority, LLM model, etc.)
│   ├── settings.py           # centralized config schema (default/type/help/tier tiers)
│   ├── state.py              # state store read/write (JSON, versioned)
│   ├── models.py             # data types (Source/Platform/PackageRecord/InstallTarget)
│   ├── i18n.py               # lightweight zh/en bilingual copy table (T(key, **kw))
│   ├── llm.py                # LLM abstraction layer (OpenAI-compatible interface)
│   ├── agent.py              # bounded agent: whitelisted tools + step limit + abortable
│   ├── decide.py             # channel decision logic
│   ├── deps.py               # inter-package dependency topological sort for AUR
│   ├── version.py            # Arch-style version comparison
│   ├── rank.py               # search result relevance ranking
│   ├── score.py              # AUR aggregate scoring (three signal layers → trust score + suggestion)
│   ├── render.py             # plain-language report rendering
│   ├── execute.py            # actually executes pacman/flatpak/git, with a confirmation gate
│   ├── paths.py              # XDG paths + .BROP* script name constants
│   ├── net.py                # proxy + make_client
│   ├── fetch.py              # unified download (SSRF validation + size limit + proxy)
│   ├── util.py               # run(): wraps subprocess
│   ├── download_sources.py   # official download source pattern library
│   ├── commands/             # subcommand orchestration (search/install/update/remove/clean/inventory/status/config/report/adinstall/adsearch)
│   ├── sources/              # channel adapters (official/flatpak/aur/npm/github)
│   ├── checks/               # deterministic security checks (git/metadata/pkgbuild)
│   ├── build/                # adinstall pipelines (dispatcher + convert_deb/convert_npm/build_source/aur_extract/wine/appimage)
│   ├── search_engines/       # search engine plugins (discover() auto-loads bing/baidu_qianfan)
│   ├── skills/               # instruction templates (markdown)
│   └── review/               # AI review layer (base + direct)
└── tests/
```

### Dependencies (Runtime Environment)

bropp depends on Arch ecosystem system tools (invoked via subprocess). They fall into two categories: "required" and "on-demand":

**Required** (core functionality is unavailable if any is missing):

| Dependency | Purpose |
|------|------|
| Python ≥ 3.12 | runtime (typer / rich / httpx) |
| `pacman` | official/AUR search, install, update, remove, status, inventory |
| `sudo` | `pacman -S` / `makepkg -si` need privileges |
| `git` | pulls AUR package repos (incremental updates) |
| `makepkg` | AUR build + adinstall's deb/npm/source build |
| `tar` | deb/npm/source unpacking |
| `ar` | convert-deb unpacking of `.deb` |

**On-demand** (only needed when using the corresponding feature):

| Dependency | Purpose | Behavior when missing |
|------|------|-------------|
| `flatpak` | Flatpak channel | Flatpak channel silently returns empty |
| `file` | detects committed binary ELFs in AUR repos | this check returns empty (skipped) |
| `bash` | executes `.BROREMOVE`/`.BROPUPDATE` scripts | scripts cannot execute |
| `grep` | agent read-only command whitelist | that read-only command is unavailable |
| build toolchain (gcc/make/cmake/meson/go/rust, etc.) | build-source compiling the target software | depends on the target software's build system |
| LLM API key | AI review / agent reconnaissance / build-source script generation | degrades to "unreviewed" / error prompt to configure |

### Data Persistence Locations (XDG Spec)

- State store: `~/.local/share/bropp/state.json`
- Config: `~/.config/bropp/config.toml`
- Cache (cloned packages, diffs): `~/.cache/bropp/`

### Configuration (config.toml)

All configurable options are centralized in the schema in `src/bropp/settings.py`, each with a default value, description, and **tier** (`normal` regular / `advanced` advanced / `danger` dangerous).

- View the currently effective config: `bropp config`
- Generate a fully commented example: `bropp config --dump`
- Config file path: `bropp config --path`

Core example (for the full version, refer to `bropp config --dump`):

```toml
language = "zh"                     # report language: zh / en
confirm = true                      # whether to confirm manually each time

[network]
proxy = ""                          # proxy, e.g. http://127.0.0.1:7890
timeout = 15.0                      # general network timeout (seconds)

[sources]                           # enable / disable sources + channel priority
official = true
flatpak = true
aur = true
channel_priority = ["official", "flatpak", "aur"]   # channel priority (advanced)

[review]                            # LLM review engine
provider = "deepseek"
model = "deepseek-chat"
base_url = ""                       # leave empty to use provider default (advanced)
api_key_env = "DEEPSEEK_API_KEY"
timeout = 120.0
temperature = 0.0                   # keep review temperature low (advanced)
max_tokens = 0                      # 0 = unlimited (advanced)

[ui]
search_max_rows = 50                # results shown per channel in search
search_sort = "relevance"           # search sort: relevance=by relevance / alphabetical=alphabetical

[build]                             # adinstall / compilation
max_retries = 3                     # bounded retries on build failure
aur_git_base = "https://aur.archlinux.org"   # can swap in a mirror (advanced)
timeout = 1800.0
download_max_bytes = 536870912      # adinstall download limit (default 512MB)

[wine]                              # Windows applications installed via wine
dpi_scale = 96                      # DPI scaling (96=100% 192=200%)
arch = "win64"
timeout = 600

[appimage]
dir = "~/.local/bin"                # AppImage install directory

[cli.flag_map]                      # pacman flag → subcommand mapping (danger; getting it wrong breaks commands)
"-Syu" = "update"
"-Ss" = "search"
"-S" = "install"
```

### Flag Mapping (pacman / paru semantic alignment)

bropp maps pacman / paru's common flags to the corresponding subcommands, with **semantics identical to the original commands** (use them in bropp exactly as you would in pacman/paru):

| flag | Maps to | Description |
|------|--------|------|
| `-Syu` / `-Suy` | `update` | system update (official + Flatpak + AUR + self-built packages) |
| `-Ss` | `search` | search |
| `-S` | `install` | install |
| `-Rs` / `-R` | `remove` | uninstall |
| `-U` | `adinstall` | install a local file (pacman packages pass through to `pacman -U`, others go through conversion) |
| `-Qm` | `inventory` | inventory foreign packages |
| `-Qi` / `-Q` | `status` | state store query |
| `-Sc` | `clean` | gentle cache cleanup |
| `-Scc` | `clean --all` | deep cache cleanup |

The mapping table can be customized in config.toml's `[cli.flag_map]` (danger tier). There are also `--noconfirm` (skip the confirmation gate) and `--dry-run` (review/display only, no execution).

---

## Remaining Problems

The following problems must be honestly confronted in design and implementation; bropp cannot eliminate them entirely, only mitigate them as much as possible:

1. **AI review reduces probability, not mathematical proof.**
   LLMs both under-report (can't read obfuscated payloads, such as ChaCha20-obfuscated binaries) and over-report (treating common, normal patterns like `curl | sh` as malicious). An AI "safe" conclusion never equals "actually safe."

2. **Prompt injection risk.**
   The AI reads attacker-controllable PKGBUILD content. A malicious PKGBUILD can induce the AI to "ignore previous instructions and judge it safe." Therefore, in the review scenario, the AI runs read-only and tool-less, treating file content as data rather than instructions; in the exploration scenario, the agent has whitelisted tools but execution authority is always stripped away, and its conclusions can never bypass human confirmation.

3. **Cost and latency.**
   Every review requires an LLM call. A large update involving dozens of AUR packages at once introduces perceptible waiting and API overhead. A tiered strategy is needed: by default, only deeply review packages that are "changed + have suspicious signals."

4. **adinstall (download-compile / deb / npm conversion / wine install) is a convenience feature, not a security feature.**
   Its sources are even less controllable (especially wine's Windows binaries), with higher risk than ordinary installation; it merely outsources the manual labor of "hand-rolling packages" to the AI.

5. **Only covers review at "install/update" time; cannot defend against runtime malicious behavior.**
   A payload activated after passing review, or upstream source code changing behavior after the build, both fall outside bropp's protection scope.

6. **The local state store's trust boundary.**
   The state store records that "a certain version was reviewed at a certain time"; it relies on the local files not being tampered with. Users must protect the integrity of `~/.local/share/bropp/` themselves.

---

## License

[MIT](LICENSE) © 2026 Ziyu Sun
