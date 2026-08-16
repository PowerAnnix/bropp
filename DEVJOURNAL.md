# bropp 开发日志

> 记录 bropp 的开发流程、关键决策与测试结果。版本历史见 [CHANGELOG.md](./CHANGELOG.md)，待办想法见 [DevelopingNotes.md](./DevelopingNotes.md)。

## 项目概况

- **目标**：取代 paru / yay，做一个多源统一（降门槛）、必要审查（安全）、AUR 兜底（生存）的 Arch 辅助包管理工具。
- **当前版本**：`0.1.9`（开发测试阶段，0.2.0 转正式）
- **位置**：`/home/sunzy/项目/bropp`
- **技术栈**：Python 3.13（`uv` 管理）+ typer + rich + httpx；hatchling 打包；pytest 测试

## 最小可用（MVP）

> 2026-08-15 定案。此前文档承诺超前于实现（代码/文档比过低），故先框定「最小可用」边界，再里程碑式推进；**先实现 + 测试，后补文档**，README 中「建设中」的能力未落地前不提前展开。

**定义**：bropp 的最小可用 = 一个能日常替代 paru / yay 的、带审查的 AUR 助手（含多源搜索与溯源），仅靠它即可完成「装 / 卸 / 更新 / 搜 / 查」全流程。

**范围内（MVP 必须达成）**：

| 能力 | 状态 |
|------|------|
| 命令 `search` / `install` / `update` / `remove` / `inventory` / `status` / `config` | ✅ 已实现 |
| 命令 `report`（查审查历史，补齐「审查」闭环） | ✅ 已实现 |
| 三源：官方仓库 / Flatpak / AUR | ✅ 已实现 |
| AUR 审查：确定性检查 + AI 审查 + 综合评分 | ✅ 已实现 |
| 状态库溯源（`[pool]` / `[AUR]` / … 来源标签） | ✅ 已实现 |
| git 增量更新 / 依赖递归解析 / 版本语义比较 | ✅ 已实现 |

**明确排除在 MVP 外（后续里程碑，先不做）**：

- `adinstall` / `adsearch`（deb / npm / 源码 / wine 转换安装）——「便利 + 生存」的进阶能力；
- `.BROPBUILD` / `.BROREMOVE` / `.BROPUPDATE` 三件套的实际生成（依赖 adinstall）；
- Agent 驱动的定制化更新（未命名，另行立项）。

**达成判据**：用户仅用 bropp 即可完成 AUR 包的安装、带审查的更新（含依赖排序）、卸载、溯源查询、审查历史查询，全程无需回退到 paru / yay。

## 架构一览

```
src/bropp/
├── cli.py        # 入口：9 命令 + pacman flag 翻译 + --version
├── config.py     # 配置读取（schema 默认值 + 深合并）
├── settings.py   # 集中配置 schema（default/type/help/tier 三档）
├── state.py      # 状态库：JSON、版本化、原子写入
├── models.py     # Source 枚举（official/flatpak/aur/converted/built/wine）+ PackageRecord
├── llm.py        # LLM 抽象层（OpenAI 兼容接口），complete + chat（多轮）
├── agent.py      # 有界 agent：白名单工具 + 步数上限 + 可中止
├── net.py        # 代理：proxy_url / subprocess_env / make_client
├── paths.py      # XDG data/cache/config 路径
├── util.py       # run()：封装 subprocess，永不抛异常，支持 stdin/env
├── decide.py     # 渠道决策（官方 → AUR；flatpak 仅显式）
├── rank.py       # 搜索结果相关度排序（纯确定性打分）
├── score.py      # AUR 综合评分：三层信号 → 综合信任分 + 建议等级
├── render.py     # 无框渲染：:: / -> / warning / error 标记，防 markup 注入
├── execute.py    # 确认闸门 + run_live（透传输出）
├── commands/     # search ✅ / install ✅ / inventory ✅ / config ✅ / status ✅ / remove ✅ / update ✅ / adinstall ✅(convert-deb) / report ✅
├── sources/      # official ✅ / aur ✅ / flatpak ✅（search/info/foreign + 纯解析函数）
├── checks/       # git_checks / metadata / pkgbuild 确定性检查
├── skills/       # markdown 指令模板（review_pkgbuild / adsearch_recon / build_bropbuild / map_deps）
└── review/       # base（Reviewer 接口）+ direct（DirectReviewer）
```

