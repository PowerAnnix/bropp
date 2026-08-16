"""GitHub 仓库搜索 + release 最新版探测：确定性候选来源。"""

from __future__ import annotations

from ..net import make_client, subprocess_env
from ..util import run
from ..version import vercmp


def parse_github_search(data: dict) -> list[dict]:
    """解析 GitHub search API 响应，返回 [{name, description, url, stars, source}]。"""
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
    """按关键词搜索 GitHub 仓库（按 stars 排序）；网络/协议错误抛异常。"""
    with make_client(timeout=timeout) as client:
        resp = client.get(
            "https://api.github.com/search/repositories",
            params={"q": term, "sort": "stars", "per_page": "20"},
        )
        resp.raise_for_status()
        return parse_github_search(resp.json())


def parse_tags(ls_remote_output: str) -> list[str]:
    """解析 `git ls-remote --tags` 输出，返回纯版本号列表（去 refs/tags/ 前缀、去 ^ 注解指针、去 v 前缀）。

    例：`refs/tags/v1.2.3` → `1.2.3`；`refs/tags/v1.2.3^{}` → 过滤（注解 tag 的提交指针）。
    """
    tags: list[str] = []
    for line in ls_remote_output.splitlines():
        # 每行形如 "<sha>\trefs/tags/<name>"，取 tab 后的 ref
        if "\t" not in line:
            continue
        ref = line.split("\t", 1)[1].strip()
        if not ref.startswith("refs/tags/"):
            continue
        name = ref[len("refs/tags/"):]
        if name.endswith("^{}"):
            continue  # 注解 tag 的底层 commit 指针，跳过
        # 去 v 前缀，便于 vercmp 比较
        if name.startswith("v") and len(name) > 1 and name[1].isdigit():
            name = name[1:]
        if name:
            tags.append(name)
    return tags


def latest_tag(owner_repo: str, timeout: int = 60) -> str | None:
    """用 `git ls-remote --tags` 拿仓库所有 tag，返回最新版本号（已去 v 前缀）。

    优先用 git 而非 GitHub API（API 匿名限流 60 次/小时，ls-remote 不限流）。
    返回 None 表示探测失败（网络错误 / 无 tag / 非法仓库）。

    注意：当前 `.BROPUPDATE` 脚本用 bash `sort -V` 自行判断（见 build_source.
    render_bropupdate_tarball），本函数暂未被 update 流程调用——它是「版本判断
    Python 化」的预留实现（vercmp 语义比较比 sort -V 严谨），将来若要把更新
    判断从 bash 迁回 Python（统一用 vercmp），直接复用即可。
    """
    url = f"https://github.com/{owner_repo}"
    result = run(["git", "ls-remote", "--tags", url], timeout=timeout, env=subprocess_env())
    if not result.ok:
        return None
    tags = parse_tags(result.stdout)
    if not tags:
        return None
    # 用 Arch 语义版本比较找最大者
    latest = tags[0]
    for t in tags[1:]:
        if vercmp(t, latest) > 0:
            latest = t
    return latest


def latest_release(owner_repo: str, timeout: int = 60) -> str | None:
    """GitHub release 的最新版本号（等价 latest_tag，语义化命名）。

    GitHub 的 release 与 tag 一一对应（release 基于 tag），故用 ls-remote 拿
    最新 tag 即是最新 release 版本。
    """
    return latest_tag(owner_repo, timeout=timeout)

