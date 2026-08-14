from bropp.decide import decide, parse_source
from bropp.models import Source


def test_parse_source():
    assert parse_source("official") is Source.OFFICIAL
    assert parse_source("flatpak") is Source.FLATPAK
    assert parse_source("aur") is Source.AUR
    assert parse_source("bogus") is None


def test_decide_explicit_no_lookup(monkeypatch):
    # 显式指定时不查任何渠道
    assert decide("foo", explicit="flatpak") is Source.FLATPAK


def test_decide_explicit_invalid():
    assert decide("foo", explicit="bogus") is None


def test_decide_official_first(monkeypatch):
    monkeypatch.setattr("bropp.decide.official.is_available", lambda name: True)
    monkeypatch.setattr("bropp.decide.aur.info", lambda name: {"name": name})
    assert decide("foo") is Source.OFFICIAL


def test_decide_aur_fallback(monkeypatch):
    monkeypatch.setattr("bropp.decide.official.is_available", lambda name: False)
    monkeypatch.setattr("bropp.decide.aur.info", lambda name: {"name": name})
    assert decide("foo") is Source.AUR


def test_decide_not_found(monkeypatch):
    monkeypatch.setattr("bropp.decide.official.is_available", lambda name: False)
    monkeypatch.setattr("bropp.decide.aur.info", lambda name: None)
    assert decide("foo") is None
