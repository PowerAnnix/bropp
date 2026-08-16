"""GitHub repository search + latest release probing: deterministic candidate source."""

from __future__ import annotations

from ..net import make_client, subprocess_env
from ..util import run
from ..version import vercmp


def parse_github_search(data: dict) -> list[dict]:
    """Parse GitHub search API response, returning [{name, description, url, stars, source}]."""
    results: list[dict] = []
    for it in data.get("items", []):
        results.append(
            {
                "name": it.get("full_name", ""),
                "description": (it.get("description") or "").strip(),
                "url": it.get("html_url", ""),
                "stars": it.get("stargazers_count", 0),
                "source": "github",
            }
        )
    return results


def search(term: str, timeout: float | None = None) -> list[dict]:
    """Search GitHub repositories by keyword (sorted by stars); raise on network/protocol errors."""
    with make_client(timeout=timeout) as client:
        resp = client.get(
            "https://api.github.com/search/repositories",
            params={"q": term, "sort": "stars", "per_page": "20"},
        )
        resp.raise_for_status()
        return parse_github_search(resp.json())


def parse_tags(ls_remote_output: str) -> list[str]:
    """Parse `git ls-remote --tags` output, returning a list of pure version numbers (stripping the refs/tags/ prefix, the ^ annotation pointer, and the v prefix).

    Example: `refs/tags/v1.2.3` -> `1.2.3`; `refs/tags/v1.2.3^{}` -> filtered (the commit pointer of an annotated tag).
    """
    tags: list[str] = []
    for line in ls_remote_output.splitlines():
        # Each line looks like "<sha>\trefs/tags/<name>", take the ref after the tab
        if "\t" not in line:
            continue
        ref = line.split("\t", 1)[1].strip()
        if not ref.startswith("refs/tags/"):
            continue
        name = ref[len("refs/tags/"):]
        if name.endswith("^{}"):
            continue  # underlying commit pointer of an annotated tag, skip
        # Strip the v prefix for vercmp comparison
        if name.startswith("v") and len(name) > 1 and name[1].isdigit():
            name = name[1:]
        if name:
            tags.append(name)
    return tags


def latest_tag(owner_repo: str, timeout: int = 60) -> str | None:
    """Use `git ls-remote --tags` to get all tags of a repository, returning the latest version number (v prefix already stripped).

    Prefer git over the GitHub API (the API has anonymous rate limiting of 60/hour, while ls-remote is not rate limited).
    Returns None to indicate probing failure (network error / no tags / invalid repository).

    Note: the current `.BROPUPDATE` script uses bash `sort -V` to decide on its own (see
    build_source.render_bropupdate_tarball). This function is not yet called by the update
    flow — it is a reserved implementation for "porting version determination to Python"
    (vercmp semantic comparison is more rigorous than sort -V). In the future, if the update
    determination is migrated from bash back to Python (using vercmp uniformly), just reuse it directly.
    """
    url = f"https://github.com/{owner_repo}"
    result = run(["git", "ls-remote", "--tags", url], timeout=timeout, env=subprocess_env())
    if not result.ok:
        return None
    tags = parse_tags(result.stdout)
    if not tags:
        return None
    # Use Arch semantic version comparison to find the greatest one
    latest = tags[0]
    for t in tags[1:]:
        if vercmp(t, latest) > 0:
            latest = t
    return latest


def latest_release(owner_repo: str, timeout: int = 60) -> str | None:
    """The latest version number of a GitHub release (equivalent to latest_tag, semantic naming).

    GitHub releases correspond one-to-one with tags (a release is based on a tag), so
    fetching the latest tag via ls-remote gives the latest release version.
    """
    return latest_tag(owner_repo, timeout=timeout)

