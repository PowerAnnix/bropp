from bropp.sources.aur import parse_aur_info, parse_aur_search, parse_qm
from bropp.sources.flatpak import parse_flatpak_search
from bropp.sources.official import parse_pacman_search


def test_parse_qm_basic():
    text = "foo 1.0-1\nbar 2:3.0-2\n"
    assert parse_qm(text) == [("foo", "1.0-1"), ("bar", "2:3.0-2")]


def test_parse_qm_empty():
    assert parse_qm("") == []


def test_parse_qm_skips_blank_lines():
    text = "foo 1.0-1\n\nbar 3.0-2\n"
    assert parse_qm(text) == [("foo", "1.0-1"), ("bar", "3.0-2")]


def test_parse_pacman_search():
    text = (
        "extra/firefox 153.0.3-2 [已安装: 153.0.3-1]\n"
        "    Fast, Private & Safe Web Browser\n"
        "archlinuxcn/firefox-portable 1:153.0.4-1\n"
        "    Firefox sandboxed by portable\n"
    )
    results = parse_pacman_search(text)
    assert results[0]["name"] == "firefox"
    assert results[0]["repo"] == "extra"
    assert results[0]["version"] == "153.0.3-2"
    assert results[0]["description"].startswith("Fast")
    assert results[1]["name"] == "firefox-portable"
    assert results[1]["repo"] == "archlinuxcn"


def test_parse_flatpak_search():
    text = (
        "com.obsproject.Studio\tLive streaming and recording\n"
        "com.obsproject.Studio\tduplicate line\n"
        "org.foo.Bar\tAnother app\n"
    )
    results = parse_flatpak_search(text)
    # 去重
    assert len(results) == 2
    assert results[0]["name"] == "com.obsproject.Studio"


def test_parse_aur_search():
    data = {
        "results": [
            {
                "Name": "foo-git",
                "Version": "1.0-1",
                "Description": "A thing",
                "NumVotes": 3,
                "Popularity": 1.5,
                "Maintainer": "someone",
                "OutOfDate": None,
                "FirstSubmitted": 1603068230,
                "LastModified": 1765515783,
            }
        ]
    }
    results = parse_aur_search(data)
    assert results[0]["name"] == "foo-git"
    assert results[0]["votes"] == 3
    assert results[0]["out_of_date"] is False
    assert results[0]["first_submitted"] == 1603068230
    assert results[0]["last_modified"] == 1765515783


def test_parse_aur_info():
    data = {
        "results": [
            {
                "Name": "paru",
                "Version": "2.1.0-2",
                "Description": "Feature packed AUR helper",
                "NumVotes": 1200,
                "Popularity": 10.5,
                "Maintainer": "Morganamilo",
                "OutOfDate": None,
                "PackageBase": "paru",
                "URL": "https://github.com/Morganamilo/paru",
                "FirstSubmitted": 1603068230,
                "LastModified": 1765515783,
            }
        ]
    }
    info = parse_aur_info(data)
    assert info["name"] == "paru"
    assert info["votes"] == 1200
    assert info["out_of_date"] is False
    assert info["maintainer"] == "Morganamilo"
    assert info["package_base"] == "paru"


def test_parse_aur_info_empty():
    assert parse_aur_info({"results": []}) is None
