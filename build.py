#!/usr/bin/python3
"""Build the System Monitor pages and the tabbed table into a folder.

usage: build.py OUTDIR [--keep PAGESDIR]

OUTDIR gets plasma-systemmonitor/*.page and ksysguard/sensorfaces/, laid out
like ~/.local/share. With --keep, the columns, sorting and panel settings of
the Processes and Details tables are taken from the pages in PAGESDIR.
"""
import argparse
import json
import re
import shutil
import socket
import sys
from pathlib import Path

sys.dont_write_bytecode = True
import build_face  # noqa: E402
import hardware  # noqa: E402

KDE = "org.kde.ksysguard."
# Windows Task Manager's colours, then a lighter partner for second lines
BLUE, PURPLE, GREEN, BROWN = "17,125,187", "139,18,174", "77,166,12", "167,79,1"
SKY, LILAC, LIME, SAND = "120,190,230", "196,140,214", "160,210,120", "222,160,110"
TEAL, ORANGE, RED, AMBER, GREY = "38,166,154", "230,126,34", "218,68,83", "246,190,0", "128,128,128"
PERCENT = dict(rangeAutoY="false", rangeFromY=0, rangeToY=100)
GRAPH = dict(lineChartSmooth="false", lineChartFillOpacity=15, showLegend="false", showGridLines="true", showYAxisLabels="true", historyAmount=60)


class Page:
    """One .page file: rows of equally wide columns, each holding one or more faces.

    Sensors this PC does not have are left out, and so are faces and rows with none left.
    """
    sensors = {}

    def __init__(self, title, icon, margin=2, load="onstart"):
        self.faces, self.rows, self.actions = [], [], ""
        self.head = f"[page]\nTitle={title}\nicon={icon}\nloadType={load}\nmargin={margin}\nversion=1\n"

    def face(self, kind, high=(), low=(), colors=None, labels=None, title="", **options):
        here = lambda ids: [i for i in ids if i in self.sensors or "(" in i]    # "(" = a pattern, matched by the app
        if high and not here(high):
            return None
        high, low = here(high), here(low)
        used = lambda k: k in self.sensors and any(k == i or "(" in i and re.fullmatch(i, k) for i in (*high, *low))
        colors, labels = ({k: v for k, v in (d or {}).items() if v and used(k)} for d in (colors, labels))
        face = f"Face-{70000001 + len(self.faces)}"
        kind = kind if "." in kind else KDE + kind
        ids = lambda sensors: json.dumps(list(sensors)).replace("\\", "\\\\")
        lines = lambda d: "".join(f"{k}={v}\n" for k, v in d.items())
        t = f"\n[{face}][Appearance]\nchartFace={kind}\nshowTitle={'true' if title else 'false'}\nTitle={title}\n"
        if colors:
            t += f"\n[{face}][SensorColors]\n" + lines(colors)
        if labels:
            t += f"\n[{face}][SensorLabels]\n" + lines(labels)
        if high or low:
            t += f"\n[{face}][Sensors]\nhighPrioritySensorIds={ids(high)}\nlowPrioritySensorIds={ids(low)}\n"
        if options:
            t += f"\n[{face}][{kind}][General]\n" + lines(options)
        self.faces.append(t)
        return face

    def graph(self, title, lines, colors, numbers=None, legend=True, **options):
        """Line chart. lines are drawn; numbers are only listed under the graph, in grey."""
        numbers = numbers or {}
        return self.face("linechart", high=lines, low=numbers, title=title, labels={**lines, **numbers},
                         colors={**dict(zip(lines, colors)), **{k: GREY for k in numbers}},
                         **{**GRAPH, "showLegend": str(legend).lower(), **options})

    def info(self, left, right, keys=None, titles=("", "")):
        """Two lists of numbers in one card; keys = colours of the graph lines they belong to."""
        faces = (self.face("textonly", high=d, labels=d, title=t, colors={k: (keys or {}).get(k, GREY) for k in d}) for d, t in zip((left, right), titles))
        return tuple(f for f in faces if f)

    def row(self, *columns, height="maximum", background=True, margins=True):
        columns = [c for c in columns if c]
        if columns:
            self.rows.append((height, background, margins, columns))

    def write(self, path):
        # No heading rows (isTitle): System Monitor 6.8 sometimes draws the next row over them (KDE bug 515590)
        t = self.head + f"actionsFace={self.actions}\n" + "".join(self.faces)
        for r, (height, background, margins, columns) in enumerate(self.rows):
            t += f"\n[page][row-{r}]\nTitle=\nheightMode={height}\nisTitle=false\nname=row-{r}\n"
            for c, faces in enumerate(columns):
                t += f"\n[page][row-{r}][column-{c}]\nname=column-{c}\nnoMargins={str(not margins).lower()}\nshowBackground={str(background).lower()}\n"
                for n, face in enumerate(faces if isinstance(faces, tuple) else (faces,)):
                    t += f"\n[page][row-{r}][column-{c}][section-{n}]\nface={face}\nisSeparator=false\nname=section-{n}\n"
        path.write_text(t)


