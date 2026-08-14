from bropp.rank import rank, score


def test_exact_name_match_ranks_first():
    items = [
        {"name": "bob", "description": "A version manager for neovim"},
        {"name": "gvim", "description": "Vi Improved with GUI"},
        {"name": "vim", "description": "Vi Improved"},
        {"name": "neovim", "description": "Fork of Vim"},
    ]
    ranked = rank(items, "vim")
    assert ranked[0]["name"] == "vim"


def test_prefix_beats_substring():
    items = [
        {"name": "xxvim", "description": ""},
        {"name": "vim-plugin", "description": ""},
    ]
    ranked = rank(items, "vim")
    assert ranked[0]["name"] == "vim-plugin"


def test_word_boundary_beats_substring():
    items = [
        {"name": "xxvim", "description": ""},
        {"name": "awesome-vim", "description": ""},
    ]
    ranked = rank(items, "vim")
    assert ranked[0]["name"] == "awesome-vim"


def test_description_only_ranks_last():
    items = [
        {"name": "foo", "description": "the vim editor"},
        {"name": "vim", "description": "editor"},
        {"name": "editor-vim-tools", "description": "x"},
    ]
    ranked = rank(items, "vim")
    assert [it["name"] for it in ranked] == ["vim", "editor-vim-tools", "foo"]


def test_aur_votes_break_ties():
    items = [
        {"name": "foo-git", "description": "", "votes": 5},
        {"name": "foo-bin", "description": "", "votes": 100},
    ]
    ranked = rank(items, "foo")
    assert ranked[0]["name"] == "foo-bin"


def test_multiword_query():
    items = [
        {"name": "python", "description": ""},
        {"name": "python-json", "description": ""},
    ]
    ranked = rank(items, "python json")
    assert ranked[0]["name"] == "python-json"


def test_empty_query_sorts_alphabetically():
    items = [
        {"name": "b", "description": ""},
        {"name": "a", "description": ""},
    ]
    ranked = rank(items, "")
    assert [it["name"] for it in ranked] == ["a", "b"]


def test_score_is_case_insensitive():
    assert score("Vim", "", "VIM") > 0
    assert score("Vim", "", "vim") == score("vim", "", "vim")
