"""AUR 包间依赖排序：拓扑排序，确定构建顺序。

update 时若 A 依赖 B（B 也是 AUR 包），必须先构建 B 再构建 A，否则
`makepkg -si A` 会因找不到 B 而失败。这里只处理「outdated 集合内部」的
依赖关系；集合外的依赖（官方仓库包 / 已安装包）由 makepkg 自行解析。
"""

from __future__ import annotations

from collections import deque


def build_order(packages: dict[str, list[str]]) -> list[str]:
    """给定 {包名: [依赖包名列表]}，返回构建顺序（被依赖的先构建）。

    - 只考虑 packages 内部存在的依赖（外部依赖交给 makepkg）；
    - 依赖自身、以及不在 packages 里的名字被忽略；
    - 有循环依赖时，剩余节点按输入顺序追加（降级，不中断）。
    """
    nodes = list(packages.keys())
    node_set = set(nodes)

    # prereq[name] = name 依赖、且也在 packages 里的包（需先构建）
    prereq: dict[str, set[str]] = {n: set() for n in nodes}
    for name, deps in packages.items():
        for d in deps:
            if d in node_set and d != name:
                prereq[name].add(d)

    # 后继：succ[b] = 依赖 b 的包（b 构建完后这些包才可能就绪）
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
