# Security Policy

bropp is a security-sensitive tool: it reviews AUR packages and, in some flows, lets an AI model read package contents. We take reports seriously.

## Reporting a vulnerability

Do **not** open a public issue for security vulnerabilities. Contact the maintainer directly instead:

- Email: sunzy0811@gmail.com

Please include:

- A description of the issue and its impact.
- Steps to reproduce.
- Affected version(s).

We aim to acknowledge reports within 48 hours and to fix confirmed issues promptly.

## In scope

- The `agent` / `adsearch` / `adinstall` tool boundaries (whitelisted tools, cache-only writes, SSRF checks, read-only command restrictions).
- The AUR review and aggregate scoring logic.
- Anything that would let an AI-generated script or a malicious PKGBUILD escape its sandbox.

## Out of scope

- Misconfiguration of the user's own `config.toml` (e.g. explicitly enabling `allow_private_urls`).
- Malicious behavior of software *after* it has been installed and confirmed by the user.