一次请求的数据流：`cli.py → commands/* → sources/decide/checks/review/execute → state + render`。

## 开发进程（按里程碑）

### M0 — 项目骨架
- 建目录树、`pyproject.toml`、`README.md`、`DevelopingNotes.md`。
- `cli.py`：注册 8 个命令 + pacman 风格 flag 翻译层。
- `models.py`（`Source` 枚举 + `PackageRecord`）、`state.py`（JSON 状态库 + 原子写入）、`config.py`。
- 跑通 `bropp --help`、flag 翻译、状态库读写自测。

### M1 — inventory 命令
- `sources/aur.py`（`pacman -Qm` 解析）、`sources/official.py`（`pacman -Si`）、`sources/flatpak.py`。
- `commands/inventory.py`：盘点外来包 + 播种状态库（只读，零风险）。
- 实测本机 102 个外来包入库。

### M2 — AI 审查层（关键转折：弃 pi，改 LLM 直连）
- 最初调研 pi agent（`pi-coding-agent`），发现它是 TypeScript CLI + agent 运行时，无法"内嵌"进 Python。
- 决定：**直接调 LLM 的 OpenAI 兼容接口**（httpx），砍掉 Node/pi 运行时。
- 实现 `llm.py`、`review/base.py`（接口）、`review/direct.py`（`DirectReviewer`）、`skills/`（markdown 模板）。
- 明确：**不引入 agent 循环**，复杂路径用"确定性流水线 + 单次 LLM + 有界重试"，模型始终无工具。
  > 注：此定案已于 2026-08-14 修订——探索型任务改用「有界 agent + 白名单工具」，见下方「2026-08-14 定案调整」。

### M3 — search 命令
- 三渠道各实现 `search()` + 纯解析函数（`pacman -Ss` / AUR RPC / `flatpak search`）。
- `commands/search.py` 按 `sources` 开关聚合三渠道。
- 区分"无结果"与"搜索失败"。

### 贯穿性改进
- `Source` 枚举收敛为 official/flatpak/aur/converted/built + 级别标签。
- 网络代理：`[network] proxy` + `net.py`。
- 弃用 rich 表格，改无框 pacman 风格输出 + `::`/`->`/`warning:`/`error:` 标记。
- `config.load()` 深合并；`--version` 显示版本。

### M4 — install 命令（安全关键路径）
- `decide.py`（渠道决策）+ `aur.info()`（精确查询）。
- `checks/`：git（提交的二进制 ELF / 单 commit）、metadata（孤儿/票数/过期）、pkgbuild（危险模式正则）。
- `execute.py`：确认闸门 + `run_live`。
- `commands/install.py` 串联：官方/Flatpak/AUR 三分支；AUR 走「clone → 检查 → AI 审查 → 报告 → 确认 → makepkg」，装完写状态库（source_hash 供 update 对比）。
- 修复：install.py 的 `run` 遮蔽 `util.run` 的 bug。

### M5 — 配置化（一切可掌控）
- `settings.py`：20 项集中 schema，每项 default/type/help/tier（normal/advanced/danger 三档）。
- `config.load()` 改用 schema 默认值 + 深合并。
- `bropp config` 命令：查看生效配置 / `--dump` 生成带注释示例 / `--path`。
- 魔法数字全部接线到配置（超时、温度、重试次数、搜索条数、flag 映射等）。

### M6 — status 命令
- `commands/status.py`：读状态库按 source 分组展示；`status <pkg>` 单包详情。
- 系统对齐：`official.is_installed()` + `flatpak.installed_apps()` 交叉核对，标出"系统已卸载"漂移。
- 补 `tests/test_state.py`；`state.load()` 容忍损坏 JSON。

