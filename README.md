# WT-Platoon

War Thunder squadron manager for Linux (GTK 4 / libadwaita).

- Member list with search, rank filter and low-rating flag
- Multiple squadrons with an active selector and independent history
- Squadron overview and rating histogram
- Squadron Battles season schedule and ranking of the participants by clan rating
- Optional WTVector dashboard with clan statistics, public clan leaderboards and player records
- Optional timestamped WTVector SQB calendar, including sessions and timed calendar exports
- Enriched Discord summaries and season reports with public aggregate WTVector clan data
- CSV export (to your home directory; Downloads with the Flatpak)
- History: arrivals, departures, activity curves and inactivity alerts
- JSON backup and restore of history; configuration and Discord webhooks are never exported
- Season report export with participation, regularity, roster changes and final ranking
- Season calendar export (`.ics`) with weekly reminders
- Private local recruitment notes per member, never sent to Discord
- Background mode: system tray icon, start at login and regular fetches of every configured squadron

## Screenshots

| Members | Overview |
|---|---|
| ![Members](docs/screenshots/members.png) | ![Overview](docs/screenshots/overview.png) |
| **History** | **Squadron Battles season** |
| ![History](docs/screenshots/history.png) | ![SRE](docs/screenshots/sre.png) |
| **WTVector (optional)** | |
| ![WTVector](docs/screenshots/wtvector.png) | |

WTVector is optional and disabled by default. Its screenshot uses fictional data.

## Requirements

Python 3.10+, GTK 4.12+, libadwaita 1.5+, PyGObject, requests, Beautiful Soup.

Install the dependencies with your distribution's package manager.

Arch / CachyOS / EndeavourOS / Manjaro:

    sudo pacman -S python-gobject python-cairo gtk4 libadwaita python-requests python-beautifulsoup4

Debian 13+ / Ubuntu 24.04+ / Linux Mint 22+:

    sudo apt install python3-gi python3-gi-cairo gir1.2-gtk-4.0 gir1.2-adw-1 python3-requests python3-bs4

Fedora 40+:

    sudo dnf install python3-gobject python3-cairo gtk4 libadwaita python3-requests python3-beautifulsoup4

openSUSE Tumbleweed / Leap 16+:

    sudo zypper install python3-gobject python3-gobject-cairo python3-gobject-Gdk typelib-1_0-Gtk-4_0 typelib-1_0-Adw-1 python3-requests python3-beautifulsoup4

Older releases (for example Debian 12 or Ubuntu 22.04) ship GTK or libadwaita versions
that are too old.

## Run

    git clone https://github.com/pixtolero/wt-platoon
    cd wt-platoon
    python wt-platoon.py

Keyboard shortcuts: `Ctrl+R` refreshes all configured squadrons and `Ctrl+E` exports the current members to CSV.

## Install

### Packages

