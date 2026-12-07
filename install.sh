#!/usr/bin/env bash
# Install WT-Platoon for the current user (no root needed).
#   ./install.sh             install or update
#   ./install.sh --uninstall remove (settings and cache are kept)
set -euo pipefail

APP_ID="io.github.pixtolero.WTPlatoon"
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
APP_DIR="$DATA/wt-platoon"
BIN="$HOME/.local/bin/wt-platoon"
DESKTOP="$DATA/applications/$APP_ID.desktop"
ICON="$DATA/icons/hicolor/scalable/apps/$APP_ID.svg"

refresh() {
    update-desktop-database "$DATA/applications" 2>/dev/null || true
    gtk-update-icon-cache -q -t "$DATA/icons/hicolor" 2>/dev/null || true
}

case "${1:-}" in
    --uninstall)
        rm -f "$BIN" "$DESKTOP" "$ICON" "$APP_DIR/wt-platoon.py" "$APP_DIR/translations.py"
        rmdir "$APP_DIR" 2>/dev/null || true
        refresh
        echo "WT-Platoon removed."
        exit 0
        ;;
    "") ;;
    *)
        echo "Usage: $0 [--uninstall]" >&2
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
    echo "Missing dependencies. On Arch / CachyOS:" >&2
    echo "  sudo pacman -S python-gobject python-cairo gtk4 libadwaita python-requests python-beautifulsoup4" >&2
    exit 1
fi

install -Dm755 "$SRC/wt-platoon.py" "$APP_DIR/wt-platoon.py"
install -Dm644 "$SRC/translations.py" "$APP_DIR/translations.py"
install -Dm644 "$SRC/data/$APP_ID.svg" "$ICON"
mkdir -p "$(dirname "$BIN")" "$(dirname "$DESKTOP")"
ln -sf "$APP_DIR/wt-platoon.py" "$BIN"
# absolute path: ~/.local/bin is not always in the desktop session's PATH
sed "s|^Exec=.*|Exec=\"$BIN\"|" "$SRC/data/$APP_ID.desktop" > "$DESKTOP"
refresh
VERSION="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$SRC/wt-platoon.py" | head -n 1)"
echo "WT-Platoon ${VERSION:-} installed. Find it in your application menu."
