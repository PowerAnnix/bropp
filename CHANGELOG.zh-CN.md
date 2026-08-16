# 更新日志

本项目遵循[语义化版本](https://semver.org/lang/zh-CN/)：`0.1.x` 为开发测试阶段，`0.2.0` 起转为正式版。

## [0.2.0-beta] - 2026-08-16

首个 beta 发布版，可上传 GitHub。

### 新增

- **zh/en 双语机制**：新增 `i18n.py` 轻量双语文案表（`T(key, **kw)` 按 `config.language` 切换）；所有用户可见 UI 文案（render/commands/build 各层）统一走 `T()`；LLM 提示层、确定性检查 message/tag 标识、业务数据有意保留中文。
- **代码注释/docstring 全部英文化**（54 个文件，约 300+ 处）。

### 变更

- **文档双语**：README / TESTS / CHANGELOG 采用「英文主文档 + `.zh-CN.md` 中文镜像」；README 加语言切换链接。
- **DEVAGENT.md** 更新至 0.1.18 状态并英文化；删除 DEVJOURNAL.md 与 DevelopingNotes.md。
- **pyproject.toml**：补 `keywords`、英文 `description`。

## [0.1.18] - 2026-08-16

### 变更

- 最后一个开发测试版：清理 wine 测试残留、确认 `.gitignore`、跑通全量测试 + 构建，为正式发布（0.2.0）做准备

## [0.1.17] - 2026-08-16

### 新增

- **tarball 上游更新探测**：`parse_upstream` 从 GitHub source URL 反推 owner/repo + 版本（release/archive 两种形态）；`sources/github.py` 加 `parse_tags`/`latest_tag`/`latest_release`（`git ls-remote --tags` 不限流 + vercmp 语义比较）；`InstallTarget` 加 `source_url` 字段（下载前保留原始 URL）
- **GitHub release tarball 自动更新**：tarball 来源 built 包若 source 可解析出 GitHub owner/repo，安装后生成 `.BROPUPDATE`（bash `sort -V` 查最新 tag，有新版才重建）

### 变更

- **git pull 增量优化**：`clone_source` → `fetch_source`（已有仓库走 `git pull --ff-only` 增量，force-push/损坏退回 clone），消除更新时全量重 clone
- **AUR 安装体验对齐 paru**：① 安装前询问「是否查看 PKGBUILD 原文」（$PAGER 展示）；② `makepkg -si` 拆三段——`makepkg -s`（装依赖，sudo）→ `makepkg -f`（构建，fakeroot 无 root）→ `pacman -U`（安装，sudo），构建阶段彻底无 root 弹窗；update 批量场景改为「逐个构建 + 统一 `pacman -U` 安装」
- **Flatpak 更新**：`update` 补 Flatpak 更新（`flatpak update`）；顺带修「无 AUR 包时提前 return 导致 flatpak/.BROPUPDATE 被跳过」的 bug，`update` 各段独立互不中断
- **缓存清理 + flag 映射**：新增 `clean` 命令（`-Scc` 映射，默认清 pacman 缓存 + downloads/，`--all` 连有状态缓存一起删）；`-U` 映射到 adinstall（装本地文件，pacman 包透传 `pacman -U`，其余走转换）；adinstall 默认来源改为 `local`；新增 `--noconfirm` flag（install/update/remove/adinstall/clean）
- **flag 映射扩展**：`-Q` → status、`-Sc` → clean（温和）、`-Scc` → clean --all（深度）
- **AppImage 支持**：新增 `appimage` Source/Platform，`build/appimage.py`（拷到 `appimage.dir` 默认 ~/.local/bin + chmod +x + 记状态库，含同名冲突检测）
- **adinstall 支持 git 仓库**：`adinstall https://github.com/xxx` 直接走 build-source（clone + 编译）

### 测试

- 217 个全绿（新增 parse_upstream / parse_tags / latest_tag / render_bropupdate_tarball / fetch_source 增量与兜底 / _find_pkgfile / _is_pacman_pkg / appimage 相关）

## [0.1.16] - 2026-08-16

### 新增

- **adinstall 全平台落地**：convert-deb / convert-npm / build-source（含 git 上游浅克隆）/ aur-extract（AUR 提取）/ wine（Windows 应用经 wine），`adinstall --from {target/local/aur}` 统一来源
- **下载闭环**：`fetch.download_to_cache` 统一下载（SSRF 公网校验 + 大小上限 + 代理），打通 `adsearch → adinstall` 网络直链
- **AUR 提取**：`adinstall --from aur <pkg>` 从 PKGBUILD 提取官方上游 source 自己构建，脱离被污染的 AUR 仓库；`sources.blocked_sources` 毒库黑名单
- **git 上游 built 包自动更新**：git 来源的 built 包安装后生成 `.BROPUPDATE`（`git ls-remote` 对比 commit 短哈希，有新版才重建）；converted/wine 不自动更新（手动 `adinstall` 新安装包覆盖）
- **GitHub release tarball 自动更新**：`parse_upstream` 从 source URL 反推 owner/repo + 版本，GitHub release 的 tarball 包安装后生成 `.BROPUPDATE`（`git ls-remote --tags` + `sort -V` 查最新 tag，有新版才重建）
- **git pull 增量优化**：`fetch_source` 对已有仓库走 `git pull --ff-only` 增量（force-push/损坏退回 clone），消除更新时全量重 clone
- **wine 平台**：`build/wine.py`（PE 依赖探测 / 打包器识别 / 兼容性预判 / 隔离 prefix / DPI 管理）；`wine.dpi_scale`/`wine.arch`/`wine.timeout` 配置；实机验证网易云成功、豆包失败（沉淀兼容性预判信号）

### 变更

- 配置重排：`config --dump` 按「常用 → 进阶 → 危险」分区 + 分组标题；`channel_priority` 归入 `sources`；`cli.flag_map` 内联展示；`PROVIDER_BASE_URLS` 迁入 `settings.py`
- 配置新增：`build.download_max_bytes`（默认 512MB）/ `build.git_depth` / `wine.*` / `sources.blocked_sources`
- **搜索引擎插件化**：引擎改为 `search_engines/` 目录下「单个文件 = 一个引擎」的插件架构（`discover()` 自动发现），可自由增删；`websearch.py` 只做聚合/去重/排序
- **百度千帆合法搜索 API**：新增 `search_engines/baidu_qianfan.py`（千帆智能搜索 API，`search.baidu_api_key_env` 配 api-key，留空默认不启用）；原百度 tn=json 非官方方案移到 `external/baidu_tnjson.py`（不进包、不打包）

### 修复

- `.gitignore` 的 `build/` 误伤 `src/bropp/build/` 源码目录（改为 `/build/` 锚定根目录）
- `util.run` 合并 wine 的特殊需求（`drop_stderr` 丢 stderr、GBK 容错解码），消除 `build/wine.py` 的重复实现
- 清债：DEVAGENT 内网代理 IP 脱敏、dist 旧产物删除

### 测试

- 158 → 213（新增 `test_fetch.py` / `test_aur_extract.py` / `test_wine.py`；`test_websearch.py` 补插件发现与千帆解析；`test_build.py` 补 git/tarball `.BROPUPDATE` + parse_upstream + fetch_source；`test_sources.py` 补 parse_tags/latest_tag）

## [0.1.15] - 2026-08-15

### 变更

- LLM 提示词从代码分离到 `skills/`（新增 `adsearch_recon.md` / `build_bropbuild.md` / `map_deps.md`），代码只加载模板 + 注入动态数据；`skills/` 现含 4 个指令模板
- TESTS.md 补充 adinstall 实机测试项（convert-deb/npm/build-source 真实安装、adsearch agent 侦察确定/模糊档），供 beta release 实机验证

## [0.1.14] - 2026-08-15

### 新增

- build-source **有界重试**：生成 `.BROPBUILD` → `makepkg -s` 装依赖 → `makepkg -Cf` 构建（捕获错误）→ 失败把错误喂 LLM 求修复重试，最多 `build.max_retries` 次；成功后 `makepkg -i` 安装
- adsearch prompt 改造：`asset_url` 改为**可空**——agent 只给「获取途径 + 安装方法建议」，仅直链易得（官方 API / release / 静态直链）时才给 `asset_url`，动态 CDN / SPA 不强猜；落盘展示补充「下载本地文件后 `adinstall /path/to/文件`」的下一步提示

## [0.1.13] - 2026-08-15

### 新增

- `adinstall` 支持 build-source：`adinstall /path/to/foo-1.2.3.tar.gz`（或本地源码目录）从源码编译。新增 `build/build_source.py`：解包 → 确定性检测构建系统（cmake/make/meson/python/go/rust/autotools）→ 列目录 → **单次 LLM 生成 `.BROPBUILD`** → 确认闸门 → `makepkg -p` → 记状态库（`source=built`）。有界重试（`build.max_retries`）后续补

## [0.1.12] - 2026-08-15

### 新增

- `adinstall` 支持 convert-npm：`adinstall /path/to/xxx.tgz` 把 npm 包转成 pacman 包。新增 `build/convert_npm.py`：解包读 package.json → 生成 `.BROPBUILD`（装到 `/usr/lib/node_modules`、`depends=('nodejs')`）→ 确认闸门 → `makepkg -p`。npm 依赖不映射到 Arch（生态不同构），安装时显式警告依赖缺口

## [0.1.11] - 2026-08-15

### 新增

- `adinstall` 命令落地（convert-deb）：`adinstall /path/to/xxx.deb` 把本地 deb 转成 pacman 包并安装。新增 `build/` 模块（platform 分派器 + `convert_deb` 流水线）：解包读 control → 依赖映射（内置表 + LLM + pacman 核对）→ 生成 `.BROPBUILD` → 确认闸门 → `makepkg -p` → 记状态库（`source=converted`）
- `util.run` 新增 `cwd` 参数（解包等需指定工作目录的命令用）

## [0.1.10] - 2026-08-15

### 新增

- `report` 命令：查看某包的历史审查结论（当前结论 + 审查历史时间线）。`PackageRecord` 新增 `review_history` 字段（向后兼容，旧记录回退空列表），`install` / `update` 审查后追加记录
- **MVP 达成**：`search` / `install` / `update` / `remove` / `inventory` / `status` / `config` / `report` 全命令可用，仅靠 bropp 即可完成「装 / 卸 / 更新 / 搜 / 查」全流程（见 DEVJOURNAL「最小可用」）

## [0.1.9] - 2026-08-15

### 新增

- **AUR 依赖递归解析**：`checks/pkgbuild.py` 新增 `parse_depends()`（解析 `depends`/`makedepends`/`checkdepends`，剥离版本约束）；`deps.py` 新增 `build_order()` 拓扑排序。`update` 在构建前按依赖序排序——被依赖的 AUR 包先于依赖它的包构建，避免 `makepkg -si` 因依赖未装而失败（集合外的官方/已装依赖仍由 makepkg 自行处理）
- **版本比较语义化**：新增 `version.py`（`vercmp`，Arch 风格 epoch/pkgver/pkgrel 比较）；`find_outdated` 改用语义比较替代字符串 `!=`，`1.0-10` vs `1.0-9`、epoch、pkgrel 差异都能正确识别「确有更新」

### 文档

- README 补「构建 / 更新 / 移除脚本（`.BROP*`）」小节，集中说明 `.BROPBUILD`/`.BROREMOVE`/`.BROPUPDATE` 的作用、生成方、执行方与时机

## [0.1.8] - 2026-08-15

### 新增

- `sources/aur.py` 新增 `fetch_repo()`：拉取 AUR 包仓库时优先 `git pull --ff-only` 增量更新，复用本地缓存；pull 失败（如上游 force-push 导致非 fast-forward、仓库损坏）自动退化为全量 `git clone` 兜底。`install` / `update` 的 AUR 流程统一改走它，消除重复的「删目录 + 全量 clone」
- `paths.py` 集中定义 `.BROPBUILD` / `.BROREMOVE` / `.BROPUPDATE` 脚本名常量；`remove` 改用常量，脚本名有了单一事实来源
- `update` 预留 converted/built/wine 包的更新入口 `_update_managed()`：执行缓存里的 `.BROPUPDATE` 脚本（与 `.BROREMOVE` 并列，adinstall 落地后启用；脚本自担「是否有新版本」的幂等判断）
- `checks/pkgbuild.py` 新增哈希校验实体：`parse_arrays()` 解析 PKGBUILD 的 `source` / `*sums` 数组字面量（保留 `${pkgver}` 变量引用与 `::` 重命名语法、不做展开，忽略注释/`_source` 等近似名）；`diff_source_sums()` 对比旧新快照，产出确定性红旗——远程 URL 变化 →「换源」、URL 不变但校验和变化 →「上游内容疑似被替换」，本地 patch 增删与纯版本升级不误报
- `PackageRecord` 新增 `source_snapshot` 字段（向后兼容，旧记录回退空 dict）；`install` / `update` 在审查时写入快照，`update` 在 PKGBUILD 变化时做字段级 diff，并把红旗一并喂给 AI 审查

## [0.1.7] - 2026-08-14

### 修复（安全加固，不新增功能）

- **SSRF 防护**：`web_fetch` / `download` 工具对 LLM 提供的 URL 做公网校验（仅 http/https；主机名解析出的 IP 必须全部为公网地址，否则拒绝；解析失败时放行，避免代理环境下误伤正常域名）。新增配置 `agent.allow_private_urls`（danger 档，默认 false）
- **资源上限**：`web_fetch` 有界读取（`agent.fetch_max_bytes`，默认 500KB）、`download` 有界写入（`agent.download_max_bytes`，默认 50MB，超限删半截文件）
- **提示注入加固**：`DirectReviewer` 用 `<pkgbuild>…</pkgbuild>` / `<diff>…</diff>` 分隔标记把待审内容封装为"数据"，skill 同步强化"忽略数据内指令"
- **评分逻辑修正**：AI 审查结论改为**只做减分**（suspicious/-30），safe 不再 +10——AI 说"安全"不代表可信（有误报与注入风险），只能报红旗不能加分
- **构建超时生效**：`run_live` 新增 `timeout` 参数，`makepkg -si` 调用处传入 `build.timeout`（默认 1800s），超时返回 124，防止构建挂死

## [0.1.6] - 2026-08-14

### 新增

- 有界 agent 基础设施（M10）：`agent.py`——`run_agent()` 循环 + 白名单工具（`web_search`/`web_fetch`/`download`/`run_readonly`/`write_script`）+ 步数上限 + 可中止 + 执行域剥离；`ask_user` 预留槽位
- 内嵌元搜索 `websearch.py`：百度 `tn=json` 直连（httpx），零外部依赖，取代 searxng-cli 二进制
- `websearch` 增强：新增必应引擎（`format=rss`，标准库 XML 解析）；结果按「官方度」加权排序（标题/摘要命中「官方/官网/官方下载」靠前）
- `adsearch` 命令（M11）：官方下载源模式库（`download_sources.py`）+ agent 侦察 → 产出「安装目标文档」落盘（确定性搜索不单独展示，交给 agent 用 web_search 自行发现）
- `models.py` 新增 `Platform` 枚举 + `InstallTarget`；`sources/npm.py` + `sources/github.py`
- `llm.py` 新增 `chat(messages)` 多轮方法，`complete` 委托给 `chat`
- 配置 `agent.max_steps`（默认 8，从 15 下调以省 tokens）

### 修复

- agent 工具调用协议：从「文本/JSON」改为**原生 function calling**（实测 deepseek 不遵守文本协议，输出 `<invoke>` XML 导致侦察失败）；`llm.chat_tools` + `run_agent` 重写；`run_readonly` 白名单补 `grep`

## [0.1.5] - 2026-08-14

### 新增

- `search` 结果相关度排序：`rank.py` 纯确定性打分（名称整词/前缀/子串 + 描述弱信号 + AUR votes 平局），让最相关的包靠前
- 配置项 `ui.search_sort`（`relevance`/`alphabetical`），默认 `relevance`
- AUR 综合评分（M9）：`score.py` 整合确定性检查 + 元数据信号（votes/热度/孤儿/新近领养）+ AI 审查 → 综合信任分 + 建议等级（推荐/谨慎/不建议）；install/update 展示评分并写入状态库
- `Suggestion` 枚举 + `PackageRecord.score/suggestion` 字段；`metadata.py` 新增「低人气老包近期修改」信号
- `search` 增强：AUR 候选展示元数据层评分 + 安全标签（孤儿/0票/低票/过时/新近领养）；`parse_aur_search` 补 `first_submitted`/`last_modified`；`metadata.py` findings 加 `tag` 短标签
- `search` 统一分段格式：`aur/<name> <version> [+票数 ~热度] [Recommended/Warning/Dangerous: 分数 scores] [标签...]`
- `install` 评分过低拦截：AUR 包综合分落入「不建议」时，确认前额外提示风险并建议切换途径 / 复核 PKGBUILD
- 评分阈值配置化：`score.recommend_min`（默认 75）/ `score.caution_min`（默认 45），advanced 档

### 变更（设计定案，尚未落代码）

- AUR 定位调整：不舍弃 AUR，改为「谨慎处理」——确定性检查 + 元数据信号 + AI 审查 → 综合信任分 → 推荐/谨慎/不建议建议
- 安全模型升级：从「不引入 agent 循环」改为「有界 agent + 白名单工具」（执行域永远剥离）
- `Source` 枚举扩展：新增 `wine`
- Agent 实现方案定案：内嵌式自开发（否决 pi）；工具协议用「文本/JSON」；白名单工具 + `ask_user` 预留槽位；`LLM` 扩展多轮 `chat()`
- 重排后续里程碑：M9 AUR 综合评分 → M10 agent 基础设施 → M11 adsearch → M12 adinstall → M13 AUR 提取 → M14 wine → M15 打包发布

## [0.1.4] - 2026-08-13

### 新增

- `status` 命令：读状态库展示（按 source 分组）+ 与系统交叉核对（标出"系统已卸载"漂移）；`status <pkg>` 单包详情
- `remove` 命令：卸载 + 清理状态库；预留 `.BROREMOVE` 移除脚本（供 adinstall 生成）
- `update` 命令：官方 `pacman -Syu` + AUR 审查更新（批量查版本 → `source_hash` 对比 → 只审有变化的包）
- `aur.info_batch()` AUR 批量精确查询、`official.is_installed()`、`flatpak.installed_apps()`

### 变更

- `state.load()` 容忍损坏 JSON（回退为空状态库）

## [0.1.3] - 2026-08-13

### 新增

- `install` 命令：渠道决策（`decide.py`）+ AUR 安全路径（clone → 确定性检查 → AI 审查 → 报告 → 确认 → makepkg）
- `checks/` 确定性检查：git（提交的二进制 ELF / 单 commit）、metadata（孤儿/票数/过期）、pkgbuild（curl|sh、base64/eval、rm -rf、systemd 等危险模式）
- `execute.py`：确认闸门（读 `confirm` 配置）+ `run_live`（透传输出）
- `paths.py`：XDG data/cache/config 路径
- M5 配置化：`settings.py` 集中 schema（20 项，含 default/type/help/tier 三档）+ `bropp config` 命令（查看 / `--dump` 示例 / `--path`）
- `aur.info()`：AUR RPC 精确查询

### 变更

- 魔法数字全部改为从配置读取（`network.timeout`、`review.timeout/temperature/max_tokens`、`ui.search_max_rows`、`cli.flag_map`、`channel_priority` 等）
- `config.load()` 用 schema 默认值 + 深合并
- 输出标记统一为 pacman 风格：`::`（阶段，粗体蓝）/ `->`（操作细节）/ `warning:`（黄）/ `error:`（红）；列表类输出（`-Ss`/`-Qi`）不用 `->`

### 修复

- `commands/install.py` 中命令入口 `run` 遮蔽 `util.run` 导致 `env` 参数报错的 bug

## [0.1.2] - 2026-08-13

### 新增

- 网络代理支持：`[network] proxy`（`config.toml`）统一控制，httpx 请求与子进程（`flatpak`/`git`）均走代理（`net.py`）
- `config.load()` 改为深合并，避免嵌套配置（`sources`/`review`/`network`）丢失默认值

### 变更

- 弃用 rich 表格，`search` / `inventory` 改为仿 pacman 的无框列表
- 搜索结果区分"无结果"与"搜索失败"（AUR RPC 失败不再误显示为空）
- 所有动态文本做 markup 转义，防包名/描述里的 `[` `]` 被误解析

## [0.1.1] - 2026-08-13

### 新增

- `search` 命令：多源搜索（官方仓库 / AUR / Flatpak），`-Ss` 等价
- 三个渠道各实现 `search()` + 纯解析函数（`pacman -Ss` / AUR RPC / `flatpak search`）

## [0.1.0] - 2026-08-13

### 新增

- 项目骨架：`pyproject.toml` + typer/rich，8 个命令（`search/install/adinstall/update/remove/inventory/status/report`）+ pacman 风格 flag 翻译（`-S`/`-Ss`/`-Syu`/`-Rs`/`-Qm`/`-Qi`）
- 数据模型：`Source` 枚举（`official/flatpak/aur/converted/built`）+ 级别标签（`[pool]`/`[AUR]`/`[converted]`/`[built]`）
- 状态库：`state.py`（JSON、版本化、原子写入）
- `inventory` 命令：盘点 `pacman -Qm` 外来包 + 播种状态库
- AI 审查层：`llm.py`（OpenAI 兼容接口）+ `review/direct.py` + skills（markdown 模板，`src/bropp/skills/`）
- 配置：`config.py`（`language`/`sources`/`channel_priority`/`review`/`confirm`）
