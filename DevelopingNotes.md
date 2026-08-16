# bropp 开发笔记

> 记录开发过程中的想法、目标与待探讨事项。随时补充。

## 核心定位

取代 paru / yay 等常规 AUR 助手，打造一个**易用、简单、可扩展、多源、可审查**的 Arch Linux 辅助包管理工具。详见 [README.md](./README.md)。

## 已确定的决策

- 渠道优先级：官方仓库 > Flatpak > AUR（谨慎处理：综合评分 + 建议）> converted/built（最后手段）
- AUR 处理原则：不舍弃 AUR，而是谨慎处理——用「确定性检查 + 元数据信号（votes/热度/孤儿/新近领养）+ AI 审查」打综合信任分，给「推荐/谨慎/不建议」建议；最终目的是安全前提下的最大便利
- 交互形态：子命令为主，AI 作为命令内部的引擎（非自由聊天 REPL）
- 人工参与：每次出报告，用户确认后才执行
- 存量 AUR 包：先盘点，能迁就迁
- AI 后端：直接调用 LLM（httpx，OpenAI 兼容接口），可插拔 `Reviewer` 接口 + `LLM` 抽象层
- 状态库：本地 JSON，版本化，落盘 `~/.local/share/bropp/state.json`
- 语言/框架：Python + typer + rich
- 溯源模型：`PackageRecord.source`（official/flatpak/aur/converted/built/wine）+ 级别标签（`[pool]`/`[AUR]`/`[converted]`/`[built]`/`[wine]`）
- 溯源边界：官方仓库/Flatpak 的包只做"派生镜像"，bropp 不争权威；`aur`/`converted`/`built`/`wine` 才是 bropp 独有的溯源信息
- 版本策略：0.1.x 为开发测试，0.2.0 转正式版
- 管辖范围：bropp 只回答 pacman/flatpak 回答不了的问题（从哪来、审没审过、变没变）。只追踪两类——bropp 自己装的包 + 所有 AUR 外来包；官方/Flatpak 直装的包不纳入，不重复维护系统级元数据（安装时间/原因归 `pacman -Qi` 和 `/var/log/pacman.log`）
- 全局设定：`~/.config/bropp/config.toml`（language / sources 开关 / channel_priority / review.provider·model / confirm）
- LLM 直连：bropp 用 httpx 调 OpenAI 兼容接口，配置决定 provider/model/base_url/api_key_env；审查场景模型无工具，探索场景走「有界 agent + 白名单工具」（见下）
- 网络代理：`[network] proxy`（config.toml）统一控制，httpx 与子进程（git/flatpak）都走它；`net.py` 集中读取（proxy_url / subprocess_env / make_client）
- 无框渲染：弃用 rich 表格，仿 pacman 输出风格；标记约定：`::`（阶段标题，粗体蓝）/ `->`（操作细节，列表类 -Ss/-Qi 不用）/ `warning:`（黄）/ `error:`（红）；`(n/x)` 进度计数留给 update
- 实测确认：本机为 Manjaro + pacman 7.1.0；`git clone` aur.archlinux.org 需代理（未配代理时 SSL 失败）

## LLM 直连要点（M2 定案）

- 采用 httpx 直连 OpenAI 兼容接口，砍掉 pi/Node 运行时；依赖 +httpx
- 关键决策（2026-08-14 修订）：审查/构建路径仍用「确定性流水线 + 单次 LLM + 有界重试」，模型无工具；探索路径（adsearch/adinstall 找源、判断类型）改为「**有界 agent + 白名单工具**」（步数上限 + 可中止 + 写权限仅限缓存 + 执行域剥离）。原「不引入 agent 循环」已作废
- 配置：`[review]` 下 provider / model / base_url / api_key_env；内置 provider 默认 base_url（deepseek/openai/groq/moonshot/ollama）
- skills 用 markdown 模板承载（`src/bropp/skills/*.md`），用 importlib.resources 加载；脚本由 bropp 自己执行
- 之前调研的 pi 方案（`pi -p --no-tools ...`）已弃用，`pi_reviewer.py` 已删除；`LLM` 抽象层将来可换回 agent 后端

## Agent 实现方案（M10 定案）

