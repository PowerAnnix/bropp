# DEVAGENT.md — Agent Continuation Guide

> Written for the AI Agent (or future self) that takes over development. Read this plus the source code as needed to continue development without loss.
> Related docs: README.md (product) / TESTS.md (test checklist) / CHANGELOG.md (version history). (DevelopingNotes.md and DEVJOURNAL.md were removed before release.)

## 1. What the project is

**bropp (Better Replacement Of Paru)** — an Arch Linux helper package manager that replaces paru / yay.

Core value (the moat vs paru):
1. **Unified multi-source**: official repo / Flatpak / AUR managed with one command set.
2. **AI review**: deterministic checks + LLM PKGBUILD review, plain-language report + human confirmation.
3. **Install from any source**: `adinstall` converts/compiles deb / npm / source / wine / appimage / AUR-extract (non-Arch-ecosystem software).
4. **Everything controllable**: all parameters centralized in config.toml, three tiers (normal/advanced/danger).

## 2. Current status

- Version **0.2.0-beta** (first beta release)
- **M0-M14 all done**: skeleton, inventory, review layer (direct LLM), search, install, config, status, remove, update, AUR aggregate scoring, bounded-agent infrastructure, adsearch, report (review history), adinstall (local deb / npm / source / wine / appimage / git repo + bounded retry); plus security hardening (SSRF / prompt injection / build timeout / score deduct-only), update incremental fetch, recursive dependency resolution, semantic version comparison, cache clean, flag mapping, i18n (zh/en), full code comment English translation, bilingual docs
- **MVP achieved**: bropp alone covers the full "install / remove / update / search / query" workflow
- **Remaining**: M15 packaging (write PKGBUILD, publish to AUR) before the stable 0.2.0 release
- Tests **217 all green**

## 3. Development commands

```bash
uv run pytest          # run tests (217)
uv run bropp <cmd>     # run CLI, e.g. uv run bropp -Ss foo
uv add <dep>           # add runtime dependency
uv add --dev <dep>     # add dev dependency
uv sync                # sync (run after version bump, refresh uv.lock)
uv build               # package (verify wheel includes skills/*.md)
```

## 4. Architecture

```
src/bropp/
├── cli.py        # entry: 12 commands + pacman flag translation + --version
├── config.py     # config loading (schema defaults + deep merge)
├── settings.py   # central config schema (default/type/help/tier + group titles)
├── state.py      # state store: JSON, versioned, atomic write, corruption-tolerant
├── models.py     # Source enum (official/flatpak/aur/converted/built/wine/appimage) + PackageRecord + InstallTarget
├── i18n.py       # lightweight zh/en bilingual string table (T(key, **kw), reads config.language)
├── llm.py        # LLM abstraction (OpenAI-compatible), the only abstraction seam complete(system,user)->str
├── agent.py      # bounded agent: whitelisted tools + step limit + abortable (M10)
├── net.py        # proxy + make_client (reads config proxy/timeout)
├── fetch.py      # unified download download_to_cache (SSRF validation + size cap + proxy, shared by agent & adinstall)
├── paths.py      # XDG data/cache/config paths + .BROPBUILD/.BROREMOVE/.BROPUPDATE script name constants
├── util.py       # run(): wraps subprocess, never raises, supports stdin/env/drop_stderr/GBK tolerance
├── decide.py     # channel decision (official->AUR; flatpak explicit only)
├── rank.py       # search result relevance ranking (pure deterministic scoring)
├── score.py      # AUR aggregate scoring: three signal layers -> trust score + suggestion level
├── version.py    # Arch-style version comparison (vercmp: epoch/pkgver/pkgrel)
├── deps.py       # AUR inter-package dependency topological sort (build_order)
├── websearch.py  # built-in meta search (baidu/bing), weighted by officialness
├── download_sources.py # known download-source pattern library (net ease cloud music verified)
├── render.py     # unboxed rendering: :: / -> / warning / error markers + reports
├── execute.py    # confirm() gate + run_live() passthrough output
├── commands/     # search/install/inventory/config/status/remove/update/report/adinstall/adsearch/clean implemented
├── sources/      # official(search/installed/version) + aur(search/info/info_batch/foreign/fetch_repo) + flatpak(search/installed_apps) + npm + github
├── checks/       # git_checks + metadata + pkgbuild (deterministic checks + source/sums/dep parsing + poison blacklist, run_all aggregates)
├── build/        # adinstall pipeline: platform dispatcher + convert_deb/convert_npm/build_source/aur_extract/wine/appimage
├── search_engines/ # search engine plugins (discover() auto-loads bing/baidu_qianfan)
├── skills/       # markdown instruction templates (review_pkgbuild/adsearch_recon/build_bropbuild/map_deps/aur_extract, importlib.resources)
└── review/       # base(Reviewer interface) + direct(DirectReviewer)
```

Data flow: `cli.py → commands/* → sources/decide/checks/review/execute → state + render`.

