from bropp import fetch
from bropp.build import _ensure_local, detect_platform
from bropp.build.build_source import (
    clean_bropbuild,
    clone_source,
    detect_build_system,
    git_version,
    is_git_url,
    split_filename,
)
from bropp.build.convert_deb import (
    builtin_map,
    parse_control,
    parse_depends_field,
    render_bropbuild,
    split_deb_version,
)
from bropp.build.convert_npm import (
    npm_to_pkgname,
    parse_package_json,
    render_bropbuild as render_bropbuild_npm,
    sanitize_npm_version,
)
from bropp.models import InstallTarget, Platform


def test_parse_control():
    text = (
        "Package: foo\n"
        "Version: 1.2.3-1\n"
        "Description: short desc\n"
        " longer description\n"
        " second line\n"
        "Depends: libc6 (>= 2.34), libssl3\n"
    )
    c = parse_control(text)
    assert c["Package"] == "foo"
    assert c["Version"] == "1.2.3-1"
    assert c["Description"] == "short desc\nlonger description\nsecond line"
    assert c["Depends"] == "libc6 (>= 2.34), libssl3"


def test_parse_depends_field():
    assert parse_depends_field("libc6 (>= 2.34), libssl3, foo | bar") == [
        "libc6",
        "libssl3",
        "foo",
    ]
    assert parse_depends_field("") == []
    assert parse_depends_field("foo:any, bar") == ["foo", "bar"]


def test_builtin_map():
    assert builtin_map(["libc6", "libssl3", "unknown-lib"]) == {
        "libc6": "glibc",
        "libssl3": "openssl",
    }


def test_split_deb_version():
    assert split_deb_version("1:2.0-1") == ("1", "2.0", "1")
    assert split_deb_version("2.0-1") == (None, "2.0", "1")
    assert split_deb_version("2.0") == (None, "2.0", "1")


def test_render_bropbuild():
    b = render_bropbuild("foo", "1.2.3-1", 'A "desc"', ["glibc", "openssl"], "foo.deb")
    assert "pkgname=foo" in b
    assert "pkgver=1.2.3" in b
    assert "pkgrel=1" in b
    assert "depends=('glibc' 'openssl')" in b
    assert 'source=("foo.deb")' in b
    assert "ar x" in b
    assert "tar -xf data.tar.*" in b
    assert "A 'desc'" in b  # 引号转义


def test_render_bropbuild_epoch():
    b = render_bropbuild("foo", "1:2.0-1", "", [], "foo.deb")
    assert "epoch=1" in b
    assert "pkgver=2.0" in b


def test_detect_platform():
    assert detect_platform("foo.deb") is Platform.CONVERT_DEB
    assert detect_platform("foo.tgz") is Platform.CONVERT_NPM
    assert detect_platform("foo.tar.gz") is Platform.BUILD_SOURCE
    assert detect_platform("foo.zip") is Platform.BUILD_SOURCE
    assert detect_platform("foo.exe") is Platform.WINE
    assert detect_platform("foo.txt") is None


def test_split_filename():
    assert split_filename("foo-1.2.3.tar.gz") == ("foo", "1.2.3")
    assert split_filename("foo_2.0.tar.xz") == ("foo", "2.0")
    assert split_filename("bar.zip") == ("bar", "1.0")


def test_detect_build_system(tmp_path):
    assert detect_build_system(tmp_path) == "unknown"
    (tmp_path / "CMakeLists.txt").write_text("")
    assert detect_build_system(tmp_path) == "cmake"


def test_clean_bropbuild():
    assert clean_bropbuild("```\npkgname=foo\n```") == "pkgname=foo"
    assert clean_bropbuild("pkgname=foo") == "pkgname=foo"


def test_parse_package_json():
    assert parse_package_json('{"name": "lodash", "version": "4.17.21"}') == {
        "name": "lodash",
        "version": "4.17.21",
    }
    assert parse_package_json("not json") == {}


def test_npm_to_pkgname():
    assert npm_to_pkgname("lodash") == "nodejs-lodash"
    assert npm_to_pkgname("@babel/core") == "nodejs-babel-core"


def test_sanitize_npm_version():
    assert sanitize_npm_version("1.0.0") == "1.0.0"
    assert sanitize_npm_version("1.0.0-beta.1") == "1.0.0_beta.1"


def test_render_bropbuild_npm():
    b = render_bropbuild_npm("nodejs-lodash", "4.17.21", "Lodash", "lodash.tgz")
    assert "pkgname=nodejs-lodash" in b
    assert "pkgver=4.17.21" in b
    assert "depends=('nodejs')" in b
    assert 'source=("lodash.tgz")' in b
    assert "/usr/lib/node_modules/nodejs-lodash" in b