- **内嵌式自开发**，不引入 pi（TypeScript CLI + agent 运行时，无法内嵌 Python，且 Node 依赖违背"轻量内嵌"；M2 已否决）。「pi 兼容接口」是伪需求——pi 是 CLI 不是库；真正保留的可插拔性在 `LLM` 抽象层 + `Reviewer` 接口
- **工具协议用「文本/JSON」**，不用原生 function calling：system prompt 描述工具清单，LLM 每轮输出 `{"tool": "<name>", "arg": {...}}` 或 `{"answer": "..."}`，bropp 解析执行后把结果 append 回对话。不依赖各 provider 的 function calling 支持差异，且每步可审查、可中止
- **白名单工具**（硬编码注册，LLM 不能自由加工具）：
  - `web_search(query)` / `web_fetch(url)` / `download(url, dest)`（仅缓存）
  - 只读命令（`file`/`cat`/`tar -tf`/`git ls-remote`/`pacman -Si`）
  - `write_script(path, content)`（仅缓存目录生成 `.BROPBUILD`/`.BROREMOVE`）
  - `ask_user(question, options)`（**预留槽位，后置启用**）：agent 需要用户决策时主动调用，bropp 暂停展示问题等输入，作为工具结果喂回；占步数、可中止，不改变执行域剥离
- **能力分层**：M10/M11 先做 web 访问 + 读写文件；`ask_user` 交互排障后置，MVP 靠「有界重试 + 交还用户」兜底
- **LLM 扩展**：`llm.py` 从单次 `complete(system,user)->str` 增加多轮 `chat(messages)->str`，`complete` 委托给 `chat`

## 命令族

`search` / `install` / `adinstall` / `adsearch` / `update` / `remove` / `inventory` / `status` / `report`

+ pacman 风格 flag：`-S` `-Ss` `-Syu` `-Rs` `-Qm` `-Qi`（双轨等价）

## adinstall / adsearch 流程设计（术语定案）

- bropp 的构建脚本称为 **`.BROPBUILD`**（区别于 AUR 标准 `PKGBUILD`，避免混淆）。内容与 PKGBUILD 同构，构建时用 `makepkg -p .BROPBUILD` 执行
- 移除脚本 **`.BROREMOVE`**：卸载时清理 pacman 追踪不到的副作用（wine prefix 等）
- 更新脚本 **`.BROPUPDATE`**（2026-08-15 定案）：converted/built/wine 包不经 pacman/AUR 追踪，更新靠脚本自身幂等地判断/执行，`update` 命令在存在脚本时执行之（与 `.BROREMOVE` 并列；adinstall 落地后生成）
- 三个脚本名集中定义在 `paths.py` 常量（`BROPBUILD`/`BROREMOVE`/`BROPUPDATE`），各处统一引用，不硬编码字符串
- **构建类型（platform）** 抽象，作为 adsearch↔adinstall 的契约：
  - `convert-deb` / `convert-npm` → 包转化，`source=converted`
  - `build-source` → 下载编译，`source=built`
  - `wine` → Windows 应用经 wine，`source=wine`
  - `aur-extract` → 提取 AUR PKGBUILD 后自己构建，`source=built`
- **adsearch 产出「安装目标文档」**（JSON，落盘缓存，可人工编辑、可重跑）：
  `{name, platform, upstream, asset_url, version, deps_hint, update_strategy}`，adinstall 消费它并按 platform 分派
- **asset_url 支持本地路径**（2026-08-14 定案）：闭源 Windows 软件（企业微信/腾讯会议）直链难拿，故 adsearch 的 agent 侦察失败时，激活 `ask_user` 询问用户是否提供本地安装包（.exe/.deb/.AppImage 等），产出 InstallTarget（`asset_url`=本地路径、`name`=用户/agent 定义的包名）；adinstall 读到本地路径时直接读文件而非下载。「自定义包名」即 `InstallTarget.name` 字段，不单独设功能
- 动态路径由「LLM 生成不同的 .BROPBUILD」承载，不由 bropp 的动态控制流承载；控制流固定：
  1. 拉源码 / 解包 → 2. 检测构建系统 → 3. 读依赖清单 → 4. LLM 映射依赖(JSON) → 5. pacman 核对 → 6. LLM 生成 .BROPBUILD → 7. makepkg → 8. 失败有界重试(≤3) → 9. 审查 + 确认 + 安装
