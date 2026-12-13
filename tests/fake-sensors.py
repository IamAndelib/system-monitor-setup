"""Stand-in for KDE's sensor service: reports a made-up PC. usage: fake-sensors.py SENSORS.json (written by machines.py)"""
import json
import math
import random
import sys
import time

from gi.repository import Gio, GLib

NAME, PATH = "org.kde.ksystemstats1", "/org/kde/ksystemstats1"
XML = f"""<node><interface name="{NAME}">
<method name="allSensors"><arg direction="out" type="a{{s(sssuidd)}}"/></method>
<method name="sensors"><arg direction="in" type="as"/><arg direction="out" type="a{{s(sssuidd)}}"/></method>
<method name="sensorData"><arg direction="in" type="as"/><arg direction="out" type="a(sv)"/></method>
<method name="subscribe"><arg direction="in" type="as"/></method>
<method name="unsubscribe"><arg direction="in" type="as"/></method>
<signal name="newSensorData"><arg type="a(sv)"/></signal>
</interface></node>"""
SENSORS = json.load(open(sys.argv[1]))
start, subscribed, level = time.monotonic(), set(), {}


def value(sensor):
    """A fixed value, a seconds counter, or a wandering [low, high]."""
    v = SENSORS[sensor]["value"]
    if isinstance(v, list):
        low, high, calm = v
        old = level.get(sensor, random.uniform(0.3, 0.6))
        # steady readings drift, rates jump
        new = old + random.uniform(-0.05, 0.05) if calm else random.random() ** 4 if random.random() < 0.35 else old * 0.4
        level[sensor] = min(1, max(0, new))
        v = low + (high - low) * level[sensor]
    elif v == "uptime":
        v = 9000 + time.monotonic() - start
    return GLib.Variant("s", v) if isinstance(v, str) else GLib.Variant("d", float(v)) if math.isfinite(v) else None


info = lambda ids: {i: tuple(SENSORS[i]["info"]) for i in ids if i in SENSORS}
data = lambda ids: [(i, value(i)) for i in ids if i in SENSORS and SENSORS[i]["value"] is not None]


def call(_bus, _sender, _path, _interface, method, args, reply):
    ids = args.unpack()[0] if args.n_children() else SENSORS
    if method in ("allSensors", "sensors"):
        reply.return_value(GLib.Variant("(a{s(sssuidd)})", (info(ids),)))
    elif method == "sensorData":
        reply.return_value(GLib.Variant("(a(sv))", (data(ids),)))
    else:
        (subscribed.update if method == "subscribe" else subscribed.difference_update)(ids)
        reply.return_value(None)


def ready(bus, _name):
    bus.register_object(PATH, Gio.DBusNodeInfo.new_for_xml(XML).interfaces[0], call, None, None)
    GLib.timeout_add(500, lambda: bus.emit_signal(None, PATH, NAME, "newSensorData", GLib.Variant("(a(sv))", (data(subscribed),))) or True)


Gio.bus_own_name(Gio.BusType.SESSION, NAME, Gio.BusNameOwnerFlags.NONE, ready, None, None)
GLib.MainLoop().run()
