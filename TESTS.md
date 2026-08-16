# 待测试清单

> 记录尚未验证、或已实现但未在真实环境充分验证的技术细节。按「类型」分组，标注状态。

## 一、已实现但未在真实环境验证

### 1. LLM 直连（真实 provider 调用）
- 现状：`LLM.complete` 只用 `httpx.MockTransport` 测了请求构造；`DirectReviewer` 只测了 mock 与未配置降级。
- 待验证：
  - 真实 API key + 真实 provider（DeepSeek / OpenAI / Ollama 等）跑一次审查，确认请求格式、鉴权头、返回解析（`extract_json` 对真实输出）。
  - 非 OpenAI 兼容的 provider（Anthropic）目前**不支持**，需确认是否需要加适配。
  - 超时/限流/错误响应时的降级行为（`DirectReviewer.review` 的 `except Exception`）。

### 2. 网络代理
- 现状：`net.py` 只用 `monkeypatch` 测了返回值；**实测确认 `git clone` aur.archlinux.org 未配代理时 SSL 失败**（本机 Manjaro + 国内网络）。
- 待验证：
  - 配了 `[network] proxy` 后，`httpx`（AUR RPC、LLM）确实走代理。
  - `flatpak search` 子进程是否真的继承代理环境变量。
  - `git clone` 是否走代理（`git` 对 `all_proxy` 的兼容性）。

### 3. skills 在安装后的加载
- 现状：已确认 wheel 里打进 `bropp/skills/review_pkgbuild.md`；dev 模式下 `load_skill` 可用。
- 待验证：真实 `pip/uv` 安装（非 editable）后 `importlib.resources.files("bropp.skills")` 能否读到 `.md`。

### 4. AUR RPC
- 现状：`search`/`info` 能跑，但观察到过 SSL EOF / 偶发失败；`info` 字段与异常已实现。
- 待验证：限流（RPC 有速率限制）下的表现；是否需要加重试策略。

### 5. install 真实安装（非 dry-run）
- 现状：三渠道均只做了 `--dry-run` 验证；真实安装（`sudo pacman`/`makepkg -si`/`flatpak install`）未执行。
- 待验证：确认闸门交互、`run_live` 透传、装后状态库写入。

### 6. adinstall 三个 platform 的真实安装
- 现状：convert-deb / convert-npm / build-source 的纯函数与「解包读元数据」已端到端验证（构造真实 deb / tgz / tarball），但**真实 `makepkg -p .BROPBUILD -si` 未执行**（需 sudo + 真机）。
- 待验证（beta release 实机）：
  - convert-deb：真实 .deb 转成 pacman 包、`ar`/`tar` 解包、依赖映射 + `pacman -Si` 核对、`.BROPBUILD` 能否被 `makepkg` 正常构建安装。
  - convert-npm：真实 .tgz 解包、`/usr/lib/node_modules` 布局、`nodejs` 运行时依赖。
  - build-source：LLM 生成的 `.BROPBUILD` 质量、`makepkg -s` 装依赖 + `makepkg -Cf` 构建 + 有界重试的真实收敛（`build.max_retries`）、`makepkg -i` 安装。

### 6c. build-source 的 git 上游（浅克隆源码编译）
- 现状：`is_git_url`（启发式判定 git 仓库）/ `clone_source`（`git clone --depth` 走代理）/ `git_version`（版本回退链）已实现并有单测（`tests/test_build.py`）；`_acquire_source` 已把 git 仓库浅克隆到 workdir、本地目录拷入、tarball 拷贝三种来源收敛为同一套「检测构建系统 + 列目录 → LLM 生成 .BROPBUILD」。`.BROPBUILD` 生成已区分 `source_mode`（tarball / dir）。但**未用真实 git 仓库 + LLM + makepkg 验证**。
- 待验证（真实网络 + LLM + makepkg 环境）：
  - 真实 git 项目（如 lazygit，Go 项目无 release tarball）：`bropp adinstall` 走 git 分支能 clone、检测出 go 构建系统、LLM 生成的 `.BROPBUILD`（source=() 留空、build() cd 进目录编译）能否被 `makepkg` 正常构建安装。
  - `git clone --depth 1` 浅克隆在真实 GitHub 上（配代理）的耗时/成功率；`git_version` 对无 tag 仓库回退到 commit 短哈希、对 shallow clone 拿不到 tag 的表现。
  - `is_git_url` 误判风险：普通 GitHub release 直链（含 `/releases/download/`）不应被误判为 git；真实 `adsearch` 产出的 `asset_url` 是否会被错误路由到 git 分支。
  - `build.git_depth` 配置对 `git clone` 深度的实际生效；需要完整历史（git describe 拿 tag）的场景是否要调大 depth。
  - `.BROPUPDATE` 生成：git 上游的 built 包安装后应生成 `~/.cache/bropp/<name>/.BROPUPDATE`（`git ls-remote` 对比 commit 短哈希，有新版才 `bropp adinstall <repo>` 重建）；`update` 命令的 `_update_managed` 应能找到并执行它。实机验证「无更新时幂等退出、有更新时触发重建」。

