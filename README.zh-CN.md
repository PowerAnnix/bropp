# bropp — Better Replacement Of Paru

> 一个多源统一、带护栏审查的 Arch Linux 辅助包管理工具。
> 一套命令管理官方仓库 / Flatpak / AUR / 自建包——对新手降门槛，也为 AUR 挂掉的那天留退路。
> 核心目标：取代 paru / yay 等常规 AUR 助手。

> **语言：** [English](README.md) | 简体中文

---

## 安装

环境要求：Arch Linux（或衍生版）、Python ≥ 3.12、[uv](https://docs.astral.sh/uv/)，以及 [依赖](#依赖运行环境) 中列出的系统工具。

```bash
sudo pacman -S uv          # 如果没有 uv 先装它
uv tool install git+https://github.com/PowerAnnix/bropp
bropp --version
```

> 想从 release 包安装？从 [Releases](https://github.com/PowerAnnix/bropp/releases) 下载 `bropp-0.2.0b0-py3-none-any.whl`，然后运行 `uv tool install ./bropp-0.2.0b0-py3-none-any.whl`。

---

## 开发前言：我们要解决什么问题

### 背景

Arch Linux 的官方仓库覆盖有限，大量软件依赖 AUR（Arch User Repository）获取。
但 AUR 是社区上传的仓库，官方明确不担保其内容安全，用户需要自行审查每个包的 PKGBUILD。

### 近期安全事件的刺激

- **2025 年 8 月**：Arch 基础设施（官网、AUR、论坛）遭受持续 DDoS 拒绝服务攻击，AUR 前后两次服务中断。
- **2026 年 6 月至今**：AUR 爆发大规模恶意软件包供应链攻击。攻击者批量领养无人维护的孤儿包、推送恶意更新，并向包仓库植入二进制后门（典型如 `storageexplorer-bin` 中隐藏的 43KB `optimizer` ELF，疑似"两阶段攻击计划"的第一阶段）。官方一度暂停新账户注册、限制包领养与推送。

### 现有工具的痛点

现有的 AUR 助手（paru / yay）本质上只做两件事：**下载 + 构建**。它们把"审查 PKGBUILD"的责任完全抛给用户。

于是用户陷入两难：

- 盲目更新 → 中招风险高；
- 手动逐行读 PKGBUILD 和 git diff → 需要大量精力与专业知识，对新手是难以负担的成本。

### 我们要做的

bropp 的目标不是"又一个下载器"，而是一套**多源统一、带护栏的辅助包管理工具**，围绕三个方向：

1. **多源统一，降门槛**：官方仓库、Flatpak、AUR，以及 deb / npm / 源码 / wine 等"非 Arch 生态"软件，都用同一套 `search` / `install` / `update` / `remove` 管理。新手不必分别去学 pacman、flatpak、AUR 助手、apt / npm / wine 各自的门道，一份状态库管所有来源，减少维护麻烦。

2. **必要的审查，而非完美防御**：AUR 是社区仓库、官方不担保安全，而 2026 年的供应链攻击说明不能闭眼更新。bropp 用「确定性检查（换源 / 校验和 / 危险模式）+ 元数据信号 + AI 审查」给每个包打一个**综合信任分**，把决定权留给用户——AI 只出建议、绝不执行。（这是"降概率"，不是"数学证明"，见文末「仍然存在的问题」。）

3. **AUR 不可用时的退路**：AUR 有过 DDoS 中断、被恶意攻击、官方暂停注册的记录。当 AUR 挂掉、或某个包在 AUR 里没有 / 评分不过关时，`adinstall` / `adsearch` 能从 deb / npm / 源码 / wine 等来源自己构建；`converted` / `built` / `wine` 三类"自建包"靠 `.BROPBUILD` / `.BROREMOVE` / `.BROPUPDATE` 三件套维持 build / update / remove 的完整生命周期。

### 现状与愿景（诚实说明）

- **已实现**：官方仓库 / Flatpak / AUR 的搜索、安装、更新、卸载；AUR 审查（确定性检查 + AI 审查 + 综合评分）；状态库溯源；git 增量更新；依赖递归解析；版本语义比较；`adinstall` 本地 deb / npm / 源码（build-source）/ wine / AppImage / git 仓库 / AUR 提取（aur-extract）全平台转换安装；`adsearch` 侦察产出「安装目标文档」并接通网络直链下载；`.BROPUPDATE` 自动更新（git 上游 + GitHub tarball）；缓存清理（`clean`）；pacman flag 映射；zh/en 双语。
- **建设中**：`M15 打包发布`——写 PKGBUILD、发布 AUR、升 0.2.0 正式版。

> wine 平台已实机验证（网易云成功、豆包失败），详见 TESTS.md「6e」与 build/wine.py 的兼容性预判。

---

## 开发思路

### 一句话定位

> bropp 不是"会聊天的 agent"，而是一套**带 AI 引擎的、有护栏的包管理命令**。
> 多源统一降门槛、必要审查保安全、adinstall 兜底保生存；AI 只出建议，决定与动作永远在用户手里。

### 核心原则

1. **可预测性 > 对话感**：子命令为主，AI 作为命令内部的引擎被按需调用，而非自由聊天 REPL。
2. **状态落盘**：所有结论写入本地 JSON 状态库（带版本号），工具不依赖任何 AI 的"记忆"。
3. **AI 只出建议、绝不执行**：AI 只能"读 + 生成"（产出报告、脚本），真正的安装/更新/迁移由主程序执行，且永远经过用户确认。
4. **有界 agent + 白名单工具**：探索型任务（找下载链接、判断构建类型）允许 agent 循环，但工具是白名单的（搜索 / 抓取 / 下载 / 只读命令 / 生成脚本）、有步数上限、可中止、写权限仅限缓存目录；执行域（makepkg / wine / pacman）永远不在 agent 工具之列。
5. **可插拔**：渠道（sources）、安全检查（checks）、AI 审查（review）三处均为可替换的接口，新增渠道/检查/换用其他 agent 不动命令层。

### 多渠道决策

固定优先级：**官方仓库 > Flatpak > AUR > converted/built（adinstall 兜底）**。

- 官方仓库：最安全，首选；
- Flatpak：沙箱隔离 + 签名，GUI 应用的优选归宿；
- AUR：**谨慎处理**——不盲目信任、也不因噎废食。每个包做**综合评分**（见下节），据此给「推荐 / 谨慎 / 不建议」的安装建议，把决定权留给用户；
- converted / built：最后手段（Arch 生态确实没有、或 AUR 评分不过关但仍需要时，走 `adinstall` 自己构建）。

> AUR 是社区仓库，官方不担保内容安全，但它在「覆盖广度」与「便利性」上不可替代。bropp 的做法不是舍弃 AUR，而是用「确定性检查 + 元数据信号 + AI 审查」给它打一个**综合信任分**，让用户在有依据的前提下做决定——「评分 + 建议」与 converted/built 的「自己构建」是互补而非替代：前者省事但需谨慎，后者费事但更可控。

来源与级别标签的对应（`PackageRecord.source`）：

| `source` 字段 | 级别标签 | 权威注册机构 |
|---------------|----------|--------------|
| `official`    | `[pool]` | `pacman -Q` |
| `flatpak`     | `[pool]` | `flatpak list` |
| `aur`         | `[AUR]`  | bropp（`pacman -Qm` 只知是"外来包"，provenance 只有 bropp 记录） |
| `converted`   | `[converted]` | bropp |
| `built`       | `[built]` | bropp |
| `wine`        | `[wine]`  | bropp（Windows 应用经 wine 安装，provenance 只有 bropp 记录） |
| `appimage`    | `[appimage]` | bropp（单文件可执行，直接部署到 appimage.dir） |

> 官方仓库与 Flatpak 的包，bropp 的记录只是"镜像"（每次 `update`/`status` 重新对齐）；只有 `aur`/`converted`/`built`/`wine`/`appimage` 五类，bropp 的记录才是不可替代的溯源信息。

### AUR 审查与综合评分

bropp 对每个 AUR 包汇总三层信号，打一个**综合信任分**，映射到建议等级（推荐 / 谨慎 / 不建议）：

1. **确定性检查（不靠 AI，减分项）**：危险模式（`curl|sh`、`rm -rf`、base64/eval）、提交的二进制 ELF、force-push / 单 commit、维护者变更等。**对付当前这波攻击，主要靠这些信号。**
2. **元数据信号（加权）**：votes 数、popularity 热度、孤儿包、**新近被领养的孤儿包**（高危）、out_of_date、首次提交时间。
3. **AI 审查（直接调用 LLM）**：把有变化的 PKGBUILD / diff 交给 LLM（OpenAI 兼容接口），产出带置信度的人话结论。审查是"只读"场景，模型无工具；只有 adsearch/adinstall 的探索步骤才使用白名单工具。

综合分 → 建议等级，install / update 在安装前展示评分与建议，最终由用户确认。评分的目的是给用户"有依据的建议"，不是替用户做主。

### 命令族

| 命令 | 说明 | AI 参与度 |
|------|------|-----------|
| `search`   | 关键词 → 确切包名 + 获取途径（确定性搜索 + 相关度排序） | 无 |
| `install`  | 从指定源安装确切包（确定性，无选型 AI；走 AUR 仍跑审查） | 中 |
| `adinstall`| 高危命令：本地 deb / npm / 源码 / wine / AppImage / git 仓库转成 pacman 包并安装；`--from aur` 提取 AUR 上游自己构建 | 高 |
| `adsearch` | 搜"Arch 里没有"的软件（npm/GitHub/deb/wine），agent 侦察 + 排序，产出安装目标（可直链下载） | 高 |
| `update`   | 官方 `pacman -Syu` + Flatpak + AUR 审查更新（只审 diff）+ `.BROPUPDATE` 自建包更新 | 中 |
| `remove`   | 卸载包，并清理状态库（converted/built/wine 先跑 `.BROREMOVE`） | 无 |
| `clean`    | 清理缓存（`-Scc`）：pacman 包缓存 + 下载缓存；`--all` 连有状态缓存一起删 | 无 |
| `inventory`| 盘点所有 AUR 包，产出迁移建议清单 | 无 |
| `status`   | 读状态库，展示装了啥、各走什么渠道 | 无 |
| `report`   | 查看某包的历史审查结论 | 无 |

全部命令同时提供 pacman 风格短 flag（`-S`、`-Ss`、`-Syu`、`-Rs`、`-Q`、`-U`、`-Sc`、`-Scc` 等），双轨等价。flag 映射表见下文「flag 映射」。

### 构建 / 更新 / 移除脚本（`.BROP*`）

converted / built / wine 三类包不是 pacman / AUR 原生的——它们没有 AUR 仓库可 `git pull`，也没有标准 PKGBUILD 可追溯。为了让这类「自己装的包」也能像 AUR 包一样被 build / update / remove 三件套管理，adinstall 会在 `~/.cache/bropp/<name>/` 下为每个包生成脚本，构成其完整生命周期（appimage 是单文件直接部署，无需 `.BROPBUILD`）：

| 脚本 | 作用 | 谁生成 | 谁执行 | 何时 |
|------|------|--------|--------|------|
| `.BROPBUILD` | 构建脚本（与 PKGBUILD 同构，含 `source=`、`build()`、依赖） | adinstall（LLM 生成） | `makepkg -p .BROPBUILD` | 安装 / 构建时 |
| `.BROREMOVE` | 移除脚本（清理 pacman 追踪不到的副作用，如 wine prefix） | adinstall（LLM 生成） | `remove` 命令 | 卸载时 |
| `.BROPUPDATE` | 更新脚本（幂等地判断「是否有新版本」并更新） | adinstall（LLM 生成） | `update` 命令 | 更新时 |

要点：

- **三个脚本是「bropp 自建包」的生命周期契约**，替代 AUR 的 PKGBUILD + git 仓库；仅 converted / built / wine 三类使用，AUR 包走 PKGBUILD + `git pull`，与它们无关。
- **LLM 只生成、绝不执行**：脚本由 adinstall 的 agent 写进缓存目录（写权限仅限缓存），真正执行永远由主程序在 `makepkg` / `bash` 里进行，且经过人工确认闸门。
- 脚本名集中定义在 `paths.py` 常量（`BROPBUILD` / `BROREMOVE` / `BROPUPDATE`），各处统一引用、不硬编码字符串。

> 当前落地状态：三个脚本均由 `adinstall` 生成（`.BROPBUILD`/`.BROREMOVE` 各 pipeline 生成，`.BROPUPDATE` 仅 git 上游与 GitHub tarball 的 built 包生成）；`remove` 执行 `.BROREMOVE`，`update` 的 `_update_managed` 执行 `.BROPUPDATE`（converted/wine 包不自动更新，手动 `adinstall` 新安装包覆盖）。

### 项目结构

```
bropp/
├── pyproject.toml            # 项目元信息 + 依赖 + 入口点
├── README.md
├── src/bropp/
│   ├── cli.py                # 入口：命令分发 + pacman flag 翻译
│   ├── config.py             # 配置读取（渠道优先级、LLM 模型等）
│   ├── settings.py           # 集中配置 schema（default/type/help/tier 三档）
│   ├── state.py              # 状态库读写（JSON，版本化）
│   ├── models.py             # 数据类型（Source/Platform/PackageRecord/InstallTarget）
│   ├── i18n.py               # 轻量 zh/en 双语文案表（T(key, **kw)）
│   ├── llm.py                # LLM 抽象层（OpenAI 兼容接口）
│   ├── agent.py              # 有界 agent：白名单工具 + 步数上限 + 可中止
│   ├── decide.py             # 渠道决策逻辑
│   ├── deps.py               # AUR 包间依赖拓扑排序
│   ├── version.py            # Arch 风格版本比较
│   ├── rank.py               # 搜索结果相关度排序
│   ├── score.py              # AUR 综合评分（三层信号 → 信任分 + 建议）
│   ├── render.py             # 人话报告渲染
│   ├── execute.py            # 真正执行 pacman/flatpak/git，带确认闸门
│   ├── paths.py              # XDG 路径 + .BROP* 脚本名常量
│   ├── net.py                # 代理 + make_client
│   ├── fetch.py              # 统一下载（SSRF 校验 + 大小上限 + 代理）
│   ├── util.py               # run()：封装 subprocess
│   ├── download_sources.py   # 官方下载源模式库
│   ├── commands/             # 子命令编排（search/install/update/remove/clean/inventory/status/config/report/adinstall/adsearch）
│   ├── sources/              # 渠道适配器（official/flatpak/aur/npm/github）
│   ├── checks/               # 确定性安全检查（git/metadata/pkgbuild）
│   ├── build/                # adinstall 流水线（分派器 + convert_deb/convert_npm/build_source/aur_extract/wine/appimage）
│   ├── search_engines/       # 搜索引擎插件（discover() 自动加载 bing/baidu_qianfan）
│   ├── skills/               # 指令模板（markdown）
│   └── review/               # AI 审查层（base + direct）
└── tests/
```

### 依赖（运行环境）

bropp 依赖 Arch 生态的系统工具（通过 subprocess 调用）。分「必需」和「按需」两类：

**必需**（缺一则核心功能不可用）：

| 依赖 | 用途 |
|------|------|
| Python ≥ 3.12 | 运行时（typer / rich / httpx） |
| `pacman` | 官方/AUR 搜索、安装、更新、移除、状态、盘点 |
| `sudo` | `pacman -S` / `makepkg -si` 需要权限 |
| `git` | 拉取 AUR 包仓库（增量更新） |
| `makepkg` | AUR 构建 + adinstall 的 deb/npm/源码构建 |
| `tar` | deb/npm/源码解包 |
| `ar` | convert-deb 解包 `.deb` |

**按需**（用到对应功能才需要）：

| 依赖 | 用途 | 缺失时的行为 |
|------|------|-------------|
| `flatpak` | Flatpak 渠道 | Flatpak 渠道静默返回空 |
| `file` | 检测 AUR 仓库提交的二进制 ELF | 该检查返回空（跳过） |
| `bash` | 执行 `.BROREMOVE`/`.BROPUPDATE` 脚本 | 脚本无法执行 |
| `grep` | agent 只读命令白名单 | 该只读命令不可用 |
| 编译工具链（gcc/make/cmake/meson/go/rust 等） | build-source 编译目标软件 | 按目标软件构建系统而定 |
| LLM API key | AI 审查 / agent 侦察 / build-source 生成脚本 | 降级为「未审查」/ 报错提示配置 |

### 数据落盘位置（XDG 规范）

- 状态库：`~/.local/share/bropp/state.json`
- 配置：`~/.config/bropp/config.toml`
- 缓存（clone 的包、diff）：`~/.cache/bropp/`

### 配置（config.toml）

所有可配置项集中在 `src/bropp/settings.py` 的 schema 里，每个选项带默认值、说明和**档位**（`normal` 常规 / `advanced` 高级 / `danger` 危险）。

- 查看当前生效配置：`bropp config`
- 生成带注释的完整示例：`bropp config --dump`
- 配置文件路径：`bropp config --path`

核心示例（完整版请以 `bropp config --dump` 为准）：

```toml
language = "zh"                     # 报告语言：zh / en
confirm = true                      # 是否每次人工确认

[network]
proxy = ""                          # 代理，如 http://127.0.0.1:7890
timeout = 15.0                      # 通用网络超时（秒）

[sources]                           # 启用 / 禁用源 + 渠道优先级
official = true
flatpak = true
aur = true
channel_priority = ["official", "flatpak", "aur"]   # 渠道优先级（advanced）

[review]                            # LLM 审查引擎
provider = "deepseek"
model = "deepseek-chat"
base_url = ""                       # 留空按 provider 取默认（advanced）
api_key_env = "DEEPSEEK_API_KEY"
timeout = 120.0
temperature = 0.0                   # 审查建议低（advanced）
max_tokens = 0                      # 0 = 不限制（advanced）

[ui]
search_max_rows = 50                # 搜索每渠道显示条数
search_sort = "relevance"           # 搜索排序：relevance=相关度 / alphabetical=字母序

[build]                             # adinstall / 编译
max_retries = 3                     # 构建失败有界重试次数
aur_git_base = "https://aur.archlinux.org"   # 可换镜像（advanced）
timeout = 1800.0
download_max_bytes = 536870912      # adinstall 下载上限（默认 512MB）

[wine]                              # Windows 应用经 wine 安装
dpi_scale = 96                      # DPI 缩放（96=100% 192=200%）
arch = "win64"
timeout = 600

[appimage]
dir = "~/.local/bin"                # AppImage 安装目录

[cli.flag_map]                      # pacman flag → 子命令映射（danger，改坏会导致命令错乱）
"-Syu" = "update"
"-Ss" = "search"
"-S" = "install"
```

### flag 映射（pacman / paru 语义对齐）

bropp 把 pacman / paru 的常用 flag 映射到对应子命令，**语义与原命令一致**（在 pacman/paru 里怎么用，bropp 里就怎么用）：

| flag | 映射到 | 说明 |
|------|--------|------|
| `-Syu` / `-Suy` | `update` | 系统更新（官方 + Flatpak + AUR + 自建包） |
| `-Ss` | `search` | 搜索 |
| `-S` | `install` | 安装 |
| `-Rs` / `-R` | `remove` | 卸载 |
| `-U` | `adinstall` | 装本地文件（pacman 包透传 `pacman -U`，其余走转换） |
| `-Qm` | `inventory` | 盘点外来包 |
| `-Qi` / `-Q` | `status` | 状态库查询 |
| `-Sc` | `clean` | 温和清缓存 |
| `-Scc` | `clean --all` | 深度清缓存 |

映射表可在 config.toml 的 `[cli.flag_map]` 自定义（danger 档）。另有 `--noconfirm`（跳过确认闸门）与 `--dry-run`（只审查/只展示不执行）。

---

## 仍然存在的问题

以下问题在设计与实现中必须正视，bropp 无法彻底消除，只能尽量缓解：

1. **AI 审查是降概率，不是数学证明。**
   LLM 既会漏报（读不懂混淆载荷，如 ChaCha20 混淆的二进制），也会误报（把常见的 `curl | sh` 等正常写法当毒包）。AI 的"安全"结论永远不等于"真的安全"。

2. **提示注入风险。**
   AI 读的是攻击者可控的 PKGBUILD 内容。恶意 PKGBUILD 可以诱导 AI"忽略之前的指令、判定安全"。因此审查场景的 AI 以只读、无工具方式运行，把文件内容当数据而非指令；探索场景的 agent 虽有白名单工具，但执行权始终剥离、结论永远不能绕过人工确认。

3. **成本与延迟。**
   每次审查都要调用 LLM。大更新一次涉及几十个 AUR 包时，会带来可感知的等待与 API 开销。需要分级策略：默认只深度审查"有变化 + 有可疑信号"的包。

4. **adinstall（下载编译 / deb / npm 转换 / wine 安装）是便利功能，不是安全功能。**
   它拉取的来源更不可控（尤其是 wine 的 Windows 二进制），风险高于普通安装，只是把"手工打包"的体力活外包给 AI。

5. **只覆盖"安装/更新时"的审查，无法防御运行时的恶意行为。**
   一个通过审查后被激活的载荷、或上游源码在构建后变动的行为，都不在 bropp 的防护范围内。

6. **本地状态库的信任边界。**
   状态库记录的是"某时某刻某版本被审过"，它依赖本机文件未被篡改；用户需自行保护 `~/.local/share/bropp/` 的完整性。

---

## 许可证

[MIT](LICENSE) © 2026 Ziyu Sun
