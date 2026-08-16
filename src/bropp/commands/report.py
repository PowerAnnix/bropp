"""report command: view the historical review conclusions for a package.

Read-only: reads the state store and shows the package's current conclusion and historical review records (review_history).
"""

from __future__ import annotations

from ..i18n import T
from ..render import error, render_report
from ..state import StateStore


def run(name: str) -> None:
    store = StateStore()
    record = store.get(name)
    if record is None:
        error(T("report.not_found", name=name))
        return
    render_report(record)
