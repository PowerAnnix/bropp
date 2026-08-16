"""PKGBUILD content checks: dangerous pattern regex matching + source/sums array parsing."""

from __future__ import annotations

import re

_PATTERNS: list[tuple[str, str, str]] = [
    (r"curl\b.*\|\s*(sh|bash)", "high", "curl | sh 远程执行"),
    (r"wget\b.*\|\s*(sh|bash)", "high", "wget | sh 远程执行"),
    (r"\bbase64\b|\beval\b", "medium", "疑似混淆（base64/eval）"),
    # Only warn for dangerous targets (root/home directory); normal cleanup like `rm -rf "${pkgdir}"` is not falsely flagged
    (r"\brm\s+-rf\s+(/\*|\/|\$HOME|~)", "high", "rm -rf 危险目标（根目录/家目录）"),
    # Writing a service file itself is standard practice; downgrade to info as a hint only, no score deduction
    (r"systemd|ExecStart|\.service", "info", "包含 systemd 单元/自启动，安装后请检查"),
    (r"\b(curl|wget)\b", "low", "构建时下载内容"),
]


def analyze_pkgbuild(text: str) -> list[dict]:
    findings: list[dict] = []
    for pattern, severity, msg in _PATTERNS:
        if re.search(pattern, text, re.IGNORECASE):
            findings.append({"severity": severity, "message": msg})
    return findings


# Array fields to parse: download sources + various checksums (used for field-level diff, see the diff layer).
# The regex requires "line start + field name + = + (...)", excluding comments (#) and variable names like `_source`.
_FIELD_RE = re.compile(
    r"^\s*(?!#)(source|sha256sums|sha512sums|sha384sums|sha224sums|b2sums|md5sums|cksums)"
    r"\s*=\s*\(([^)]*)\)",
    re.MULTILINE,
)

# Array element: a quoted string (with internal spaces/escapes) or a bare token.
_TOKEN_RE = re.compile(r'"(?:[^"\\]|\\.)*"|\'(?:[^\'\\]|\\.)*\'|\S+')


def _unquote(token: str) -> str:
    """Strip paired surrounding quotes; handle \\" and \\\\ escapes inside double quotes. Return bare tokens unchanged."""
    if len(token) >= 2 and token[0] in ('"', "'") and token[-1] == token[0]:
        inner = token[1:-1]
        if token[0] == '"':
            inner = inner.replace('\\"', '"').replace("\\\\", "\\")
        return inner
    return token


def parse_arrays(text: str) -> dict[str, list[str]]:
    """Parse bash array literals such as source / *sums in PKGBUILD, returning {field name: [element...]}.

    - Only recognize "line start + field name + = + single-line/multi-line `(...)` literal array", tokenizing elements by quotes;
    - Preserve variable references like `${pkgver}` and the `filename::URL` rename syntax, and **do NOT expand variables** —
      field-level diff compares the "template", so a `${pkgver}` change caused by a version bump does not count as a source change;
    - Complex syntax (variable concatenation, `$(...)` command substitution, loop generation) that cannot be parsed yields empty,
      fail-open preferring to report nothing over falsely flagging. This is parsing at the "necessary" level, not full bash parsing.
    """
    result: dict[str, list[str]] = {}
    for m in _FIELD_RE.finditer(text):
        field = m.group(1)
        body = m.group(2)
        if field in result:
            continue  # duplicate definition, take the first (rare)
        result[field] = [_unquote(t) for t in _TOKEN_RE.findall(body)]
    return result


def _remote_url(s: str) -> str | None:
    """Extract a remote URL from a source element; return None for local files (patch/install/desktop, etc.)."""
    if s.startswith(("http://", "https://")):
        return s
    if "::" in s:  # makepkg rename syntax: filename::URL
        s = s.split("::", 1)[1]
        if s.startswith(("http://", "https://")):
            return s
    return None


