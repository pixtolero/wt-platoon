# Changelog

All notable changes to this project are documented here.
Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) — versioning: [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Changed
- Overview: the histogram now shows the distribution of activity (maximum 3,960), with its own bar for members with no activity. The cards show members with activity and average activity; the SRE rating card only appears when ratings exist.

### Changed
- Member list highlights activity (number and progress bar). The personal rating, which only counts during SRE, is shown in the subtitle when above 0, and the low-rating flag only applies then.

### Added
- Sort members by rating, activity, name, rank or date joined, in either order.

### Fixed
- Avatars stay visible after sorting, searching or filtering.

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
