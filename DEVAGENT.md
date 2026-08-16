# DEVAGENT.md — Agent 接续开发指南

> 写给接手开发的 AI Agent（或未来的自己）。读完这份 + 按需读源码，即可无损接续开发。
> 相关文档：README.md（产品说明）/ DevelopingNotes.md（想法与决策）/ DEVJOURNAL.md（开发日志）/ TESTS.md（待测试清单）/ CHANGELOG.md（版本历史）。

## 一、项目是什么

**bropp（Better Replacement Of Paru）**——取代 paru / yay 的 Arch Linux 辅助包管理工具。

核心价值（区别于 paru 的壁垒）：
1. **多源统一**：官方仓库 / Flatpak / AUR 一套命令管理。
2. **AI 审查**：确定性检查 + LLM 审查 PKGBUILD，人话报告 + 人工确认。
3. **任意来源安装**：`adinstall` 转换/编译 deb / npm / 源码 / wine（非 Arch 生态软件）。
4. **一切可掌控**：所有参数集中在 config.toml，三档（normal/advanced/danger）。

## 二、当前状态

- 版本 **0.1.15**（`0.1.x` 开发测试，`0.2.0` 正式）
- **已完成 M0-M12 + report**：骨架、inventory、审查层（LLM 直连）、search、install、配置化、status、remove、update、AUR 综合评分、有界 agent 基础设施、adsearch、report（审查历史）、adinstall（本地 deb / npm / 源码编译 + 有界重试）；另有安全加固（SSRF/提示注入/构建超时/评分只减分）、update 增量拉取、依赖递归解析、版本语义比较
- **MVP 已达成**（见 DEVJOURNAL「最小可用」）：仅靠 bropp 即可完成「装/卸/更新/搜/查」全流程
- **待做**：M13 AUR 提取、M14 wine 平台、M15 打包发布
- 测试 **158 个全绿**

## 三、开发命令

```bash
uv run pytest          # 跑测试（158 个）
uv run bropp <cmd>     # 运行 CLI，如 uv run bropp -Ss foo
uv add <dep>           # 加运行时依赖
uv add --dev <dep>     # 加开发依赖
uv sync                # 同步（改版本号后执行，刷新 uv.lock）
uv build               # 打包（验证 wheel 含 skills/*.md）
```

## 四、架构

```
src/bropp/
├── cli.py        # 入口：9 命令 + pacman flag 翻译 + --version
├── config.py     # 配置读取（schema 默认值 + 深合并）
├── settings.py   # 集中配置 schema（default/type/help/tier 三档 + 分组标题）
├── state.py      # 状态库：JSON、版本化、原子写入、容忍损坏
├── models.py     # Source 枚举（official/flatpak/aur/converted/built/wine）+ PackageRecord
├── llm.py        # LLM 抽象层（OpenAI 兼容），唯一抽象缝 complete(system,user)->str
├── agent.py      # 有界 agent：白名单工具 + 步数上限 + 可中止（M10）
├── net.py        # 代理 + make_client（读 config 的 proxy/timeout）
├── fetch.py      # 统一下载 download_to_cache（SSRF 校验 + 大小上限 + 代理，agent 与 adinstall 共用）
├── paths.py      # XDG data/cache/config 路径 + .BROPBUILD/.BROREMOVE/.BROPUPDATE 脚本名常量
├── util.py       # run()：封装 subprocess，永不抛异常，支持 stdin/env/drop_stderr/GBK 容错
├── decide.py     # 渠道决策（官方→AUR；flatpak 仅显式）
├── rank.py       # 搜索结果相关度排序（纯确定性打分）
├── score.py      # AUR 综合评分：三层信号 → 综合信任分 + 建议等级
├── version.py    # Arch 风格版本比较（vercmp：epoch/pkgver/pkgrel）
├── deps.py       # AUR 包间依赖拓扑排序（build_order）
├── websearch.py  # 内嵌元搜索（百度 tn=json / 必应 RSS），按官方度加权
├── render.py     # 无框渲染：:: / -> / warning / error 标记 + 各报告
├── execute.py    # confirm() 确认闸门 + run_live() 透传输出
├── commands/     # search/install/inventory/config/status/remove/update/report/adinstall/adsearch 已实现
├── sources/      # official(搜索/是否安装/版本) + aur(搜索/info/info_batch/外来包/fetch_repo) + flatpak(搜索/已装应用)
├── checks/       # git_checks + metadata + pkgbuild（确定性检查 + source/sums/依赖解析 + 毒库黑名单，run_all 汇总）
├── build/        # adinstall 流水线：platform 分派器 + convert_deb/convert_npm/build_source/aur_extract/wine
├── skills/       # markdown 指令模板（review_pkgbuild/adsearch_recon/build_bropbuild/map_deps/aur_extract，importlib.resources 加载）
└── review/       # base(Reviewer 接口) + direct(DirectReviewer)
```

