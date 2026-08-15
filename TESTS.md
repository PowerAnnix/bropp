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
