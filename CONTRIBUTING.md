# Contributing to WT-Platoon

Thanks for your interest in contributing! Bug reports, translations, parser fixtures, docs, and code improvements are all welcome.

## Development setup

WT-Platoon is a Linux desktop app built with Python 3.10+, GTK 4.12+, libadwaita 1.5+, PyGObject, `requests`, and `beautifulsoup4`.

For distribution-specific package commands and how to run the app from source, see the [Requirements](README.md#requirements) and [Run](README.md#run) sections in `README.md`.

Keep `translations.py`, `tray.py`, and `wtvector.py` next to `wt-platoon.py`, since the app imports them as sibling modules.

## Running checks and tests

The test suite runs offline using fixtures and lightweight GTK stubs, so it does not fetch live pages or require a display server. To run the logic, fixture, and UI smoke tests without system GTK packages, install the two Python test dependencies (`requests` and `beautifulsoup4`).

Run the same checks used in CI (`.github/workflows/ci.yml`):

```sh
# Syntax checks
python3 -m py_compile wt-platoon.py tray.py wtvector.py scripts/release.py
bash -n install.sh

# Offline unit tests
python3 -m unittest discover -s tests -v

# Version and changelog consistency
python3 scripts/release.py check
```

If you are changing parsers, see [`tests/README.md`](tests/README.md) for fixture layout and guidelines.

## Translations

UI strings live in `translations.py` (currently English, French, Spanish, Italian, German, and Russian). When updating translations, keep string keys and format placeholders consistent across languages and run the test suite (`tests/test_i18n.py` is included in discovery).

## Pull request workflow

1. Fork the repository and create a branch from `main` for your change.
2. Keep each pull request focused on one fix or feature.
3. Add or update tests (or parser fixtures) when changing behavior, and use anonymized/fictional data for fixtures.
4. Run the checks above before opening your pull request.
5. Open a pull request against `main` with a clear description of what changed and how you tested it.

## Reporting bugs and proposing changes

- Open an issue with clear steps to reproduce, your distribution/GTK versions, and any relevant output.
- Do not include Discord webhooks, personal recruitment notes, or private configuration files in issues, fixtures, or pull requests.
