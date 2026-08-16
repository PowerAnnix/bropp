"""Metadata checks: maintainer, votes, popularity, orphan, out-of-date, recent modification of old packages."""

from __future__ import annotations

import time


def analyze(info: dict | None) -> list[dict]:
    if not info:
        return [{"severity": "medium", "tag": "无信息", "message": "AUR 无此包信息"}]
    findings: list[dict] = []

    maintainer = info.get("maintainer")
    if not maintainer:
        findings.append({"severity": "medium", "tag": "孤儿", "message": "孤儿包（无维护者）"})

    votes = info.get("votes", 0)
    if votes == 0:
        findings.append({"severity": "medium", "tag": "0票", "message": "0 票，低人气，需警惕"})
    elif votes < 5:
        findings.append({"severity": "low", "tag": "低票", "message": f"仅 {votes} 票"})

    if info.get("out_of_date"):
        findings.append({"severity": "low", "tag": "过时", "message": "上游已标记过期"})

    # A low-popularity old package recently modified (suspected recent adoption / maintainer change): a typical
    # feature of current attacks is adopting a low-popularity orphan package and immediately pushing a malicious update.
    # Precise adoption detection requires AUR adoption history (not provided by the current RPC), so here
    # "low votes + old package + recently active" is used as an approximation, and high-vote active packages are not falsely flagged.
    first = info.get("first_submitted")
    last = info.get("last_modified")
    if maintainer and first and last and votes < 20:
        try:
            now = time.time()
            if now - int(first) > 180 * 86400 and now - int(last) < 30 * 86400:
                findings.append(
                    {
                        "severity": "medium",
                        "tag": "新近领养",
                        "message": "低人气老包近期有修改（疑似新近领养/维护者变更，需警惕）",
                    }
                )
        except (TypeError, ValueError):
            pass

    return findings