数据流：`cli.py → commands/* → sources/decide/checks/review/execute → state + render`。

**关键接口（接续开发时复用）：**
- 渠道：`decide.decide(name, explicit)`；`aur.info/info_batch/search`；`aur.fetch_repo(name, git_base, dest, env=...)`（git 增量拉取，返回 `(ok, err)`）；`official.is_available/is_installed/search`；`flatpak.installed_apps/search`
- 审查：`DirectReviewer.from_config().review(name=..., content=...)` → `ReviewResult(verdict, confidence, summary, raw)`
- 检查：`checks.run_all(repo, info, pkgbuild_text) -> list[{"severity","message"}]`；`checks.pkgbuild.parse_arrays/parse_depends/diff_source_sums`
- 版本与依赖：`version.vercmp(a, b)`（Arch 语义比较）；`deps.build_order({name: [依赖]})`（拓扑排序，被依赖的先）
- 状态：`StateStore().get/upsert/remove/list_all`
- 执行：`execute.confirm(prompt)` + `execute.run_live(cmd, cwd=...)`（透传）；`util.run(cmd, env=...)`（捕获）

## 五、必须遵守的约定

1. **安全模型（最高优先级）**：AI 只出建议、绝不执行。审查（只读）场景模型无工具；探索场景（adsearch/adinstall）用「有界 agent + 白名单工具」（搜索/抓取/下载/只读命令/生成脚本），有步数上限、可中止、写权限仅限缓存目录；**执行域（makepkg/wine/pacman）永远不是 agent 工具**。复杂构建路径仍用「确定性流水线 + 单次 LLM + 有界重试」。
2. **输出标记**：`::`（阶段标题，粗体蓝）/ `->`（操作细节）/ `warning:`（黄）/ `error:`（红）；**列表类输出（-Ss/-Qi）不用 `->`**；动态文本一律 `_s()` 转义防 markup 注入。
3. **状态库是唯一记忆**：JSON 版本化、原子写入；`source_hash`（PKGBUILD 的 sha256）供 update 对比"变没变"。
4. **Source 枚举 + 级别标签**：`official/flatpak/aur/converted/built/wine` → 标签 `[pool]/[pool]/[AUR]/[converted]/[built]/[wine]`；converted/built/wine 归 `adinstall`。
5. **脚本名约定**：缓存目录 `~/.cache/bropp/<name>/` 下的构建/移除/更新脚本统一用 `paths.py` 的常量 `.BROPBUILD` / `.BROREMOVE` / `.BROPUPDATE`，不硬编码字符串。`.BROPUPDATE` 是 converted/built/wine 包的更新脚本（脚本自担幂等判断，bropp 存在即执行）。
6. **配置**：所有可调参数进 `settings.py`（含 tier）；代码里不写死魔法数字；`config.load()` 深合并。
7. **命名坑**：命令模块入口函数叫 `run()`，会遮蔽 `util.run`。当前 install/update 已改用 `aur.fetch_repo` 不再需要 `util.run`；若未来命令模块要用 `util.run`，import 时用别名 `from ..util import run as capture`。
8. **渠道优先级**：官方 > Flatpak > AUR（谨慎处理：综合评分 + 建议）> converted/built（最后手段，走 `adinstall`）。AUR 不舍弃，而是用「确定性检查 + 元数据信号 + AI 审查」打综合信任分，给「推荐/谨慎/不建议」建议。

