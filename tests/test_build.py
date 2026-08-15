from bropp.build import detect_platform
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
from bropp.models import Platform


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
    assert detect_platform("foo.exe") is Platform.WINE
    assert detect_platform("foo.txt") is None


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
