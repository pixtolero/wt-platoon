# SPDX-License-Identifier: MIT
"""System tray icon for WT-Platoon (StatusNotifierItem over D-Bus).

Only Gio is needed. The icon's menu uses the ``com.canonical.dbusmenu``
protocol, which the usual hosts understand (KDE Plasma, Xfce, Cinnamon, and
GNOME with the AppIndicator extension). When no host is running the icon is
simply not shown; it appears as soon as one starts.
"""
import os

from gi.repository import Gio, GLib

WATCHER = "org.kde.StatusNotifierWatcher"
ITEM_PATH = "/StatusNotifierItem"
MENU_PATH = "/MenuBar"
ITEM_IFACE = "org.kde.StatusNotifierItem"
MENU_IFACE = "com.canonical.dbusmenu"

_ITEM_XML = """<node><interface name="org.kde.StatusNotifierItem">
<method name="ContextMenu"><arg type="i" direction="in"/><arg type="i" direction="in"/></method>
<method name="Activate"><arg type="i" direction="in"/><arg type="i" direction="in"/></method>
<method name="SecondaryActivate"><arg type="i" direction="in"/><arg type="i" direction="in"/></method>
<method name="Scroll"><arg type="i" direction="in"/><arg type="s" direction="in"/></method>
<signal name="NewTitle"/><signal name="NewIcon"/><signal name="NewToolTip"/>
<signal name="NewStatus"><arg type="s"/></signal>
<property name="Category" type="s" access="read"/>
<property name="Id" type="s" access="read"/>
<property name="Title" type="s" access="read"/>
<property name="Status" type="s" access="read"/>
<property name="WindowId" type="i" access="read"/>
<property name="IconName" type="s" access="read"/>
<property name="IconThemePath" type="s" access="read"/>
<property name="IconPixmap" type="a(iiay)" access="read"/>
<property name="OverlayIconName" type="s" access="read"/>
<property name="OverlayIconPixmap" type="a(iiay)" access="read"/>
<property name="AttentionIconName" type="s" access="read"/>
<property name="AttentionIconPixmap" type="a(iiay)" access="read"/>
<property name="ToolTip" type="(sa(iiay)ss)" access="read"/>
<property name="ItemIsMenu" type="b" access="read"/>
<property name="Menu" type="o" access="read"/>
</interface></node>"""

_MENU_XML = """<node><interface name="com.canonical.dbusmenu">
<method name="GetLayout">
  <arg type="i" direction="in"/><arg type="i" direction="in"/><arg type="as" direction="in"/>
  <arg type="u" direction="out"/><arg type="(ia{sv}av)" direction="out"/></method>
<method name="GetGroupProperties">
  <arg type="ai" direction="in"/><arg type="as" direction="in"/>
  <arg type="a(ia{sv})" direction="out"/></method>
<method name="GetProperty">
  <arg type="i" direction="in"/><arg type="s" direction="in"/><arg type="v" direction="out"/></method>
<method name="Event">
  <arg type="i" direction="in"/><arg type="s" direction="in"/><arg type="v" direction="in"/>
  <arg type="u" direction="in"/></method>
<method name="AboutToShow"><arg type="i" direction="in"/><arg type="b" direction="out"/></method>
<signal name="LayoutUpdated"><arg type="u"/><arg type="i"/></signal>
<property name="Version" type="u" access="read"/>
<property name="TextDirection" type="s" access="read"/>
<property name="Status" type="s" access="read"/>
<property name="IconThemePath" type="as" access="read"/>
</interface></node>"""


def _noop(*_args):
    return None