def test_ensure_local_passthrough_local_path():
    # 本地路径（非 http(s)）应原样透传，不触发下载
    t = InstallTarget(name="foo", platform=Platform.CONVERT_DEB, asset_url="/tmp/foo.deb")
    out = _ensure_local(t)
    assert out is t
    assert t.asset_url == "/tmp/foo.deb"


def test_ensure_local_downloads_http_url(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))

    def fake_download(url, max_bytes=None):
        return fetch.cache_home() / "downloads" / "foo.deb"

    monkeypatch.setattr(fetch, "download_to_cache", fake_download)
    t = InstallTarget(
        name="foo",
        platform=Platform.CONVERT_DEB,
        asset_url="https://example.com/foo.deb",
    )
    out = _ensure_local(t)
    assert out is t
    assert t.asset_url.startswith(str(tmp_path))  # 已替换为本地绝对路径


def test_ensure_local_download_failure_returns_none(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))

    def boom(url, max_bytes=None):
        raise fetch.DownloadError("网络错误")

    monkeypatch.setattr(fetch, "download_to_cache", boom)
    t = InstallTarget(name="foo", platform=Platform.CONVERT_DEB, asset_url="https://example.com/foo.deb")
    assert _ensure_local(t) is None


# ── build-source git 上游 ──

def test_is_git_url_true_cases():
    # git 专属协议 / .git 结尾 / 知名托管平台 owner/repo 形态
    assert is_git_url("git@github.com:user/repo.git")
    assert is_git_url("ssh://git@github.com/user/repo.git")
    assert is_git_url("git://github.com/user/repo")
    assert is_git_url("https://github.com/user/repo")
    assert is_git_url("https://github.com/user/repo.git")
    assert is_git_url("https://gitlab.com/user/repo")
    assert is_git_url("https://gitee.com/user/repo")


def test_is_git_url_false_cases():
    # 宁可漏判、不可误判：普通 http 下载地址 / 本地路径 / 空串都不算 git
    assert not is_git_url("https://example.com/foo.tar.gz")
    assert not is_git_url("https://github.com/user/repo/releases/download/v1/foo.tar.gz")
    assert not is_git_url("/tmp/foo.tar.gz")
    assert not is_git_url("")
    assert not is_git_url("foo")


def test_git_version_fallback_chain(monkeypatch, tmp_path):
    # 模拟 git describe 失败 → 回退到 rev-parse；两者都失败 → 固定 1.0
    from bropp.util import CmdResult

    def fake_run(cmd, cwd=None, timeout=30):
        if cmd[0] == "git" and "describe" in cmd:
            return CmdResult(128, "", "fatal: no tags")
        if cmd[0] == "git" and "rev-parse" in cmd:
            return CmdResult(0, "abc1234\n", "")
        return CmdResult(0, "", "")

    monkeypatch.setattr("bropp.build.build_source.run", fake_run)
    assert git_version(tmp_path) == "abc1234"


def test_git_version_ultimate_fallback(monkeypatch, tmp_path):
    from bropp.util import CmdResult

    def fake_run(cmd, cwd=None, timeout=30):
        return CmdResult(128, "", "error")

    monkeypatch.setattr("bropp.build.build_source.run", fake_run)
    assert git_version(tmp_path) == "1.0"


def test_clone_source_passes_depth_and_env(monkeypatch, tmp_path):
    # 验证 clone_source 构造了 --depth 参数、走了代理 env、返回成功
    from bropp.util import CmdResult

    captured = {}

    def fake_run(cmd, timeout=30, env=None):
        captured["cmd"] = cmd
        captured["env"] = env
        return CmdResult(0, "", "")

    monkeypatch.setattr("bropp.build.build_source.run", fake_run)
    monkeypatch.setattr("bropp.build.build_source.subprocess_env", lambda: {"https_proxy": "http://p"})

    ok, err = clone_source("https://github.com/u/r", tmp_path / "r", depth=2)
    assert ok is True
    assert captured["cmd"][0] == "git"
    assert "--depth" in captured["cmd"]
    assert "2" in captured["cmd"]
    assert captured["env"] == {"https_proxy": "http://p"}


def test_clone_source_failure(monkeypatch, tmp_path):
    from bropp.util import CmdResult

    monkeypatch.setattr(
        "bropp.build.build_source.run",
        lambda *a, **k: CmdResult(128, "", "fatal: not found"),
    )
    ok, err = clone_source("https://github.com/u/r", tmp_path / "r")
    assert ok is False
    assert "not found" in err