### M7 — remove 命令
- `commands/remove.py`：从状态库查渠道（回退 `decide`）→ `sudo pacman -Rns` / `flatpak uninstall` → 清理状态库。
- 预留 `.BROREMOVE`（adinstall 生成的移除脚本，供 converted/built 包清理 pacman 追踪不到的副作用）。

### M8 — update 命令（核心）
- `commands/update.py`：官方委托 `sudo pacman -Syu`；AUR 遍历状态库 → `aur.info_batch()` 批量查版本 → 有更新才 clone → 算 `source_hash` → 变了才 checks + AI 审查 → 报告 → 确认 → `makepkg -si` → 更新状态库。

### 2026-08-14 — 定案调整（AUR 谨慎评分 + 安全模型修订）

- **AUR 定位调整（谨慎处理 + 综合评分）**：明确 AUR 是「不舍弃、但谨慎处理」的渠道——用「确定性检查 + 元数据信号 + AI 审查」给每个 AUR 包打综合信任分，据此给「推荐/谨慎/不建议」建议，把决定权留给用户。converted/built 仍是最后手段。最终目的是「安全前提下的最大便利」，而非「全部自己构建」。
- **安全模型修订**：原「不引入 agent 循环」升级为「有界 agent + 白名单工具」。探索型任务（找下载链接、判断构建类型）单次无工具调用不够（如网易云 wine：动态 .exe 链接、编排 .BROPBUILD、更新/移除脚本）。修订为：白名单工具（搜索/抓取/下载/只读命令/生成脚本）+ 步数上限 + 可中止 + 写权限仅限缓存；**执行域（makepkg/wine/pacman）永远不在 agent 工具之列**。
- **Source 枚举扩展**：新增 `wine`（Windows 应用经 wine 安装）。
- **构建类型（platform）抽象**：convert-deb / convert-npm / build-source / wine / aur-extract，作为 adsearch↔adinstall 的契约。
- **adsearch↔adinstall 分工**：adsearch 产出「安装目标文档」（JSON，落盘缓存，可编辑可重跑），adinstall 消费它并按 platform 分派流水线。

### M9 — AUR 综合评分（谨慎处理的核心）
- 新增 `score.py`：`compute_score(findings, info, review)` 纯函数，基准 100 分，确定性/元数据 findings 按 severity 减分（high/-30、medium/-15、low/-5），人气（votes/popularity）加分，AI 结论（suspicious/-30，safe/unknown 不变——只做减分器），映射到建议等级（recommend/caution/avoid）。
- `models.py` 新增 `Suggestion` 枚举；`PackageRecord` 加 `score`/`suggestion` 字段（向后兼容）。
- `metadata.py` 新增「低人气老包近期修改（疑似新近领养/维护者变更）」信号——`votes < 20` 过滤避免高票活跃包误报。
- `render.py` 加评分/建议渲染；install / update 接入评分并落状态库。
- `tests/test_score.py`（10 个）+ `test_checks.py`（2 个新信号）→ 测试总数 66。

### M10 — 有界 agent 基础设施
- `llm.py` 扩展：新增 `chat(messages) -> str`（多轮），`complete` 委托给 `chat`。
- 新增 `agent.py`：`run_agent(llm, system, tools, max_steps, should_abort, on_step) -> AgentResult`；工具协议用「文本/JSON」（`{"tool": name, "arg": {...}}` / `{"answer": ...}`）。
- 白名单工具（`build_tools()` 硬编码注册）：`web_search`（内嵌 `websearch.py`，百度 tn=json 直连，零外部依赖）/ `web_fetch`（httpx + 去标签）/ `download`（仅缓存）/ `run_readonly`（命令+子命令双白名单）/ `write_script`（仅缓存，防路径穿越）。
- `ask_user` 预留槽位：默认不注册，传入 handler 才启用。
- 配置：`agent.max_steps`（15）。
- `tests/test_agent.py`（16 个）+ `test_websearch.py`（2 个）→ 测试总数 86；web_search 已实测跑通。

