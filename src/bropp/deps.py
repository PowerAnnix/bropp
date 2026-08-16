"""Dependency ordering among AUR packages: topological sort to determine build order.

During update, if A depends on B (B is also an AUR package), B must be built before A, otherwise
`makepkg -si A` would fail because B cannot be found. Here only the dependency relationships "inside the outdated set"
are handled; dependencies outside the set (official repo packages / installed packages) are resolved by makepkg itself.
"""

from __future__ import annotations

from collections import deque


def build_order(packages: dict[str, list[str]]) -> list[str]:
    """Given {package name: [dependency package name list]}, return the build order (dependencies built first).

    - Only dependencies that exist inside packages are considered (external dependencies are left to makepkg);
    - self-dependencies and names not in packages are ignored;
    - on circular dependencies, the remaining nodes are appended in input order (degraded, not interrupted).
    """
    nodes = list(packages.keys())
    node_set = set(nodes)

    # prereq[name] = packages that name depends on and that are also in packages (must be built first)
    prereq: dict[str, set[str]] = {n: set() for n in nodes}
    for name, deps in packages.items():
        for d in deps:
            if d in node_set and d != name:
                prereq[name].add(d)

    # successors: succ[b] = packages that depend on b (only after b is built can these packages become ready)
    succ: dict[str, list[str]] = {n: [] for n in nodes}
    indegree = {n: len(prereq[n]) for n in nodes}
    for name in nodes:
        for b in prereq[name]:
            succ[b].append(name)

    queue = deque(n for n in nodes if indegree[n] == 0)
    order: list[str] = []
    while queue:
        n = queue.popleft()
        order.append(n)
        for m in succ[n]:
            indegree[m] -= 1
            if indegree[m] == 0:
                queue.append(m)

    if len(order) < len(nodes):
        order.extend(n for n in nodes if n not in order)
    return order
