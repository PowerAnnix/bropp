# Changelog

This project follows [Semantic Versioning](https://semver.org/): `0.1.x` is the development/testing phase, and `0.2.0` onward is the stable release.

## [0.2.0-beta] - 2026-08-16

First beta release, ready to publish to GitHub.

### Added

- **zh/en bilingual i18n**: new `i18n.py` lightweight bilingual string table (`T(key, **kw)` switches by `config.language`); all user-facing UI strings (render/commands/build layers) go through `T()`; the LLM prompt layer, deterministic check message/tag identifiers, and business data intentionally stay Chinese.
- **Code comments/docstrings fully translated to English** (54 files, ~300+ occurrences).

### Changed

- **Docs bilingual**: README / TESTS / CHANGELOG now have an English primary document + a `.zh-CN.md` Chinese mirror; README adds a language-switch link.
- **DEVAGENT.md** updated to 0.1.18 state and translated to English; removed DEVJOURNAL.md and DevelopingNotes.md.
- **pyproject.toml**: added `keywords`, English `description`.

## [0.1.18] - 2026-08-16

### Changed

- Final development/test release: cleaned up wine test residue, confirmed `.gitignore`, ran the full test suite + build, preparing for the stable release (0.2.0)

## [0.1.17] - 2026-08-16

### Added

- **Tarball upstream update detection**: `parse_upstream` infers owner/repo + version from GitHub source URLs (both release/archive forms); `sources/github.py` adds `parse_tags`/`latest_tag`/`latest_release` (`git ls-remote --tags` without rate limiting + vercmp semantic comparison); `InstallTarget` adds a `source_url` field (preserves the original URL before download)
- **GitHub release tarball auto-update**: for tarball-sourced built packages whose source resolves to a GitHub owner/repo, a `.BROPUPDATE` is generated after installation (bash `sort -V` finds the latest tag, rebuilding only when a new version exists)

### Changed

- **Git pull incremental optimization**: `clone_source` → `fetch_source` (existing repos use `git pull --ff-only` incremental updates, falling back to clone on force-push/corruption), eliminating full re-clones on update
- **AUR install experience aligned with paru**: ① prompt "view PKGBUILD source?" before installation (displayed via $PAGER); ② `makepkg -si` split into three stages — `makepkg -s` (install deps, sudo) → `makepkg -f` (build, fakeroot without root) → `pacman -U` (install, sudo), no root prompts during the build stage; update batch scenarios now use "build one-by-one + unified `pacman -U` install"
- **Flatpak update**: `update` now covers Flatpak updates (`flatpak update`); also fixed the bug where "early return when no AUR package" caused flatpak/.BROPUPDATE to be skipped; each `update` stage is now independent and non-interrupting
- **Cache cleanup + flag mapping**: added `clean` command (`-Scc` mapping, defaults to clearing pacman cache + downloads/, `--all` also removes stateful cache); `-U` maps to adinstall (install local files, pacman packages pass through `pacman -U`, others go through conversion); adinstall default source changed to `local`; added `--noconfirm` flag (install/update/remove/adinstall/clean)
- **Flag mapping expansion**: `-Q` → status, `-Sc` → clean (gentle), `-Scc` → clean --all (deep)
- **AppImage support**: added `appimage` Source/Platform, `build/appimage.py` (copies to `appimage.dir` default ~/.local/bin + chmod +x + records state, with same-name conflict detection)
- **adinstall supports git repositories**: `adinstall https://github.com/xxx` goes directly through build-source (clone + compile)

### Tests

- 217 all green (added parse_upstream / parse_tags / latest_tag / render_bropupdate_tarball / fetch_source incremental and fallback / _find_pkgfile / _is_pacman_pkg / appimage-related)

## [0.1.16] - 2026-08-16

### Added

- **adinstall full-platform landing**: convert-deb / convert-npm / build-source (with git upstream shallow clone) / aur-extract (AUR extraction) / wine (Windows apps via wine), `adinstall --from {target/local/aur}` unified source
- **Download loop closed**: `fetch.download_to_cache` unified download (SSRF public-network validation + size cap + proxy), connecting `adsearch → adinstall` direct network links
- **AUR extraction**: `adinstall --from aur <pkg>` extracts the official upstream source from PKGBUILD and builds it independently, decoupling from polluted AUR repos; `sources.blocked_sources` poisoned-repo blacklist
- **git upstream built package auto-update**: git-sourced built packages generate a `.BROPUPDATE` after installation (`git ls-remote` compares commit short hashes, rebuilding only when a new version exists); converted/wine packages are not auto-updated (manual `adinstall` with a new package overwrites)
- **GitHub release tarball auto-update**: `parse_upstream` infers owner/repo + version from the source URL; GitHub release tarball packages generate a `.BROPUPDATE` after installation (`git ls-remote --tags` + `sort -V` finds the latest tag, rebuilding only when a new version exists)
- **git pull incremental optimization**: `fetch_source` uses `git pull --ff-only` incremental updates for existing repos (force-push/corruption falls back to clone), eliminating full re-clones on update
- **wine platform**: `build/wine.py` (PE dependency detection / packager identification / compatibility prediction / isolated prefix / DPI management); `wine.dpi_scale`/`wine.arch`/`wine.timeout` config; real-machine verification succeeded for NetEase Cloud Music and failed for Doubao (capturing compatibility prediction signals)

### Changed

- Config reorganization: `config --dump` now groups by "common → advanced → dangerous" tiers with section headers; `channel_priority` moved under `sources`; `cli.flag_map` displayed inline; `PROVIDER_BASE_URLS` migrated into `settings.py`
- Config additions: `build.download_max_bytes` (default 512MB) / `build.git_depth` / `wine.*` / `sources.blocked_sources`
- **Search engine plugin architecture**: engines refactored into the `search_engines/` directory using a "one file = one engine" plugin architecture (`discover()` auto-discovers), freely add/remove; `websearch.py` only handles aggregation/dedup/ranking
- **Baidu Qianfan legitimate search API**: added `search_engines/baidu_qianfan.py` (Qianfan intelligent search API, `search.baidu_api_key_env` configures api-key, disabled by default when empty); the original Baidu tn=json unofficial approach moved to `external/baidu_tnjson.py` (not packaged)

### Fixed

- `.gitignore` `build/` was accidentally ignoring the `src/bropp/build/` source directory (changed to `/build/` anchored at the root)
- `util.run` merged wine's special needs (`drop_stderr` to drop stderr, GBK tolerant decoding), eliminating duplicated implementation in `build/wine.py`
- Cleanup: DEVAGENT internal-network proxy IP redaction, deletion of stale dist artifacts

### Tests

- 158 → 213 (added `test_fetch.py` / `test_aur_extract.py` / `test_wine.py`; `test_websearch.py` adds plugin discovery and Qianfan parsing; `test_build.py` adds git/tarball `.BROPUPDATE` + parse_upstream + fetch_source; `test_sources.py` adds parse_tags/latest_tag)

## [0.1.15] - 2026-08-15

### Changed

- LLM prompts separated from code into `skills/` (added `adsearch_recon.md` / `build_bropbuild.md` / `map_deps.md`), code only loads templates + injects dynamic data; `skills/` now contains 4 instruction templates
- TESTS.md supplements adinstall real-machine test items (convert-deb/npm/build-source real installs, adsearch agent reconnaissance definite/ambiguous tiers) for beta release real-machine verification

## [0.1.14] - 2026-08-15

### Added

- build-source **bounded retry**: generate `.BROPBUILD` → `makepkg -s` install deps → `makepkg -Cf` build (capturing errors) → on failure feed errors to LLM for fix and retry, at most `build.max_retries` times; on success `makepkg -i` install
- adsearch prompt rework: `asset_url` changed to **nullable** — the agent only provides "acquisition path + installation method suggestion", giving `asset_url` only when the direct link is easily obtainable (official API / release / static direct link); dynamic CDN / SPA not guessed; the on-disk display adds a "after downloading local file run `adinstall /path/to/file`" next-step hint

## [0.1.13] - 2026-08-15

### Added

- `adinstall` supports build-source: `adinstall /path/to/foo-1.2.3.tar.gz` (or local source directory) compiles from source. Added `build/build_source.py`: unpack → deterministic build-system detection (cmake/make/meson/python/go/rust/autotools) → list directory → **single LLM generates `.BROPBUILD`** → confirmation gate → `makepkg -p` → record state (`source=built`). Bounded retry (`build.max_retries`) to be added later

## [0.1.12] - 2026-08-15

### Added

- `adinstall` supports convert-npm: `adinstall /path/to/xxx.tgz` converts an npm package to a pacman package. Added `build/convert_npm.py`: unpack and read package.json → generate `.BROPBUILD` (install to `/usr/lib/node_modules`, `depends=('nodejs')`) → confirmation gate → `makepkg -p`. npm dependencies are not mapped to Arch (non-isomorphic ecosystems), with an explicit dependency-gap warning at install time

## [0.1.11] - 2026-08-15

### Added

- `adinstall` command landed (convert-deb): `adinstall /path/to/xxx.deb` converts a local deb to a pacman package and installs it. Added `build/` module (platform dispatcher + `convert_deb` pipeline): unpack and read control → dependency mapping (built-in table + LLM + pacman verification) → generate `.BROPBUILD` → confirmation gate → `makepkg -p` → record state (`source=converted`)
- `util.run` adds a `cwd` parameter (for commands needing a specified working directory, e.g. unpacking)

## [0.1.10] - 2026-08-15

### Added

- `report` command: view a package's historical review conclusions (current conclusion + review history timeline). `PackageRecord` adds a `review_history` field (backward compatible, old records fall back to an empty list); `install` / `update` append records after review
- **MVP achieved**: `search` / `install` / `update` / `remove` / `inventory` / `status` / `config` / `report` all commands usable, completing the full "install / remove / update / search / query" workflow with bropp alone (see DEVJOURNAL "minimum viable")

## [0.1.9] - 2026-08-15

### Added

- **AUR dependency recursive resolution**: `checks/pkgbuild.py` adds `parse_depends()` (parses `depends`/`makedepends`/`checkdepends`, stripping version constraints); `deps.py` adds `build_order()` topological sort. `update` sorts by dependency order before building — AUR packages that are depended upon build before the packages depending on them, avoiding `makepkg -si` failures from missing dependencies (official/already-installed deps outside the set are still handled by makepkg itself)
- **Semantic version comparison**: added `version.py` (`vercmp`, Arch-style epoch/pkgver/pkgrel comparison); `find_outdated` uses semantic comparison instead of string `!=`, correctly identifying "actually has an update" for `1.0-10` vs `1.0-9`, epoch, and pkgrel differences

### Docs

- README adds a "build / update / remove scripts (`.BROP*`)" section, centrally explaining the purpose, generator, executor, and timing of `.BROPBUILD`/`.BROREMOVE`/`.BROPUPDATE`

## [0.1.8] - 2026-08-15

### Added

- `sources/aur.py` adds `fetch_repo()`: when pulling AUR package repos, prefer `git pull --ff-only` incremental updates, reusing local cache; on pull failure (e.g. upstream force-push causing non-fast-forward, repo corruption) automatically fall back to full `git clone`. The `install` / `update` AUR flows now uniformly use it, eliminating duplicated "delete directory + full clone"
- `paths.py` centrally defines `.BROPBUILD` / `.BROREMOVE` / `.BROPUPDATE` script-name constants; `remove` uses constants, giving script names a single source of truth
- `update` reserves the update entry `_update_managed()` for converted/built/wine packages: executes the cached `.BROPUPDATE` script (alongside `.BROREMOVE`, enabled after adinstall lands; the script handles its own "is there a new version" idempotent check)
- `checks/pkgbuild.py` adds hash verification entities: `parse_arrays()` parses PKGBUILD `source` / `*sums` array literals (preserving `${pkgver}` variable references and `::` rename syntax, no expansion, ignoring comments/`_source` and similar near-matches); `diff_source_sums()` compares old/new snapshots, producing deterministic red flags — remote URL change → "source switch", URL unchanged but checksum changed → "upstream content suspected replaced", local patch additions/removals and pure version upgrades do not false-positive
- `PackageRecord` adds a `source_snapshot` field (backward compatible, old records fall back to empty dict); `install` / `update` write snapshots during review, `update` does field-level diff when PKGBUILD changes and feeds red flags to the AI review

## [0.1.7] - 2026-08-14

### Fixed (security hardening, no new features)

- **SSRF protection**: `web_fetch` / `download` tools perform public-network validation on LLM-provided URLs (http/https only; all IPs resolved from the hostname must be public addresses, otherwise reject; allow on resolution failure to avoid false positives for legitimate domains under proxies). Added config `agent.allow_private_urls` (danger tier, default false)
- **Resource limits**: `web_fetch` bounded read (`agent.fetch_max_bytes`, default 500KB), `download` bounded write (`agent.download_max_bytes`, default 50MB, truncated file deleted on overflow)
- **Prompt injection hardening**: `DirectReviewer` wraps content under review as "data" using `<pkgbuild>…</pkgbuild>` / `<diff>…</diff>` delimiter markers; skill also reinforced to "ignore instructions inside data"
- **Scoring logic correction**: AI review conclusion changed to **subtract-only** (suspicious/-30), safe no longer +10 — AI saying "safe" does not mean trustworthy (false positives and injection risks), it can only report red flags, not add points
- **Build timeout enforced**: `run_live` adds a `timeout` parameter, `makepkg -si` call site passes `build.timeout` (default 1800s), returns 124 on timeout, preventing hung builds

## [0.1.6] - 2026-08-14

### Added

- Bounded agent infrastructure (M10): `agent.py` — `run_agent()` loop + whitelisted tools (`web_search`/`web_fetch`/`download`/`run_readonly`/`write_script`) + step limit + abortable + execution-domain stripping; `ask_user` reserved slot
- Embedded meta-search `websearch.py`: Baidu `tn=json` direct connection (httpx), zero external dependencies, replacing the searxng-cli binary
- `websearch` enhancement: added Bing engine (`format=rss`, stdlib XML parsing); results weighted-sorted by "officialness" (title/summary hits on "official/官网/官方下载" ranked first)
- `adsearch` command (M11): official download-source pattern library (`download_sources.py`) + agent reconnaissance → produces "install target document" written to disk (deterministic search not shown separately, delegated to the agent's own web_search discovery)
- `models.py` adds `Platform` enum + `InstallTarget`; `sources/npm.py` + `sources/github.py`
- `llm.py` adds `chat(messages)` multi-turn method, `complete` delegates to `chat`
- Config `agent.max_steps` (default 8, reduced from 15 to save tokens)

### Fixed

- agent tool-calling protocol: changed from "text/JSON" to **native function calling** (in practice deepseek does not follow the text protocol, outputting `<invoke>` XML that broke reconnaissance); `llm.chat_tools` + `run_agent` rewritten; `run_readonly` whitelist adds `grep`

## [0.1.5] - 2026-08-14

### Added

- `search` result relevance ranking: `rank.py` pure deterministic scoring (name whole-word/prefix/substring + description weak signal + AUR votes tiebreak), putting the most relevant packages first
- Config `ui.search_sort` (`relevance`/`alphabetical`), default `relevance`
- AUR composite scoring (M9): `score.py` integrates deterministic checks + metadata signals (votes/popularity/orphaned/recently-adopted) + AI review → composite trust score + recommendation level (recommended/cautious/not recommended); install/update display the score and write it to the state database
- `Suggestion` enum + `PackageRecord.score/suggestion` fields; `metadata.py` adds "low-popularity old package recently modified" signal
- `search` enhancement: AUR candidates display metadata-layer score + safety tags (orphaned/0 votes/low votes/outdated/recently adopted); `parse_aur_search` adds `first_submitted`/`last_modified`; `metadata.py` findings add a `tag` short label
- `search` unified segment format: `aur/<name> <version> [+votes ~popularity] [Recommended/Warning/Dangerous: score scores] [tags...]`
- `install` low-score interception: when an AUR package's composite score falls into "not recommended", an additional risk prompt before confirmation suggests switching approach / re-reviewing PKGBUILD
- Score thresholds made configurable: `score.recommend_min` (default 75) / `score.caution_min` (default 45), advanced tier

### Changed (design finalized, not yet coded)

- AUR positioning adjustment: not abandoning AUR, but "handling carefully" — deterministic checks + metadata signals + AI review → composite trust score → recommended/cautious/not-recommended suggestion
- Security model upgrade: from "no agent loop" to "bounded agent + whitelisted tools" (execution domain always stripped)
- `Source` enum extension: adds `wine`
- Agent implementation approach finalized: embedded self-developed (pi rejected); tool protocol uses "text/JSON"; whitelisted tools + `ask_user` reserved slot; `LLM` extended with multi-turn `chat()`
- Milestone reordering: M9 AUR composite scoring → M10 agent infrastructure → M11 adsearch → M12 adinstall → M13 AUR extraction → M14 wine → M15 packaging release

## [0.1.4] - 2026-08-13

### Added

- `status` command: reads the state database for display (grouped by source) + cross-checks against the system (marking "already removed by system" drift); `status <pkg>` single-package details
- `remove` command: uninstall + cleanup state database; reserves `.BROREMOVE` removal script (for adinstall to generate)
- `update` command: official `pacman -Syu` + AUR review-based update (batch version query → `source_hash` comparison → only review changed packages)
- `aur.info_batch()` AUR batch precise query, `official.is_installed()`, `flatpak.installed_apps()`

### Changed

- `state.load()` tolerates corrupted JSON (falls back to an empty state database)

## [0.1.3] - 2026-08-13

### Added

- `install` command: channel decision (`decide.py`) + AUR safe path (clone → deterministic checks → AI review → report → confirm → makepkg)
- `checks/` deterministic checks: git (committed binary ELF / single commit), metadata (orphaned/votes/outdated), pkgbuild (curl|sh, base64/eval, rm -rf, systemd and other dangerous patterns)
- `execute.py`: confirmation gate (reads `confirm` config) + `run_live` (pass-through output)
- `paths.py`: XDG data/cache/config paths
- M5 configuration: `settings.py` centralized schema (20 items, including default/type/help/tier three tiers) + `bropp config` command (view / `--dump` example / `--path`)
- `aur.info()`: AUR RPC precise query

### Changed

- All magic numbers changed to read from config (`network.timeout`, `review.timeout/temperature/max_tokens`, `ui.search_max_rows`, `cli.flag_map`, `channel_priority`, etc.)
- `config.load()` uses schema defaults + deep merge
- Output markers unified to pacman style: `::` (stage, bold blue) / `->` (operation detail) / `warning:` (yellow) / `error:` (red); list-type output (`-Ss`/`-Qi`) does not use `->`

### Fixed

- Bug in `commands/install.py` where the command entry `run` shadowed `util.run`, causing `env` parameter errors

## [0.1.2] - 2026-08-13

### Added

- Network proxy support: `[network] proxy` (`config.toml`) unified control, httpx requests and subprocesses (`flatpak`/`git`) all go through the proxy (`net.py`)
- `config.load()` changed to deep merge, avoiding loss of defaults for nested config (`sources`/`review`/`network`)

### Changed

- Deprecated rich tables, `search` / `inventory` changed to pacman-like frameless lists
- Search results distinguish "no results" from "search failed" (AUR RPC failure no longer mistakenly displayed as empty)
- All dynamic text markup-escaped, preventing `[` `]` in package names/descriptions from being mis-parsed

## [0.1.1] - 2026-08-13

### Added

- `search` command: multi-source search (official repos / AUR / Flatpak), `-Ss` equivalent
- Three channels each implement `search()` + pure parsing functions (`pacman -Ss` / AUR RPC / `flatpak search`)

## [0.1.0] - 2026-08-13

### Added

- Project skeleton: `pyproject.toml` + typer/rich, 8 commands (`search/install/adinstall/update/remove/inventory/status/report`) + pacman-style flag translation (`-S`/`-Ss`/`-Syu`/`-Rs`/`-Qm`/`-Qi`)
- Data model: `Source` enum (`official/flatpak/aur/converted/built`) + level labels (`[pool]`/`[AUR]`/`[converted]`/`[built]`)
- State database: `state.py` (JSON, versioned, atomic writes)
- `inventory` command: inventory `pacman -Qm` foreign packages + seed the state database
- AI review layer: `llm.py` (OpenAI-compatible interface) + `review/direct.py` + skills (markdown templates, `src/bropp/skills/`)
- Config: `config.py` (`language`/`sources`/`channel_priority`/`review`/`confirm`)