**Key interfaces (reuse when continuing development):**
- Channels: `decide.decide(name, explicit)`; `aur.info/info_batch/search`; `aur.fetch_repo(name, git_base, dest, env=...)` (git incremental fetch, returns `(ok, err)`); `official.is_available/is_installed/search`; `flatpak.installed_apps/search`
- Review: `DirectReviewer.from_config().review(name=..., content=...)` → `ReviewResult(verdict, confidence, summary, raw)`
- Checks: `checks.run_all(repo, info, pkgbuild_text) -> list[{"severity","message"}]`; `checks.pkgbuild.parse_arrays/parse_depends/diff_source_sums`
- Version & deps: `version.vercmp(a, b)` (Arch semantic compare); `deps.build_order({name: [deps]})` (topological sort, depended-upon first)
- State: `StateStore().get/upsert/remove/list_all`
- Execution: `execute.confirm(prompt)` + `execute.run_live(cmd, cwd=...)` (passthrough); `util.run(cmd, env=...)` (capture)
- i18n: `i18n.T(key, **kw)` (resolves the current `config.language`); add new strings to `i18n._MESSAGES`

## 5. Conventions that MUST be followed

1. **Security model (highest priority)**: AI only suggests, never executes. Review (read-only) scenarios have no tools; exploration scenarios (adsearch/adinstall) use "bounded agent + whitelisted tools" (search/fetch/download/read-only commands/script generation), with step limit, abortable, write limited to cache; **the execution domain (makepkg/wine/pacman) is never an agent tool**. Complex build paths still use "deterministic pipeline + single LLM + bounded retry".
2. **Output markers**: `::` (phase title, bold blue) / `->` (operation detail) / `warning:` (yellow) / `error:` (red); **list output (-Ss/-Qi) does NOT use `->`**; dynamic text always escaped via `_s()` to prevent markup injection.
3. **State store is the only memory**: JSON versioned, atomic write; `source_hash` (PKGBUILD sha256) for update to compare "changed or not".
4. **Source enum + level tags**: `official/flatpak/aur/converted/built/wine/appimage` → tags `[pool]/[pool]/[AUR]/[converted]/[built]/[wine]/[appimage]`; converted/built/wine/appimage belong to `adinstall`.
5. **Script name convention**: build/remove/update scripts under `~/.cache/bropp/<name>/` use `paths.py` constants `.BROPBUILD` / `.BROREMOVE` / `.BROPUPDATE`, never hardcoded strings. `.BROPUPDATE` is the update script for converted/built/wine packages (the script handles idempotent "is there a new version" itself; bropp just runs it if present).
6. **Config**: all tunable params go into `settings.py` (with tier); no magic numbers in code; `config.load()` deep merges.
7. **Naming pitfall**: command modules name their entry function `run()`, which shadows `util.run`. install/update now use `aur.fetch_repo` and no longer need `util.run`; if a future command module needs `util.run`, import it with an alias `from ..util import run as capture`.
8. **Channel priority**: official > Flatpak > AUR (cautious: aggregate score + suggestion) > converted/built (last resort, via `adinstall`). AUR is not abandoned — "deterministic checks + metadata signals + AI review" produce an aggregate trust score with a "recommend/caution/avoid" suggestion.

## 5.2 Deep breath (periodic review, K.I.S.S.)

> Run this checklist on every "deep breath" and record the results. Be honest and elegant — avoid code & docs rotting through iteration.

1. **Simplify/optimize**: scan the code for simplifiable logic, mergeable duplication, deletable dead code (unused imports, unwired modules).
2. **Bug fixes**: edge cases, version compatibility (e.g. requires-python vs features used), error-handling gaps.
3. **Dev-standard conformance**: all tunables in `settings.py` (no hardcoded magic numbers); uniform output markers (`::`/`->`/`warning:`/`error:`); dynamic text `_s()`-escaped; script names via `paths.py` constants; naming pitfall avoided; UI strings go through `i18n.T()` (not hardcoded), except the LLM prompt layer and deterministic check message/tag identifiers which intentionally stay Chinese.
4. **Test coverage**: new code has pure-function tests; full `pytest` green.
5. **Doc drift**: README/DEVAGENT/TESTS vs code consistency (structure diagram, command table, version, test count, "implemented/building" phrasing, dependency list).

## 6. Known pitfalls (hit on real machines)

- `commands/install.py`'s `def run()` shadowed `util.run` (error `unexpected keyword argument 'env'`); solved with a `capture` alias.
- AUR RPC and `git clone` of aur.archlinux.org need a proxy in China, otherwise SSL EOF; configure `[network] proxy`.
- This machine is **Manjaro + pacman 7.1.0** (not pure Arch); pacman behaves the same but repo structure differs.
- Renamed/abandoned AUR packages' git repos may clone successfully but be **empty** (no PKGBUILD); update must tolerate and skip.
- `pacman -Ss` output contains `[installed: ...]` Chinese annotation and `(group)` suffix; parsing already handles it.
- i18n: LLM prompt layer (agent tool descriptions, review/direct.py prompts, build .BROPBUILD generation prompts) and checks' message/tag identifiers intentionally stay Chinese; only the user-facing UI layer goes through `i18n.T()`.