- 失败处理：有界重试（报错喂 LLM 求修复 → 改 → 重试）；3 次不收敛则优雅收手，交出错误日志 + 当前 .BROPBUILD，或建议替代渠道；全程写入状态库可溯源
- 降失败率：生成前先查 AUR/上游是否已有现成 PKGBUILD，能不生成就不生成（AUR 提取即此思路的系统化）
- 定位：常见场景的尽力而为，非万能魔法；故 adinstall 属高危命令，需人工确认

### M11 渗透测试结论（2026-08-14，deepseek-v4-flash）

| 场景 | 代表 | 结果 |
|------|------|------|
| 官方 API 明确 | VS Code（convert-deb） | ✅ 7 步，直链 + 版本 + 完整 deb 依赖 + 更新策略 |
| 开源 GitHub 项目 | lazygit（build-source） | ✅ 5 步，release tarball 直链 + 版本 + checksum 核对 |
| 闭源 Windows 客户端 | 企业微信（wine） | ❌ 8 步超时，官网 SPA + 动态 CDN 直链（dldir1.qq.com）难拿 |

- 结论：agent 侦察对「API/Release 明确」的软件成功率高；对「SPA 官网 + 动态直链」的闭源软件失败——这类走**模式库**或**本地包兜底**。
- 教训：agent 工具协议必须用**原生 function calling**（deepseek 不遵守文本/JSON 协议，输出 `<invoke>` XML）；`run_readonly` 白名单需含 `grep`。

### 实现路径细化（2026-08-15，MVP 后审视）

> 结论：adinstall / adsearch 是「便利 + 生存」的进阶能力，不在 MVP。实现按**确定性从高到低**推进，一次只打通一个 platform。

**模块边界（先分清，避免混谈）**：
- **adsearch**（已实现基础版）：回答「包从哪来」——模式库 / agent 侦察 / 问用户，产出 InstallTarget（`name/platform/asset_url/version/deps_hint/update_strategy`）。
- **adinstall**（未实现）：回答「包怎么装」——消费 InstallTarget，按 platform 构建，产出 `.BROP*` 三件套 → `makepkg` → 审查 + 确认 + 安装 → 记状态库。
- 下文的「排序」是 **adinstall 的 platform 实现顺序**，不是 adsearch 的。

**获取途径的优先级（2026-08-15 修订：本地包是主路径，非兜底）**：
- **本地包 > 模式库 > agent 侦察**。
- 对很多用户（单位信创 / 内网 / 专属软件，如中科院 ARP Client），用户**手里已有 deb / rpm / AppImage / exe**，犯难的不是「包从哪来」而是「包如何部署安装」。故本地包直接转安装是一等入口：`adinstall /path/to/xxx.deb` 直接转，不经 adsearch 侦察。
- agent 侦察只对「API/Release 明确」的软件可靠（VS Code 7 步、lazygit 5 步），对「SPA 官网 + 动态 CDN」失败（企业微信）。

**adsearch 产出分档：确定 vs 模糊（2026-08-15 修订）**：
- agent 不强求直链，产出**「获取途径 + 安装方法建议」**（`upstream` + `platform`）；只有确定时才给直链（`asset_url`）。
- **确定档**（`asset_url` 非空）：模式库命中、静态直链（release API / 下载页直链）→ 可直接 `adinstall` 下载 + 装。
- **模糊档**（`asset_url` 空）：动态 CDN / SPA / 需 JS 渲染 → 只给 `upstream` + `platform` 建议，引导用户自行下载得到本地文件后 `adinstall 本地文件`。
- 判定边界写在 `build_recon_prompt`：不确定就别硬猜 asset_url，给途径即可——「替用户拿直链」易失败，「引导用户拿到本地文件」易成功，两档用 `asset_url` 是否为空区分，`InstallTarget` 不加新字段。

**用户层交互约定（adsearch ↔ adinstall，2026-08-15 定案）**：

- **adsearch 返回**：一份「安装目标文档」落盘 `~/.cache/bropp/targets/<name>.json` + 打印（名称/类型/官网/直链/版本/依赖/更新策略）。这是**情报，不是动作**；末尾提示下一步——有直链 → `adinstall <name>`，无直链 →「去官网下载后 `adinstall /path/to/文件`」。
- **adinstall 输入**：两种，按参数自动判断（`Path(arg).is_file()` → 本地转换，否则当包名读 target）：
  - `adinstall <name>`：读 target；有直链下载+装，无直链提示手动下载。
  - `adinstall /path/to/本地文件`：按扩展名判 platform，包名从文件提取（deb 读 control）。
