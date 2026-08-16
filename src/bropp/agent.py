"""A bounded agent: whitelisted tools + step limit + abortable + execution domain isolation.

Design points (see DevelopingNotes "Agent implementation plan"):
- Tool calls use **native function calling** (OpenAI tools parameter); the model returns structured tool_calls;
- Whitelisted tools are hardcoded and registered, the LLM cannot freely add tools;
- Write operations (download / write_script) are limited to the cache directory; makepkg/wine/pacman are never tools;
- ask_user is a reserved slot: not registered by default, only enabled when a handler is passed in.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .llm import LLM
from .net import make_client
from .paths import cache_home
from .util import run


@dataclass
class Tool:
    """A single whitelisted tool."""

    name: str
    description: str                              # description shown to the LLM
    schema: dict                                  # parameter JSON schema (shown to the LLM)
    handler: Callable[[dict], str]                # execution: argument dict -> result text

    def to_openai(self) -> dict:
        """Convert to an OpenAI function calling tool definition."""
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
    """The result of one agent run."""

    answer: str            # final answer (may be an error message when aborted)
    steps: int             # number of steps executed
    aborted: bool          # whether it did not complete normally (limit exceeded / external abort / LLM error)
    history: list[dict] = field(default_factory=list)  # full message history, for review/troubleshooting


def parse_agent_output(text: str) -> dict | None:
    """Tolerantly extract a JSON object from LLM output (tolerating markdown fences and surrounding noise)."""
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
    """Build the system prompt: goal + tool usage hints (tool definitions are passed via the API's tools parameter)."""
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
    """Run a bounded agent loop (native function calling) until the model gives a final answer / exceeds the limit / is aborted.

    Arguments:
    - llm: LLM instance (must support chat_tools(messages, tools))
    - system: system prompt (describes the goal)
    - tools: whitelisted tool registry {name: Tool}
    - max_steps: maximum step limit
    - should_abort: called each step; returning True aborts (used for Ctrl-C etc.)
    - on_step: per-step callback (renders progress/log), signature (step, tool_name, arg, result)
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
            # the model no longer requests a tool, so content is the final answer
            messages.append({"role": "assistant", "content": content})
            return AgentResult(content, step + 1, False, messages)

        # record the assistant's tool_calls, then execute them one by one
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
# Whitelisted tool implementations
# --------------------------------------------------------------------------

# Read-only command whitelist: command name -> set of allowed subcommands (empty set means any arguments)
_READONLY_ALLOWED: dict[str, set[str]] = {
    "file": set(),
    "cat": set(),
    "grep": set(),
    "tar": {"-t", "--list"},
    "git": {"ls-remote", "log", "show", "status"},
    "pacman": {"-Si", "-Ss", "-Qi", "-Qs", "-Qm"},
}

# read-only commands that take file/dir path arguments: their paths must resolve inside the
# cache directory, otherwise an LLM (possibly prompt-injected) could read arbitrary system files
# (e.g. `cat /etc/shadow`, `file ~/.ssh/id_rsa`) under the cover of a "read-only" tool.
_PATH_GUARDED = {"file", "cat", "grep"}


def _path_in_cache(p: str) -> bool:
    """Whether a path argument resolves inside the cache directory (blocks arbitrary file reads)."""
    base = cache_home().resolve()
    try:
        t = Path(p).expanduser()
        if not t.is_absolute():
            t = base / t
        t = t.resolve()
    except (OSError, RuntimeError, ValueError):
        return False
    return str(t).startswith(str(base) + os.sep) or t == base


def _strip_html(text: str) -> str:
    """Roughly strip HTML tags to obtain plain text."""
    text = re.sub(r"<script[\s\S]*?</script>", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"<style[\s\S]*?</style>", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"&amp;", "&", text)
    text = re.sub(r"&lt;", "<", text)
    text = re.sub(r"&gt;", ">", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def _agent_limits() -> tuple[bool, int, int]:
    """Read the agent tools' network limit config: (allow_private_urls, fetch_max_bytes, download_max_bytes)."""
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
        from . import fetch

        err = fetch.check_public_url(url)
        if err:
            return f"error: {err}"
    try:
        with make_client() as client:
            with client.stream("GET", url, follow_redirects=True) as resp:
                resp.raise_for_status()
                # bounded read: only read fetch_max bytes, to prevent oversized pages from exhausting memory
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
    """Download to the cache (agent whitelist tool entry point).

    Thin wrapper: the real logic is in fetch.download_to_cache (the unified download shared with adinstall);
    here it only translates the result into "text for the LLM" — the LLM needs to know whether the download
    succeeded and where it landed, while adinstall needs a Path result, so the two layers return different
    shapes but share the same core.
    """
    url = str(arg.get("url", "")).strip()
    dest = str(arg.get("dest", "")).strip()
    if not url:
        return "error: 缺少 url"
    from . import fetch

    allow_private, _, _ = _agent_limits()
    try:
        target = fetch.download_to_cache(url, dest, allow_private=allow_private)
    except fetch.DownloadError as e:
        return f"error: {e}"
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
    cwd = None
    if prog in _PATH_GUARDED:
        paths = [a for a in cmd[1:] if not a.startswith("-")]
        if prog == "grep" and paths:
            paths = paths[1:]  # first non-flag arg is the pattern, not a path
        for p in paths:
            if not _path_in_cache(p):
                return f"error: 路径参数 {p} 超出缓存目录"
        cwd = str(cache_home())
    try:
        timeout = int(arg.get("timeout", 30))
    except (TypeError, ValueError):
        timeout = 30
    result = run(cmd, timeout=timeout, cwd=cwd)
    if not result.ok:
        return f"error: {result.stderr.strip()[:200]}"
    return result.stdout[:3000] or "(无输出)"


def _write_script(arg: dict) -> str:
    path = str(arg.get("path", "")).strip()
    content = str(arg.get("content", ""))
    if not path:
        return "error: 缺少 path"
    from . import fetch

    target = fetch._safe_target(path)
    if target is None:
        return "error: 写入路径超出缓存目录"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return f"已写入 {target}"


def build_tools(ask_user: Callable[[dict], str] | None = None) -> dict[str, Tool]:
    """Construct the whitelist tool registry. When ask_user is None (default) that tool is not registered (reserved slot)."""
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
