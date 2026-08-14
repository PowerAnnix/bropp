import json

import httpx

from bropp.llm import LLM, llm_from_config
from bropp.models import Verdict
from bropp.review.direct import DirectReviewer, extract_json, parse_verdict


def _mock_llm(response_text):
    def handler(request):
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": response_text}}]},
        )

    return LLM(
        base_url="https://example.com/v1",
        model="test-model",
        client=httpx.Client(transport=httpx.MockTransport(handler)),
    )


# --- 解析层 ---


def test_extract_json_plain():
    data = extract_json('{"verdict":"safe","confidence":0.9,"summary":"ok"}')
    assert data["verdict"] == "safe"


def test_extract_json_with_fence():
    text = '```json\n{"verdict":"suspicious"}\n```'
    assert extract_json(text)["verdict"] == "suspicious"


def test_extract_json_bad():
    assert extract_json("no json here") is None


def test_parse_verdict_safe():
    r = parse_verdict('{"verdict":"safe","confidence":0.85,"summary":"正常"}')
    assert r.verdict is Verdict.SAFE
    assert r.confidence == 0.85


def test_parse_verdict_unparseable():
    r = parse_verdict("random text")
    assert r.verdict is Verdict.UNKNOWN


# --- LLM 层 ---


def test_llm_complete_builds_openai_request():
    captured = {}

    def handler(request):
        captured["url"] = str(request.url)
        captured["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "hi"}}]},
        )

    llm = LLM(
        base_url="https://api.deepseek.com/v1",
        model="deepseek-chat",
        api_key="sk-123",
        client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    out = llm.complete("sys", "usr")
    assert out == "hi"
    assert captured["url"].endswith("/chat/completions")
    assert captured["body"]["model"] == "deepseek-chat"
    assert captured["body"]["messages"][0]["role"] == "system"
    assert captured["body"]["messages"][1]["content"] == "usr"


def test_llm_from_config_unset():
    assert llm_from_config({}) is None


def test_llm_from_config_set(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-1")
    cfg = {
        "review": {
            "provider": "deepseek",
            "model": "deepseek-chat",
            "api_key_env": "DEEPSEEK_API_KEY",
        },
        "network": {"proxy": ""},
    }
    llm = llm_from_config(cfg)
    assert llm is not None
    assert llm.model == "deepseek-chat"
    assert llm.api_key == "sk-1"


# --- 审查器 ---


def test_direct_reviewer_returns_safe():
    llm = _mock_llm('{"verdict":"safe","confidence":0.9,"summary":"正常"}')
    r = DirectReviewer(llm=llm).review(name="foo", content="pkgbase=foo")
    assert r.verdict is Verdict.SAFE
    assert r.confidence == 0.9


def test_direct_reviewer_not_configured():
    r = DirectReviewer(llm=None).review(name="foo", content="x")
    assert r.verdict is Verdict.UNKNOWN