### 6d. aur-extract（AUR 源污染后的生存策略）
- 现状：`extract_source_sums`（复用 `parse_arrays` 提取 source/sums）、`check_blocked_source`（毒库黑名单检测）已实现并有单测（`tests/test_aur_extract.py`）；`build/aur_extract.py` 完整流水线（拉 PKGBUILD → 毒库检测 → LLM 翻译 .BROPBUILD → 确认 → makepkg → 记状态库）已落地；`adinstall --from aur <pkg>` 入口已接线。但**未用真实 AUR 包 + LLM + makepkg 验证**。
- 待验证（真实网络 + LLM + makepkg 环境）：
  - 真实 AUR 包（找一个结构标准的包）：`adinstall --from aur <pkg>` 能否拉 PKGBUILD、提取 source/sums、LLM 生成的 .BROPBUILD（沿用 source+sums、重写 build/package）能否被 makepkg 正常构建安装。
  - 含本地 patch 文件的 AUR 包：.BROPBUILD 是否正确引用本地 patch（不从网络重下）。
  - `sources.blocked_sources` 黑名单：填入真实毒库域名后，source 命中时是否正确拒绝并提示「建议抛弃 AUR、改从 git/其他途径获取」。
  - 提取后的更新：`.BROPUPDATE` 是否直查上游（不 pull 原 AUR）；上游源失效时的提示是否符合预期（提示重新 adsearch）。
  - 结构复杂的 PKGBUILD（变量拼接 / 命令替换的 source）能否被 `parse_arrays` 正确 fail-open（返回空 → 降级提示「无法自动提取」而非崩溃）。

### 6e. wine 平台（Windows 应用经 wine 安装）
- 现状：**已落地进 bropp**（`build/wine.py`：纯函数 `pe_imports`/`detect_installer`/`classify_deps`/`compat_risks` + prefix 管理 + `run_pipeline`；`adinstall --from local /path/x.exe` 或 `adinstall /path/x.exe` 走 wine）。配置项 `wine.dpi_scale`（默认 96）/`wine.arch`/`wine.timeout`。实机验证用独立脚本 `tools/wine_probe.py` 完成。环境：wine-11.14 + winetricks 20260125 + Wayland + 4K 屏。
- 已实机验证的结论（重要，直接决定 wine 模块设计）：
  - **wine 通用能力可用**：prefix 初始化、mono/gecko 安装、GUI 程序（notepad）启动、DPI 注册表（`HKCU\Control Panel\Desktop\LogPixels`）设置均验证通过。
  - **DPI 两步法**（关键经验，网易云实测）：4K 屏下 192（200%）观感最佳，但**部分应用（如网易云）默认不开启高 DPI 支持**，直接设 192 会导致「窗口画很大、实际内容只渲染在左下角 1x 区域」的错位。正确做法：**先设 96（100%）→ 在软件内设置打开高 DPI → 再调回 192**。wine 模块需支持「DPI 可随时改」+ 提示用户两步操作。
  - **编码坑**：wine 命令中文输出是 GBK，`subprocess` 需 `errors="replace"` 容错解码，否则 `UnicodeDecodeError`。
  - **stderr 刷屏坑**：wine 的 fixme 日志会刷爆 pipe 缓冲区导致 `subprocess` 卡死，wineboot/install 类命令应丢弃 stderr（`stderr=DEVNULL`）。
  - **mono/gecko 首次初始化**：`wineboot --init` 会弹 mono/gecko 安装提示，headless 下可能卡住；需 `WINEDLLOVERRIDES="mscoree,mshtml="` 禁用或提前装好 wine-mono/wine-gecko。