## 五之二、深呼吸（定期审查，K.I.S.S.）

> 每次「深呼吸」按此 checklist 审查，结果记入 DEVJOURNAL。诚实且优雅——避免代码与文档在迭代中腐化。

1. **简化/优化**：扫一遍代码，找可简化的逻辑、可合并的重复、可删除的死代码（未用 import、未接线模块）。
2. **bug 修复**：找边界问题、版本兼容（如 requires-python 与所用特性的匹配）、错误处理缺口。
3. **开发标准符合度**：所有可调变量是否进 `settings.py`（而非硬编码魔法数字）；输出标记是否统一（`::`/`->`/`warning:`/`error:`）；动态文本是否 `_s()` 转义；脚本名是否走 `paths.py` 常量；命名坑是否回避。
4. **测试覆盖**：新代码是否有纯函数测试；跑全量 `pytest` 确认全绿。
5. **文档偏差**：README/DEVAGENT/DEVJOURNAL/DevelopingNotes 与代码是否一致（结构图、命令表、版本号、测试数、「已实现/建设中」表述、依赖清单）。

## 六、已知坑（实测踩过）

- `commands/install.py` 里 `def run()` 遮蔽了 `util.run`（报 `unexpected keyword argument 'env'`），已用 `capture` 别名解决。
- AUR RPC 与 `git clone` aur.archlinux.org 在国内需代理，否则 SSL EOF 失败；配 `[network] proxy`。
- 本机是 **Manjaro + pacman 7.1.0**（非纯 Arch），pacman 行为一致但仓库结构不同。
- AUR 改名/废弃包的 git 仓库可能 clone 成功但**为空**（无 PKGBUILD），update 里需容错跳过。
- `pacman -Ss` 输出含 `[已安装: ...]` 中文标注与 `(group)` 后缀，解析已兼容。

## 六之二、环境与可用工具（给接续开发的 Agent）

### 网络代理

- 国内访问 Google、AUR、GitHub 等站点常需代理；可用代理地址由开发者自行维护（不写入仓库，避免泄露内网 IP）。
- 终端全局用法：
  ```bash
  export https_proxy=<你的代理地址> http_proxy=<你的代理地址>
  ```
- bropp 内：写进 `~/.config/bropp/config.toml` 的 `[network] proxy`，httpx 与子进程（git/flatpak）都会走它。

### 本地搜索工具 searxng-go（已内嵌，仅作机制参考）

- `web_search` 工具已**内嵌实现**（`src/bropp/websearch.py`），用 httpx 直连百度 `tn=json` 接口拿 JSON，零外部依赖，无需 searxng-cli 二进制。
- searxng-go（`/home/sunzy/项目/searxng-go/`）保留作为**机制参考**：其核心是「引擎适配器 = 构造请求 + 解析响应」，百度 `tn=json` 返回 JSON 免去 HTML 解析。
- 若需扩展更多引擎（必应/搜狗/360），参考 `searxng-go/pkg/engines/*.go`，在 `websearch.py` 的 `_ENGINES` 注册表加引擎即可。

## 七、下一步任务（2026-08-14 定案）

> 两个关键定案：① AUR 不放弃但谨慎处理——用「确定性检查 + 元数据信号 + AI 审查」打综合信任分，给「推荐/谨慎/不建议」建议；converted/built 仍是最后手段。② 安全模型从「不引入 agent 循环」升级为「有界 agent + 白名单工具」（执行域永远剥离）。

### M9 — AUR 综合评分（谨慎处理的核心）✅ 已完成
- 整合已有 `checks/`（确定性检查）+ `checks/metadata.py`（votes/热度/孤儿/新近领养/过期）+ `review/`（AI 结论）→ 单一综合信任分 + 建议等级（推荐/谨慎/不建议）。
- install / update 在安装前展示评分与建议；评分写入状态库（`score`/`suggestion` 字段）。
- 实现：`score.py`（compute_score）+ `metadata.py` 低人气老包近期修改信号 + `render.py` 评分渲染；`tests/test_score.py`。

