from bropp.commands.adsearch import build_recon_prompt
from bropp.download_sources import _extract, match
from bropp.models import InstallTarget, Platform
from bropp.sources.github import parse_github_search
from bropp.sources.npm import parse_npm_search


def test_parse_npm_search():
    data = {
        "objects": [
            {
                "package": {
                    "name": "foo",
                    "version": "1.0",
                    "description": "desc",
                    "links": {"npm": "https://npmjs.com/package/foo"},
                }
            }
        ]
    }
    results = parse_npm_search(data)
    assert results[0]["name"] == "foo"
    assert results[0]["source"] == "npm"
    assert results[0]["url"] == "https://npmjs.com/package/foo"


def test_parse_npm_search_default_url():
    data = {"objects": [{"package": {"name": "bar", "version": "1.0", "description": "", "links": {}}}]}
    results = parse_npm_search(data)
    assert results[0]["url"] == "https://www.npmjs.com/package/bar"


def test_parse_github_search():
    data = {
        "items": [
            {
                "full_name": "owner/repo",
                "description": "d",
                "html_url": "https://github.com/owner/repo",
                "stargazers_count": 100,
            }
        ]
    }
    results = parse_github_search(data)
    assert results[0]["name"] == "owner/repo"
    assert results[0]["stars"] == 100
    assert results[0]["source"] == "github"


def test_match_known_sources():
    assert match("网易云音乐") is not None
    assert match("netease-cloud-music") is not None
    assert match("不存在的软件xyz") is None


def test_extract_dotted_path():
    data = {"data": {"downloadUrl": "https://x/a.exe"}}
    assert _extract(data, "data.downloadUrl") == "https://x/a.exe"
    assert _extract(data, "data.missing") == ""
    assert _extract({}, "a.b") == ""


def test_install_target_roundtrip():
    t = InstallTarget(
        name="foo",
        platform=Platform.WINE,
        upstream="https://x",
        asset_url="https://x/a.exe",
        version="1.0",
        deps_hint=["wine"],
        update_strategy="recheck",
    )
    t2 = InstallTarget.from_dict(t.to_dict())
    assert t2.name == "foo"
    assert t2.platform is Platform.WINE
    assert t2.asset_url == "https://x/a.exe"
    assert t2.deps_hint == ["wine"]


def test_build_recon_prompt():
    p = build_recon_prompt("网易云音乐")
    assert "网易云音乐" in p
    assert "platform" in p
    assert "asset_url" in p
    assert "web_search" in p
    assert "web_fetch" in p
    # 确定/模糊边界：不强求直链
    assert "不要硬猜 asset_url" in p
    assert "获取途径" in p
    # 占位符全部被替换
    assert "{{" not in p