### M11 — adsearch（侦察与决策）
- `models.py` 新增 `Platform` 枚举（convert-deb/convert-npm/build-source/wine/aur-extract）+ `InstallTarget`（安装目标文档，落盘缓存）。
- 确定性搜索层：`sources/npm.py`（npm registry API）+ `sources/github.py`（GitHub Search API，按 stars 排序）。
- `download_sources.py`：官方下载源模式库——`match()`（关键词别名）+ `fetch_info()`（调官方 API 拿 `{asset_url, version}`）。网易云已验证：`api/pc/package/download/latest` → `data.downloadUrl`/`data.appVer`。
- `commands/adsearch.py`：流程 = 模式库命中（直接拿直链）→ 否则 agent 侦察（`build_recon_prompt` + `run_agent`）→ 落盘 `~/.cache/bropp/targets/<name>.json`（确定性搜索不单独展示，交给 agent 侦察；`sources/npm.py`/`github.py` 留作 M12 adinstall 的依赖解析/release 获取）。
- `cli.py` 注册 `adsearch` 命令。
- 实测修复：agent 工具协议改用原生 function calling（deepseek 不遵守文本/JSON 协议）；`run_readonly` 补 grep；`adsearch` 列表输出改为不带 `->`。
- `tests/test_adsearch.py`（7 个）→ 测试总数 97；实测 `bropp adsearch 网易云音乐` 完整跑通（模式库命中路径，无需 LLM）。

## 深呼吸（定期审查记录）

> 按 DEVAGENT「五之二 深呼吸」checklist 执行，记录每次发现与修补。

### 2026-08-15（第一次深呼吸）

- **版本兼容 bug**：`requires-python = ">=3.10"` 但 `tarfile.extractall(filter="data")` 是 Python 3.12 才有的参数 → 改 `requires-python = ">=3.12"`。
- **死代码**：`build/build_source.py` 未使用的 `from ..util import run` → 删除。
- **误报修复**：`checks/pkgbuild.py` 的 `rm -rf`（medium）与 `systemd`（medium）误报严重——`rm -rf "${pkgdir}"`、写 service 文件是标准做法，几乎每个正常包都中招 → `rm -rf` 改为只报危险目标（`/`、`$HOME`、`~`），`systemd` 降为 info（提示不扣分）。
- **文档偏差**：README 结构图 `build/` 仍标「未落地」、命令族表 `adinstall` 仍标「未落地」、现状与愿景仍写「adinstall 尚未落地」→ 全部更新为「convert-deb/npm/build-source 已落地，wine 待做」。
- **新增**：README 补「依赖（运行环境）」节（必需/按需分层 + 缺失时的降级行为）；DEVAGENT 固化「五之二 深呼吸」checklist。

### 2026-08-15（第二次深呼吸，交接 agent 接手后）

- **本轮改动**：抽公共下载 `fetch.download_to_cache`（SSRF 校验 + 大小上限 + 代理，与 agent 共用）；`build.dispatch` 加 `_ensure_local` 统一下载前置，打通 `adsearch → adinstall` 网络直链闭环；`build.download_max_bytes` 默认 512MB（adinstall 专用，与 agent 的 50MB 分开）；`PROVIDER_BASE_URLS` 从 `llm.py` 迁到 `settings.py`（单一事实来源）。
- **深呼吸修补**：① `fetch.py` 的 `allow_private` 用 `is None` 判断但默认 `False`，导致「从 config 读」死代码 → 默认改 `None` 触发回落；② 下载文件原落缓存根目录（与包目录混），且 docstring 误写 `downloads/` → 统一落到 `downloads/` 子目录，修 docstring；③ `build._ensure_local` 里 `536_870_912` 魔法数字 → 改从 `settings.get_setting()` 读默认值。
- **测试**：158 → 170（新增 `test_fetch.py` 12 个 + `test_build.py` 增补 3 个；`test_agent.py` 已迁移函数改指向 `fetch`）。

### 2026-08-16（第三次深呼吸，0.1.16 发布前）

