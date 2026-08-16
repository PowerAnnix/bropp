import subprocess

from bropp.sources.aur import fetch_repo, parse_aur_info, parse_aur_search, parse_qm
from bropp.sources.flatpak import parse_flatpak_search
from bropp.sources.github import latest_tag, parse_tags
from bropp.sources.official import parse_pacman_q, parse_pacman_search
from bropp.util import CmdResult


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


def test_parse_pacman_q():
    assert parse_pacman_q("foo 1.0-1\n") == "1.0-1"
    assert parse_pacman_q("bar 2:3.0-2\n") == "2:3.0-2"
    assert parse_pacman_q("") == ""
    assert parse_pacman_q("noversion\n") == ""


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


# --- fetch_repo（git 增量拉取） ---


def _git(repo, *args):
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


def _commit(repo, msg):
    subprocess.run(
        ["git", "-C", str(repo), "-c", "user.email=a@b.c", "-c", "user.name=x", "commit", "-qm", msg],
        check=True,
        capture_output=True,
    )


def test_fetch_repo_clone_then_incremental(tmp_path):
    remote = tmp_path / "remote" / "foo.git"
    remote.mkdir(parents=True)
    _git(remote, "init", "-q")
    (remote / "PKGBUILD").write_text("pkgver=1\n")
    _git(remote, "add", ".")
    _commit(remote, "v1")

    git_base = "file://" + str(tmp_path / "remote")
    dest = tmp_path / "cache" / "foo"

    # 首次：clone
    ok, err = fetch_repo("foo", git_base, dest)
    assert ok, err
    assert (dest / "PKGBUILD").read_text() == "pkgver=1\n"

    # 远程更新后：走增量 pull，缓存不被删除重建
    (remote / "PKGBUILD").write_text("pkgver=2\n")
    _git(remote, "add", ".")
    _commit(remote, "v2")

    ok, err = fetch_repo("foo", git_base, dest)
    assert ok, err
    assert (dest / "PKGBUILD").read_text() == "pkgver=2\n"


def test_fetch_repo_falls_back_to_clone_on_pull_failure(tmp_path, monkeypatch):
    import bropp.sources.aur as aur_mod

    dest = tmp_path / "cache" / "foo"
    (dest / ".git").mkdir(parents=True)  # 已存在，会走 pull 分支

    calls = []

    def fake_run(cmd, env=None):
        calls.append(cmd)
        if "pull" in cmd:
            return CmdResult(1, "", "not a fast-forward")
        if "clone" in cmd:
            return CmdResult(0, "", "")
        return CmdResult(0, "", "")

    monkeypatch.setattr(aur_mod, "run", fake_run)
    ok, _ = fetch_repo("foo", "https://aur.example", dest)
    assert ok
    assert any("pull" in c for c in calls)
    assert any("clone" in c for c in calls)


# --- github release 最新版探测 ---


def test_parse_tags_strips_prefixes_and_pointers():
    out = (
        "abc\trefs/tags/v1.2.3\n"
        "def\trefs/tags/v1.2.3^{}\n"      # 注解 tag 指针，跳过
        "ghi\trefs/tags/v2.0.0\n"
        "jkl\trefs/tags/0.9\n"            # 无 v 前缀
        "mno\trefs/heads/main\n"          # 非 tag，跳过
    )
    assert parse_tags(out) == ["1.2.3", "2.0.0", "0.9"]


def test_parse_tags_empty():
    assert parse_tags("") == []


def test_latest_tag_uses_vercmp(monkeypatch):
    import bropp.sources.github as gh

    def fake_run(cmd, timeout=60, env=None):
        return CmdResult(0, "a\trefs/tags/v1.2.3\nb\trefs/tags/v1.10.0\nc\trefs/tags/v1.9.0\n", "")

    monkeypatch.setattr(gh, "run", fake_run)
    # 语义比较：1.10.0 > 1.9.0 > 1.2.3
    assert latest_tag("owner/repo") == "1.10.0"


def test_latest_tag_none_on_failure(monkeypatch):
    import bropp.sources.github as gh

    monkeypatch.setattr(gh, "run", lambda *a, **k: CmdResult(128, "", "error"))
    assert latest_tag("owner/repo") is None
