from bropp.skills import load


def test_all_skills_loadable():
    for name in ("review_pkgbuild", "adsearch_recon", "build_bropbuild", "map_deps"):
        text = load(name)
        assert text.strip(), f"skill {name} 为空"
