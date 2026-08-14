"""PKGBUILD 内容检查：危险模式正则匹配。"""

from __future__ import annotations

import re

_PATTERNS: list[tuple[str, str, str]] = [
    (r"curl\b.*\|\s*(sh|bash)", "high", "curl | sh 远程执行"),
    (r"wget\b.*\|\s*(sh|bash)", "high", "wget | sh 远程执行"),
    (r"\bbase64\b|\beval\b", "medium", "疑似混淆（base64/eval）"),
    (r"\brm\s+-rf\b", "medium", "含 rm -rf 破坏性操作"),
    (r"systemd|ExecStart|\.service", "medium", "疑似写入 systemd 单元/自启动"),
    (r"\b(curl|wget)\b", "low", "构建时下载内容"),
]


def analyze_pkgbuild(text: str) -> list[dict]:
    findings: list[dict] = []
    for pattern, severity, msg in _PATTERNS:
        if re.search(pattern, text, re.IGNORECASE):
            findings.append({"severity": severity, "message": msg})
    return findings