## 6.2 Environment & available tools (for the continuing agent)

### Network proxy

- Accessing Google/AUR/GitHub from China usually needs a proxy; the proxy address is maintained by the developer (never committed, to avoid leaking intranet IPs).
- Global terminal usage:
  ```bash
  export https_proxy=<your proxy> http_proxy=<your proxy>
  ```
- Within bropp: put it in `[network] proxy` of `~/.config/bropp/config.toml`; httpx and subprocesses (git/flatpak) both use it.

### Built-in search (searxng-go kept only as mechanism reference)

- `web_search` is **built-in** (`src/bropp/websearch.py`), zero external deps. The search engines are now **plugins** (`src/bropp/search_engines/`): `discover()` auto-loads `bing.py` and `baidu_qianfan.py` (Baidu Qianfan legal API via api-key; the old `tn=json` scrape was moved out).
- searxng-go is kept only as a **mechanism reference**: its core is "engine adapter = build request + parse response".
- To add more engines (sogou/360/etc.), add a module under `search_engines/` implementing the adapter interface; `discover()` picks it up automatically.

## 7. Roadmap (finalized 2026-08-14, all M9-M14 done)

> Two key decisions: ① AUR is not abandoned but handled cautiously — "deterministic checks + metadata signals + AI review" produce an aggregate trust score with a "recommend/caution/avoid" suggestion; converted/built remain the last resort. ② The security model upgraded from "no agent loop" to "bounded agent + whitelisted tools" (execution domain always detached).

### M9 — AUR aggregate scoring ✅ done
- Integrates `checks/` (deterministic) + `checks/metadata.py` (votes/popularity/orphan/recent-adoption/out-of-date) + `review/` (AI verdict) → single aggregate trust score + suggestion level (recommend/caution/avoid).
- install/update show the score & suggestion before install; score written to state store (`score`/`suggestion` fields).

### M10 — bounded agent infrastructure ✅ done
- **Embedded self-built**, no `pi` (TypeScript CLI can't be embedded in Python; rejected at M2).
- `llm.py` extended: `chat(messages)` + `chat_tools(messages, tools)` (**native function calling**).
- `agent.py`: `run_agent(llm, system, tools, max_steps, should_abort, on_step) -> AgentResult`.
- Tool protocol: **native function calling** (OpenAI tools param, model returns structured tool_calls); bropp executes whitelisted tools, appends results back, step +1, stops on limit/abort. ⚠️ deepseek does not obey the "text/JSON protocol" in practice — do not regress.
- Whitelisted tools: `web_search` / `web_fetch` / `download` (cache only) / `run_readonly` (command+subcommand double whitelist, incl. grep) / `write_script` (cache only).
- `ask_user(question, options)`: reserved slot (enabled later).
- Hard constraint: writes limited to `~/.cache/bropp/`; makepkg/wine/pacman never tools.

### M11 — adsearch (recon & decision) ✅ done
- Agent recon: find official site, locate download/source URL, determine platform & version.
- Produces an **install target document** (JSON to cache, editable, re-runnable): `{name, platform, upstream, asset_url, version, deps_hint, update_strategy}`.
- Pentest conclusion (deepseek-v4-flash): VS Code (convert-deb) 7 steps ok with dep resolution; lazygit (build-source) 5 steps ok with checksum verify; WeCom (wine, closed-source Windows) 8 steps fail — SPA site + dynamic CDN direct link is hard.
- `agent.max_steps` default lowered to **8** (config-controllable).

### M12 — adinstall core (platform abstraction + convert/build) ✅ done
- `build/` module: platform dispatch (convert-deb / convert-npm / build-source).
- Fixed control flow: fetch → detect build system → read deps → LLM maps deps (`pacman -Si` verify) → LLM generates `.BROPBUILD` + `.BROREMOVE` → `makepkg -p .BROPBUILD` → bounded retry (`build.max_retries`) → review + confirm + install → state store.
- **Local package fallback**: `InstallTarget.asset_url` supports local paths (e.g. `/path/xxx.exe`) — adinstall reads the file directly instead of downloading.

### M13 — AUR extract (PKGBUILD → .BROPBUILD) ✅ done
- Fetch AUR PKGBUILD (read-only) → extract `source=` upstream URL + `build()` logic + deps → LLM translates into `.BROPBUILD` → build-source pipeline.
- Positioning: **fallback when AUR score is low** — build from upstream source ourselves instead of consuming the AUR PKGBUILD directly.

### M14 — wine platform ✅ done
- wine pipeline: download .exe → wine install into isolated prefix → DPI two-step (96→192) → generate .BROREMOVE (delete prefix) + optional .BROPUPDATE.
- Real-machine verified: NetEase Cloud Music (wine-friendly) succeeds; Doubao (Electron + PowerShell/WMI + online downloader) fails. Compatibility pre-check warns on high-risk signals.

### M15 — packaging & release (remaining)
- Write PKGBUILD → publish to AUR → finalize docs → bump to 0.2.0.
