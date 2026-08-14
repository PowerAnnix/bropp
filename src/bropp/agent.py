"""有界 agent：白名单工具 + 步数上限 + 可中止 + 执行域剥离。

设计要点（见 DevelopingNotes「Agent 实现方案」）：
- 工具调用用**原生 function calling**（OpenAI tools 参数），模型返回结构化 tool_calls；
- 白名单工具硬编码注册，LLM 不能自由添加工具；
- 写操作（download / write_script）仅限缓存目录；makepkg/wine/pacman 永不为工具；
- ask_user 是预留槽位：默认不注册，传入 handler 才启用。
"""

from __future__ import annotations

import ipaddress
import json
import re
import socket
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable
from urllib.parse import urlparse

from .llm import LLM
from .net import make_client
from .paths import cache_home
from .util import run


@dataclass
class Tool:
    """一个白名单工具。"""

    name: str
    description: str                              # 给 LLM 看的说明
    schema: dict                                  # 参数 JSON schema（给 LLM 看）
    handler: Callable[[dict], str]                # 执行：参数 dict -> 结果文本

    def to_openai(self) -> dict:
        """转成 OpenAI function calling 的 tool 定义。"""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.schema,
            },
        }


@dataclass
class AgentResult:
    """一次 agent 运行的结果。"""

    answer: str            # 最终答案（中止时可能是错误说明）
    steps: int             # 执行的步数
    aborted: bool          # 是否未正常完成（超限 / 外部中止 / LLM 错误）
    history: list[dict] = field(default_factory=list)  # 完整消息历史，供审查/排查


def parse_agent_output(text: str) -> dict | None:
    """从 LLM 输出容错提取 JSON 对象（容忍 markdown 围栏、前后废话）。"""
    text = re.sub(r"```(?:json)?", "", text)
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return None
    try:
        return json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return None


def build_system_prompt(tools: dict[str, Tool], goal: str) -> str:
    """生成 system prompt：目标 + 工具使用提示（工具定义由 API 的 tools 参数传递）。"""
    lines = [
        goal,
        "",
        "你可以调用系统提供的工具（如 web_search / web_fetch / run_readonly 等）获取信息。",
        "需要外部信息时先调用工具，不要凭空编造；拿到足够信息后，直接输出最终结论。",
    ]
    return "\n".join(lines)


def run_agent(
    llm: LLM,
    system: str,
    tools: dict[str, Tool],
    max_steps: int = 15,
    should_abort: Callable[[], bool] | None = None,
    on_step: Callable[[int, str, dict, str], None] | None = None,
) -> AgentResult:
    """运行有界 agent 循环（原生 function calling），直到模型给出最终答案 / 超限 / 被中止。

    参数：
    - llm：LLM 实例（需支持 chat_tools(messages, tools)）
    - system：system prompt（描述目标）
    - tools：白名单工具注册表 {name: Tool}
    - max_steps：最大步数上限
    - should_abort：每步调用，返回 True 则中止（用于 Ctrl-C 等）
    - on_step：每步回调（渲染进度/日志），签名 (step, tool_name, arg, result)
    """
    messages: list[dict] = [{"role": "system", "content": system}]
    tool_defs = [t.to_openai() for t in tools.values()]

    for step in range(max_steps):
        if should_abort is not None and should_abort():
            return AgentResult("已中止", step, True, messages)

        try:
            content, tool_calls = llm.chat_tools(messages, tool_defs)
        except Exception as e:
            return AgentResult(f"LLM 调用失败：{e}", step, True, messages)

        if not tool_calls:
            # 模型不再请求工具，content 即最终答案
            messages.append({"role": "assistant", "content": content})
            return AgentResult(content, step + 1, False, messages)

        # 记录 assistant 的 tool_calls，然后逐个执行
        messages.append({"role": "assistant", "content": content or None, "tool_calls": tool_calls})
        for tc in tool_calls:
            fn = tc.get("function", {})
            name = fn.get("name", "")
            try:
                arg = json.loads(fn.get("arguments") or "{}")
            except json.JSONDecodeError:
                arg = {}
            tool = tools.get(name)
            if tool is None:
                result = f"error: 未知工具 {name}（可用：{', '.join(tools)}）"
            else:
                try:
                    result = tool.handler(arg)
                except Exception as e:
                    result = f"error: 工具 {name} 执行失败：{e}"
            messages.append({"role": "tool", "tool_call_id": tc.get("id", ""), "content": result})
            if on_step is not None:
                on_step(step, name, arg, result)

    return AgentResult(f"超过最大步数 {max_steps}", max_steps, True, messages)


