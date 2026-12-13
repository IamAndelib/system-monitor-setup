"""Answer "which Plasma version is this?" in the test session, where no desktop runs."""
import sys

from gi.repository import Gio, GLib

XML = '<node><interface name="org.qtproject.Qt.QCoreApplication"><property name="applicationVersion" type="s" access="read"/></interface></node>'


def ready(bus, _name):
    bus.register_object("/MainApplication", Gio.DBusNodeInfo.new_for_xml(XML).interfaces[0], None, lambda *_: GLib.Variant("s", sys.argv[1]), None)


Gio.bus_own_name(Gio.BusType.SESSION, "org.kde.plasmashell", Gio.BusNameOwnerFlags.NONE, ready, None, None)
GLib.MainLoop().run()