- **重复代码消除**：`build/wine.py` 里自己重写了 `run()`（返回三元组），与 `util.run()` 重复 → 把 wine 的特殊需求（`drop_stderr` 丢 stderr 防 fixme 刷爆 pipe、`errors="replace"` 容错 GBK 解码）**合并进 `util.run`**，wine.py 改为复用 `util.run` 返回的 `CmdResult`。
- **`.gitignore` 大坑修复**：`build/` 规则误伤 `src/bropp/build/` 源码目录（整个 adinstall 核心从未进 git）→ 改 `/build/` 锚定根目录（已在上一 commit 修复）。
- **文档偏差**：DEVAGENT 架构图 `build/` 仍标「wine 待做」、缺 `fetch.py`/`websearch.py`、`commands/` 描述过时 → 已同步。
- **搜索引擎插件化**：`websearch.py` 的引擎改成 `search_engines/` 目录下「单个文件 = 一个引擎」的插件架构（`discover()` 自动发现），核心 `websearch.py` 只做聚合/去重/排序。
- **千帆合法 API 替换百度 tn=json**：新增 `search_engines/baidu_qianfan.py`（千帆智能搜索 API，`search.baidu_api_key_env` 配 api-key，留空不启用）；百度 tn=json 方案移到 `external/baidu_tnjson.py`（不进包、不打包、不被 discover）。
- **测试**：198 → 200（`test_websearch.py` 改 parse_qianfan + 新增无 api-key 返回空测试）。

### 2026-08-16（update 机制确认 + git 包 .BROPUPDATE 落地）

- **update 机制梳理**：官方（pacman -Syu）/ AUR（批量查版→git pull→只审 diff→makepkg）完整；converted/built/wine 走 `.BROPUPDATE`、flatpak 未实现。
- **决策（用户定）**：`.BROPUPDATE` 只做「有确定更新途径」的包——即 **git 上游的 built 包**；converted / wine 不自动更新（99% 用户提供安装包，走手动 `adinstall 新文件` 覆盖更新，Windows 应用多有自主更新）；tarball 上游的 agent 探测留后。
- **落地**：`build_source.py` 新增 `git_head_short`（commit 短哈希）+ `render_bropupdate_git`（生成幂等 .BROPUPDATE 脚本：`git ls-remote` 对比 commit，有新版才 `bropp adinstall <repo>` 重建）；git 来源安装后生成 `.BROPUPDATE`；`update.py` 的 `_update_managed` 注释更新为真实现状。
- **测试**：200 → 203（`test_build.py` 新增 git_head_short 正反例 + render_bropupdate_git 3 项）。

### 2026-08-16（tarball 上游更新探测 + git pull 优化）

- **tarball 更新策略（基于 AUR -bin 包实验数据）**：AUR 的 -bin 包 source 绝大多数是「GitHub release，版本号嵌在 URL 的 tag 段（`v${pkgver}`）」，更新 = 查最新 tag → 替换 pkgver。
- **落地**：① `parse_upstream(url)` 纯函数（从 GitHub URL 反推 owner/repo + 版本 + 类型，支持 release/archive 两种形态，非 GitHub 返回 None）；② `sources/github.py` 加 `parse_tags`（解析 ls-remote 输出）+ `latest_tag`/`latest_release`（用 `git ls-remote --tags` 不限流 + vercmp 语义比较找最新版）；③ `InstallTarget` 加 `source_url` 字段（`_ensure_local` 下载前保留原始 URL）；④ tarball 来源 built 包若 source 可解析出 GitHub owner/repo，生成 `.BROPUPDATE`（bash `sort -V` 版本排序 + `bropp adinstall` 重建）。
- **git pull 优化**：`clone_source` → `fetch_source`（已有仓库走 `git pull --ff-only` 增量，force-push/损坏退回 clone），消除「更新时全量重 clone」的代价；`_acquire_source` 改用它。
- **测试**：203 → 213（`test_build.py` 补 parse_upstream/render_bropupdate_tarball/fetch_source 增量与兜底；`test_sources.py` 补 parse_tags/latest_tag）。

### 2026-08-16（第四次深呼吸，0.1.17 发布前）