# --------------------------------------------------------------------------
# 白名单工具实现
# --------------------------------------------------------------------------

# 只读命令白名单：命令名 -> 允许的子命令集合（空集合表示任意参数）
_READONLY_ALLOWED: dict[str, set[str]] = {
    "file": set(),
    "cat": set(),
    "grep": set(),
    "tar": {"-t", "--list"},
    "git": {"ls-remote", "log", "show", "status"},
    "pacman": {"-Si", "-Ss", "-Qi", "-Qs", "-Qm"},
}


def _safe_target(dest: str) -> Path | None:
    """把缓存目录内的相对路径解析为绝对路径；越界返回 None。"""
    base = cache_home().resolve()
    target = (base / dest).resolve() if dest else base
    if not str(target).startswith(str(base) + "/") and target != base:
        return None
    return target


def _strip_html(text: str) -> str:
    """粗略去 HTML 标签，得到纯文本。"""
    text = re.sub(r"<script[\s\S]*?</script>", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"<style[\s\S]*?</style>", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"&amp;", "&", text)
    text = re.sub(r"&lt;", "<", text)
    text = re.sub(r"&gt;", ">", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def _is_private_ip(ip_str: str) -> bool:
    """判断 IP 是否属于内网 / 环回 / 链路本地 / 保留等非公网地址（纯函数，便于测试）。"""
    ip = ipaddress.ip_address(ip_str)
    return not ip.is_global


def _check_public_url(url: str) -> str | None:
    """校验 URL 只指向公网地址；合法返回 None，否则返回错误说明。

    防 SSRF：agent 的 web_fetch / download 工具由 LLM 给 URL，可能被诱导
    访问本机（127.0.0.1 / ::1）、内网（10/8、172.16/12、192.168/16）、
    云元数据地址（169.254.169.254）等。规则：
    - 仅允许 http/https；
    - 主机名解析出的 IP 若有任一非公网（is_global=False）即拒绝；
    - localhost / *.localhost / *.local 直接拒绝。
    解析失败时**放行**（而非拒绝）：真正的 SSRF 目标（内网 IP 字面量、
    localhost、云元数据 IP）都不依赖 DNS 解析，能在此被拦；而公网域名在
    代理环境（[network] proxy）下本地直连解析常失败/被污染，若 fail-closed
    会误伤正常抓取。放行后由下游 httpx（走代理）决定成败。
    已知残余风险：DNS 重绑定（解析与连接时二次解析不一致）属 TOCTOU，
    需在连接层钉 IP 才能彻底解决。
    """
    try:
        p = urlparse(url)
    except ValueError:
        return "无效 URL"
    if p.scheme not in ("http", "https"):
        return "仅允许 http/https"
    host = p.hostname
    if not host:
        return "缺少主机名"
    if host == "localhost" or host.endswith(".localhost") or host.endswith(".local"):
        return "禁止访问本机/内网地址"
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror:
        return None
    for info in infos:
        if _is_private_ip(info[4][0]):
            return "禁止访问内网/保留地址"
    return None


def _agent_limits() -> tuple[bool, int, int]:
    """读取 agent 工具的网络限制配置：(allow_private_urls, fetch_max_bytes, download_max_bytes)。"""
    from .config import load

    a = load().get("agent") or {}
    return (
        bool(a.get("allow_private_urls", False)),
        int(a.get("fetch_max_bytes", 500_000)),
        int(a.get("download_max_bytes", 50_000_000)),
    )


def _web_search(arg: dict) -> str:
    from .websearch import search

    query = str(arg.get("query", "")).strip()
    if not query:
        return "error: 缺少 query"
    results = search(query)
    if not results:
        return "error: 无搜索结果"
    return json.dumps(
        {"query": query, "count": len(results), "results": results},
        ensure_ascii=False,
    )[:3000]


def _web_fetch(arg: dict) -> str:
    url = str(arg.get("url", "")).strip()
    if not url:
        return "error: 缺少 url"
    allow_private, fetch_max, _ = _agent_limits()
    if not allow_private:
        err = _check_public_url(url)
        if err:
            return f"error: {err}"
    try:
        with make_client() as client:
            with client.stream("GET", url, follow_redirects=True) as resp:
                resp.raise_for_status()
                # 有界读取：只读 fetch_max 字节，防超大页面拖垮内存
                buf = bytearray()
                for chunk in resp.iter_bytes():
                    buf.extend(chunk)
                    if len(buf) >= fetch_max:
                        break
                text = bytes(buf[:fetch_max]).decode("utf-8", errors="replace")
    except Exception as e:
        return f"error: 抓取失败：{e}"
    return _strip_html(text)[:5000]


def _download(arg: dict) -> str:
    url = str(arg.get("url", "")).strip()
    dest = str(arg.get("dest", "")).strip()
    if not url:
        return "error: 缺少 url"
    allow_private, _, download_max = _agent_limits()
    if not allow_private:
        err = _check_public_url(url)
        if err:
            return f"error: {err}"
    target = _safe_target(dest)
    if target is None:
        return "error: 目标路径超出缓存目录"
    if not dest:
        target = target / Path(url.split("?")[0]).name
    try:
        with make_client() as client:
            with client.stream("GET", url, follow_redirects=True) as resp:
                resp.raise_for_status()
                target.parent.mkdir(parents=True, exist_ok=True)
                written = 0
                with open(target, "wb") as f:
                    for chunk in resp.iter_bytes():
                        written += len(chunk)
                        if written > download_max:
                            # 超限：删掉半截文件，避免留下坏数据
                            f.close()
                            target.unlink(missing_ok=True)
                            return f"error: 下载超过上限 {download_max} 字节，已中止"
                        f.write(chunk)
    except Exception as e:
        return f"error: 下载失败：{e}"
    return f"已下载到 {target}（{target.stat().st_size} 字节）"


def _run_readonly(arg: dict) -> str:
    cmd = arg.get("cmd")
    if not isinstance(cmd, list) or not cmd:
        return "error: 需要 cmd 数组"
    prog = cmd[0]
    allowed = _READONLY_ALLOWED.get(prog)
    if allowed is None:
        return f"error: 命令 {prog} 不在只读白名单（可用：{', '.join(_READONLY_ALLOWED)}）"
    if allowed and len(cmd) >= 2 and cmd[1] not in allowed:
        return f"error: {prog} {cmd[1]} 不是只读子命令"
    try:
        timeout = int(arg.get("timeout", 30))
    except (TypeError, ValueError):
        timeout = 30
    result = run(cmd, timeout=timeout)
    if not result.ok:
        return f"error: {result.stderr.strip()[:200]}"
    return result.stdout[:3000] or "(无输出)"


def _write_script(arg: dict) -> str:
    path = str(arg.get("path", "")).strip()
    content = str(arg.get("content", ""))
    if not path:
        return "error: 缺少 path"
    target = _safe_target(path)
    if target is None:
        return "error: 写入路径超出缓存目录"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return f"已写入 {target}"


def build_tools(ask_user: Callable[[dict], str] | None = None) -> dict[str, Tool]:
    """构造白名单工具注册表。ask_user 为 None 时（默认）不注册该工具（预留槽位）。"""
    tools = {
        "web_search": Tool(
            "web_search",
            "用元搜索引擎搜索网页，返回结果摘要",
            {"type": "object", "properties": {"query": {"type": "string", "description": "搜索关键词"}}, "required": ["query"]},
            _web_search,
        ),
        "web_fetch": Tool(
            "web_fetch",
            "抓取网页并转为纯文本",
            {"type": "object", "properties": {"url": {"type": "string", "description": "网页 URL"}}, "required": ["url"]},
            _web_fetch,
        ),
        "download": Tool(
            "download",
            "下载文件到缓存目录（写操作仅限缓存）",
            {"type": "object", "properties": {"url": {"type": "string"}, "dest": {"type": "string", "description": "缓存内相对路径，可空"}}, "required": ["url"]},
            _download,
        ),
        "run_readonly": Tool(
            "run_readonly",
            "运行只读命令（file/cat/tar -t/git ls-remote/pacman -Si 等）",
            {"type": "object", "properties": {"cmd": {"type": "array", "items": {"type": "string"}, "description": "命令数组"}}, "required": ["cmd"]},
            _run_readonly,
        ),
        "write_script": Tool(
            "write_script",
            "写脚本文件到缓存目录（如 .BROPBUILD，仅限缓存）",
            {"type": "object", "properties": {"path": {"type": "string"}, "content": {"type": "string"}}, "required": ["path", "content"]},
            _write_script,
        ),
    }
    if ask_user is not None:
        tools["ask_user"] = Tool(
            "ask_user",
            "需要用户决策时提问，返回用户回答",
            {"type": "object", "properties": {"question": {"type": "string"}, "options": {"type": "array", "items": {"type": "string"}}}, "required": ["question"]},
            ask_user,
        )
    return tools