class Tray:
    """Tray icon with a left-click action and a menu of (label, callback).

    ``start()`` and ``stop()`` can be called repeatedly (settings toggle)."""

    def __init__(self, title: str, icon_name: str, icon_theme_path: str,
                 on_activate, items: list):
        self.title = title
        self.icon_name = icon_name
        self.icon_theme_path = icon_theme_path
        self.on_activate = on_activate
        self.items = items  # [(label, callback)], ids are 1, 2, ...
        self._conn = None
        self._regs = []
        self._owner = 0
        self._watch = 0
        self._has_name = False
        self._has_watcher = False
        self._announced = False
        self.name = f"org.kde.StatusNotifierItem-{os.getpid()}-1"

    # ---- life cycle ---------------------------------------------------- #

    def start(self) -> bool:
        if self._conn is not None:
            return True
        try:
            conn = Gio.bus_get_sync(Gio.BusType.SESSION, None)
            item = Gio.DBusNodeInfo.new_for_xml(_ITEM_XML).interfaces[0]
            menu = Gio.DBusNodeInfo.new_for_xml(_MENU_XML).interfaces[0]
            self._regs = [
                conn.register_object(ITEM_PATH, item, self._item_call,
                                     self._item_property, None),
                conn.register_object(MENU_PATH, menu, self._menu_call,
                                     self._menu_property, None),
            ]
        except GLib.Error as exc:
            print(f"wt-platoon: no tray icon: {exc.message}")
            self._regs = []
            return False
        self._conn = conn
        self._has_name = self._has_watcher = self._announced = False
        self._owner = Gio.bus_own_name_on_connection(
            conn, self.name, Gio.BusNameOwnerFlags.NONE,
            self._name_acquired, _noop)
        self._watch = Gio.bus_watch_name_on_connection(
            conn, WATCHER, Gio.BusNameWatcherFlags.NONE,
            self._watcher_appeared, self._watcher_vanished)
        return True

    def stop(self):
        conn, self._conn = self._conn, None
        if conn is None:
            return
        if self._watch:
            Gio.bus_unwatch_name(self._watch)
        if self._owner:
            Gio.bus_unown_name(self._owner)  # the host drops the icon
        for reg in self._regs:
            conn.unregister_object(reg)
        self._regs, self._owner, self._watch = [], 0, 0

    # ---- registration with the host ------------------------------------ #

    def _name_acquired(self, *_args):
        self._has_name = True
        self._announce()

    def _watcher_appeared(self, *_args):
        self._has_watcher = True
        self._announced = False  # a restarted host forgets our icon
        self._announce()

    def _watcher_vanished(self, *_args):
        self._has_watcher = False

    def _announce(self):
        if not (self._conn and self._has_name and self._has_watcher) or self._announced:
            return
        self._announced = True
        self._conn.call(
            WATCHER, "/StatusNotifierWatcher", WATCHER,
            "RegisterStatusNotifierItem", GLib.Variant("(s)", (self.name,)),
            None, Gio.DBusCallFlags.NONE, -1, None, self._announce_done)

    def _announce_done(self, conn, result):
        try:
            conn.call_finish(result)
        except GLib.Error as exc:
            self._announced = False
            print(f"wt-platoon: tray registration failed: {exc.message}")

    # ---- org.kde.StatusNotifierItem ------------------------------------ #

    def _item_call(self, _conn, _sender, _path, _iface, method, _params, invocation):
        if method in ("Activate", "SecondaryActivate"):
            self.on_activate()
        invocation.return_value(None)  # ContextMenu / Scroll: the host shows the menu

    def _item_property(self, _conn, _sender, _path, _iface, name):
        empty_pixmap = GLib.Variant("a(iiay)", [])
        values = {
            "Category": GLib.Variant("s", "ApplicationStatus"),
            "Id": GLib.Variant("s", "wt-platoon"),
            "Title": GLib.Variant("s", self.title),
            "Status": GLib.Variant("s", "Active"),
            "WindowId": GLib.Variant("i", 0),
            "IconName": GLib.Variant("s", self.icon_name),
            "IconThemePath": GLib.Variant("s", self.icon_theme_path),
            "IconPixmap": empty_pixmap,
            "OverlayIconName": GLib.Variant("s", ""),
            "OverlayIconPixmap": empty_pixmap,
            "AttentionIconName": GLib.Variant("s", ""),
            "AttentionIconPixmap": empty_pixmap,
            "ToolTip": GLib.Variant("(sa(iiay)ss)", ("", [], self.title, "")),
            "ItemIsMenu": GLib.Variant("b", False),
            "Menu": GLib.Variant("o", MENU_PATH),
        }
        return values.get(name)

    # ---- com.canonical.dbusmenu ---------------------------------------- #

    def _entry(self, index: int):
        label = self.items[index - 1][0]
        props = {"label": GLib.Variant("s", label),
                 "enabled": GLib.Variant("b", True),
                 "visible": GLib.Variant("b", True)}
        return (index, props, [])

    def _menu_call(self, _conn, _sender, _path, _iface, method, params, invocation):
        if method == "GetLayout":
            children = [GLib.Variant("(ia{sv}av)", self._entry(i))
                        for i in range(1, len(self.items) + 1)]
            root = (0, {"children-display": GLib.Variant("s", "submenu")}, children)
            invocation.return_value(GLib.Variant("(u(ia{sv}av))", (1, root)))
        elif method == "GetGroupProperties":
            ids = params.unpack()[0] or range(1, len(self.items) + 1)
            entries = [(i, self._entry(i)[1]) for i in ids if 1 <= i <= len(self.items)]
            invocation.return_value(GLib.Variant("(a(ia{sv}))", (entries,)))
        elif method == "GetProperty":
            item_id, name = params.unpack()
            value = (self._entry(item_id)[1].get(name)
                     if 1 <= item_id <= len(self.items) else None)
            if value is None:
                invocation.return_dbus_error(
                    "org.freedesktop.DBus.Error.InvalidArgs", "unknown property")
            else:
                invocation.return_value(GLib.Variant("(v)", (value,)))
        elif method == "Event":
            item_id, event, _data, _stamp = params.unpack()
            invocation.return_value(None)
            if event == "clicked" and 1 <= item_id <= len(self.items):
                self.items[item_id - 1][1]()
        elif method == "AboutToShow":
            invocation.return_value(GLib.Variant("(b)", (False,)))
        else:
            invocation.return_dbus_error(
                "org.freedesktop.DBus.Error.UnknownMethod", method)

    def _menu_property(self, _conn, _sender, _path, _iface, name):
        return {
            "Version": GLib.Variant("u", 3),
            "TextDirection": GLib.Variant("s", "ltr"),
            "Status": GLib.Variant("s", "normal"),
            "IconThemePath": GLib.Variant("as", []),
        }.get(name)
