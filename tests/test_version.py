from bropp.version import vercmp


def test_vercmp_equal():
    assert vercmp("1.0", "1.0") == 0
    assert vercmp("1.0-1", "1.0-1") == 0


def test_vercmp_pkgver():
    assert vercmp("1.0", "2.0") == -1
    assert vercmp("2.0", "1.0") == 1
    # 数字段按数值比较，10 > 9
    assert vercmp("1.0.9", "1.0.10") == -1
    assert vercmp("1.0.10", "1.0.9") == 1


def test_vercmp_pkgrel():
    assert vercmp("1.0-1", "1.0-2") == -1
    # 字典序会判错：1.0-10 与 1.0-9，数值比较才对
    assert vercmp("1.0-10", "1.0-9") == 1


def test_vercmp_epoch():
    assert vercmp("1:1.0", "1.0") == 1
    assert vercmp("1.0", "1:1.0") == -1


def test_vercmp_prerelease():
    # 1.0rc1 比 1.0 大（非数字段继续比较）
    assert vercmp("1.0rc1", "1.0") == 1


def test_vercmp_pkgrel_vs_no_pkgrel():
    assert vercmp("1.0", "1.0-1") == -1
    assert vercmp("1.0-1", "1.0") == 1


def test_vercmp_rc_is_not_pkgrel():
    # 1.0-rc1 的 rc1 不是纯数字 pkgrel，整体应视为 pkgver
    assert vercmp("1.0-rc1", "1.0") == 1