- **豆包（字节 AI 客户端）失败案例**（2026-08-16 实机）：
  - 现象：在线安装器（NSIS，工程名 SamanDownloader，6.9MB 纯下载器）点「立即安装」后崩溃死锁（`Unhandled page fault` + `heap.c` 死锁）。
  - 根因（日志确证）：① 安装器调用 **PowerShell**（`powershell -Command "(Get-WmiObject Win32_ComputerSystemProduct).UUID"`）读硬件指纹做设备风控，wine 的 powershell 是 **stub（未实现）**；② 客户端是 **Electron/Chromium** 系，wine 的 EGL/GPU 加速初始化失败（`libEGL failed to create dri2 screen`）。
  - 结论：豆包这类「Electron + PowerShell/WMI 风控 + 在线安装器」的应用，**wine 基本跑不了**（本质限制，非代码可绕过）。但用户反馈豆包**旧版全量安装包**在 wine 下「运行大体正常」——说明「在线下载器」比「Electron」更是高风险信号。
- **兼容性预判信号（写入 wine 模块的确定性检查）**：
  - 检测到 `powershell` / `WMI` 调用（`strings` 或 PE import）→ 高风险：wine 无 PowerShell。
  - 检测到 Electron/Chromium 特征（`libEGL`、`electron`、`chromium`）→ 高风险。
  - NSIS「在线下载器」（体积小 + SamanDownloader/UrlDownloader 特征 + 无嵌入 payload）→ 高风险：联网依赖 + 下载地址动态。
