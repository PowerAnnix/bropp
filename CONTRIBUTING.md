# Contributing to bropp

Thanks for helping test bropp! The project is in early beta — feedback, bug reports, and pull requests are all welcome.

## Getting started

```bash
git clone https://github.com/PowerAnnix/bropp.git
cd bropp
uv sync
uv run pytest          # run the test suite
uv run bropp --help    # run the CLI
```

## Development

- Python ≥ 3.12; dependency management via [uv](https://docs.astral.sh/uv/).
- Entry point: `src/bropp/cli.py`; subcommands live in `src/bropp/commands/`.
- All tunable parameters go into `src/bropp/settings.py` (no magic numbers in code).
- New code should come with pure-function tests; keep `uv run pytest` green.

## Reporting bugs

Please use the bug report template. The details that matter most for reproducing Arch-specific issues:

- Your distro and `pacman -V` version (Arch / Manjaro / EndeavourOS …, and pacman 6 vs 7).
- The exact command you ran and its full output.
- Your config: `bropp config --path` (the file path) and `bropp config` (effective config, with secrets redacted).

## Security

If you found a security vulnerability, do **not** open a public issue — see [SECURITY.md](SECURITY.md).

## Conventions

- Output markers: `::` (phase) / `->` (detail) / `warning:` / `error:`.
- UI strings go through `i18n.T()`; see `src/bropp/i18n.py`.
- The AI only recommends, never executes — see the security model in the README.
