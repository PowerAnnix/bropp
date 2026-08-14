import bropp.net as net


def test_proxy_url_and_env(monkeypatch):
    monkeypatch.setattr(net, "load", lambda: {"network": {"proxy": "http://127.0.0.1:7890"}})
    assert net.proxy_url() == "http://127.0.0.1:7890"
    env = net.subprocess_env()
    assert env["http_proxy"] == "http://127.0.0.1:7890"
    assert env["https_proxy"] == "http://127.0.0.1:7890"
    assert env["all_proxy"] == "http://127.0.0.1:7890"


def test_proxy_empty(monkeypatch):
    monkeypatch.setattr(net, "load", lambda: {})
    assert net.proxy_url() == ""
    assert net.subprocess_env() == {}