- **死代码标注**：`sources/github.py` 的 `latest_tag`/`latest_release` 当前未被调用（`.BROPUPDATE` 脚本用 bash `sort -V` 自行判断），属「版本判断 Python 化」的预留实现 → 补注释说明定位，避免误判为死代码。
- **别名保留**：`clone_source` 保留为 `fetch_source` 别名（首次安装语义），测试仍引用，可接受。
- 其余 checklist 项（简化/测试覆盖/文档偏差）无新问题。

### 2026-08-16（AUR 安装体验对齐 paru）

- **查看 PKGBUILD 确认项**：`execute.maybe_view_pkgbuild()` 安装/更新前询问「是否查看 PKGBUILD 原文」，用 `$PAGER`（回退 less/直接打印）展示，对齐 paru「安装前必须看 PKGBUILD」的安全行为。
- **makepkg 三段拆分**：`makepkg -si` → `makepkg -s`（装依赖，sudo）→ `makepkg -f`（构建，fakeroot 无 root）→ `pacman -U`（安装，sudo）；构建阶段彻底无 root 弹窗。update 批量场景改为「逐个构建 + 统一 `pacman -U --needed` 批量安装」。
- **测试**：213 → 215（`test_update.py` 补 `_find_pkgfile` 2 项）。

### 2026-08-16（缓存清理 + flag 映射补齐）

- **`-Scc` → clean 命令**：分层清理——默认清 pacman 包缓存（透传 `pacman -Scc`）+ `downloads/`（无状态）；`--all` 连有状态缓存（wine prefix / AUR 包目录 / targets）一起删（强警告 + 确认）。
- **`-U` → adinstall**：装本地文件统一入口——`.pkg.tar.zst/.xz` 透传 `pacman -U`（对齐 pacman 语义），其余（deb/npm/源码/wine）走转换；adinstall 默认来源改为 `local`。
- **`--noconfirm` flag**：install/update/remove/adinstall/clean 均支持，通过 `execute.set_noconfirm()` 全局开关实现（不污染各命令函数签名）。
- **flag 映射原则定案**：pacman/paru 已有 flag 必须语义一致可用；bropp 特有功能的映射以不破坏原语义为前提；双杠 flag 与变量同等重要，覆盖所有场景。
- **测试**：215 → 216（`test_aur_extract.py` 补 `_is_pacman_pkg`）。

### 2026-08-16（flag 映射扩展 + AppImage + git 仓库）

- **flag 映射扩展**：`-Q` → status、`-Sc` → clean（温和）、`-Scc` → clean --all（深度，main 里对 -Scc 注入 --all 参数）。
- **AppImage 支持**：新增 `Source.APPIMAGE`/`Platform.APPIMAGE` + `build/appimage.py`（拷到 `appimage.dir` 默认 ~/.local/bin + chmod +x + 记状态库，含同名冲突检测）；配置 `appimage.dir`。
- **adinstall 支持 git 仓库**：`adinstall https://github.com/xxx` 走 `is_git_url` 判断 → build-source（clone + 编译）。
- **冲突检测**：AppImage 安装前检测目标文件/状态库同名，冲突则报错（不静默覆盖）。
- **测试**：216 → 217（`test_build.py` 补 detect_platform 的 .appimage + appimage._target_dir）。

### 2026-08-15（配置结构重排）

- **目标**：让 `config --dump` 按「常用 → 进阶 → 危险」分区，帮用户快速定位要改的项。
- **改动**：① `SETTINGS` 重排为 常用（language/confirm）→ 网络 → LLM → 渠道 → 显示 → 评分 → 构建 → agent → flag 映射；② 新增 `GROUP_TITLES` 分组标题，`sample_toml` 按分组输出；③ `channel_priority` 由裸顶层键迁入 `sources.channel_priority`（唯一读取处 `search.py` 同步改）；④ `cli.flag_map` 由展开子段改为内联 `flag_map = { ... }`（`_emit` 区分「dict 值」与「分组」）。
- **测试**：170 → 174（`test_settings.py` 新增分组顺序锁定、channel_priority 归位、flag_map 内联 3 项）。

### 2026-08-16（build-source 支持 git 上游）