### M10 — 有界 agent 基础设施 ✅ 已完成
- 实现方式：**内嵌式自开发**，不引入 pi（TypeScript CLI 无法内嵌 Python，M2 已否决）。
- `llm.py` 扩展：新增 `chat(messages)` + `chat_tools(messages, tools)`（**原生 function calling**）。
- 新增 `agent.py`：`run_agent(llm, system, tools, max_steps, should_abort, on_step) -> AgentResult`。
- 工具协议：**原生 function calling**（OpenAI tools 参数，模型返回结构化 tool_calls）；bropp 执行白名单工具，结果 append 回对话，步数 +1，超限/中止则停。⚠️ 实测 deepseek 不遵守「文本/JSON 协议」，勿回退。
- 白名单工具（硬编码注册）：`web_search`（内嵌 websearch.py）/ `web_fetch` / `download`（仅缓存）/ `run_readonly`（命令+子命令双白名单，含 grep）/ `write_script`（仅缓存）。
- `ask_user(question, options)`：预留槽位（后置启用）。
- 硬约束：写操作仅限 `~/.cache/bropp/`；makepkg/wine/pacman 永不为工具。

### M11 — adsearch（侦察与决策）✅ 已完成
- agent 侦察：找官网、定位下载/源码 URL、判断 platform、版本号。
- 产出**安装目标文档**（JSON 落盘缓存，可人工编辑、可重跑）：`{name, platform, upstream, asset_url, version, deps_hint, update_strategy}`。
- 实现：`download_sources.py` 官方下载源模式库（网易云已验证）；`commands/adsearch.py`（模式库命中 → 直链 / 否则 agent 侦察）；`models.py` 加 `Platform` 枚举 + `InstallTarget`；`sources/npm.py` + `sources/github.py`（暂未用，留 M12）。
- **渗透测试结论**（deepseek-v4-flash）：VS Code（convert-deb）7 步成功含依赖解析、lazygit（build-source）5 步成功含 checksum 核对；企业微信（wine，闭源 Windows）8 步失败——SPA 官网 + 动态 CDN 直链难拿。
- `agent.max_steps` 默认降为 **8**（config 可控）。

### M12 — adinstall 核心（platform 抽象 + convert/build）
- `build/` 模块：platform 分派（convert-deb / convert-npm / build-source）。
- 固定控制流：拉取 → 检测构建系统 → 读依赖 → LLM 映射依赖（`pacman -Si` 核对）→ LLM 生成 `.BROPBUILD` + `.BROREMOVE` → `makepkg -p .BROPBUILD` → 有界重试（`build.max_retries`）→ 审查 + 确认 + 安装 → 记状态库。
- 先做 convert-deb / convert-npm（确定性高），再做 build-source。
- **本地包兜底（2026-08-14 定案）**：`InstallTarget.asset_url` 支持本地路径（如 `/path/xxx.exe`）——adinstall 读到本地路径时直接读文件而非下载。配合 adsearch 侦察失败时激活 `ask_user` 询问用户提供本地安装包。「自定义包名」= `InstallTarget.name` 字段。
- `sources/npm.py` 需加 `info(name)`/`dependencies(name)`（convert-npm 依赖解析）；`sources/github.py` 需加 `latest_release(owner/repo)`（build-source 拿 release 直链）。

### M13 — AUR 提取（PKGBUILD → .BROPBUILD）
- 拉 AUR PKGBUILD（只读）→ 提取 `source=` 上游 URL + `build()` 逻辑 + 依赖 → agent 翻译成 `.BROPBUILD` → 走 build-source 流水线。
- 定位：**AUR 评分不过关时的备选路径**——当综合分低（如孤儿包刚被领养、PKGBUILD 有可疑信号）但用户仍需该软件时，从上游源码自己构建替代直接吃 AUR 的 PKGBUILD。不是舍弃 AUR，而是给低分包一个更可控的兜底。

### M14 — wine 平台安装
- wine 流水线：下载 .exe → wine 安装 → 生成 .desktop/图标 → 更新脚本（重查 URL）+ 移除脚本（清 wine prefix）。
- 最复杂、最不可控，最后做。

### M15 — 打包发布
- 写 PKGBUILD → 发布 AUR → 收尾文档 → 升 0.2.0。
