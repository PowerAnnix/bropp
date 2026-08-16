"""fetch 模块测试：统一下载（SSRF 校验 / 大小上限 / 越界 / 代理）。

用 httpx.MockTransport 模拟响应，不发起真实网络请求；真实网络/代理/LLM
相关的实机验证项见 TESTS.md。
"""

from pathlib import Path

import httpx
import pytest

from bropp import fetch


def _mock_client(body: bytes, *, status: int = 200):
    """构造一个返回固定 body 的 httpx.Client（走 MockTransport）。"""

    def handler(request):
        return httpx.Response(status, content=body)

    return httpx.Client(transport=httpx.MockTransport(handler))


def test_download_to_cache_basic(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    monkeypatch.setattr(fetch, "make_client", lambda: _mock_client(b"hello world"))
    # 允许内网：绕过 SSRF 校验，聚焦下载本身
    p = fetch.download_to_cache("http://example.com/f.txt", allow_private=True)
    assert p.read_bytes() == b"hello world"
    assert p.parent == fetch.cache_home() / "downloads"


def test_download_to_cache_named_dest(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    monkeypatch.setattr(fetch, "make_client", lambda: _mock_client(b"x"))
    p = fetch.download_to_cache("http://example.com/a.bin", dest="sub/out.bin", allow_private=True)
    assert p.name == "out.bin"
    assert p.read_bytes() == b"x"


def test_download_to_cache_over_limit_deletes_file(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    monkeypatch.setattr(fetch, "make_client", lambda: _mock_client(b"0123456789"))
    # 上限 5 字节，body 10 字节 → 超限，且不应留下半截文件
    with pytest.raises(fetch.DownloadError, match="超过上限"):
        fetch.download_to_cache("http://example.com/big.bin", max_bytes=5, allow_private=True)
    # downloads/ 子目录下不应留下半截文件
    downloads = fetch.cache_home() / "downloads"
    leftovers = [p for p in downloads.iterdir() if p.is_file()] if downloads.exists() else []
    assert leftovers == []


def test_download_to_cache_blocks_private_url(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    with pytest.raises(fetch.DownloadError, match="内网"):
        fetch.download_to_cache("http://127.0.0.1/x", allow_private=False)


def test_download_to_cache_allows_private_when_enabled(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    monkeypatch.setattr(fetch, "make_client", lambda: _mock_client(b"ok"))
    p = fetch.download_to_cache("http://127.0.0.1/x", allow_private=True)
    assert p.read_bytes() == b"ok"


def test_download_to_cache_path_escape(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    with pytest.raises(fetch.DownloadError, match="超出缓存目录"):
        fetch.download_to_cache("http://example.com/x", dest="../../etc/passwd", allow_private=True)


def test_download_to_cache_http_error(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    monkeypatch.setattr(fetch, "make_client", lambda: _mock_client(b"nf", status=404))
    with pytest.raises(fetch.DownloadError):
        fetch.download_to_cache("http://example.com/nope", allow_private=True)


def test_check_public_url_rejects_bad_scheme():
    assert fetch.check_public_url("ftp://example.com/x") is not None
    assert fetch.check_public_url("file:///etc/passwd") is not None


def test_download_uses_proxy_env(tmp_path, monkeypatch):
    # 确认 make_client 读取的是 net.make_client（已带代理逻辑）；此处仅验证
    # 下载函数调用了 make_client，代理注入本身由 net.py 的测试覆盖。
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    called = {"n": 0}

    def fake_client():
        called["n"] += 1
        return _mock_client(b"ok")

    monkeypatch.setattr(fetch, "make_client", fake_client)
    fetch.download_to_cache("http://example.com/x", allow_private=True)
    assert called["n"] == 1