Each [release](https://github.com/pixtolero/wt-platoon/releases/latest) carries ready-made packages.
Download the one for your distribution, then replace `X.Y.Z` with its version:

Debian 13+ / Ubuntu 24.04+ / Linux Mint 22+:

    sudo apt install ./wt-platoon_X.Y.Z_all.deb

Fedora 40+:

    sudo dnf install ./wt-platoon-X.Y.Z-1.*.noarch.rpm

Arch / CachyOS / EndeavourOS / Manjaro:

    sudo pacman -U ./wt-platoon-X.Y.Z-1-any.pkg.tar.zst

Flatpak (any distribution, the GNOME runtime comes from Flathub):

    flatpak install --user ./wt-platoon.flatpak
    flatpak run io.github.pixtolero.WTPlatoon

NixOS / Nix (flakes enabled):

    nix profile install github:pixtolero/wt-platoon

### From source

    ./install.sh              # for the current user
    ./install.sh --timer      # same, plus one background snapshot a day (systemd user timer)
    ./install.sh --uninstall

The history needs one record per day to be reliable (inactivity streaks, arrivals and
departures). `wt-platoon --snapshot` records today's data without opening a window; the
`--timer` option installs and enables a timer that runs it daily (after
`sudo make install-systemd`, each user enables it with `systemctl --user daemon-reload`
then `systemctl --user enable --now wt-platoon-snapshot.timer`). If the weekly Discord summary is enabled in Preferences,
the same run sends it (at most once every 7 days). "Daily summary" works the same way, once
a day.

## Languages

English, French, Spanish, Italian, German and Russian. The language follows your system by default; change it in Preferences → Language (restart required). Translations live in `translations.py`; improvements are welcome. `translations.py`, `tray.py` and `wtvector.py` must sit next to `wt-platoon.py`.

## Season dates

The schedule comes from the War Thunder forum. When the forum is unavailable or only has an ended season, the app reads [`data/season.json`](data/season.json) from the `main` branch on GitHub and shows an alert if needed. New dates are announced on Discord; to publish them, edit that file (no new release needed):

```json
{
  "season_start": "2027-01-01",
  "season_end": "2027-02-28",
  "weeks": [
    {"start": "2027-01-01", "end": "2027-01-07", "br": 14.7},
    {"start": "2027-02-22", "end": "2027-02-28", "br": 4.7, "end_of_season": true}
  ]
}
```

The values above are examples. Dates are `YYYY-MM-DD`, weeks are numbered automatically, and `weeks` may be left empty.

## Optional WTVector data

Preferences → **WTVector (optional)** enables public data from `wtv.spectra.select` for the squadron dashboard, clan and player leaderboards, and the SQB calendar. It is **off by default** and needs no API key. When enabled, WTVector weeks and EU/US sessions keep their timestamps, and calendar exports use timed events. If WTVector is unavailable, the existing War Thunder forum and GitHub schedule remain the fallback.

WTVector is an unofficial third-party source. Responses are cached in memory for five minutes, and a failed request never prevents the squadron from loading. Discord summaries include only aggregate clan statistics; public player names in record boards are not added to Discord messages. The season report JSON can include the public WTVector clan and record data when it is exported explicitly.

## Data and privacy

The app reads public pages on warthunder.com, forum.warthunder.com
(and the season file on raw.githubusercontent.com if needed). With WTVector enabled, it
also reads the public `wtv.spectra.select` endpoints described above. At startup it also
asks api.github.com for the latest release, to tell you about updates (you can turn this
off in Preferences; nothing is installed automatically). Settings are kept in `~/.config/wt-platoon`, cache in `~/.cache/wt-platoon`.

The app identifies itself honestly (`wt-platoon/<version>`, with the project URL) and
keeps requests to a minimum: data fetched less than 5 minutes ago is reused instead of
requesting the page again.

Each successful refresh is recorded in `~/.local/share/wt-platoon/history.db`
(SQLite, one snapshot per day).

If you set a Discord webhook, general stats with activity alerts are posted only
when you choose "Send stats to Discord", or automatically if you turn on "Daily summary"
or "Weekly summary" in Preferences. Member names are not sent unless you turn on
"Include member names" in Preferences. The URL is stored in the config file.

Data comes from web pages that can change without notice.

## Releases & versioning

[Semantic Versioning](https://semver.org/); the version is `__version__` in `wt-platoon.py` (`python wt-platoon.py --version`) and changes are listed in [CHANGELOG.md](CHANGELOG.md). Each release on the [Releases page](https://github.com/pixtolero/wt-platoon/releases) provides the deb, RPM, Arch and Flatpak packages, plus a `.tar.gz`, a `.zip` and their `SHA256SUMS`.

### Releasing (maintainers)

1. Add entries under `## [Unreleased]` in `CHANGELOG.md`.
2. On a clean `main`: `python3 scripts/release.py prepare X.Y.Z` (`--dry-run` to preview). It bumps the version, dates the changelog, commits `Release vX.Y.Z` and tags it.
3. `git push origin main vX.Y.Z` — the Release workflow checks consistency, runs the tests, builds the archives and publishes the GitHub release.

## License

MIT. Unofficial project, not affiliated with or endorsed by Gaijin Entertainment.
