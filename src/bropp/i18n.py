"""Lightweight bilingual (zh / en) string table for bropp.

Design (predictable over fancy, no gettext dependency):
- A single module holds the zh/en translations for every user-facing string,
  keyed by a stable identifier.
- ``tr(key, lang, **kw)`` looks up the message in the chosen language and
  interpolates ``**kw`` via ``str.format``.
- ``T(key, **kw)`` is a convenience wrapper that reads ``config.language``
  automatically so callers in the command/render layers don't have to thread
  the language through every function signature.

Keys are plain descriptive strings (e.g. ``"install.cancelled"``). A missing
key falls back to the key itself so a typo never crashes the CLI.
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# Message tables: key -> {zh, en}
# ---------------------------------------------------------------------------

_MESSAGES: dict[str, dict[str, str]] = {
    # ---- generic / shared ----
    "common.cancelled": {"zh": "已取消", "en": "Cancelled"},
    "common.confirm_install": {"zh": "确认安装？", "en": "Confirm installation?"},
    "common.continue_install": {"zh": "继续安装？", "en": "Continue installation?"},
    "common.dry_run_note": {"zh": "（dry-run，未执行安装）", "en": "(dry-run, not executed)"},
    "common.will_run": {"zh": "将执行：{cmd}", "en": "Will run: {cmd}"},

    # ---- install ----
    "install.resolve_failed": {"zh": "判断渠道时网络出错：{e}", "en": "Network error while resolving channel: {e}"},
    "install.not_found": {"zh": "未找到包 {name}，可用 `bropp search` 查询", "en": "Package {name} not found; try `bropp search`"},
    "install.official": {"zh": "安装官方仓库包：{name}", "en": "Installing official package: {name}"},
    "install.flatpak": {"zh": "安装 Flatpak：{name}", "en": "Installing Flatpak: {name}"},
    "install.aur_query_failed": {"zh": "查询 AUR 失败：{e}", "en": "Failed to query AUR: {e}"},
    "install.aur_not_found": {"zh": "AUR 无此包 {name}", "en": "No such package in AUR: {name}"},
    "install.fetch_failed": {"zh": "拉取失败：{e}", "en": "Fetch failed: {e}"},
    "install.no_pkgbuild": {"zh": "仓库里没有 PKGBUILD", "en": "No PKGBUILD in the repository"},
    "install.avoid_risk": {"zh": "该包综合评分 {score} 分，存在较高风险（建议等级：不建议）", "en": "Package scores {score} with elevated risk (suggestion: avoid)"},
    "install.avoid_hint": {"zh": "建议：切换安装途径（官方仓库 / Flatpak / 自己构建），或自行复核 PKGBUILD 后再决定", "en": "Suggestion: switch source (official / Flatpak / build yourself), or review the PKGBUILD before deciding"},
    "install.pkgbuild_path": {"zh": "PKGBUILD 位置：{path}", "en": "PKGBUILD location: {path}"},
    "install.deps_failed": {"zh": "装构建依赖失败", "en": "Failed to install build dependencies"},
    "install.build_failed": {"zh": "构建失败", "en": "Build failed"},
    "install.no_artifact": {"zh": "未找到构建产物，无法安装", "en": "No build artifact found; cannot install"},
    "install.done": {"zh": "已安装 {name}", "en": "Installed {name}"},
    "install.state_saved": {"zh": "已写入状态库", "en": "State store updated"},

    # ---- update ----
    "update.official": {"zh": "官方仓库升级", "en": "Official repository upgrade"},
    "update.flatpak": {"zh": "Flatpak 更新", "en": "Flatpak update"},
    "update.check_aur": {"zh": "检查 AUR 更新", "en": "Checking AUR updates"},
    "update.no_aur": {"zh": "状态库中没有 AUR 包", "en": "No AUR packages in the state store"},
    "update.aur_query_failed": {"zh": "查询 AUR 失败：{e}", "en": "Failed to query AUR: {e}"},
    "update.all_latest": {"zh": "所有 AUR 包均是最新", "en": "All AUR packages are up to date"},
    "update.found": {"zh": "发现 {n} 个可更新的 AUR 包", "en": "Found {n} updatable AUR package(s)"},
    "update.fetch_skip": {"zh": "{name}：拉取失败，跳过（{e}）", "en": "{name}: fetch failed, skipped ({e})"},
    "update.no_pkgbuild_skip": {"zh": "{name}：无 PKGBUILD，跳过", "en": "{name}: no PKGBUILD, skipped"},
    "update.confirm": {"zh": "确认更新这些包？", "en": "Confirm updating these packages?"},
    "update.build": {"zh": "构建 {name}", "en": "Building {name}"},
    "update.deps_fail_skip": {"zh": "{name} 装依赖失败，跳过", "en": "{name}: dependency install failed, skipped"},
    "update.build_fail_skip": {"zh": "{name} 构建失败，跳过", "en": "{name}: build failed, skipped"},
    "update.no_artifact_skip": {"zh": "{name} 未找到构建产物，跳过", "en": "{name}: no build artifact, skipped"},
    "update.confirm_install_n": {"zh": "确认安装 {n} 个包？", "en": "Confirm installing {n} package(s)?"},
    "update.done": {"zh": "AUR 更新完成", "en": "AUR update complete"},
    "update.managed": {"zh": "bropp 自建包更新（.BROPUPDATE）", "en": "Updating bropp-managed packages (.BROPUPDATE)"},
    "update.managed_skip": {"zh": "{name}：无 {script} 脚本，跳过（converted/wine 包请手动 `adinstall` 新安装包覆盖更新）", "en": "{name}: no {script} script, skipped (converted/wine packages require manual `adinstall` with a new installer)"},
    "update.managed_run": {"zh": "将执行更新脚本：{script}", "en": "Will run update script: {script}"},
    "update.managed_confirm": {"zh": "更新 {name}？", "en": "Update {name}?"},

    # ---- render ----
    "render.inventory_title": {"zh": "AUR 包盘点（pacman -Qm）", "en": "AUR package inventory (pacman -Qm)"},
    "render.migrate_hint": {"zh": "（官方仓库有同名包，可迁移）", "en": "(official repo has a same-name package, migratable)"},
    "render.search_title": {"zh": "搜索 {query}", "en": "Search {query}"},
    "render.search_failed": {"zh": "搜索失败：{e}", "en": "Search failed: {e}"},
    "render.no_result": {"zh": "（无结果）", "en": "(no results)"},
    "render.aur_score_note": {"zh": "（评分为元数据层：votes/热度/孤儿/过时/新近领养，未含 PKGBUILD 与 AI 审查）", "en": "(score is metadata-only: votes/popularity/orphan/out-of-date/recent-adoption; PKGBUILD and AI review not included)"},
    "render.more_rows": {"zh": "（仅显示前 {n} 条，共 {total} 条）", "en": "(showing first {n} of {total})"},
    "render.score_label": {"zh": "评分", "en": "Score"},
    "render.suggest_label": {"zh": "建议", "en": "Suggestion"},
    "render.install_report": {"zh": "安装审查报告：{name}", "en": "Install review report: {name}"},
    "render.orphan": {"zh": "（孤儿）", "en": "(orphan)"},
    "render.maintainer": {"zh": "版本 {version} | 维护者 {maintainer} | {votes} 票", "en": "Version {version} | Maintainer {maintainer} | {votes} votes"},
    "render.deterministic": {"zh": "确定性检查", "en": "Deterministic checks"},
    "render.no_anomaly": {"zh": "未发现异常", "en": "No anomalies found"},
    "render.ai_review": {"zh": "AI 审查", "en": "AI review"},
    "render.confidence": {"zh": "置信度 {c:.2f}", "en": "Confidence {c:.2f}"},
    "render.overall_score": {"zh": "综合评分", "en": "Overall score"},
    "render.state_title": {"zh": "状态库", "en": "State store"},
    "render.empty": {"zh": "（空）", "en": "(empty)"},
    "render.uninstalled_mark": {"zh": "（系统已卸载）", "en": "(removed from system)"},
    "render.pkg_detail": {"zh": "包详情：{name}", "en": "Package detail: {name}"},
    "render.channel": {"zh": "渠道 {source}（{tag}）", "en": "Channel {source} ({tag})"},
    "render.version": {"zh": "版本 {version}", "en": "Version {version}"},
    "render.verdict": {"zh": "结论 {verdict}", "en": "Verdict {verdict}"},
    "render.reviewed_at": {"zh": "审查时间 {at}", "en": "Reviewed at {at}"},
    "render.source_hash": {"zh": "source_hash {h}", "en": "source_hash {h}"},
    "render.notes": {"zh": "备注 {notes}", "en": "Notes {notes}"},
    "render.not_installed": {"zh": "系统里未安装（状态库记录可能过期）", "en": "Not installed on system (state record may be stale)"},
    "render.report_title": {"zh": "审查报告：{name}", "en": "Review report: {name}"},
    "render.current_verdict": {"zh": "当前结论 {verdict}", "en": "Current verdict {verdict}"},
    "render.recent_review": {"zh": "最近审查 {at}", "en": "Last reviewed {at}"},
    "render.history_title": {"zh": "审查历史", "en": "Review history"},
    "render.no_history": {"zh": "（无历史记录）", "en": "(no history)"},
    "render.not_reviewed": {"zh": "（未审查）", "en": "(not reviewed)"},
    "render.not_rated": {"zh": "（未评级）", "en": "(not rated)"},
    "render.none": {"zh": "（无）", "en": "(none)"},
    "render.points": {"zh": "{n} 分", "en": "{n} points"},
    "render.update_summary": {"zh": "更新摘要", "en": "Update summary"},
    "render.pkgbuild_unchanged": {"zh": "（PKGBUILD 未变，无需复审）", "en": "(PKGBUILD unchanged, no re-review needed)"},

    # ---- execute ----
    "execute.view_pkgbuild_prompt": {"zh": "是否查看 PKGBUILD 原文？[Y/n] ", "en": "View the PKGBUILD source? [Y/n] "},

    # ---- remove ----
    "remove.not_found": {"zh": "找不到包 {name}（不在状态库，也判定不了渠道）", "en": "Package {name} not found (not in state store, cannot resolve channel)"},
    "remove.title": {"zh": "卸载 {name}", "en": "Removing {name}"},
    "remove.will_flatpak": {"zh": "将执行：flatpak uninstall -y {name}", "en": "Will run: flatpak uninstall -y {name}"},
    "remove.will_remove_script": {"zh": "将先执行移除脚本：{script}", "en": "Will first run the remove script: {script}"},
    "remove.will_pacman": {"zh": "将执行：sudo pacman -Rns {name}", "en": "Will run: sudo pacman -Rns {name}"},
    "remove.dry_run_note": {"zh": "（dry-run，未执行）", "en": "(dry-run, not executed)"},
    "remove.confirm": {"zh": "确认卸载？", "en": "Confirm removal?"},
    "remove.state_removed": {"zh": "已从状态库移除", "en": "Removed from state store"},

    # ---- report / status ----
    "report.not_found": {"zh": "状态库中没有 {name}", "en": "No {name} in the state store"},

    # ---- fetch ----
    "fetch.invalid_url": {"zh": "无效 URL", "en": "Invalid URL"},
    "fetch.only_http": {"zh": "仅允许 http/https", "en": "Only http/https allowed"},
    "fetch.missing_host": {"zh": "缺少主机名", "en": "Missing host"},
    "fetch.local_forbidden": {"zh": "禁止访问本机/内网地址", "en": "Access to localhost/intranet addresses forbidden"},
    "fetch.private_forbidden": {"zh": "禁止访问内网/保留地址", "en": "Access to intranet/reserved addresses forbidden"},
    "fetch.missing_url": {"zh": "缺少 URL", "en": "Missing URL"},
    "fetch.path_outside_cache": {"zh": "目标路径超出缓存目录", "en": "Target path outside the cache directory"},
    "fetch.exceeded": {"zh": "下载超过上限 {max_bytes} 字节，已中止并清理半截文件", "en": "Download exceeded the {max_bytes} byte limit, aborted and partial file cleaned"},
    "fetch.failed": {"zh": "下载失败：{e}", "en": "Download failed: {e}"},

    # ---- appimage ----
    "appimage.not_found": {"zh": "AppImage 不存在：{src}", "en": "AppImage does not exist: {src}"},
    "appimage.conflict_state": {"zh": "状态库已有同名包 {name}（来源：{source}），继续安装可能冲突", "en": "State store already has a package named {name} (source: {source}), continuing may conflict"},
    "appimage.target_exists": {"zh": "目标文件已存在：{dest}，请先手动移除或改名后重试", "en": "Target file already exists: {dest}, remove or rename it first"},
    "appimage.install": {"zh": "安装 AppImage：{name}", "en": "Installing AppImage: {name}"},
    "appimage.target": {"zh": "目标：{dest}", "en": "Target: {dest}"},
    "appimage.notes": {"zh": "AppImage 安装于 {dest}", "en": "AppImage installed at {dest}"},
    "appimage.done": {"zh": "已安装 {name}", "en": "Installed {name}"},
    "appimage.run_hint": {"zh": "运行：{name}（已在 PATH：{dir}）", "en": "Run: {name} (already on PATH: {dir})"},

    # ---- convert (deb/npm) ----
    "convert.deb_not_found": {"zh": "deb 文件不存在：{path}", "en": "deb file does not exist: {path}"},
    "convert.deb_title": {"zh": "转换 deb 包：{name}", "en": "Converting deb package: {name}"},
    "convert.deb_no_control": {"zh": "无法读取 deb 包的 control 元数据", "en": "Cannot read the deb package's control metadata"},
    "convert.deb_dep_map_failed": {"zh": "依赖映射 LLM 调用失败：{e}", "en": "Dependency mapping LLM call failed: {e}"},
    "convert.pkg_version": {"zh": "包名 {name} · 版本 {version}", "en": "Package {name} · version {version}"},
    "convert.deps_mapped": {"zh": "依赖（映射后） {deps}", "en": "Dependencies (after mapping) {deps}"},
    "convert.deps_unmapped": {"zh": "以下依赖未能映射到 Arch 包，请人工检查：{deps}", "en": "The following dependencies could not be mapped to Arch packages, check manually: {deps}"},
    "convert.none": {"zh": "（无）", "en": "(none)"},
    "convert.third_party_deb_warn": {"zh": "该包来自第三方二进制（deb），未做内容审查，安装存在风险，请自行确认来源可信", "en": "This package comes from a third-party binary (deb) without content review; installing is risky, verify the source yourself"},
    "convert.third_party_npm_warn": {"zh": "该包来自第三方（npm registry），未做内容审查，安装存在风险，请自行确认来源可信", "en": "This package comes from a third party (npm registry) without content review; installing is risky, verify the source yourself"},
    "convert.npm_not_found": {"zh": "npm 包不存在：{path}", "en": "npm package does not exist: {path}"},
    "convert.npm_title": {"zh": "转换 npm 包：{name}", "en": "Converting npm package: {name}"},
    "convert.npm_no_pkgjson": {"zh": "无法读取 npm 包的 package.json", "en": "Cannot read the npm package's package.json"},
    "convert.npm_raw_name": {"zh": "npm 原始名 {name}", "en": "npm original name {name}"},
    "convert.npm_deps_warn": {"zh": "npm 依赖未打包到 pacman 包，运行前需自行安装：{deps}", "en": "npm dependencies are not bundled into the pacman package, install them yourself before running: {deps}"},
    "convert.build_script": {"zh": "构建脚本：{path}", "en": "Build script: {path}"},
    "convert.makepkg_failed": {"zh": "makepkg 失败（返回码 {rc}）", "en": "makepkg failed (exit code {rc})"},

    # ---- aur-extract ----
    "extract.missing_name": {"zh": "缺少包名", "en": "Missing package name"},
    "extract.llm_required": {"zh": "aur-extract 依赖 LLM 生成构建脚本，请先配置 [review] provider/model/api_key_env", "en": "aur-extract relies on an LLM to generate the build script; configure [review] provider/model/api_key_env first"},
    "extract.fetch_failed": {"zh": "拉取 AUR 包 {name} 失败：{e}", "en": "Failed to fetch AUR package {name}: {e}"},
    "extract.unknown_error": {"zh": "未知错误", "en": "unknown error"},
    "extract.empty_repo": {"zh": "AUR 包 {name} 仓库为空（可能已改名/废弃），无 PKGBUILD", "en": "AUR package {name} repo is empty (maybe renamed/abandoned), no PKGBUILD"},
    "extract.no_source": {"zh": "无法从 PKGBUILD 提取 source（结构复杂或非字面量数组），无法自动提取，请手动审查", "en": "Cannot extract source from PKGBUILD (complex structure or non-literal array); manual review required"},
    "extract.blocked": {"zh": "该 AUR 源已被污染，建议抛弃此 AUR 包，改从 git 或其他途径获取", "en": "This AUR source is compromised; abandon this AUR package and fetch from git or another route"},
    "extract.title": {"zh": "AUR 提取：{name}", "en": "AUR extract: {name}"},
    "extract.upstream": {"zh": "上游 source：{sources}", "en": "Upstream source: {sources}"},
    "extract.sums_deps": {"zh": "校验和字段数：{sums} · 依赖：{deps} 项", "en": "Checksum fields: {sums} · dependencies: {deps} item(s)"},
    "extract.llm_failed": {"zh": "LLM 生成构建脚本失败：{e}", "en": "LLM failed to generate the build script: {e}"},
    "extract.reuse_warn": {"zh": "提取将沿用 PKGBUILD 的 source 与校验和（这部分可能本身被污染），请务必核对上游是否可信", "en": "Extraction reuses the PKGBUILD's source and checksums (which may themselves be compromised); verify the upstream is trustworthy"},
    "extract.detach_warn": {"zh": "脱离 AUR 后，更新走 .BROPUPDATE 直查上游；若上游源日后失效，需重新 `bropp adsearch` 查看可用提取包", "en": "After detaching from AUR, updates go through .BROPUPDATE querying upstream; if the upstream source later dies, re-run `bropp adsearch` for available extract packages"},
    "extract.confirm": {"zh": "确认提取并安装？", "en": "Confirm extract and install?"},
    "extract.notes": {"zh": "AUR 提取（aur-extract）：从 PKGBUILD 提取上游 source 自己构建，脱离原 AUR 仓库", "en": "AUR extract (aur-extract): extract upstream source from PKGBUILD and build ourselves, detached from the original AUR repo"},
    "extract.done_note": {"zh": "已写入状态库（来源：built，经 AUR 提取）", "en": "State store updated (source: built, via AUR extract)"},

    # ---- build dispatch ----
    "build.downloading": {"zh": "下载：{url}", "en": "Downloading: {url}"},
    "build.download_failed": {"zh": "下载失败：{e}", "en": "Download failed: {e}"},
    "build.unsupported_platform": {"zh": "暂不支持 platform：{platform}", "en": "Unsupported platform: {platform}"},

    # ---- adinstall ----
    "adinstall.pacman_pkg": {"zh": "安装本地 pacman 包：{name}", "en": "Installing local pacman package: {name}"},
    "adinstall.unknown_type": {"zh": "无法识别文件类型：{arg}（当前支持 .pkg.tar.zst / .deb / .tgz / .tar.gz / .zip / .exe / .msi / .appimage）", "en": "Unrecognized file type: {arg} (supported: .pkg.tar.zst / .deb / .tgz / .tar.gz / .zip / .exe / .msi / .appimage)"},
    "adinstall.local_not_found": {"zh": "本地文件/目录不存在：{arg}", "en": "Local file/directory does not exist: {arg}"},
    "adinstall.file_not_found": {"zh": "文件不存在：{arg}", "en": "File does not exist: {arg}"},
    "adinstall.target_not_found": {"zh": "找不到安装目标 {arg}，请先 `bropp adsearch {arg}`", "en": "Install target {arg} not found; run `bropp adsearch {arg}` first"},
    "adinstall.target_corrupt": {"zh": "安装目标文档损坏：{path}", "en": "Install target document corrupt: {path}"},

    # ---- adsearch ----
    "adsearch.title": {"zh": "adsearch：{query}", "en": "adsearch: {query}"},
    "adsearch.pattern_hit": {"zh": "模式库命中：官方直链 {url}", "en": "Pattern library hit: official direct link {url}"},
    "adsearch.no_llm": {"zh": "未配置 LLM，跳过 agent 侦察；可先 `bropp config` 查看 [review] 配置", "en": "No LLM configured, skipping agent recon; run `bropp config` to check [review]"},
    "adsearch.no_target": {"zh": "agent 侦察未能产出安装目标", "en": "Agent recon failed to produce an install target"},
    "adsearch.aborted": {"zh": "agent 侦察中止：{answer}", "en": "Agent recon aborted: {answer}"},
    "adsearch.target_title": {"zh": "安装目标", "en": "Install target"},
    "adsearch.name": {"zh": "名称 {value}", "en": "Name {value}"},
    "adsearch.platform": {"zh": "类型 {value}", "en": "Platform {value}"},
    "adsearch.upstream": {"zh": "官网 {value}", "en": "Upstream {value}"},
    "adsearch.asset_url": {"zh": "直链 {value}", "en": "Direct link {value}"},
    "adsearch.version": {"zh": "版本 {value}", "en": "Version {value}"},
    "adsearch.deps": {"zh": "依赖 {value}", "en": "Dependencies {value}"},
    "adsearch.update_strategy": {"zh": "更新策略 {value}", "en": "Update strategy {value}"},
    "adsearch.saved": {"zh": "已落盘 {path}", "en": "Saved to {path}"},
    "adsearch.undetermined": {"zh": "（未定）", "en": "(undetermined)"},
    "adsearch.none": {"zh": "（无）", "en": "(none)"},
    "adsearch.next_direct": {"zh": "下一步：`bropp adinstall {name}`（将自动下载并安装）", "en": "Next: `bropp adinstall {name}` (will download and install automatically)"},
    "adsearch.next_manual": {"zh": "下一步：去官网下载得到本地文件后 `bropp adinstall /path/to/文件`", "en": "Next: download a local file from the official site then `bropp adinstall /path/to/file`"},

    # ---- clean ----
    "clean.pacman_cache": {"zh": "清理 pacman 包缓存", "en": "Cleaning pacman package cache"},
    "clean.remove_downloads": {"zh": "删除下载缓存：{path}", "en": "Removing download cache: {path}"},
    "clean.all_warn1": {"zh": "--all：将删除所有 bropp 缓存，包括：", "en": "--all: will remove all bropp caches, including:"},
    "clean.all_warn2": {"zh": "  - AUR 包 git 仓库 / 构建产物 / .BROP* 脚本", "en": "  - AUR package git repos / build artifacts / .BROP* scripts"},
    "clean.all_warn3": {"zh": "  - wine prefix（已装 wine 应用将无法运行/卸载）", "en": "  - wine prefixes (installed wine apps will no longer run/uninstall)"},
    "clean.all_warn4": {"zh": "  - adsearch 安装目标文档", "en": "  - adsearch install target documents"},
    "clean.confirm_all": {"zh": "确认全部删除？", "en": "Confirm removing everything?"},
    "clean.deep_cancelled": {"zh": "已取消深度清理", "en": "Deep clean cancelled"},
    "clean.remove": {"zh": "删除 {path}", "en": "Removing {path}"},
    "clean.done": {"zh": "缓存清理完成", "en": "Cache cleanup complete"},

    # ---- inventory ----
    "inventory.migrate": {"zh": "可迁官方仓库", "en": "Migratable to official"},
    "inventory.stay_aur": {"zh": "留在 AUR", "en": "Stay on AUR"},
    "inventory.flatpak_yes": {"zh": "Flatpak 已安装，可用 `bropp search` 检查 Flatpak 替代。", "en": "Flatpak is installed; use `bropp search` to check for Flatpak alternatives."},
    "inventory.flatpak_no": {"zh": "未检测到 Flatpak；如需 Flatpak 替代可先安装 flatpak。", "en": "Flatpak not detected; install flatpak first if you want Flatpak alternatives."},
    "inventory.summary": {"zh": "共 {n} 个外来包。{note}", "en": "{n} foreign package(s) total. {note}"},
    "inventory.state_updated": {"zh": "状态库已更新。", "en": "State store updated."},

    # ---- wine ----
    "wine.risk_electron": {"zh": "检测到 Electron/Chromium/CEF 内核，wine 的 GPU 渲染可能异常（可尝试软渲染）", "en": "Electron/Chromium/CEF engine detected; wine GPU rendering may be abnormal (try software rendering)"},
    "wine.risk_online_installer": {"zh": "疑似 NSIS「在线下载器」（体积小，可能安装时联网下载 + 调 PowerShell/WMI 风控），wine 大概率失败", "en": "Likely an NSIS \"online downloader\" (small size, may download at install time + call PowerShell/WMI risk control); wine will likely fail"},
    "wine.installer_not_found": {"zh": "安装包不存在：{exe}", "en": "Installer does not exist: {exe}"},
    "wine.title": {"zh": "wine 安装：{name}", "en": "wine install: {name}"},
    "wine.pkg_info": {"zh": "安装包 {name} · 打包器 {installer}", "en": "Installer {name} · packer {installer}"},
    "wine.unrecognized": {"zh": "未识别", "en": "unrecognized"},
    "wine.prefix_failed": {"zh": "创建 wine prefix 失败：{err}", "en": "Failed to create wine prefix: {err}"},
    "wine.dpi_scale": {"zh": "DPI 缩放 {dpi}（{pct}%）", "en": "DPI scale {dpi} ({pct}%)"},
    "wine.dpi_failed": {"zh": "设置 DPI 失败：{err}", "en": "Failed to set DPI: {err}"},
    "wine.mono_gecko": {"zh": "mono: {mono} · gecko: {gecko}", "en": "mono: {mono} · gecko: {gecko}"},
    "wine.installed": {"zh": "已装", "en": "installed"},
    "wine.mono_missing": {"zh": "未装（.NET 应用需 wine-mono）", "en": "missing (.NET apps need wine-mono)"},
    "wine.gecko_missing": {"zh": "未装（HTML/CEF 应用需 wine-gecko）", "en": "missing (HTML/CEF apps need wine-gecko)"},
    "wine.risk_header": {"zh": "兼容性预判发现高风险信号：", "en": "Compatibility pre-check found high-risk signals:"},
    "wine.binary_warn": {"zh": "该包是 Windows 二进制（wine），未做内容审查，安装存在风险，请自行确认来源可信", "en": "This is a Windows binary (wine) without content review; installing is risky, verify the source yourself"},
    "wine.silent_install": {"zh": "静默安装：wine {name} {args}", "en": "Silent install: wine {name} {args}"},
    "wine.install_failed": {"zh": "wine 安装失败（返回码 {rc}）：{err}", "en": "wine install failed (exit code {rc}): {err}"},
    "wine.notes": {"zh": "wine 安装（prefix: {prefix}）", "en": "wine install (prefix: {prefix})"},
    "wine.done_note": {"zh": "已写入状态库（来源：wine）", "en": "State store updated (source: wine)"},
    "wine.dpi_hint": {"zh": "提示：部分应用需先在软件内开启高 DPI，再调 wine.dpi_scale 到 192 获得最佳观感", "en": "Hint: some apps need high DPI enabled in-app first, then raise wine.dpi_scale to 192 for best results"},

    # ---- build-source ----
    "buildsrc.unknown_error": {"zh": "未知错误", "en": "unknown error"},
    "buildsrc.source_not_found": {"zh": "源码不存在：{asset}", "en": "Source does not exist: {asset}"},
    "buildsrc.git_failed": {"zh": "git 拉取失败：{err}", "en": "git fetch failed: {err}"},
    "buildsrc.unpack_failed": {"zh": "无法解包源码（仅支持 tar.gz/tar.xz/tar.bz2/zip）", "en": "Cannot unpack source (only tar.gz/tar.xz/tar.bz2/zip supported)"},
    "buildsrc.llm_required": {"zh": "build-source 依赖 LLM 生成构建脚本，请先配置 [review] provider/model/api_key_env", "en": "build-source relies on an LLM to generate the build script; configure [review] provider/model/api_key_env first"},
    "buildsrc.title": {"zh": "编译源码：{name}", "en": "Compiling source: {name}"},
    "buildsrc.build_sys": {"zh": "构建系统：{build_sys} · 包名 {name} · 版本 {version}", "en": "Build system: {build_sys} · package {name} · version {version}"},
    "buildsrc.llm_failed": {"zh": "LLM 生成构建脚本失败：{e}", "en": "LLM failed to generate the build script: {e}"},
    "buildsrc.retry": {"zh": "构建失败，第 {attempt}/{max_retries} 次重试：{err}", "en": "Build failed, retry {attempt}/{max_retries}: {err}"},
    "buildsrc.retries_exhausted": {"zh": "构建重试 {n} 次仍未成功，请查看构建脚本：{path}", "en": "Build failed after {n} retries, inspect the build script: {path}"},
    "buildsrc.llm_warn": {"zh": "该包由 LLM 生成的构建脚本编译，未做内容审查，安装存在风险，请自行确认来源可信", "en": "This package is compiled by an LLM-generated build script without content review; installing is risky, verify the source yourself"},
    "buildsrc.makepkg_failed": {"zh": "makepkg 安装失败（返回码 {rc}）", "en": "makepkg install failed (exit code {rc})"},
    "buildsrc.update_script": {"zh": "已生成更新脚本：{path}", "en": "Update script generated: {path}"},
    "buildsrc.no_git_head": {"zh": "无法取 git HEAD，跳过生成 .BROPUPDATE", "en": "Cannot get git HEAD, skipping .BROPUPDATE generation"},

    # ---- review ----
    "review.unparsable": {"zh": "无法解析 AI 输出", "en": "Unable to parse AI output"},
    "review.unconfigured": {"zh": "审查引擎未配置：请在 ~/.config/bropp/config.toml 的 [review] 里设置 provider/model/api_key_env", "en": "Review engine unconfigured: set provider/model/api_key_env under [review] in ~/.config/bropp/config.toml"},
    "review.llm_failed": {"zh": "LLM 调用失败：{e}", "en": "LLM call failed: {e}"},

    # ---- channel labels ----
    "channel.official": {"zh": "官方仓库", "en": "Official"},
    "channel.flatpak": {"zh": "Flatpak", "en": "Flatpak"},
    "channel.aur": {"zh": "AUR", "en": "AUR"},
    "channel.converted": {"zh": "转换包", "en": "Converted"},
    "channel.built": {"zh": "自编译", "en": "Built"},
    "channel.wine": {"zh": "Wine", "en": "Wine"},

    # ---- score reasons ----
    "score.votes_bonus": {"zh": "[+{bonus}] {votes} 票", "en": "[+{bonus}] {votes} votes"},
    "score.popularity_bonus": {"zh": "[+{bonus}] 热度 {popularity:.1f}", "en": "[+{bonus}] popularity {popularity:.1f}"},
    "score.ai_suspicious": {"zh": "[{delta}] AI 审查：可疑", "en": "[{delta}] AI review: suspicious"},

    # ---- settings help texts ----
    "setting.tier_label": {"zh": "档位", "en": "tier"},
    "setting.language": {"zh": "报告语言：zh / en", "en": "Report language: zh / en"},
    "setting.confirm": {"zh": "是否每次执行前人工确认", "en": "Ask for human confirmation before each action"},
    "setting.network_proxy": {"zh": "网络代理，如 http://127.0.0.1:7890；留空不启用", "en": "Network proxy, e.g. http://127.0.0.1:7890; empty disables it"},
    "setting.network_timeout": {"zh": "通用网络超时（秒），用于 AUR/Flatpak 等", "en": "General network timeout (seconds), for AUR/Flatpak etc."},
    "setting.review_provider": {"zh": "LLM provider：deepseek/openai/groq/moonshot/ollama", "en": "LLM provider: deepseek/openai/groq/moonshot/ollama"},
    "setting.review_model": {"zh": "模型名，如 deepseek-chat", "en": "Model name, e.g. deepseek-chat"},
    "setting.review_api_key_env": {"zh": "从哪个环境变量读 API key", "en": "Which environment variable holds the API key"},
    "setting.review_base_url": {"zh": "OpenAI 兼容接口地址；留空按 provider 取默认", "en": "OpenAI-compatible endpoint; empty resolves the provider default"},
    "setting.review_timeout": {"zh": "LLM 请求超时（秒）", "en": "LLM request timeout (seconds)"},
    "setting.review_temperature": {"zh": "LLM 生成温度（审查建议低）", "en": "LLM generation temperature (low recommended for review)"},
    "setting.review_max_tokens": {"zh": "LLM 最大生成 token 数；0 = 不限制", "en": "Max generated tokens; 0 = unlimited"},
    "setting.sources_official": {"zh": "启用官方仓库渠道", "en": "Enable the official repository channel"},
    "setting.sources_flatpak": {"zh": "启用 Flatpak 渠道", "en": "Enable the Flatpak channel"},
    "setting.sources_aur": {"zh": "启用 AUR 渠道", "en": "Enable the AUR channel"},
    "setting.channel_priority": {"zh": "渠道优先级（决定 search 的搜索顺序）", "en": "Channel priority (determines search order)"},
    "setting.blocked_sources": {"zh": "已知被污染的下载源（域名 / 仓库 URL 前缀）黑名单；AUR 提取时若 source 命中则拒绝并建议改从 git/其他途径获取", "en": "Blacklist of known compromised download sources (domains / repo URL prefixes); AUR extraction refuses a source hit and suggests git/other routes"},
    "setting.search_max_rows": {"zh": "搜索每渠道最多显示条数", "en": "Max rows shown per channel in search"},
    "setting.search_sort": {"zh": "搜索排序：relevance=相关度排序，alphabetical=字母序", "en": "Search sort: relevance=by relevance, alphabetical=alphabetical"},
    "setting.baidu_api_key_env": {"zh": "百度千帆智能搜索的 api-key 环境变量名（留空则默认不启用百度搜索，仅剩 bing）", "en": "Env var name for Baidu Qianfan search api-key (empty disables Baidu search, leaving bing only)"},
    "setting.recommend_min": {"zh": "综合评分 ≥ 此值建议「推荐」", "en": "Aggregate score ≥ this suggests \"recommend\""},
    "setting.caution_min": {"zh": "综合评分 ≥ 此值「谨慎」，低于此值「不建议」", "en": "Aggregate score ≥ this is \"caution\", below is \"avoid\""},
    "setting.max_retries": {"zh": "构建失败有界重试次数（adinstall）", "en": "Bounded retry count on build failure (adinstall)"},
    "setting.aur_git_base": {"zh": "AUR git 仓库地址（可换镜像）", "en": "AUR git repository base URL (mirror-swappable)"},
    "setting.build_timeout": {"zh": "构建超时（秒）", "en": "Build timeout (seconds)"},
    "setting.git_depth": {"zh": "build-source 从 git 仓库拉源码时的浅克隆深度（--depth；1=只取最新，省时省盘，一般够用）", "en": "Shallow-clone depth when build-source pulls source from git (--depth; 1=latest only, saves time/disk, usually enough)"},
    "setting.download_max_bytes": {"zh": "adinstall 下载安装包的最大字节数（默认 512MB；agent 侦察的下载另见 agent.download_max_bytes）", "en": "Max bytes for adinstall installer downloads (default 512MB; see agent.download_max_bytes for agent recon downloads)"},
    "setting.wine_dpi_scale": {"zh": "wine prefix 的 DPI 缩放（96=100% 144=150% 192=200%）。默认 96：部分应用（如网易云）默认不开启高 DPI，直接设高会错位，建议先 96 在软件内开高 DPI 后再调 192", "en": "DPI scale of the wine prefix (96=100% 144=150% 192=200%). Default 96: some apps (e.g. NetEase Cloud Music) don't enable high DPI by default; setting high directly misaligns content — set 96 first, enable high DPI in-app, then raise to 192"},
    "setting.wine_arch": {"zh": "wine prefix 架构：win64 / win32", "en": "wine prefix architecture: win64 / win32"},
    "setting.wine_timeout": {"zh": "wine 静默安装超时（秒）", "en": "wine silent install timeout (seconds)"},
    "setting.appimage_dir": {"zh": "AppImage 安装目录（单文件可执行，默认放 PATH 里的 ~/.local/bin）", "en": "AppImage install directory (single-file executable, defaults to ~/.local/bin on PATH)"},
    "setting.agent_max_steps": {"zh": "有界 agent 的最大步数", "en": "Max steps of the bounded agent"},
    "setting.agent_fetch_max_bytes": {"zh": "web_fetch 单次最大读取字节数（防超大页面拖垮内存）", "en": "Max bytes read per web_fetch (prevents huge pages from exhausting memory)"},
    "setting.agent_download_max_bytes": {"zh": "download 单次最大下载字节数（防撑爆磁盘）", "en": "Max bytes per download (prevents filling the disk)"},
    "setting.allow_private_urls": {"zh": "是否允许 agent 访问内网/本机地址（默认禁止，防 SSRF）", "en": "Whether to allow the agent to access intranet/localhost addresses (default denied, SSRF protection)"},
    "setting.flag_map": {"zh": "pacman 风格 flag → 子命令映射（改坏会导致命令错乱）", "en": "pacman-style flag → subcommand mapping (misconfiguring breaks command dispatch)"},
    "setting.sample_header1": {"zh": "bropp 配置示例（`bropp config --dump` 生成，可复制到 ~/.config/bropp/config.toml）", "en": "bropp sample config (generated by `bropp config --dump`, copy to ~/.config/bropp/config.toml)"},
    "setting.sample_header2": {"zh": "档位：normal=常规，advanced=高级，danger=危险（改前请三思）", "en": "Tier: normal=common, advanced=advanced, danger=dangerous (think before changing)"},
    "setting.sample_header3": {"zh": "排列顺序：常用 → 进阶 → 危险，便于快速找到要改的项", "en": "Order: common → advanced → dangerous, to find items quickly"},

    # ---- group titles ----
    "group.network": {"zh": "网络（国内访问 AUR / LLM / GitHub 通常需配代理）", "en": "Network (AUR / LLM / GitHub access usually needs a proxy in China)"},
    "group.review": {"zh": "LLM 审查引擎（AI 审查的核心配置）", "en": "LLM review engine (core config of AI review)"},
    "group.sources": {"zh": "渠道开关（启用 / 禁用各来源）", "en": "Channel switches (enable / disable each source)"},
    "group.ui": {"zh": "显示偏好", "en": "Display preferences"},
    "group.search": {"zh": "内嵌搜索（元搜索引擎）", "en": "Built-in search (meta search engine)"},
    "group.score": {"zh": "AUR 综合评分阈值", "en": "AUR aggregate score thresholds"},
    "group.build": {"zh": "构建 / adinstall", "en": "Build / adinstall"},
    "group.wine": {"zh": "wine（Windows 应用）", "en": "wine (Windows apps)"},
    "group.appimage": {"zh": "AppImage（单文件可执行）", "en": "AppImage (single-file executable)"},
    "group.agent": {"zh": "有界 agent 侦察", "en": "Bounded agent reconnaissance"},
    "group.cli": {"zh": "pacman flag 映射（危险）", "en": "pacman flag mapping (dangerous)"},

    # ---- suggestion labels (mapped from score) ----
    "suggestion.recommend": {"zh": "推荐", "en": "Recommended"},
    "suggestion.caution": {"zh": "谨慎", "en": "Warning"},
    "suggestion.avoid": {"zh": "不建议", "en": "Dangerous"},
    "render.scores_unit": {"zh": "分", "en": "scores"},

    # ---- tag labels ----
    "tag.orphan": {"zh": "孤儿", "en": "orphan"},
    "tag.zero_votes": {"zh": "0票", "en": "0 votes"},
    "tag.low_votes": {"zh": "低票", "en": "low votes"},
    "tag.outdated": {"zh": "过时", "en": "out-of-date"},
    "tag.recent_adopt": {"zh": "新近领养", "en": "recently adopted"},
    "tag.no_info": {"zh": "无信息", "en": "no info"},
}


def tr(key: str, lang: str, **kw) -> str:
    """Look up ``key`` in ``lang`` (``"zh"`` / ``"en"``) and format ``kw``.

    Falls back to ``"en"`` then to the key itself so a missing entry never
    raises. Interpolation uses ``str.format``; missing placeholders are left
    as-is by Python's default behaviour only when they are absent from kw,
    so callers must pass all placeholders.
    """
    entry = _MESSAGES.get(key)
    if entry is None:
        return key
    text = entry.get(lang) or entry.get("en") or key
    if kw:
        return text.format(**kw)
    return text


def _current_lang() -> str:
    """Read ``config.language`` lazily; defaults to ``"zh"``."""
    try:
        from .config import load

        return load().get("language", "zh")
    except Exception:
        return "zh"


def T(key: str, **kw) -> str:
    """Convenience wrapper: resolve ``key`` in the currently configured language."""
    return tr(key, _current_lang(), **kw)


def channel_label(source: str) -> str:
    """Human-readable channel label for a ``Source`` value in current language."""
    return T(f"channel.{source}")