- **确认闸门做在 adinstall**（adsearch 是只读侦察，无需闸门）：卡在「生成 `.BROPBUILD` 之后、`makepkg` 之前」——展示「将装什么 + 来源 + 依赖映射 + 二进制风险警告」，再 `confirm("确认安装？")`，复用 `install._aur` 的「展示 → 确认 → 执行」模式。

**包管理形态定案：pacman 封装，而非 bropp 自定义包（2026-08-15）**：

- 结论：converted/built/wine 一律**封装成 pacman 包**（方案 A），与 AUR 包享受同一套 `pacman -Q/-Rns/-Qo`、依赖管理、版本管理；不做「bropp 自定义包」形态（方案 B）。
- **`.BROP*` 三件套是「补 pacman 管不到的部分」，不是「替代 pacman」**：`.BROPBUILD`=构建脚本；`.BROREMOVE`=清理 pacman 追踪不到的副作用（wine prefix、~/.config 残留）——**即使封装，wine 的 prefix 仍需要 `.BROREMOVE`**；`.BROPUPDATE`=查上游新版本 + 触发重建（pacman 不追踪 converted 包的上游）。
- 反对方案 B 的理由：① 放弃统一管理 = 重复造轮子 + 文件残留风险；② 跨发行版是伪需求/过早（bropp 核心是 Arch/AUR 生态）；③ 打断与 AUR 包的一致性。
- 边界：若未来真做「跨发行版多源包管理器」，属战略级 pivot，需单独立项，不在 adinstall 实现细节内。

**AUR 的 `.install` 与 bropp 的 `.BROREMOVE`（对比澄清，2026-08-15）**：

- AUR 包除 PKGBUILD 外还可带 `<pkgname>.install`（含 `post_install`/`pre_remove`/`post_remove` 等钩子），故「卸载清理」机制存在；但**不强制、靠作者自觉**，且清理用户目录（wine prefix）是敏感操作、作者不敢自动删——故现实是 wine 类包残留 prefix 没人管。
- 「清理用户目录数据」本质是信任边界问题：自动删则误删风险、不删则残留、唯一合理折中是「给脚本 + 用户确认」——这正是 `.BROREMOVE` 的设计。
- bropp 的 `.BROREMOVE` 相对 `.install` 的差异：① 显式独立 + 执行前 confirm 闸门（而非隐式嵌在 pacman 流程）；② LLM 生成（据「该包会创建什么」）而非作者手写；③ 仍是尽力而为，非根治。

**模糊需求场景（需求 → 选型，2026-08-15 定案：方向 A）**：

- 场景：用户给的不是确定软件名，而是需求描述（如「入门级修图的轻量软件」）。
- 关键洞察：这类需求**大概率 Arch 生态现成**（gimp/krita/pinta 都在官方仓库），必须**先查 Arch 生态**，否则会舍近求远、甚至诱导 wine 装 Windows 软件。
- 处理：adsearch 的 agent 侦察改为三段——① `web_search` 理解需求产出候选（2~4 个）；② 对每候选 `pacman -Ss`/AUR RPC 探测生态，现成的标记「`bropp install` 即可」；③ Arch 没有的候选才走外部途径侦察。产出从「单一 InstallTarget」变为「候选清单」（每个候选带来源建议）。
- 边界定案（方向 A）：模糊需求归 `adsearch`，`search` 保持纯确定性（不做 LLM 语义解析）。理由：改动小、不碰 search 定位、adsearch 的 query 定义本就是「需求或软件名」。

**排序**：`convert-deb` → `convert-npm` → `build-source` → `wine`（最不可控，最后或搁置）。

**第一步：本地 deb → pacman 格式（不依赖网络侦察的最短闭环）**
- 流程：`adinstall <本地.deb>` → `ar x` + `tar xf` 解包 → 从 `control` 提取包名/版本/描述/依赖 → 依赖映射 → LLM 生成 `.BROPBUILD` → `makepkg -p .BROPBUILD` → 审查 + 确认 + 安装 → 记状态库（`source=converted`）。
- deb→arch 是机械活，`ar` / `tar` 均为系统工具；包名/版本/依赖都从 control **确定性提取**，LLM 只用在「deb 依赖名 → Arch 包名」的映射，其余不依赖 AI。

