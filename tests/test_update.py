from bropp.commands.update import find_outdated, _hash
from bropp.models import PackageRecord, Source


def test_find_outdated():
    records = [
        PackageRecord(name="a", source=Source.AUR, version="1.0"),
        PackageRecord(name="b", source=Source.AUR, version="1.0"),
        PackageRecord(name="c", source=Source.OFFICIAL, version="1.0"),
    ]
    infos = {"a": {"version": "1.0"}, "b": {"version": "2.0"}, "c": {"version": "9.0"}}
    outdated = find_outdated(records, infos)
    names = {r.name for r, _ in outdated}
    # b 有更新；a 版本相同；c 是官方包被忽略
    assert names == {"b"}


def test_find_outdated_skips_missing_info():
    records = [PackageRecord(name="a", source=Source.AUR, version="1.0")]
    infos = {}
    assert find_outdated(records, infos) == []


def test_find_outdated_epoch():
    records = [PackageRecord(name="a", source=Source.AUR, version="1.0")]
    infos = {"a": {"version": "1:1.0"}}
    assert {r.name for r, _ in find_outdated(records, infos)} == {"a"}


def test_find_outdated_pkgrel():
    records = [PackageRecord(name="a", source=Source.AUR, version="1.0-1")]
    infos = {"a": {"version": "1.0-2"}}
    assert {r.name for r, _ in find_outdated(records, infos)} == {"a"}


def test_find_outdated_not_newer():
    # AUR 版本 <= 记录版本 → 不算 outdated（字符串 != 会在此误判）
    records = [PackageRecord(name="a", source=Source.AUR, version="1.0-2")]
    infos = {"a": {"version": "1.0-1"}}
    assert find_outdated(records, infos) == []


def test_hash_stable():
    assert _hash("pkgname=foo\n") == _hash("pkgname=foo\n")
    assert _hash("pkgname=foo\n") != _hash("pkgname=bar\n")
