# WT-Platoon — system-wide install (FHS layout, GNU conventions).
#
#   make              print this help
#   make install      install for all users (needs root, or use DESTDIR for packaging)
#   make install-systemd
#                     also install the daily snapshot systemd user units
#   make uninstall    remove installed files
#
# Overridable locations:
#   make install PREFIX=/usr/local
#   make install DESTDIR=/tmp/pkg PREFIX=/usr
#
PREFIX ?= /usr
BINDIR ?= $(PREFIX)/bin
DATADIR ?= $(PREFIX)/share
APPDIR ?= $(DATADIR)/wt-platoon
DESKTOPDIR ?= $(DATADIR)/applications
ICONDIR ?= $(DATADIR)/icons/hicolor
UNITDIR ?= $(PREFIX)/lib/systemd/user

APP_ID := io.github.pixtolero.WTPlatoon
SOURCES := wt-platoon.py translations.py tray.py wtvector.py
UNITS := data/wt-platoon-snapshot.service data/wt-platoon-snapshot.timer

VERSION := $(shell sed -n 's/^__version__ = "\(.*\)"/\1/p' wt-platoon.py | head -n 1)

.PHONY: all install install-systemd uninstall help

all: help

help:
	@echo "WT-Platoon $(VERSION)"
	@echo "  make install           install system-wide (PREFIX=$(PREFIX))"
	@echo "  make install-systemd   install and enable the daily snapshot timer"
	@echo "  make uninstall         remove installed files"

install: $(SOURCES)
	install -d $(DESTDIR)$(APPDIR) $(DESTDIR)$(BINDIR) \
	    $(DESTDIR)$(DESKTOPDIR) \
	    $(DESTDIR)$(ICONDIR)/scalable/apps \
	    $(DESTDIR)$(ICONDIR)/symbolic/apps
	install -m755 wt-platoon.py $(DESTDIR)$(APPDIR)/wt-platoon.py
	install -m644 translations.py $(DESTDIR)$(APPDIR)/translations.py
	install -m644 tray.py $(DESTDIR)$(APPDIR)/tray.py
	install -m644 wtvector.py $(DESTDIR)$(APPDIR)/wtvector.py
	ln -sf ../share/wt-platoon/wt-platoon.py $(DESTDIR)$(BINDIR)/wt-platoon
	install -m644 data/$(APP_ID).desktop $(DESTDIR)$(DESKTOPDIR)/$(APP_ID).desktop
	install -m644 data/$(APP_ID).svg \
	    $(DESTDIR)$(ICONDIR)/scalable/apps/$(APP_ID).svg
	install -m644 data/icons/hicolor/symbolic/apps/$(APP_ID)-symbolic.svg \
	    $(DESTDIR)$(ICONDIR)/symbolic/apps/$(APP_ID)-symbolic.svg
ifeq ($(strip $(DESTDIR)),)
	-update-desktop-database $(DESKTOPDIR)
	-gtk-update-icon-cache -q -t $(ICONDIR)
endif

install-systemd: install $(UNITS)
	install -d $(DESTDIR)$(UNITDIR)
	sed 's|^ExecStart=.*|ExecStart=$(BINDIR)/wt-platoon --snapshot|' \
	    data/wt-platoon-snapshot.service > $(DESTDIR)$(UNITDIR)/wt-platoon-snapshot.service
	chmod 644 $(DESTDIR)$(UNITDIR)/wt-platoon-snapshot.service
	install -m644 data/wt-platoon-snapshot.timer $(DESTDIR)$(UNITDIR)
ifeq ($(strip $(DESTDIR)),)
	@if [ "$$(id -u)" = 0 ]; then \
	    echo "Each user enables the timer with:"; \
	    echo "  systemctl --user daemon-reload && systemctl --user enable --now wt-platoon-snapshot.timer"; \
	else \
	    systemctl --user daemon-reload; \
	    systemctl --user enable --now wt-platoon-snapshot.timer; \
	fi
endif

uninstall:
	-systemctl --user disable --now wt-platoon-snapshot.timer
	rm -f $(DESTDIR)$(UNITDIR)/wt-platoon-snapshot.service \
	    $(DESTDIR)$(UNITDIR)/wt-platoon-snapshot.timer
	rm -f $(DESTDIR)$(BINDIR)/wt-platoon
	rm -f $(DESTDIR)$(DESKTOPDIR)/$(APP_ID).desktop
	rm -f $(DESTDIR)$(ICONDIR)/scalable/apps/$(APP_ID).svg
	rm -f $(DESTDIR)$(ICONDIR)/symbolic/apps/$(APP_ID)-symbolic.svg
	rm -rf $(DESTDIR)$(APPDIR)
	-update-desktop-database $(DESTDIR)$(DESKTOPDIR)
	-gtk-update-icon-cache -q -t $(DESTDIR)$(ICONDIR)
