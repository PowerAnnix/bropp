# Security Policy

bropp is a security-sensitive tool: it reviews AUR packages and, in some flows, lets an AI model read package contents. We take reports seriously.

## Reporting a vulnerability

Do **not** open a public issue for security vulnerabilities. Contact the maintainer directly instead:

- Email: sunzy0811@gmail.com

Please include:

- A description of the issue and its impact.
- Steps to reproduce.
- Affected version(s).

## Response expectations

Please be honest about what to expect from this project's maintenance:

- bropp is maintained by a **single student / individual developer** with limited time and expertise.
- There is **no guaranteed response time** — security reports and issues are reviewed as time allows.
- The maintainer may use an **AI agent** to assist with triage and fixes; its suggestions are still reviewed by a human before merging.

If you need a guaranteed SLA or production-grade security support, bropp in its current form is not the right tool for you. For hobby and personal use, however, reports are welcome and appreciated.

## In scope

- The `agent` / `adsearch` / `adinstall` tool boundaries (whitelisted tools, cache-only writes, SSRF checks, read-only command restrictions).
- The AUR review and aggregate scoring logic.
- Anything that would let an AI-generated script or a malicious PKGBUILD escape its sandbox.

## Out of scope

- Misconfiguration of the user's own `config.toml` (e.g. explicitly enabling `allow_private_urls`).
- Malicious behavior of software *after* it has been installed and confirmed by the user.
