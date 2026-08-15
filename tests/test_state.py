from bropp.models import PackageRecord, Source, Verdict
from bropp.state import StateStore


def test_upsert_get_remove(tmp_path):
    s = StateStore(tmp_path / "state.json")
    s.upsert(PackageRecord(name="foo", source=Source.AUR, version="1.0"))
    assert s.get("foo").version == "1.0"
    s.remove("foo")
    assert s.get("foo") is None


def test_upsert_overwrites(tmp_path):
    s = StateStore(tmp_path / "state.json")
    s.upsert(PackageRecord(name="foo", source=Source.AUR, version="1.0"))
    s.upsert(PackageRecord(name="foo", source=Source.AUR, version="2.0", verdict=Verdict.SAFE))
    r = s.get("foo")
    assert r.version == "2.0"
    assert r.verdict is Verdict.SAFE


def test_list_all(tmp_path):
    s = StateStore(tmp_path / "state.json")
    s.upsert(PackageRecord(name="a", source=Source.AUR))
    s.upsert(PackageRecord(name="b", source=Source.OFFICIAL))
    assert {r.name for r in s.list_all()} == {"a", "b"}


def test_load_missing_returns_empty(tmp_path):
    s = StateStore(tmp_path / "nope.json")
    assert s.list_all() == []
    assert s.get("x") is None


def test_corrupt_json_tolerated(tmp_path):
    p = tmp_path / "state.json"
    p.write_text("{ 非法 json")
    s = StateStore(p)
    assert s.list_all() == []
    assert s.get("x") is None


def test_source_snapshot_roundtrip(tmp_path):
    s = StateStore(tmp_path / "state.json")
    snapshot = {"source": ["http://a/x.tar.gz"], "sha256sums": ["aaa"]}
    s.upsert(PackageRecord(name="foo", source=Source.AUR, source_snapshot=snapshot))
    r = s.get("foo")
    assert r.source_snapshot == snapshot


def test_legacy_record_without_snapshot(tmp_path):
    # 旧状态库记录（无 source_snapshot 字段）读取时回退为空 dict
    p = tmp_path / "state.json"
    p.write_text('{"version": 1, "packages": {"foo": {"name": "foo", "source": "aur"}}}')
    s = StateStore(p)
    r = s.get("foo")
    assert r.source_snapshot == {}
