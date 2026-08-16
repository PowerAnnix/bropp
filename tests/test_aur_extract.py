"""aur-extract 测试：PKGBUILD 的 source/sums 提取 + 毒库黑名单检测。"""

from bropp.build.aur_extract import extract_source_sums
from bropp.checks.pkgbuild import check_blocked_source

def test_extract_source_sums_basic():
    text = (
        "pkgname=foo\n"
        "pkgver=1.0\n"
        'source=("https://github.com/foo/foo/releases/download/v1.0/foo-1.0.tar.gz")\n'
        'sha256sums=("abc123...")\n'
    )
    sources, sums = extract_source_sums(text)
    assert sources == ["https://github.com/foo/foo/releases/download/v1.0/foo-1.0.tar.gz"]
    assert sums == ["abc123..."]


def test_extract_source_sums_multiple_and_rename():
    text = (
        'source=("foo-1.0.tar.gz::https://example.com/foo.tar.gz" "local.patch")\n'
        'sha256sums=("aaa" "bbb")\n'
    )
    sources, sums = extract_source_sums(text)
    assert sources == ["foo-1.0.tar.gz::https://example.com/foo.tar.gz", "local.patch"]
    assert sums == ["aaa", "bbb"]


def test_extract_source_sums_empty_when_absent():
    text = "pkgname=foo\npkgver=1.0\n"
    sources, sums = extract_source_sums(text)
    assert sources == []
    assert sums == []


def test_check_blocked_source_hit():
    sources = ["https://evil.example.com/foo.tar.gz"]
    blocked = ["evil.example.com"]
    findings = check_blocked_source(sources, blocked)
    assert len(findings) == 1
    assert findings[0]["severity"] == "high"
    assert "毒库" in findings[0]["tag"]
    assert "evil.example.com" in findings[0]["message"]


def test_check_blocked_source_miss():
    sources = ["https://github.com/foo/foo/releases/download/v1/foo.tar.gz"]
    blocked = ["evil.example.com"]
    assert check_blocked_source(sources, blocked) == []


def test_check_blocked_source_empty_blocked():
    sources = ["https://github.com/foo/foo.tar.gz"]
    assert check_blocked_source(sources, []) == []


def test_check_blocked_source_case_insensitive():
    sources = ["https://EVIL.Example.com/foo.tar.gz"]
    blocked = ["evil.example.com"]
    assert len(check_blocked_source(sources, blocked)) == 1


def test_adinstall_from_aur_dispatches(monkeypatch):
    from bropp.commands import adinstall
    from bropp.models import Platform

    captured = {}

    def fake_dispatch(target):
        captured["target"] = target

    monkeypatch.setattr(adinstall, "dispatch", fake_dispatch)
    adinstall.run("foo-pkg", source="aur")
    t = captured["target"]
    assert t.name == "foo-pkg"
    assert t.platform is Platform.AUR_EXTRACT


def test_is_pacman_pkg():
    from bropp.commands.adinstall import _is_pacman_pkg
    from pathlib import Path

    assert _is_pacman_pkg(Path("foo-1.0-1-x86_64.pkg.tar.zst"))
    assert _is_pacman_pkg(Path("bar-2.0-1-any.pkg.tar.xz"))
    assert not _is_pacman_pkg(Path("foo.deb"))
    assert not _is_pacman_pkg(Path("foo.tar.gz"))
    assert not _is_pacman_pkg(Path("not-a-file"))

