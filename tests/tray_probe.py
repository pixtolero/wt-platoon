"""Run by tests/test_tray.py inside a private D-Bus session: starts the tray,
plays the part of the tray host (watcher) and of its menu client.
Exit codes: 0 ok, 77 cannot run here, 1 failure."""
import sys
import threading
from pathlib import Path

try:
    import gi
    from gi.repository import Gio, GLib
except Exception:
    sys.exit(77)

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import tray  # noqa: E402

registered = threading.Event()
names = []
clicks = []
WATCHER_XML = """<node><interface name="org.kde.StatusNotifierWatcher">
<method name="RegisterStatusNotifierItem"><arg type="s" direction="in"/></method>
</interface></node>"""


def watcher_call(_c, _s, _p, _i, _m, params, invocation):
    names.append(params.unpack()[0])
    invocation.return_value(None)
    registered.set()


conn = Gio.bus_get_sync(Gio.BusType.SESSION, None)
conn.register_object("/StatusNotifierWatcher",
                     Gio.DBusNodeInfo.new_for_xml(WATCHER_XML).interfaces[0],
                     watcher_call, None, None)
Gio.bus_own_name_on_connection(conn, tray.WATCHER, Gio.BusNameOwnerFlags.NONE,
                               lambda *a: None, lambda *a: None)
icon = tray.Tray("WT-Platoon", "wt-icon-symbolic", "/tmp/icons",
                 lambda: clicks.append("activate"),
                 [("Show", lambda: clicks.append("show")),
                  ("Quit", lambda: clicks.append("quit"))])
assert icon.start()
loop = GLib.MainLoop()
failure = []


def client():
    try:
        assert registered.wait(10), "tray did not register with the watcher"
        assert names[0].startswith("org.kde.StatusNotifierItem-"), names
        addr = Gio.dbus_address_get_for_bus_sync(Gio.BusType.SESSION, None)
        c = Gio.DBusConnection.new_for_address_sync(
            addr, Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT
            | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION, None, None)

        def call(path, iface, method, args, out):
            return c.call_sync(names[0], path, iface, method, args,
                               GLib.VariantType(out), Gio.DBusCallFlags.NONE,
                               5000, None).unpack()

        props = call(tray.ITEM_PATH, "org.freedesktop.DBus.Properties", "GetAll",
                     GLib.Variant("(s)", (tray.ITEM_IFACE,)), "(a{sv})")[0]
        assert props["IconName"] == "wt-icon-symbolic", props
        assert props["IconThemePath"] == "/tmp/icons", props
        assert props["Menu"] == tray.MENU_PATH and props["ItemIsMenu"] is False
        _, (root_id, _p, children) = call(
            tray.MENU_PATH, tray.MENU_IFACE, "GetLayout",
            GLib.Variant("(iias)", (0, -1, [])), "(u(ia{sv}av))")
        labels = [ch[1]["label"] for ch in children]
        assert (root_id, labels) == (0, ["Show", "Quit"]), (root_id, labels)
        group = call(tray.MENU_PATH, tray.MENU_IFACE, "GetGroupProperties",
                     GLib.Variant("(aias)", ([], [])), "(a(ia{sv}))")[0]
        assert [g[0] for g in group] == [1, 2], group
        call(tray.MENU_PATH, tray.MENU_IFACE, "Event",
             GLib.Variant("(isvu)", (2, "clicked", GLib.Variant("i", 0), 0)), "()")
        call(tray.ITEM_PATH, tray.ITEM_IFACE, "Activate",
             GLib.Variant("(ii)", (0, 0)), "()")
        assert clicks == ["quit", "activate"], clicks
        c.close_sync(None)
    except BaseException as exc:  # noqa: BLE001 - report everything
        failure.append(repr(exc))
    finally:
        GLib.idle_add(loop.quit)


threading.Thread(target=client, daemon=True).start()
GLib.timeout_add_seconds(20, lambda: (failure.append("timeout"), loop.quit()))
loop.run()
icon.stop()
if failure:
    print("FAIL:", failure[0])
    sys.exit(1)
print("tray probe ok")
