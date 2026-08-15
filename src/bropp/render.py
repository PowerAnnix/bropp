"""报告渲染：无框输出，仿 pacman 的标记风格。

标记约定（与 pacman / makepkg 对齐）：
- "::"        阶段/状态标题（粗体蓝）
- "->"        操作细节/子项（列表类输出如 -Ss/-Qi 不用 ->）
- "warning:"  警告（黄）
- "error:"    错误（红）
所有动态文本做转义，防 markup 注入。
"""

from __future__ import annotations

from rich.console import Console
from rich.markup import escape

from .score import suggestion_label, suggestion_label_en

console = Console()

_CHANNEL_LABEL = {
    "official": "官方仓库",
    "flatpak": "Flatpak",
    "aur": "AUR",
    "converted": "转换包",
    "built": "自编译",
}

_SEVERITY_COLOR = {
    "high": "red",
    "medium": "yellow",
    "low": "cyan",
    "info": "dim",
}

_VERDICT_COLOR = {
    "safe": "green",
    "suspicious": "red",
    "unknown": "yellow",
}

_SUGGESTION_COLOR = {
    "recommend": "green",
    "caution": "yellow",
    "avoid": "red",
}

_TAG_COLOR = {
    "孤儿": "yellow",
    "0票": "yellow",
    "低票": "dim",
    "过时": "yellow",
    "新近领养": "red",
    "无信息": "red",
}


def _s(value: object) -> str:
    """转义后返回字符串，防 markup 注入。"""
    return escape(str(value))


def phase(msg: str) -> None:
    """:: 阶段/状态标题（粗体蓝）。"""
    console.print(f"[bold blue]::[/bold blue] {_s(msg)}")


def detail(msg: str) -> None:
    """-> 操作细节/子项。"""
    console.print(f"  -> {_s(msg)}")


def warn(msg: str) -> None:
    console.print(f"[yellow]warning:[/yellow] {_s(msg)}")


def error(msg: str) -> None:
    console.print(f"[red]error:[/red] {_s(msg)}")


def render_inventory(items: list[dict]) -> None:
    """渲染 AUR 包盘点结果（列表，仿 -Qm，无 ->）。"""
    phase("AUR 包盘点（pacman -Qm）")
    for it in items:
        line = f"  [cyan]{_s(it['name'])}[/cyan] {_s(it['version'])}"
        if it["official"]:
            line += "  [green]（官方仓库有同名包，可迁移）[/green]"
        console.print(line)


def render_search(
    groups: dict[str, list[dict]],
    query: str,
    errors: dict[str, str] | None = None,
    max_rows: int = 50,
) -> None:
    """渲染多源搜索结果（仿 -Ss，无 ->）。"""
    errors = errors or {}
    phase(f"搜索 {query}")
    for channel, items in groups.items():
        label = _CHANNEL_LABEL.get(channel, channel)
        console.print(f"\n[bold]{label}:[/bold]")
        if channel in errors:
            warn(f"搜索失败：{errors[channel]}")
            continue
        if not items:
            console.print("  [dim]（无结果）[/dim]")
            continue
        if channel == "aur" and any("score" in it for it in items):
            console.print(
                "  [dim]（评分为元数据层：votes/热度/孤儿/过时/新近领养，未含 PKGBUILD 与 AI 审查）[/dim]"
            )
        for it in items[:max_rows]:
            if channel == "official":
                head = (
                    f"[green]{_s(it['repo'])}[/green]/[cyan]{_s(it['name'])}[/cyan]"
                    f" {_s(it.get('version', ''))}"
                )
            elif channel == "aur":
                head = (
                    f"[magenta]aur[/magenta]/[cyan]{_s(it['name'])}[/cyan]"
                    f" {_s(it.get('version', ''))}"
                )
                # 人气段：[+票数 ~热度]
                votes = it.get("votes", 0)
                popularity = it.get("popularity", 0.0)
                head += f" [dim][+{_s(votes)} ~{_s(f'{popularity:.2f}')}][/dim]"
                # 安全段：[Recommended/Warning/Dangerous: score scores]
                score = it.get("score")
                if score is not None:
                    scolor = _SUGGESTION_COLOR.get(score.suggestion.value, "yellow")
                    head += (
                        f" [{scolor}]{suggestion_label_en(score.suggestion)}:"
                        f" {score.score} scores[/{scolor}]"
                    )
                # 标签段：[低票] [过时] [新近领养] ...
                for f in it.get("findings", []):
                    tag = f.get("tag")
                    if tag:
                        color = _TAG_COLOR.get(tag, "yellow")
                        head += f" [{color}]{_s(tag)}[/{color}]"
            else:  # flatpak
                head = f"[blue]flatpak[/blue]/[cyan]{_s(it['name'])}[/cyan]"
            console.print(f"  {head}")
            desc = (it.get("description") or "").strip().replace("\n", " ")
            if desc:
                console.print(f"      [dim]{_s(desc)}[/dim]")
        if len(items) > max_rows:
            console.print(f"  [dim]...（仅显示前 {max_rows} 条，共 {len(items)} 条）[/dim]")


def _render_score(result, prefix: str = "  -> ") -> None:
    """渲染综合评分与建议等级。"""
    color = _SUGGESTION_COLOR.get(result.suggestion.value, "yellow")
    console.print(
        f"{prefix}评分 [{color}]{result.score}[/{color}]"
        f" · 建议 [{color}]{_s(suggestion_label(result.suggestion))}[/{color}]"
    )
    for reason in result.reasons:
        console.print(f"      [dim]{_s(reason)}[/dim]")


