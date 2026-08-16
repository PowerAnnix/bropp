"""Report rendering: unboxed output in the pacman marker style.

Marker convention (aligned with pacman / makepkg):
- "::"        phase/status title (bold blue)
- "->"        operation detail / sub-item (list output like -Ss/-Qi does not use ->)
- "warning:"  warning (yellow)
- "error:"    error (red)
All dynamic text is escaped to prevent markup injection.
"""

from __future__ import annotations

from rich.console import Console
from rich.markup import escape

from .i18n import T, channel_label

console = Console()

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

# The tag values come from checks/ (deterministic check identifiers) and are
# intentionally kept as fixed Chinese identifiers (see checks/metadata.py and
# checks/pkgbuild.py). So the color map keys are those literal Chinese tags,
# NOT i18n-resolved strings — otherwise an English-language run would fail to
# match the Chinese tag emitted by checks.
_TAG_COLOR = {
    "孤儿": "yellow",
    "0票": "yellow",
    "低票": "dim",
    "过时": "yellow",
    "新近领养": "red",
    "无信息": "red",
}


def _s(value: object) -> str:
    """Return an escaped string to prevent markup injection."""
    return escape(str(value))


def _suggestion_label(s) -> str:
    """Resolve a suggestion level to its label in the current language."""
    return T(f"suggestion.{s.value}")


def phase(msg: str) -> None:
    """:: phase/status title (bold blue)."""
    console.print(f"[bold blue]::[/bold blue] {_s(msg)}")


def detail(msg: str) -> None:
    """-> operation detail / sub-item."""
    console.print(f"  -> {_s(msg)}")


def warn(msg: str) -> None:
    console.print(f"[yellow]warning:[/yellow] {_s(msg)}")


def error(msg: str) -> None:
    console.print(f"[red]error:[/red] {_s(msg)}")


def render_inventory(items: list[dict]) -> None:
    """Render the AUR package inventory (list, like -Qm, no ->)."""
    phase(T("render.inventory_title"))
    for it in items:
        line = f"  [cyan]{_s(it['name'])}[/cyan] {_s(it['version'])}"
        if it["official"]:
            line += f"  [green]{T('render.migrate_hint')}[/green]"
        console.print(line)


def render_search(
    groups: dict[str, list[dict]],
    query: str,
    errors: dict[str, str] | None = None,
    max_rows: int = 50,
) -> None:
    """Render multi-source search results (like -Ss, no ->)."""
    errors = errors or {}
    phase(T("render.search_title", query=query))
    for channel, items in groups.items():
        label = channel_label(channel)
        console.print(f"\n[bold]{_s(label)}:[/bold]")
        if channel in errors:
            warn(T("render.search_failed", e=errors[channel]))
            continue
        if not items:
            console.print(f"  [dim]{T('render.no_result')}[/dim]")
            continue
        if channel == "aur" and any("score" in it for it in items):
            console.print(f"  [dim]{T('render.aur_score_note')}[/dim]")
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
                # popularity segment: [+votes ~popularity]
                votes = it.get("votes", 0)
                popularity = it.get("popularity", 0.0)
                head += f" [dim][+{_s(votes)} ~{_s(f'{popularity:.2f}')}][/dim]"
                # safety segment: [Recommended/Warning/Dangerous: score scores]
                score = it.get("score")
                if score is not None:
                    scolor = _SUGGESTION_COLOR.get(score.suggestion.value, "yellow")
                    head += (
                        f" [{scolor}]{_suggestion_label(score.suggestion)}:"
                        f" {score.score} {T('render.scores_unit')}[/{scolor}]"
                    )
                # tag segment: [low votes] [out-of-date] [recently adopted] ...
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
            console.print(
                f"  [dim]{T('render.more_rows', n=max_rows, total=len(items))}[/dim]"
            )