**依赖映射是硬约束（核心难点）**：
- deb/npm 依赖名（libc6、libssl3…）与 Arch 包名（glibc、openssl…）不同构，LLM 映射必须经 `pacman -Si`/`pacman -Ss` **核对**，映射不到的依赖显式报告，而非静默跳过装错。

**git 链条现状**：
- `aur.fetch_repo`（clone + pull 增量）已实现，但它拉的是 **AUR 的 PKGBUILD 仓库**（install/update 用）。
- build-source 需要的「拉上游源码仓库」（git clone GitHub 等）**未实现**，属 adinstall；两条路——git clone（对 git 项目）或 download release tarball（对 release 项目）。

**上游二进制：不审查，只警告 + 闸门（2026-08-15 定案）**：
- 从定位边界、工作量、确定程度看，审查上游二进制（deb 内文件、wine 的 .exe）都不可行。
- 故 adsearch 给出二进制地址时**明确警告**「存在风险，使用需谨慎」；adinstall 运行时**告知**用户即可。审查不必要，**人工确认闸门不可省**。

**`.BROPUPDATE`：构建时一起生成，不异步（2026-08-15 定案）**：
- `.BROPUPDATE` 跟随 `.BROPBUILD` / `.BROREMOVE` 在**构建时同一次**生成，基于 InstallTarget 的 `update_strategy` 落地。
- 理由：update 是高频命令，不该每次烧 LLM 异步侦察（违背「可预测」原则）；源结构变化是少数情况，脚本写成幂等容错，失败时提示重新 `adsearch`。

**架构建议**：
- `build/` 模块采用与 `sources/` 相同的适配器模式：一个 platform 分派器 + 每 platform 一个 pipeline 模块（convert_deb / convert_npm / build_source / wine），统一输出 `.BROPBUILD` / `.BROREMOVE` / `.BROPUPDATE` 三件套。

## 路线图（M6 - M15）

> 除 `report` 外，其余命令均为必需。**adsearch + adinstall 是区别于 paru 的核心竞争点**（paru/yay 本就带 PKGBUILD 审查提示，"AUR+审查"不是壁垒）。排序原则：风险从低到高、依赖从少到多。
> 2026-08-14 重排：先做「AUR 综合评分」（复用已有 checks/metadata/review），再做「有界 agent 基础设施」→ adsearch（侦察）→ adinstall（构建）→ AUR 提取 → wine，最后打包发布。

- [x] **M6 — status**：读状态库，按 source 分组展示；`status <pkg>` 单包详情；与 `pacman -Q/-Qm`、`flatpak list` 交叉核对，标出漂移；补 `tests/test_state.py`。
- [x] **M7 — remove**：从状态库查渠道（回退 `decide`）→ `sudo pacman -Rns` / `flatpak uninstall` → 清理状态库；预留 `.BROREMOVE`。
- [x] **M8 — update**（核心）：官方委托 `sudo pacman -Syu`；AUR 遍历状态库 → 批量查版本 → 对比 → 有更新才 clone → 算 `source_hash` → 变了才 checks + AI 审查 → 报告 → 确认 → `makepkg -si` → 更新状态库。
- [x] **M9 — AUR 综合评分**：整合 `checks/`（确定性检查）+ `metadata`（votes/热度/孤儿/新近领养/过期）+ `review/`（AI 结论）→ 综合信任分 + 建议等级（推荐/谨慎/不建议）；install/update 展示评分与建议，评分入状态库。复用已有功能，风险低、依赖少。
- [x] **M10 — 有界 agent 基础设施**：`agent.py`（有界循环 + 白名单工具注册表 + 可中止）。工具：`web_search`/`web_fetch`/`download`（仅缓存）/只读命令/`write_script`（仅缓存）。写操作仅限 `~/.cache/bropp/`；makepkg/wine/pacman 永不为工具。
- [x] **M11 — adsearch**（侦察与决策）：确定性搜索层（npm/GitHub/deb/AUR 探测）+ agent 侦察（找上游/下载 URL、判断 platform、版本）→ 产出「安装目标文档」。
- [ ] **M12 — adinstall 核心**（构建与执行）：platform 分派（convert-deb/convert-npm/build-source）→ 固定控制流 → `.BROPBUILD`+`.BROREMOVE` → `makepkg`（有界重试）→ 审查 + 确认 + 安装 → 记状态库。
- [ ] **M13 — AUR 提取**：拉 AUR PKGBUILD（只读）→ 提取 source/build/依赖 → agent 翻译成 `.BROPBUILD` → 走 build-source 流水线。定位：AUR 评分不过关时的备选兜底，非「舍弃 AUR」。
- [ ] **M14 — wine 平台**：下载 .exe → wine 安装 → .desktop/图标 → 更新脚本 + 移除脚本（清 wine prefix）。最复杂，最后做。
- [ ] **M15 — 打包发布**：写 PKGBUILD → 发布 AUR → 0.2.0。