def kept_settings(pages):
    """Table settings the user changed in the app, as saved in their current pages: (Processes, Details)."""
    apps, procs = {}, {}
    tab = {build_face.detail_key(k): k for k in "viewMode userFilterMode sortedColumns columnWidths sortColumn sortDirection columnDisplay".split()}
    for path in sorted(pages.glob("tm-*.page")):
        target = None
        for line in path.read_text().splitlines():
            if line.startswith("["):
                face = re.fullmatch(r"\[Face-\d+\]\[(.+)\]\[General\]", line)
                target = None
                if face and path.name.startswith(("tm-1-", "tm-2-details", "tm-8-")):   # tm-8 = older name of Details
                    target = procs if face[1] == KDE + "processtable" else apps
            elif target is not None and "=" in line:
                key, value = line.split("=", 1)
                if target is apps and key in tab:
                    procs[tab[key]] = value
                else:
                    target[key] = value
    return apps, procs


def build(out, keep=None):
    Page.sensors = found = hardware.sensors()
    disk, root, boot = hardware.storage()
    hw = hardware.load(found, disk)
    adapters, gpus, batteries = hardware.networks(found), [g for g in hardware.gpus(found) if g in hw], hardware.batteries(found)
    pages, faces = out / "plasma-systemmonitor", out / "ksysguard/sensorfaces"
    pages.mkdir(parents=True, exist_ok=True)
    shutil.copytree(Path(__file__).parent / "faces", faces, dirs_exist_ok=True)

    cpu, load, speed = "cpu/all/", "cpu/all/usage", "cpu/all/averageFrequency"
    mem, swap = "memory/physical/", "memory/swap/"
    read, write, part = f"disk/{disk}/read", f"disk/{disk}/write", f"disk/{root}/"
    fan, case_fans = hw["cpu"]["fan"], hw["cpu"]["case_fans"]
    names = lambda section: (hw[section]["name"], hw[section]["detail"])
    gpu_title = lambda gpu: gpu.replace("gpu", "GPU ")
    network_titles = {"wifi": "Wi-Fi", "ethernet": "Ethernet"}

    # Overview: every part of this PC gets a card, spread over two rows
    p = Page("Overview", "dashboard-show")
    cards = [p.graph("CPU", {load: "Utilization"}, [BLUE], {speed: "Speed", cpu + "averageTemperature": "Temperature", fan: "Fan"}, **PERCENT),
             p.graph("Memory", {mem + "usedPercent": "In use"}, [PURPLE], {mem + "used": "Used", mem + "free": "Available"}, **PERCENT)]
    for gpu in sorted(gpus[:2]):
        g = f"gpu/{gpu}/"
        cards.append(p.graph(gpu_title(gpu) if len(gpus) > 1 else "GPU", {g + "usage": "Utilization"}, [BLUE],
                             {g + "usedVram": "Memory", g + "temperature": "Temperature", g + "fan1": "Fan"}, **PERCENT))
    cards.append(p.graph("Disk", {read: "Read", write: "Write"}, [GREEN, LIME], {part + "free": "Free", hw["disk"]["temperature"]: "Temp"}))
    for interface, kind in adapters[:1]:
        net = f"network/{interface}/"
        cards.append(p.graph(network_titles[kind], {net + "downloadBits": "Receive", net + "uploadBits": "Send"}, [BROWN, SAND], {net + "signal": "Signal"}))
    for battery in list(batteries.values())[:1]:
        cards.append(p.graph("Battery", {battery + "/chargePercentage": "Charge"}, [TEAL], {battery + "/charge": "Energy left", battery + "/chargeRate": "Power"}, **PERCENT))
    pc = {"os/system/name": "System", "os/system/version": "Version", "os/kernel/version": "Kernel", "os/plasma/plasmaVersion": "Plasma",
          "os/plasma/kfVersion": "Frameworks", "os/plasma/qtVersion": "Qt", "os/plasma/windowsystem": "Session", "os/system/uptime": "Up time"}
    for name, battery in batteries.items():
        label = "Battery" if len(batteries) == 1 else name
        pc |= {battery + "/capacity": f"{label} capacity", battery + "/health": f"{label} health"}
    cards.append(p.face("local.taskmanager.list", high=pc, labels=pc, colors={k: GREY for k in pc}, title=socket.gethostname().split(".")[0]))
    cards = [c for c in cards if c]
    half = (len(cards) + 1) // 2
    p.row(*cards[:half])
    p.row(*cards[half:])
    p.write(pages / "tm-0-overview.page")

    # Processes, with Details as its second tab
    apps = "appName usage memory ioCharactersActuallyReadRate ioCharactersActuallyWrittenRate netInbound netOutbound gpu_usage gpu_memory".split()
    procs = "name pid username usage memory totalTime numThreads command".split()
    display = lambda cols: json.dumps({c: "textScaled" if c == "usage" else "text" for c in cols})
    kept_apps, kept_procs = kept_settings(keep) if keep else ({}, {})
    app_settings = {**dict(sortedColumns=",".join(apps), columnDisplay=display(apps), columnWidths="0.22,0.08,0.10,0.10,0.10,0.10,0.10,0.10,0.10",
                           sortColumn="usage", sortDirection=1, showDetails="true"), **kept_apps}
    proc_settings = {**dict(sortedColumns=",".join(procs), columnDisplay=display(procs), columnWidths="0.2,0.08,0.10,0.08,0.10,0.10,0.07,0.27",
                            sortColumn="name", sortDirection=0, userFilterMode=3), **kept_procs}
    try:
        build_face.build(faces)
        tables = [("tm-1-processes", "Processes", "view-list-details-symbolic", build_face.ID,
                   {**app_settings, **{build_face.detail_key(k): v for k, v in proc_settings.items() if k not in build_face.SHARED}})]
    except (build_face.TablesDiffer, OSError) as e:
        shutil.rmtree(faces / build_face.ID, ignore_errors=True)
        print(f"NOTE: the tabbed table does not fit this version of Plasma, so Processes and Details become two pages.\n      ({e})")
        tables = [("tm-1-processes", "Processes", "view-list-details-symbolic", "applicationstable", {**app_settings, "showDetails": kept_apps.get("showDetails", "false")}),
                  ("tm-2-details", "Details", "view-process-system-symbolic", "processtable", proc_settings)]
    for file, title, icon, face, settings in tables:
        p = Page(title, icon, 0, "")
        p.actions = p.face(face, **settings)
        p.row(p.actions, height="balanced", background=False, margins=False)
        p.write(pages / f"{file}.page")

    # CPU: one graph per thread, then the total beside its numbers
    p = Page("CPU", "speedometer-symbolic")
    threads = sorted(int(s[7:-6]) for s in found if re.fullmatch(r"cpu/cpu\d+/usage", s))
    # Up to three rows if they fit, full rows if possible
    fits = [n for n in range(4, 9) if len(threads) <= n * 3]
    wide = next((n for n in fits if len(threads) % n == 0), fits[0] if fits else 8)
    clocks = len(threads) <= wide * 3   # beyond three rows, leave room for the total below
    for first in range(0, len(threads), wide):
        p.row(*(p.face("linechart", high=[f"cpu/cpu{n}/usage"], low=[f"cpu/cpu{n}/frequency"] if clocks else [],
                       colors={f"cpu/cpu{n}/usage": BLUE, f"cpu/cpu{n}/frequency": GREY}, labels={f"cpu/cpu{n}/usage": f"CPU {n}" if wide < 7 else str(n), f"cpu/cpu{n}/frequency": "Speed"},
                       **{**GRAPH, "showLegend": "true", "showYAxisLabels": "false"}, **PERCENT) for n in threads[first:first + wide]), height="balanced")
    p.row(p.graph("Total utilization", {load: ""}, [BLUE], legend=False, **PERCENT),
          p.info({load: "Utilization", cpu + "user": "Apps", cpu + "system": "System", speed: "Average speed", cpu + "maximumFrequency": "Fastest core", "os/system/uptime": "Up time"},
                 {cpu + "averageTemperature": "Temperature", hw["cpu"]["board_temperature"]: hw["cpu"]["board_temperature_label"], fan: "CPU fan", case_fans: "Case fans",
                  "cpu/loadaverages/loadaverage1": "Load, 1 min", "cpu/loadaverages/loadaverage15": "Load, 15 min"}, {load: BLUE}, names("cpu")))
    p.write(pages / "tm-3-cpu.page")

    # Memory and disk
    others = hardware.other_disks(found, disk)
    p = Page("Memory" if others else "Memory and Disk", "media-flash-memory-stick-symbolic")
    used, swapped = mem + "usedPercent", swap + "usedPercent"
    p.row(p.graph("Memory usage", {used: "", swapped: ""}, [PURPLE, LILAC], legend=False, **PERCENT),
          p.info({used: "In use", mem + "used": "In use (size)", mem + "application": "Apps", mem + "cache": "Cached", mem + "free": "Available"},
                 {mem + "total": "Usable", swapped: "Swap in use", swap + "used": "Swap (size)", swap + "total": "Swap total", "pressure/memory/some10Sec": "Memory pressure"},
                 {used: PURPLE, swapped: LILAC}, names("memory")))
    if others:   # too much for one page
        p.write(pages / "tm-4-memory.page")
        p = Page("Disks", "drive-harddisk-symbolic")
    p.row(p.graph("Disk transfer rate", {read: "", write: ""}, [GREEN, LIME], legend=False),
          p.info({read: "Read", write: "Write", "pressure/io/some10Sec": "Waiting on disk", hw["disk"]["temperature"]: "Temperature"},
                 {f"disk/{disk}/total": "Capacity", part + "used": "Used", part + "free": "Free", part + "usedPercent": "Full"}, {read: GREEN, write: LIME}, names("disk")))
    p.row(*(p.graph(model, {f"disk/{d}/read": "Read", f"disk/{d}/write": "Write"}, [GREEN, LIME]) for d, model in others.items()))
    bars = {part + "used": GREEN, **({f"disk/{boot}/used": LIME} if boot else {})}
    p.row(p.face("horizontalbars", high=["disk/(?!all).*/used"], colors=bars, title="Storage"), height="minimum")
    p.write(pages / ("tm-4-storage.page" if others else "tm-4-memory.page"))

    # One page per GPU
    for gpu in gpus:
        p, card, g = Page(gpu_title(gpu), "monitor-symbolic"), hw[gpu], f"gpu/{gpu}/"
        core, vclock, hotspot, power = g + "coreFrequency", g + "memoryFrequency", g + card["hotspot"], g + card["power"]
        power_scale, clock_scale = (dict(rangeAutoY="false", rangeFromY=0, rangeToY=card[k]) if card[k] else {} for k in ("power_max", "clock_max"))
        p.row(p.graph("Utilization", {g + "usage": ""}, [BLUE], legend=False, **PERCENT),
              p.info({g + "usage": "Utilization", g + "usedVram": "Memory in use", g + "totalVram": "Memory total", core: "Core clock", vclock: "Memory clock"},
                     {g + "temperature": "Temperature", hotspot: "Hotspot", power: "Power draw", g + "fan1": "Fan", g + "in0": "Core voltage"}, {g + "usage": BLUE}, names(gpu)))
        p.row(p.graph("Memory", {g + "usedPercent": "Memory in use"}, [PURPLE], **PERCENT),
              p.graph("Temperature", {g + "temperature": "Edge", hotspot: "Hotspot"} if hotspot in found else {g + "temperature": "Temperature"}, [ORANGE, RED], **{**PERCENT, "rangeToY": 110}))
        p.row(p.graph("Clock speeds", {core: "Core clock", vclock: "Memory clock"}, [BLUE, SKY], **clock_scale),
              p.graph("Power", {power: "Power draw"}, [AMBER], **power_scale))
        p.write(pages / f"tm-5-{gpu}.page")

    # One page per network adapter
    for interface, kind in adapters:
        wireless, net = kind == "wifi", f"network/{interface}/"
        down, up, signal = net + "downloadBits", net + "uploadBits", net + "signal"
        p = Page(network_titles[kind], "network-wireless-symbolic" if wireless else "network-wired-symbolic")
        info = p.info({down: "Receive", up: "Send", net + "totalDownload": "Total received", net + "totalUpload": "Total sent", signal: "Signal strength"},
                      {net + "network": "Network", net + "ipv4address": "IPv4 address", net + "ipv4gateway": "Gateway", net + "ipv4dns": "DNS server", net + "ipv4subnet": "Subnet mask"},
                      {down: BROWN, up: SAND, signal: TEAL}, names(kind))
        if wireless:
            p.row(p.graph("Receive", {down: "Receive"}, [BROWN], legend=False), p.graph("Send", {up: "Send"}, [SAND], legend=False))
            p.row(p.graph("Signal strength", {signal: "Signal"}, [TEAL], legend=False, **PERCENT), info)
        else:
            p.row(p.graph("Transfer rate", {down: "Receive", up: "Send"}, [BROWN, SAND], legend=False), info)
        cols = "appName netInbound netOutbound".split()
        p.row(p.face("applicationstable", sortedColumns=",".join(cols), columnDisplay=display(cols), columnWidths="0.6,0.195,0.195", sortColumn="netInbound", sortDirection=1, showDetails="false", showToolBar="false"), margins=False)
        p.write(pages / f"tm-6-{kind}-{interface}.page")

    # Batteries, usually one
    p = Page("Battery", "battery-full-symbolic")
    for name, battery in batteries.items():
        b = battery + "/"
        charge, rate = b + "chargePercentage", b + "chargeRate"
        p.row(p.graph("Charge" if len(batteries) == 1 else f"{name} charge", {charge: ""}, [TEAL], legend=False, **PERCENT),
              p.info({charge: "Charge", b + "charge": "Energy left", rate: "Power"},
                     {b + "capacity": "Full charge holds", b + "design": "When new", b + "health": "Health"}, {charge: TEAL, rate: AMBER}, names(name)))
        p.row(p.graph("Power, below zero on battery" if len(batteries) == 1 else f"{name} power, below zero on battery", {rate: ""}, [AMBER], legend=False, lineChartFillOpacity=0))   # filled, more use would look like less
    if batteries:
        p.write(pages / "tm-7-battery.page")

    parts = [f"{len(threads)} CPU threads", f"disk {', '.join([disk, *others])}", *map(gpu_title, gpus), *(f"{network_titles[k]} {i}" for i, k in adapters), *(f"battery {b}" for b in batteries)]
    print(f"Built {len(list(pages.glob('*.page')))} pages for this PC: {'; '.join(parts)}")


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    args.add_argument("outdir", type=Path)
    args.add_argument("--keep", type=Path)
    args = args.parse_args()
    build(args.outdir, args.keep)
    if old := hardware.renamed(Page.sensors):
        print(f"\nNetwork adapter left out: KDE's sensor service still lists it under an old name ({', '.join(old)}).\n"
              "To fix it: systemctl --user restart plasma-ksystemstats, then run ./install.sh again.\n")