def render_install_report(
    name: str,
    info: dict | None,
    findings: list[dict],
    review,
    score=None,
) -> None:
    """渲染安装审查报告（AUR 路径）。"""
    phase(f"安装审查报告：{name}")
    if info:
        maintainer = info.get("maintainer") or "（孤儿）"
        detail(
            f"版本 {info.get('version', '')} | 维护者 {maintainer}"
            f" | {info.get('votes', 0)} 票"
        )
    console.print()

    phase("确定性检查")
    if findings:
        for f in findings:
            color = _SEVERITY_COLOR.get(f.get("severity", "info"), "dim")
            console.print(f"  -> [{color}]{_s(f['message'])}[/{color}]")
    else:
        console.print("  -> [green]未发现异常[/green]")
    console.print()

    phase("AI 审查")
    vcolor = _VERDICT_COLOR.get(review.verdict.value, "yellow")
    console.print(
        f"  -> [{vcolor}]{_s(review.verdict.value)}[/{vcolor}]"
        f"（置信度 {review.confidence:.2f}）"
    )
    if review.summary:
        console.print(f"  -> {_s(review.summary)}")

    if score is not None:
        console.print()
        phase("综合评分")
        _render_score(score)


def render_status(records, installed_check) -> None:
    """渲染状态库总览（按 source 分组，标出系统漂移）。"""
    phase("状态库")
    if not records:
        console.print("  -> [dim]（空）[/dim]")
        return
    groups: dict[str, list] = {}
    for r in records:
        groups.setdefault(r.source.value, []).append(r)
    for source in ("official", "flatpak", "aur", "converted", "built"):
        items = groups.get(source, [])
        if not items:
            continue
        label = _CHANNEL_LABEL.get(source, source)
        console.print(f"\n[bold]{label}:[/bold]（{len(items)}）")
        for r in items:
            mark = "" if installed_check(r) else "  [red]（系统已卸载）[/red]"
            vcolor = _VERDICT_COLOR.get(r.verdict.value, "yellow")
            console.print(
                f"  [cyan]{_s(r.name)}[/cyan] {_s(r.version)}"
                f" [{vcolor}]{_s(r.verdict.value)}[/{vcolor}]{mark}"
            )


def render_status_single(record, installed: bool) -> None:
    """渲染单包详情。"""
    phase(f"包详情：{record.name}")
    detail(f"渠道 {record.source.value}（{record.source.tag}）")
    detail(f"版本 {record.version}")
    detail(f"结论 {record.verdict.value}")
    detail(f"审查时间 {record.last_reviewed_at or '（未审查）'}")
    detail(f"source_hash {record.source_hash[:16] if record.source_hash else '（无）'}")
    if record.notes:
        detail(f"备注 {record.notes}")
    if not installed:
        warn("系统里未安装（状态库记录可能过期）")


def render_report(record) -> None:
    """渲染某包的历史审查报告（当前结论 + 历史记录）。"""
    phase(f"审查报告：{record.name}")
    detail(f"渠道 {record.source.value}（{record.source.tag}）")
    detail(f"版本 {record.version}")
    vcolor = _VERDICT_COLOR.get(record.verdict.value, "yellow")
    detail(f"当前结论 [{vcolor}]{_s(record.verdict.value)}[/{vcolor}]")
    if record.score is not None:
        detail(f"综合评分 {record.score} · 建议 {_s(suggestion_label(record.suggestion)) if record.suggestion else '（未评级）'}")
    detail(f"最近审查 {record.last_reviewed_at or '（未审查）'}")
    if record.notes:
        detail(f"备注 {record.notes}")

    console.print()
    phase("审查历史")
    if not record.review_history:
        console.print("  -> [dim]（无历史记录）[/dim]")
        return
    for h in reversed(record.review_history):
        v = str(h.get("verdict", "unknown"))
        vc = _VERDICT_COLOR.get(v, "yellow")
        score = h.get("score")
        line = f"  -> {_s(h.get('at', ''))}  [{vc}]{_s(v)}[/{vc}]"
        if score is not None:
            line += f"  {score} 分"
        console.print(line)
        summary = (h.get("summary") or "").strip()
        if summary:
            console.print(f"      [dim]{_s(summary)}[/dim]")


def render_update_summary(items: list[dict]) -> None:
    """渲染 AUR 更新摘要。"""
    phase("更新摘要")
    for it in items:
        r = it["record"]
        cur = it["info"]
        review = it["review"]
        if review is None:
            note = "  [dim]（PKGBUILD 未变，无需复审）[/dim]"
        else:
            vcolor = _VERDICT_COLOR.get(review.verdict.value, "yellow")
            note = f"  [{vcolor}]{_s(review.verdict.value)}[/{vcolor}]（{review.confidence:.2f}）"
        console.print(
            f"  -> [cyan]{_s(r.name)}[/cyan] {_s(r.version)} → {_s(cur['version'])}{note}"
        )
        for f in it.get("findings", []):
            color = _SEVERITY_COLOR.get(f.get("severity", "info"), "dim")
            console.print(f"      [{color}]{_s(f['message'])}[/{color}]")
        if it.get("score") is not None:
            _render_score(it["score"], prefix="      ")