- **暂缓/可选**：`report`（读状态库审查历史，非必需）。

## 想法与目标（待补充）

> 后续新想法按「日期 · 内容 · 状态」记录在此。

### 2026-08-15 · 新指令的 flag 映射 · 待评估

- 问题：bropp 相对 pacman 的新指令（adsearch/adinstall/report）是否需要映射到短 flag？
- 初步判断：不建议强造 pacman 风格 flag（污染肌肉记忆、新指令低频、子命令已直观）；若将来需要，用 `-A` 系列（A=Advanced/Any source）作为 bropp 自己的命名空间，与 pacman 的 S/R/Q 区分（如 `-As`=adsearch、`-Ai`=adinstall）。
- 状态：待评估，不阻塞 adinstall 主线。

### 2026-08-13 · Agent Update（自更新机制）· 待评估

**原始构想**：bropp 面向个人使用 + 开源分发，用户水平与精力有限、不会频繁更新。故提供内置 agent，用户反馈问题/不顺手处/改进点，agent 便捷地完成「本地源码修改 → 构建 → 再分发」的自更新，让每个人的 bropp 都是"独一份、属于自己的"。

**评估与边界（2026-08-13）**：

- 认同内核：个性化、低门槛自服务、"拥有自己的工具"与"一切可掌控"一脉相承。
- **安全悖论**：bropp 本身是防"AI/恶意代码乱改东西"的安全工具；让内置 agent 改自己的源码，等于把最危险的"AI 自动执行修改"引入自身。故自修改**绝不能全自动**——必须走与审查相同的闸门：AI 只出 diff → 用户确认 → git 可回滚。
- **更新矛盾**：安全工具依赖更新获取安全补丁；大量无法合并的个人 fork 会导致腐化。需有"本地补丁层 + 可 rebase 回上游"的机制，让个性化与接收安全更新不打架。
- **扩展点优先**：个性化应优先走 config（M5）、skills、可插拔 sources/checks/review；源码自改是最后手段。

**建议落地形态（拆分）**：

1. `bropp feedback`：收集问题/建议 → 本地记录 + 可选 LLM 归类 →（开源后）提交 issue。安全，优先做。
2. AI 辅助定制：受控 patch 流程（agent 出 diff → 审查 → 应用 → git 提交，可回滚/变基），而非"agent 直接改文件重编译"。

**状态**：思想已记录，未排期。

### 2026-08-16 · 搜索引擎：百度 tn=json → 千帆合法 API · 待办

- **问题**：当前 `websearch.py` 的百度引擎用 `https://www.baidu.com/s?tn=json` 直接抓取搜索结果，属非官方接口、不打算开源。
- **目标**：换成百度千帆**合法智能搜索 API**（需 api-key），开源合规。
- **已调研的接口要点**（千帆文档）：
  - 接口：`POST https://qianfan.baidubce.com/v2/ai_search/web_search`
  - 鉴权：`Authorization: Bearer <API Key>`
  - 请求体：`{"messages": [{"role": "user", "content": query}], "search_source": "baidu_search_v2", "resource_type_filter": [{"type": "web", "top_k": 10}]}`
  - 返回：`references: [{title, url, snippet, content, ...}]`
  - 免费额度：每月 1500 次。
- **实现约定（已定）**：
  - api-key 参照 `review.api_key_env` 套路，新增配置 `search.baidu_api_key_env`；**留空默认不启用百度搜索**（仅剩 bing）。
  - 删除代码里的百度 `tn=json` 方案（`parse_baidu` / `_search_baidu`）。
  - 留存：改之前先 `git tag` 打一个 tag 保存「百度 tn=json」版本（如 `baidu-tnjson`）。
- **状态**：待办（beta 发布后处理）。

---