- **目标**：让只有 git 仓库、无 release tarball 的开源项目（如 lazygit）也能从源码编译安装。
- **改动**：① `build_source.py` 新增 `is_git_url`（启发式判定，宁可漏判不误判）/ `clone_source`（`git clone --depth` 走代理）/ `git_version`（版本回退链 describe→rev-parse→1.0）；② `_acquire_source` 把三种来源（本地目录/git 仓库/tarball）收敛为同一套「检测构建系统 + 列目录」，源码统一落到 `cache_home()/<name>/`；③ `_llm_generate_bropbuild` 加 `source_mode`（tarball/dir）区分 `.BROPBUILD` 的 source 写法；④ 新增配置 `build.git_depth`（默认 1，advanced）。
- **测试**：174 → 180（`test_build.py` 新增 is_git_url 正反例、git_version 回退、clone_source 参数/失败 6 项）。

### 2026-08-16（M13 — AUR 提取 aur-extract）

- **定位**：AUR 源被污染后的生存策略——从 PKGBUILD 提取「官方上游 source + sums」（未被污染、客观可验证），交给 LLM 重写 build()/package()，产出 `.BROP*` 自己构建，从此脱离可能持续被污染的 AUR 仓库。
- **改动**：① `build/aur_extract.py` 流水线（拉 PKGBUILD → `check_blocked_source` 毒库检测 → LLM 翻译 .BROPBUILD → 确认 → makepkg → 记状态库 source=built）；② `checks/pkgbuild.check_blocked_source` 纯函数（source 命中黑名单即 high 红旗）；③ 新增配置 `sources.blocked_sources`（毒库黑名单，danger 档，默认空）；④ `adinstall` 加 `--from {target/local/aur}` 统一来源，`dispatch` 加 AUR_EXTRACT 分支；⑤ 新增 skill `aur_extract.md`。
- **安全边界**：沿用 source+sums 意味着 source 指向毒源时无法拦截（换源检测在提取场景无旧快照可比），故生成后高亮展示上游 URL + 人工确认闸门不可省；毒库黑名单机制已搭好、初始清单留空待渗透测试阶段填充。
- **测试**：180 → 188（新增 `test_aur_extract.py` 8 项：source/sums 提取、毒库命中/未命中/空清单/大小写、`--from aur` 分派）。

### 2026-08-16（M14 — wine 平台）

- **定位**：把 Windows 应用（.exe）装进隔离的 wine prefix，是 adinstall 里最复杂、最不可控的一环。
- **实机验证先行**（`tools/wine_probe.py` 独立脚本，wine-11.14 + Wayland + 4K 屏）：网易云（150MB 全量 NSIS，CEF 内核）装→跑→登录全部成功（wine 模块首个成功案例）；豆包（字节 AI，在线下载器 + PowerShell/WMI 风控 + Electron）崩溃失败——得出兼容性高风险信号：Electron/Chromium + PowerShell/WMI + 在线下载器。DPI 两步法（先 96 软件内开高 DPI 再 192）是关键经验。
- **落地改动**：① `build/wine.py`（纯函数 `pe_imports`/`detect_installer`/`silent_args`/`classify_deps`/`compat_risks` + prefix 管理 `create_prefix`/`set_dpi`/`has_mono_gecko` + `run_pipeline`）；② 新增配置 `wine.dpi_scale`（默认 96）/`wine.arch`/`wine.timeout`；③ `dispatch` 加 WINE 分支，`.exe`/`.msi` 经 `detect_platform` 自动路由 wine。
- **工程坑（已规避）**：wine 中文输出 GBK 需 `errors="replace"`；fixme 日志刷爆 pipe 需丢 stderr；wineboot 首次弹 mono/gecko 提示。
- **测试**：188 → 198（新增 `test_wine.py` 10 项：PE 依赖、打包器识别、静默参数、依赖分类、兼容性预判）。

## 测试结果（当前 217 个，全绿）