def _url_checksums(arrays: dict) -> list[tuple[str, str]]:
    """Align source with sums by position, keeping only "remote URL and its checksum", returning [(url, checksum), ...]."""
    src = arrays.get("source", [])
    sums = (
        arrays.get("sha256sums")
        or arrays.get("b2sums")
        or arrays.get("sha512sums")
        or arrays.get("sha384sums")
        or arrays.get("sha224sums")
        or arrays.get("md5sums")
        or arrays.get("cksums")
        or []
    )
    pairs: list[tuple[str, str]] = []
    for i, s in enumerate(src):
        url = _remote_url(s)
        if url is None:
            continue
        checksum = sums[i] if i < len(sums) else ""
        pairs.append((url, checksum))
    return pairs


def diff_source_sums(old: dict, new: dict) -> list[dict]:
    """Compare old/new source+sums snapshots (produced by parse_arrays), producing deterministic red flags (without AI).

    Targeting the "source swap" supply-chain attack (see README method ②): after adopting an orphan
    package, point `source=` at one's own controlled malicious repository and change `sha256sums=` in sync. Rules:
    - Old snapshot empty (first review, no history to compare) -> produce nothing;
    - Remote URL set changed -> high "source swap";
    - Remote URLs unchanged but checksum changed -> high "upstream content suspected replaced";
    - Add/remove of non-URL elements such as local patches, and pure version bumps (${pkgver} template unchanged) do not trigger.
    """
    if not old:
        return []
    old_pairs = _url_checksums(old)
    new_pairs = _url_checksums(new)
    old_urls = [u for u, _ in old_pairs]
    new_urls = [u for u, _ in new_pairs]
    if old_urls != new_urls:
        return [
            {
                "severity": "high",
                "tag": "换源",
                "message": "下载源变更：source 指向的远程仓库/URL 发生变化，请核对是否仍指向可信上游",
            }
        ]
    if old_pairs != new_pairs:
        return [
            {
                "severity": "high",
                "tag": "换源",
                "message": "校验和变化但下载源未变：上游内容疑似被替换，请核对 sha256sums",
            }
        ]
    return []


# Dependency fields (used for update's build-order topological sort)
_DEP_FIELD_RE = re.compile(
    r"^\s*(?!#)(depends|makedepends|checkdepends)\s*=\s*\(([^)]*)\)",
    re.MULTILINE,
)


def check_blocked_source(sources: list[str], blocked: list[str]) -> list[dict]:
    """Detect whether the source list hits the "known polluted download source" blacklist.

    Used in the AUR extraction (aur-extract) scenario: when the user does not trust an AUR
    repository and wants to extract the "official upstream source" from its PKGBUILD to build
    it themselves, first check whether source points to a known malicious repository (domain /
    repository URL prefix). A hit produces a high red flag, based on which the caller rejects
    the extraction and suggests obtaining it from git / other channels instead, rather than
    continuing to use the polluted source.

    Matching rules (substring/prefix hit counts):
    - Each item in blocked is a domain (e.g. "evil.example.com") or a URL prefix;
    - A hit occurs if the host or full URL of any URL in source contains the fragment.
    Pure function, convenient for unit testing; returns empty directly when blocked is empty (no red flags).
    """
    findings: list[dict] = []
    if not blocked:
        return findings
    lowered = [b.lower() for b in blocked if b]
    for src in sources:
        s = src.lower()
        for b in lowered:
            if b in s:
                findings.append(
                    {
                        "severity": "high",
                        "tag": "毒库",
                        "message": f"source 指向已知被污染下载源：{src}（命中黑名单 {b}）",
                    }
                )
                break  # one source only needs to hit once, avoid duplicate reporting
    return findings


def parse_depends(text: str) -> list[str]:
    """Parse PKGBUILD's depends / makedepends / checkdepends, returning clean package names (version constraints stripped, deduplicated).

    Version constraints (`foo>=1.0`, `foo=1.0`) are stripped, keeping only the package name. Only
    "line start + field + = + array" literals are recognized; complex syntax such as variable
    concatenation and `$(...)` that cannot be parsed is skipped (fail-open). This is parsing at
    the "necessary" level, used by update to determine inter-package dependency order (external
    dependencies are handled by makepkg itself).
    """
    names: list[str] = []
    for m in _DEP_FIELD_RE.finditer(text):
        for tok in _TOKEN_RE.findall(m.group(2)):
            name = re.sub(r"[<>=].*$", "", _unquote(tok)).strip()
            if name and name not in names:
                names.append(name)
    return names