def _render_score(result, prefix: str = "  -> ") -> None:
    """Render the overall score and suggestion level."""
    color = _SUGGESTION_COLOR.get(result.suggestion.value, "yellow")
    console.print(
        f"{prefix}{T('render.score_label')} [{color}]{result.score}[/{color}]"
        f" · {T('render.suggest_label')} [{color}]{_suggestion_label(result.suggestion)}[/{color}]"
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
    """Render the install review report (AUR path)."""
    phase(T("render.install_report", name=name))
    if info:
        maintainer = info.get("maintainer") or T("render.orphan")
        detail(
            T(
                "render.maintainer",
                version=info.get("version", ""),
                maintainer=maintainer,
                votes=info.get("votes", 0),
            )
        )
    console.print()

    phase(T("render.deterministic"))
    if findings:
        for f in findings:
            color = _SEVERITY_COLOR.get(f.get("severity", "info"), "dim")
            console.print(f"  -> [{color}]{_s(f['message'])}[/{color}]")
    else:
        console.print(f"  -> [green]{T('render.no_anomaly')}[/green]")
    console.print()

    phase(T("render.ai_review"))
    vcolor = _VERDICT_COLOR.get(review.verdict.value, "yellow")
    console.print(
        f"  -> [{vcolor}]{_s(review.verdict.value)}[/{vcolor}]"
        f"（{T('render.confidence', c=review.confidence)}）"
    )
    if review.summary:
        console.print(f"  -> {_s(review.summary)}")

    if score is not None:
        console.print()
        phase(T("render.overall_score"))
        _render_score(score)


def render_status(records, installed_check) -> None:
    """Render the state store overview (grouped by source, marking system drift)."""
    phase(T("render.state_title"))
    if not records:
        console.print(f"  -> [dim]{T('render.empty')}[/dim]")
        return
    groups: dict[str, list] = {}
    for r in records:
        groups.setdefault(r.source.value, []).append(r)
    for source in ("official", "flatpak", "aur", "converted", "built"):
        items = groups.get(source, [])
        if not items:
            continue
        label = channel_label(source)
        console.print(f"\n[bold]{_s(label)}:[/bold]（{len(items)}）")
        for r in items:
            mark = "" if installed_check(r) else f"  [red]{T('render.uninstalled_mark')}[/red]"
            vcolor = _VERDICT_COLOR.get(r.verdict.value, "yellow")
            console.print(
                f"  [cyan]{_s(r.name)}[/cyan] {_s(r.version)}"
                f" [{vcolor}]{_s(r.verdict.value)}[/{vcolor}]{mark}"
            )


def render_status_single(record, installed: bool) -> None:
    """Render single-package detail."""
    phase(T("render.pkg_detail", name=record.name))
    detail(T("render.channel", source=record.source.value, tag=record.source.tag))
    detail(T("render.version", version=record.version))
    detail(T("render.verdict", verdict=record.verdict.value))
    detail(T("render.reviewed_at", at=record.last_reviewed_at or T("render.not_reviewed")))
    detail(T("render.source_hash", h=record.source_hash[:16] if record.source_hash else T("render.none")))
    if record.notes:
        detail(T("render.notes", notes=record.notes))
    if not installed:
        warn(T("render.not_installed"))


def render_report(record) -> None:
    """Render a package's review history (current verdict + history)."""
    phase(T("render.report_title", name=record.name))
    detail(T("render.channel", source=record.source.value, tag=record.source.tag))
    detail(T("render.version", version=record.version))
    vcolor = _VERDICT_COLOR.get(record.verdict.value, "yellow")
    detail(T("render.current_verdict", verdict=f"[{vcolor}]{_s(record.verdict.value)}[/{vcolor}]"))
    if record.score is not None:
        detail(
            T(
                "render.overall_score"
            )
            + f" {record.score} · "
            + T("render.suggest_label")
            + f" {_s(_suggestion_label(record.suggestion)) if record.suggestion else T('render.not_rated')}"
        )
    detail(T("render.recent_review", at=record.last_reviewed_at or T("render.not_reviewed")))
    if record.notes:
        detail(T("render.notes", notes=record.notes))

    console.print()
    phase(T("render.history_title"))
    if not record.review_history:
        console.print(f"  -> [dim]{T('render.no_history')}[/dim]")
        return
    for h in reversed(record.review_history):
        v = str(h.get("verdict", "unknown"))
        vc = _VERDICT_COLOR.get(v, "yellow")
        line = f"  -> {_s(h.get('at', ''))}  [{vc}]{_s(v)}[/{vc}]"
        score = h.get("score")
        if score is not None:
            line += f"  {T('render.points', n=score)}"
        console.print(line)
        summary = (h.get("summary") or "").strip()
        if summary:
            console.print(f"      [dim]{_s(summary)}[/dim]")


def render_update_summary(items: list[dict]) -> None:
    """Render the AUR update summary."""
    phase(T("render.update_summary"))
    for it in items:
        r = it["record"]
        cur = it["info"]
        review = it["review"]
        if review is None:
            note = f"  [dim]{T('render.pkgbuild_unchanged')}[/dim]"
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
