from bropp.settings import (
    TIER_DANGER,
    SETTINGS,
    _toml_value,
    defaults,
    get_setting,
    sample_toml,
)


def test_defaults_has_expected_keys():
    cfg = defaults()
    assert cfg["language"] == "zh"
    assert cfg["sources"]["aur"] is True
    assert cfg["review"]["provider"] == ""
    assert cfg["network"]["timeout"] == 15.0
    assert cfg["build"]["max_retries"] == 3
    assert cfg["cli"]["flag_map"]["-Ss"] == "search"
    assert cfg["score"]["recommend_min"] == 75
    assert cfg["score"]["caution_min"] == 45


def test_defaults_are_independent():
    a = defaults()
    b = defaults()
    a["cli"]["flag_map"]["-S"] = "bogus"
    assert b["cli"]["flag_map"]["-S"] == "install"


def test_get_setting():
    s = get_setting("build.max_retries")
    assert s is not None and s.tier == "normal"
    assert get_setting("cli.flag_map").tier == TIER_DANGER
    assert get_setting("nope") is None


def test_toml_value():
    assert _toml_value("zh") == '"zh"'
    assert _toml_value(True) == "true"
    assert _toml_value(3) == "3"
    assert _toml_value(["a", "b"]) == '["a", "b"]'


def test_sample_toml_contains_keys():
    text = sample_toml()
    assert "[review]" in text
    assert "network" in text
    assert "档位：danger" in text
