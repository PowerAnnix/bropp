from bropp.websearch import _dedup, _official_score, parse_baidu, parse_bing


def test_parse_baidu():
    data = {
        "feed": {
            "entry": [
                {"title": "Arch Linux", "url": "https://archlinux.org/", "abs": "网站"},
                {"title": "", "url": "https://empty", "abs": ""},
                {"title": "GitHub", "url": "https://github.com/topics/arch-linux", "abs": "topic"},
            ]
        }
    }
    results = parse_baidu(data)
    assert len(results) == 2
    assert results[0]["title"] == "Arch Linux"
    assert results[0]["url"] == "https://archlinux.org/"
    assert results[0]["engine"] == "baidu"
    assert results[0]["content"] == "网站"


def test_parse_bing():
    xml = (
        "<rss><channel>"
        "<item><title>官网下载</title><link>https://music.163.com/download</link>"
        "<description>下载客户端</description></item>"
        "<item><title></title><link>https://x</link><description></description></item>"
        "<item><title>第三方</title><link>https://soft.example.com</link>"
        "<description>desc</description></item>"
        "</channel></rss>"
    )
    results = parse_bing(xml)
    assert len(results) == 2
    assert results[0]["title"] == "官网下载"
    assert results[0]["engine"] == "bing"
    assert results[0]["url"] == "https://music.163.com/download"


def test_parse_bing_invalid_xml():
    assert parse_bing("not xml") == []


def test_dedup():
    items = [
        {"url": "a", "title": "1"},
        {"url": "b", "title": "2"},
        {"url": "a", "title": "1-dup"},
    ]
    out = _dedup(items)
    assert len(out) == 2
    assert [r["url"] for r in out] == ["a", "b"]


def test_official_score_weights_official_words():
    official = {"title": "网易云音乐 官方下载", "content": "官网下载客户端"}
    thirdparty = {"title": "网易云音乐下载", "content": "华军软件园"}
    assert _official_score(official) > _official_score(thirdparty)
    assert _official_score(thirdparty) == 0


def test_official_score_title_beats_content():
    in_title = {"title": "官方下载 网易云", "content": ""}
    in_content = {"title": "网易云", "content": "官方下载"}
    assert _official_score(in_title) > _official_score(in_content)