| 文件 | 数量 | 覆盖内容 |
|------|------|----------|
| `tests/test_sources.py` | 14 | `parse_qm`/`parse_pacman_search`/`parse_flatpak_search`/`parse_aur_search`/`parse_aur_info`/`fetch_repo`/`parse_tags`/`latest_tag` |
| `tests/test_review.py` | 10 | `extract_json`/`parse_verdict`、`LLM.complete`（MockTransport）、`llm_from_config`、`DirectReviewer` |
| `tests/test_net.py` | 2 | 代理 URL/子进程环境变量 |
| `tests/test_decide.py` | 6 | `parse_source`、渠道决策（显式/优先级/未命中） |
| `tests/test_checks.py` | 26 | pkgbuild 危险模式、metadata、git 单 commit、source/sums 解析与换源 diff、依赖解析、rm-rf/systemd 误报消除 |
| `tests/test_settings.py` | 9 | schema 默认值、深拷贝独立、档位、示例生成、分组顺序锁定、channel_priority 归位、flag_map 内联 |
| `tests/test_state.py` | 10 | 状态库 upsert/get/remove/list_all、损坏 JSON 容错、source_snapshot/review_history 序列化与向后兼容、review_entry |
| `tests/test_rank.py` | 8 | 相关度打分（精确名/前缀/整词/子串/描述/votes 平局/多词/大小写） |
| `tests/test_score.py` | 14 | 综合评分（减分/加分/AI 只减分/阈值边界/clamp/理由/标签） |
| `tests/test_agent.py` | 19 | agent 循环/工具协议解析/白名单/步数上限/中止/ask_user 预留/SSRF URL 校验 |
| `tests/test_websearch.py` | 8 | 千帆解析/必应 RSS 解析/URL 去重/官方度加权/插件发现/无 api-key 返回空 |
| `tests/test_adsearch.py` | 7 | npm/GitHub 解析、模式库匹配、点分提取、InstallTarget、recon prompt |
| `tests/test_update.py` | 8 | `find_outdated`（vercmp 语义）、`_hash`、`_find_pkgfile`（zst/xz） |
| `tests/test_version.py` | 7 | Arch 版本比较（epoch/pkgver/pkgrel/prerelease） |
| `tests/test_deps.py` | 6 | 依赖拓扑排序（传递/环降级/外部依赖忽略） |
| `tests/test_build.py` | 33 | deb control/依赖字段解析、内置映射、版本拆分、`.BROPBUILD` 渲染、platform 检测、npm package.json/包名/版本/渲染、build-source 文件名拆分/构建系统检测/脚本清理、`_ensure_local`（透传/下载/失败短路）、git 上游（is_git_url 正反例/git_version 回退/clone_source 参数与失败/git_head_short/`.BROPUPDATE` 生成/parse_upstream/fetch_source 增量与兜底）、appimage（detect_platform/.target_dir） |
| `tests/test_fetch.py` | 12 | 统一下载（下载/命名 dest/超限删文件/SSRF 拦截/越界/404/代理调用） |
| `tests/test_aur_extract.py` | 9 | source/sums 提取、毒库命中/未命中/空清单/大小写、`--from aur` 分派、`_is_pacman_pkg` |
| `tests/test_wine.py` | 10 | PE 依赖、打包器识别、静默参数、依赖分类、兼容性预判 |
| `tests/test_skills.py` | 1 | skills 4 个指令模板均可加载 |

运行方式：`uv run pytest`（依赖 `pytest`，dev 依赖）。

## 当前状态与下一步

**已完成**：M0 骨架、M1 inventory、M2 审查层（LLM 直连）、M3 search、M4 install、M5 配置化、M6 status、M7 remove、M8 update、M9 AUR 综合评分、M10 有界 agent 基础设施、M11 adsearch、M12 adinstall（convert-deb/convert-npm/build-source + 有界重试）、report（审查历史）；另有安全加固、update 增量拉取、依赖递归解析、版本语义比较。

**待做**：M13 AUR 提取、M14 wine 平台、M15 打包发布（0.2.0）。

待测试的细节见 [TESTS.md](./TESTS.md)；Agent 接续开发见 [DEVAGENT.md](./DEVAGENT.md)。
