# WT-Platoon

War Thunder squadron manager for Linux (GTK 4 / libadwaita).

- Member list with search, rank filter and low-rating flag
- Squadron overview and rating histogram
- Squadron Battles season schedule
- Optional StatShark summary
- CSV export (to your home directory)
- History: arrivals, departures and rating curves

## Requirements

Python 3.10+, GTK 4.12+, libadwaita 1.5+, PyGObject, requests, Beautiful Soup.

Arch / CachyOS:

    sudo pacman -S python-gobject python-cairo gtk4 libadwaita python-requests python-beautifulsoup4

## Run

    git clone https://github.com/pixtolero/wt-platoon
    cd wt-platoon
    python wt-platoon.py

## Install

    ./install.sh              # for the current user
    ./install.sh --uninstall

## Data and privacy

The app reads public pages on warthunder.com, forum.warthunder.com and, if you
set a URL, statshark.net. With avatars enabled it requests one profile page per
member. Settings are kept in `~/.config/wt-platoon`, cache in `~/.cache/wt-platoon`.

Each successful refresh is recorded in `~/.local/share/wt-platoon/history.db`
(SQLite, one snapshot per day).

If you set a Discord webhook, general stats (no member names) are posted only
when you choose "Send stats to Discord". The URL is stored in the config file.

Data comes from web pages that can change without notice.

## License

MIT. Unofficial project, not affiliated with or endorsed by Gaijin Entertainment
or StatShark.