- **网易云成功案例**（2026-08-16 实机，wine 模块首个完整成功）：
  - 安装包：150MB 全量 NSIS（非在线下载器），`/S` 静默安装成功；文件落 `Program Files (x86)\NetEase\CloudMusic\`。
  - 依赖：CEF 内核（`libcef.dll` 132MB）+ ffmpeg 音视频库 + **自带 `msvcp120.dll`/`msvcr120.dll`（VC++2013）**，无需额外装 .NET/VC++。
  - 运行：`cloudmusic.exe` 启动成功，能播放音乐、显示登录窗口。**唯一瑕疵**：`regsvr32 Orpheus_shell_ext.dll` 失败（右键菜单集成，不影响运行）。
  - 结论：网易云是 wine 友好应用（CEF 系，官方有 Linux 版故 Windows 版相对"老实"）。wine 模块的「装→跑→卸」成功案例达成。
- 待验证（beta release 实机，`bropp adinstall` 走 wine 而非 `tools/wine_probe.py`）：
  - `bropp adinstall /path/to/NeteaseCloudMusic.exe`（wine 平台）能否复现实机成功：建 prefix → DPI → 静默安装 → cloudmusic.exe 启动播放。
  - `.BROREMOVE`（删 prefix）真实卸载是否干净；`.BROPUPDATE`（重查上游 exe 新版本）尚未实现，wine 包更新策略待定。
  - 兼容性预判（`compat_risks`）对豆包类「在线下载器」是否在安装前正确给出高风险警告。
  - `wine.dpi_scale` 两步法（96 → 软件内开高 DPI → 192）的实际操作体验。

### 6b. adsearch → adinstall 下载闭环（网络直链）
- 现状：`fetch.download_to_cache`（统一下载：SSRF 公网校验 + 大小上限 + 代理）已实现并有单测（`tests/test_fetch.py`，用 `httpx.MockTransport`）；`build._ensure_local` 已在 `dispatch` 前统一把 http(s) 直链下载为本地文件。但**未用真实网络 + 真实直链验证**。
- 待验证（真实网络 + LLM + makepkg 环境）：
  - `bropp adsearch code`（VS Code，模式库命中 → 官方 API 直链）→ `bropp adinstall code` 能真实下载 .deb 并走 convert-deb 流水线。
  - 代理环境下下载：配 `[network] proxy` 后，`download_to_cache` 的 httpx 请求确实走代理（GitHub release 等被墙直链）。
  - 大小上限：adinstall 下载走 `build.download_max_bytes`（默认 512MB，应对较大的源码/安装包）；agent 侦察走 `agent.download_max_bytes`（默认 50MB）。两者分开，实机验证超 512MB 的极端包是否仍需进一步调大。
  - SSRF 校验在真实 DNS 下对正常公网直链不误拦、对内网/本机地址确实拦截。
  - 下载失败（404 / 网络断）时 `_ensure_local` 返回 None、`adinstall` 干净中止且不进入 pipeline、不留半截文件。

### 7. adsearch 的 agent 侦察（确定档 / 模糊档）
- 现状：`build_recon_prompt` 已改造为「asset_url 可空 + 确定/模糊边界」，但**未用真实 LLM 跑过 agent 侦察**（现有测试只 mock 了 prompt 结构）。
- 待验证（真实 LLM）：
  - 确定档（如 VS Code / lazygit）：agent 能否给直链 + 正确 platform。
  - 模糊档（如企业微信 / 动态 CDN 官网）：agent 能否克制地给「途径 + 建议」、asset_url 留空，而不是硬猜直链。
  - 依赖映射（convert-deb 的 `_llm_map_deps`）：真实 LLM 输出能否被 `parse_agent_output` 正确解析。

## 二、边界情况待覆盖

- `parse_pacman_search`：epoch（`1:xxx`）、`[已安装: ...]` 标注、无描述行、超长描述、多仓库同名包、`(group)` 后缀。
- `parse_qm`：`pacman -Qm` 特殊包名下的行为。
- 中文本地化：pacman 输出里的中文标注（`[已安装]`、`名字 :` 等）不破坏解析。
- `render` 的 markup 转义：包名/描述含 `[` `]`、`*`、`[bold]` 等是否安全渲染。
- `extract_json`：AI 输出嵌套 JSON、多个 JSON 块、中文 summary。
- `checks.git_checks.committed_binaries`：真实 ELF / 伪装成文本的二进制 / 多文件性能。

## 三、状态库测试（已实现，剩余边界待补）

- 已覆盖（`tests/test_state.py`）：upsert/get/remove/list_all、损坏 JSON 容错。
- 待补：原子写入（写入中途失败不损坏原文件）、状态库版本迁移。

## 四、待实现功能（实现后再测）

- `agent`（有界 agent + 白名单工具）：步数上限、可中止、写权限仅限缓存、执行域剥离。
- `adsearch`：npm/GitHub/deb 确定性搜索 + agent 侦察（找 URL、判断 platform）→ 安装目标文档。
- `adinstall`：platform 分派（convert-deb/convert-npm/build-source）+ `.BROPBUILD`/`.BROREMOVE` 生成 + 有界重试（`build.max_retries`）。
- `AUR 提取`：PKGBUILD → `.BROPBUILD` 翻译。
- `wine`：wine 安装 + 更新/移除脚本。
- `report`（暂缓）：读状态库审查历史。

## 五、交互 / UX 手动验证

- 确认闸门：`y/N` 交互、默认值、非 tty（管道/CI）环境下的行为（install/remove/update 均用 `confirm()`，未实测）。
- live 输出：`makepkg`/`pacman`/`flatpak` 进度是否实时透传（`run_live` 未实测）。
- flag 翻译边界：`-Syu`、`-Ss <词>`、`-S <包>`、`-Rs <包>`、`--version`/`-V`、`bropp` 无参数（帮助）。
- `bropp config`：`--dump` 示例配置能否直接 `cp` 成 config.toml 生效。
- `update` 真实运行：AUR 批量查询（102 包）超时/限流；clone 空仓库（改名包）时"无 PKGBUILD"跳过是否合理；`makepkg -si` 逐个安装。
- `status` 漂移检测：卸载某个包后 `status` 是否正确标红"系统已卸载"。
