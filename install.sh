#!/usr/bin/env bash
# Install WT-Platoon for the current user (no root needed).
#   ./install.sh             install or update
#   ./install.sh --timer     install or update, and record the squadron once a day
#                            in the background (systemd user timer; also sends the
#                            weekly Discord summary when enabled in Preferences)
#   ./install.sh --uninstall remove (settings and cache are kept)
set -euo pipefail

APP_ID="io.github.pixtolero.WTPlatoon"
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
APP_DIR="$DATA/wt-platoon"
BIN="$HOME/.local/bin/wt-platoon"
DESKTOP="$DATA/applications/$APP_ID.desktop"
ICON="$DATA/icons/hicolor/scalable/apps/$APP_ID.svg"
SYMBOLIC="$DATA/icons/hicolor/symbolic/apps/$APP_ID-symbolic.svg"
AUTOSTART="${XDG_CONFIG_HOME:-$HOME/.config}/autostart/$APP_ID.desktop"
UNIT_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"

refresh() {
    update-desktop-database "$DATA/applications" 2>/dev/null || true
    gtk-update-icon-cache -q -t "$DATA/icons/hicolor" 2>/dev/null || true
}

WITH_TIMER=0
case "${1:-}" in
    --uninstall)
        systemctl --user disable --now wt-platoon-snapshot.timer 2>/dev/null || true
        rm -f "$UNIT_DIR/wt-platoon-snapshot.timer" "$UNIT_DIR/wt-platoon-snapshot.service"
        systemctl --user daemon-reload 2>/dev/null || true
        rm -f "$BIN" "$DESKTOP" "$ICON" "$SYMBOLIC" "$AUTOSTART" \
            "$APP_DIR/wt-platoon.py" "$APP_DIR/translations.py" "$APP_DIR/tray.py" \
            "$APP_DIR/wtvector.py"
        rmdir "$APP_DIR" 2>/dev/null || true
        refresh
        echo "WT-Platoon removed."
        exit 0
        ;;
    "") ;;
    --timer) WITH_TIMER=1 ;;
    *)
        echo "Usage: $0 [--timer | --uninstall]" >&2
        exit 1
        ;;
esac

if ! python3 - <<'PY'
import cairo, requests, bs4, gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Gtk, Adw
PY
then
    # pick the command for this distribution (ID, then ID_LIKE, from os-release)
    ids="$( . /etc/os-release 2>/dev/null; echo "${ID:-} ${ID_LIKE:-}" )"
    cmd=""
    for id in $ids; do
        case "$id" in
            arch|cachyos|endeavouros|manjaro)
                cmd="sudo pacman -S python-gobject python-cairo gtk4 libadwaita python-requests python-beautifulsoup4" ;;
            debian|ubuntu|linuxmint|pop)
                cmd="sudo apt install python3-gi python3-gi-cairo gir1.2-gtk-4.0 gir1.2-adw-1 python3-requests python3-bs4" ;;
            fedora)
                cmd="sudo dnf install python3-gobject python3-cairo gtk4 libadwaita python3-requests python3-beautifulsoup4" ;;
            opensuse*|suse)
                cmd="sudo zypper install python3-gobject python3-gobject-cairo python3-gobject-Gdk typelib-1_0-Gtk-4_0 typelib-1_0-Adw-1 python3-requests python3-beautifulsoup4" ;;
        esac
        [ -n "$cmd" ] && break
    done
    echo "Missing dependencies (Python 3.10+, GTK 4.12+, libadwaita 1.5+)." >&2
    if [ -n "$cmd" ]; then
        echo "On this system:" >&2
        echo "  $cmd" >&2
    else
        echo "See the Requirements section of README.md for your distribution." >&2
    fi
    exit 1
fi

install -Dm755 "$SRC/wt-platoon.py" "$APP_DIR/wt-platoon.py"
install -Dm644 "$SRC/translations.py" "$APP_DIR/translations.py"
install -Dm644 "$SRC/tray.py" "$APP_DIR/tray.py"
install -Dm644 "$SRC/wtvector.py" "$APP_DIR/wtvector.py"
install -Dm644 "$SRC/data/icons/hicolor/symbolic/apps/$APP_ID-symbolic.svg" "$SYMBOLIC"
install -Dm644 "$SRC/data/$APP_ID.svg" "$ICON"
mkdir -p "$(dirname "$BIN")" "$(dirname "$DESKTOP")"
ln -sf "$APP_DIR/wt-platoon.py" "$BIN"
# absolute path: ~/.local/bin is not always in the desktop session's PATH
sed "s|^Exec=.*|Exec=\"$BIN\"|" "$SRC/data/$APP_ID.desktop" > "$DESKTOP"
refresh
if [ "$WITH_TIMER" = 1 ]; then
    install -Dm644 "$SRC/data/wt-platoon-snapshot.service" "$UNIT_DIR/wt-platoon-snapshot.service"
    install -Dm644 "$SRC/data/wt-platoon-snapshot.timer" "$UNIT_DIR/wt-platoon-snapshot.timer"
    systemctl --user daemon-reload
    systemctl --user enable --now wt-platoon-snapshot.timer
    echo "Daily background snapshot enabled (systemctl --user status wt-platoon-snapshot.timer)."
fi
VERSION="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$SRC/wt-platoon.py" | head -n 1)"
echo "WT-Platoon ${VERSION:-} installed. Find it in your application menu."
