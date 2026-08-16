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


def test_sample_toml_group_order():
    """锁定「常用 → 进阶 → 危险」的分组展示顺序，防止后续无意打乱。"""
    text = sample_toml()
    # 顺序断言：language/confirm → network → review → sources → ui → score → build → agent → cli
    order = ["language", "confirm", "[network]", "[review]", "[sources]", "[ui]", "[score]", "[build]", "[agent]", "[cli]"]
    positions = [text.index(marker) for marker in order]
    assert positions == sorted(positions)


def test_sample_toml_has_group_titles():
    text = sample_toml()
    assert "网络（国内访问" in text
    assert "LLM 审查引擎" in text
    assert "渠道开关" in text


def test_sample_toml_channel_priority_inside_sources():
    """channel_priority 已归入 [sources] 段，不再是裸顶层键。"""
    text = sample_toml()
    # key 已迁移到 sources 分组内
    assert "channel_priority" in defaults()["sources"]
    # 输出里 [sources] 段内应含 channel_priority，且它出现在 [sources] 之后、[ui] 之前
    src_pos = text.index("[sources]")
    ui_pos = text.index("[ui]")
    cp_pos = text.index("channel_priority")
    assert src_pos < cp_pos < ui_pos


def test_sample_toml_flag_map_inline():
    """cli.flag_map 应内联为 flag_map = { ... }，而非展开成 [cli.flag_map] 子段。"""
    text = sample_toml()
    assert "flag_map = {" in text
    assert "[cli.flag_map]" not in text
