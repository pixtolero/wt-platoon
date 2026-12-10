# Changelog

All notable changes to this project are documented here.
Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) — versioning: [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added
- SRE ranking: change of each member's rating since the previous record (never before the season start), and the same low-rating marker as the members list.
- Discord: the SRE ranking (top 20 with their change) is part of the summary embed, weekly or manual, when member names are enabled.

### Changed
- The language is applied immediately (the window is rebuilt, keeping the data and the open tab); no restart needed.

## [1.2.0] - 2026-12-09

### Added
- Background mode (Preferences → Background): closing the window keeps the app running with a system tray icon (monochrome icon; menu: show, refresh now, quit), and the squadron is fetched every N hours (1–24, default 6) without moving the open tab. "Start at login" adds an autostart entry that launches `wt-platoon --background`, hidden in the tray. The tray uses the StatusNotifierItem protocol (KDE Plasma, Xfce, Cinnamon; GNOME needs the AppIndicator extension).

## [1.1.0] - 2026-12-09

### Added
- SRE tab: ranking of the members by personal clan rating (only those above 0, i.e. who played this season), or a message when no member has taken part yet.
- Overview: one line with the change since the previous record ("Since 04 Dec: arrivals 3, departures 2, average activity +120").
- Optional weekly Discord summary (Preferences → Discord → "Weekly summary", off by default): sent at most once every 7 days, when the app fetches the squadron or from the background run; it compares with about a week earlier.
- `wt-platoon --snapshot`: records today's data without a window. `./install.sh --timer` sets up a daily systemd user timer for it (removed by `--uninstall`).
- Members tab: "Inactive for N+ days" filter (N is the existing "Inactivity alert (days)" setting), based on consecutive recorded days at zero activity.
- Menu: "Export inactive members (CSV)": the members at zero for N+ days (respecting the search and rank filters) with rank, join date, days inactive, inactive since, last recorded activity day and its points. Member names starting with `=`, `+`, `-` or `@` are escaped in both CSV exports.
- Discord message: colour-coded alert embeds (critical: under 20 activity points, red; to watch: 20–99, orange; green "no alert" otherwise), plus arrivals, departures and average change since the previous record. Setting "Include member names" (off by default): without it only counts per rank are sent; with it, the members are listed with their activity and rank, and arrivals/departures by name.
- About window (menu): version, licence, links, data locations, library versions for bug reports, and a notice that the tool is unofficial.
- Interface translations: French, Spanish, Italian, German and Russian (texts live in `translations.py`). New "Language" setting (automatic by default, from the system locale); a restart is needed after changing it.
- Inactivity streaks: members at zero activity show since when it was recorded, and the list header counts those at zero for N or more recorded days (setting: "Inactivity alert (days)", default 3).
- Sort members by rating, activity, name, rank or date joined, in either order.

### Changed
- `install.sh` shows the dependency command for the detected distribution (Arch, Debian/Ubuntu, Fedora, openSUSE) when something is missing.
- Discord message layout: one line per member in the alerts (up to 20 names), ranks on a single line, one footer for the whole message.
- The app now identifies itself as `wt-platoon/<version> (+project URL)` instead of a Firefox User-Agent.
- Fewer requests: refreshing within 5 minutes of the last fetch reuses the cached squadron data (also across restarts) and says so, instead of querying warthunder.com again.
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

[Unreleased]: https://github.com/pixtolero/wt-platoon/compare/v1.2.0...HEAD
[1.2.0]: https://github.com/pixtolero/wt-platoon/compare/v1.1.0...v1.2.0
[1.1.0]: https://github.com/pixtolero/wt-platoon/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/pixtolero/wt-platoon/releases/tag/v1.0.0
