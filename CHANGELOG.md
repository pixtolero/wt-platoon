# Changelog

All notable changes to this project are documented here.
Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) — versioning: [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added
- About window (menu): version, licence, links, data locations, library versions for bug reports, and a notice that the tool is unofficial.
- Interface translations: French, Spanish, Italian, German and Russian (texts live in `translations.py`). New "Language" setting (automatic by default, from the system locale); a restart is needed after changing it.
- Inactivity streaks: members at zero activity show since when it was recorded, and the list header counts those at zero for N or more recorded days (setting: "Inactivity alert (days)", default 3).
- Sort members by rating, activity, name, rank or date joined, in either order.

### Changed
- History tab: curves show activity (average, members with activity, per member); the SRE rating curve only appears once ratings exist.
- Discord message reports activity (members with and without activity, average, maximum); the SRE rating appears only when ratings exist.
- Default sort is now by activity.
- Member list highlights activity (number and progress bar). The personal rating, which only counts during SRE, is shown in the subtitle when above 0, and the low-rating flag only applies then.
- Overview: the histogram now shows the distribution of activity (maximum 3,960), with its own bar for members with no activity. The cards show members with activity and average activity; the SRE rating card only appears when ratings exist.

### Removed
- StatShark summary and its setting: statshark.net's robots.txt disallows automated access to squadron pages, and the data was a single line. The now unused `statshark_url` setting is ignored.
- Member avatars: they required loading one player profile page per member, which warthunder.com's robots.txt disallows. The now unused `fetch_avatars` setting is ignored.

## [1.0.0] - 2026-12-05

First versioned release.

### Added
- GTK4/libadwaita squadron manager: member list with filters, sorting and CSV export.
- Squadron Battles season schedule and best-effort StatShark summary.
- Member activity history (SQLite) and inactivity flag.
- `install.sh` (with `--uninstall`), desktop entry and icon.
- `--version` flag.

[Unreleased]: https://github.com/pixtolero/wt-platoon/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/pixtolero/wt-platoon/releases/tag/v1.0.0
