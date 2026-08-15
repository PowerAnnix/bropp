from bropp.deps import build_order


def test_build_order_no_deps():
    assert build_order({"a": [], "b": []}) == ["a", "b"]


def test_build_order_dependency_first():
    # a 依赖 b → b 先构建
    assert build_order({"a": ["b"], "b": []}) == ["b", "a"]


def test_build_order_transitive():
    # a -> b -> c
    order = build_order({"a": ["b"], "b": ["c"], "c": []})
    assert order.index("c") < order.index("b") < order.index("a")


def test_build_order_ignores_external_deps():
    # b 依赖不在集合里的官方包 → 不影响排序
    assert build_order({"a": ["b"], "b": ["ext"]}) == ["b", "a"]


def test_build_order_self_and_missing_ignored():
    assert build_order({"a": ["a", "missing"]}) == ["a"]


def test_build_order_cycle_degrades():
    # 环 a<->b：降级不中断，仍输出全部节点
    assert sorted(build_order({"a": ["b"], "b": ["a"]})) == ["a", "b"]
