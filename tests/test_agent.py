from bropp import fetch
from bropp.agent import (
    AgentResult,
    Tool,
    build_system_prompt,
    build_tools,
    parse_agent_output,
    run_agent,
)

# 下载/SSRF 内核已抽到 bropp.fetch，agent 的私有函数删除，测试直接指向 fetch
_check_public_url = fetch.check_public_url
_is_private_ip = fetch._is_private_ip
_safe_target = fetch._safe_target


class FakeLLM:
    def __init__(self, replies):
        self.replies = list(replies)  # [(content, tool_calls), ...]
        self.calls = []

    def chat_tools(self, messages, tools, temperature=None):
        self.calls.append(messages)
        return self.replies.pop(0) if self.replies else ("默认答案", [])


def _echo_tool():
    return Tool("echo", "回显", {}, lambda arg: f"echo:{arg}")


def _tool_call(name, arguments):
    return [{"id": "1", "type": "function", "function": {"name": name, "arguments": arguments}}]


def test_parse_agent_output_json():
    assert parse_agent_output('{"name": "foo"}') == {"name": "foo"}
    assert parse_agent_output('```json\n{"a": 1}\n```') == {"a": 1}


def test_parse_agent_output_invalid():
    assert parse_agent_output("这不是 JSON") is None
    assert parse_agent_output("") is None


def test_build_system_prompt_contains_goal():
    prompt = build_system_prompt({"echo": _echo_tool()}, "帮我查点东西")
    assert "帮我查点东西" in prompt
    assert "工具" in prompt


def test_tool_to_openai():
    t = _echo_tool()
    d = t.to_openai()
    assert d["type"] == "function"
    assert d["function"]["name"] == "echo"


def test_run_agent_immediate_answer():
    llm = FakeLLM([("直接完成", [])])
    r = run_agent(llm, "sys", {"echo": _echo_tool()})
    assert isinstance(r, AgentResult)
    assert r.answer == "直接完成"
    assert r.steps == 1
    assert r.aborted is False


def test_run_agent_tool_then_answer():
    llm = FakeLLM([("", _tool_call("echo", '{"k": "v"}')), ("搞定", [])])
    tools = {"echo": _echo_tool()}
    r = run_agent(llm, "sys", tools)
    assert r.answer == "搞定"
    assert r.steps == 2
    assert r.aborted is False


def test_run_agent_unknown_tool():
    llm = FakeLLM([("", _tool_call("nope", "{}")), ("x", [])])
    r = run_agent(llm, "sys", {"echo": _echo_tool()})
    assert r.answer == "x"
    assert any(
        "未知工具" in m["content"]
        for m in llm.calls[-1]
        if m.get("role") == "tool"
    )


def test_run_agent_max_steps():
    llm = FakeLLM([("", _tool_call("echo", "{}"))] * 100)
    r = run_agent(llm, "sys", {"echo": _echo_tool()}, max_steps=3)
    assert r.aborted is True
    assert r.steps == 3
    assert "最大步数" in r.answer


def test_run_agent_should_abort():
    llm = FakeLLM([("", _tool_call("echo", "{}"))] * 10)
    r = run_agent(llm, "sys", {"echo": _echo_tool()}, should_abort=lambda: True)
    assert r.aborted is True
    assert r.steps == 0


def test_run_agent_llm_error():
    class BoomLLM:
        def chat_tools(self, messages, tools, temperature=None):
            raise RuntimeError("网络炸了")

    r = run_agent(BoomLLM(), "sys", {"echo": _echo_tool()})
    assert r.aborted is True
    assert "LLM 调用失败" in r.answer


def test_safe_target_ok_and_escape():
    ok = _safe_target("foo/bar.txt")
    assert ok is not None
    assert ok.name == "bar.txt"
    assert _safe_target("../evil") is None
    assert _safe_target("../../etc/passwd") is None


def test_run_readonly_whitelist():
    t = build_tools()["run_readonly"]
    assert "不在只读白名单" in t.handler({"cmd": ["rm", "-rf", "/"]})
    assert "不是只读子命令" in t.handler({"cmd": ["pacman", "-S", "foo"]})


def test_run_readonly_path_guard(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    t = build_tools()["run_readonly"]
    assert "超出缓存目录" in t.handler({"cmd": ["cat", "/etc/shadow"]})
    assert "超出缓存目录" in t.handler({"cmd": ["file", "/home/u/.ssh/id_rsa"]})
    assert "超出缓存目录" in t.handler({"cmd": ["grep", "x", "/etc/passwd"]})
    assert "超出缓存目录" in t.handler({"cmd": ["cat", "../../../etc/passwd"]})


def test_write_script_path_escape_blocked(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    t = build_tools()["write_script"]
    assert "超出缓存目录" in t.handler({"path": "../evil", "content": "x"})


def test_build_tools_ask_user_reserved():
    tools = build_tools()
    assert "ask_user" not in tools
    tools_with_ask = build_tools(ask_user=lambda arg: "用户回答")
    assert "ask_user" in tools_with_ask
    assert tools_with_ask["ask_user"].handler({"question": "q"}) == "用户回答"


def test_is_private_ip():
    for ip in ("127.0.0.1", "10.0.0.1", "172.16.0.1", "192.168.1.1",
               "169.254.169.254", "0.0.0.0", "::1", "fe80::1", "fc00::1"):
        assert _is_private_ip(ip), ip
    for ip in ("8.8.8.8", "1.1.1.1", "2606:4700:4700::1111"):
        assert not _is_private_ip(ip), ip


def test_check_public_url_blocks_private():
    # IP 字面量无需 DNS，可直接验证；localhost 在解析前就被拦
    assert _check_public_url("http://127.0.0.1/x") is not None
    assert _check_public_url("http://169.254.169.254/latest/meta-data") is not None
    assert _check_public_url("http://[::1]/") is not None
    assert _check_public_url("http://localhost/x") is not None


def test_check_public_url_blocks_bad_scheme():
    assert _check_public_url("ftp://example.com/x") is not None
    assert _check_public_url("file:///etc/passwd") is not None


def test_check_public_url_allows_public_ip():
    assert _check_public_url("http://8.8.8.8/") is None


def test_check_public_url_allows_on_dns_failure(monkeypatch):
    # 解析失败放行：代理环境下本地直连 DNS 常失败，交给下游 httpx+代理处理
    import socket as socket_mod

    def boom(host, *args, **kwargs):
        raise socket_mod.gaierror("getaddrinfo failed")

    monkeypatch.setattr("bropp.fetch.socket.getaddrinfo", boom)
    assert _check_public_url("http://example.com/") is None
