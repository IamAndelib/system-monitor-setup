#!/usr/bin/python3
"""Build the System Monitor pages and the tabbed table into a folder.

usage: build.py OUTDIR [--keep PAGESDIR]

OUTDIR gets plasma-systemmonitor/*.page and ksysguard/sensorfaces/, laid out
like ~/.local/share. With --keep, the columns, sorting and panel settings of
the Processes and Details tables are taken from the pages in PAGESDIR.
"""
import argparse
import json
import os
import pwd
import socket
import subprocess
import sys
import tomllib
from pathlib import Path

sys.dont_write_bytecode = True
import build_face  # noqa: E402

KDE = "org.kde.ksysguard."
# Windows Task Manager's colours, then a lighter partner for second lines
BLUE, PURPLE, GREEN, BROWN = "17,125,187", "139,18,174", "77,166,12", "167,79,1"
SKY, LILAC, LIME, SAND = "120,190,230", "196,140,214", "160,210,120", "222,160,110"
TEAL, ORANGE, RED, AMBER, GREY = "38,166,154", "230,126,34", "218,68,83", "246,190,0", "128,128,128"
PERCENT = dict(rangeAutoY="false", rangeFromY=0, rangeToY=100)
GRAPH = dict(lineChartSmooth="false", lineChartFillOpacity=15, showLegend="false", showGridLines="true", showYAxisLabels="true", historyAmount=60)


class Page:
    """One .page file: rows of equally wide columns, each holding one or more faces."""

    def __init__(self, title, icon, margin=2, load="onstart"):
        self.faces, self.rows, self.actions = [], [], ""
        self.head = f"[page]\nTitle={title}\nicon={icon}\nloadType={load}\nmargin={margin}\nversion=1\n"

    def face(self, kind, high=(), low=(), colors=None, labels=None, title="", **options):
        face = f"Face-{70000001 + len(self.faces)}"
        kind = kind if "." in kind else KDE + kind
        ids = lambda sensors: json.dumps(list(sensors)).replace("\\", "\\\\")
        lines = lambda d: "".join(f"{k}={v}\n" for k, v in d.items())
        t = f"\n[{face}][Appearance]\nchartFace={kind}\nshowTitle={'true' if title else 'false'}\nTitle={title}\n"
        if colors:
            t += f"\n[{face}][SensorColors]\n" + lines(colors)
        labels = {k: v for k, v in (labels or {}).items() if v}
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
        return tuple(self.face("textonly", high=d, labels=d, title=t, colors={k: (keys or {}).get(k, GREY) for k in d})
                     for d, t in zip((left, right), titles))

    def row(self, *columns, height="maximum", background=True, margins=True):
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


def find_hardware():
    """Disk and partition that hold the home folder, the /boot partition, and the Wi-Fi adapter."""
    home = subprocess.run(["findmnt", "-no", "SOURCE", "-T", pwd.getpwuid(os.getuid()).pw_dir], capture_output=True, text=True, check=True).stdout.split("[")[0].strip()
    ask = lambda dev, col: subprocess.run(["lsblk", "-no", col, dev], capture_output=True, text=True, check=True).stdout.split()
    disk = ask(home, "PKNAME")[0]
    boot = next((line.split()[0] for line in subprocess.run(["lsblk", "-nro", "UUID,MOUNTPOINTS", f"/dev/{disk}"], capture_output=True, text=True, check=True).stdout.splitlines()
                 if line.split()[1:] == ["/boot"]), None)
    wifi = next((n.name for n in sorted(Path("/sys/class/net").iterdir()) if (n / "wireless").exists()), None)
    return disk, ask(home, "UUID")[0], boot, wifi


def kept_settings(pages):
    """Table settings the user changed in the app, as saved in their current pages."""
    kept = {}
    sources = (("tm-1-processes.page", "local.applicationstable.bottomdetails", str),   # before the tabs
               ("tm-8-details.page", KDE + "processtable", build_face.detail_key),
               ("tm-1-processes.page", build_face.ID, str))
    for file, face, rename in sources:
        path, inside = pages / file, False
        for line in path.read_text().splitlines() if path.exists() else ():
            if line.startswith("["):
                inside = line.endswith(f"][{face}][General]")
            elif inside and "=" in line:
                key, value = line.split("=", 1)
                if rename is str or key not in build_face.SHARED:
                    kept[rename(key)] = value
    return kept


def build(out, keep=None):
    hw = tomllib.loads((Path(__file__).parent / "hardware.toml").read_text())
    disk, root, boot, wifi = find_hardware()
    pages = out / "plasma-systemmonitor"
    pages.mkdir(parents=True, exist_ok=True)
    build_face.build(out / "ksysguard/sensorfaces")

    cpu, load, speed = "cpu/all/", "cpu/all/usage", "cpu/all/averageFrequency"
    mem, swap = "memory/physical/", "memory/swap/"
    read, write, part = f"disk/{disk}/read", f"disk/{disk}/write", f"disk/{root}/"
    net = f"network/{wifi}/"
    down, up, signal = net + "downloadBits", net + "uploadBits", net + "signal"
    gpu = f"gpu/{hw['gpu']['id']}/"
    hotspot, power = gpu + hw["gpu"]["hotspot"], gpu + hw["gpu"]["power"]
    board = hw["board"]
    names = lambda section: (hw[section]["name"], hw[section]["detail"])

    # Overview
    p = Page("Overview", "dashboard-show")
    p.row(p.graph("CPU", {load: "Utilization"}, [BLUE], {speed: "Speed", cpu + "averageTemperature": "Temperature", board["cpu_fan"]: "Fan"}, **PERCENT),
          p.graph("Memory", {mem + "usedPercent": "In use"}, [PURPLE], {mem + "used": "Used", mem + "free": "Available"}, **PERCENT),
          p.graph("GPU", {gpu + "usage": "Utilization"}, [BLUE], {gpu + "usedVram": "Memory", gpu + "temperature": "Temperature", gpu + "fan1": "Fan"}, **PERCENT))
    pc = {"os/system/name": "System", "os/system/version": "Version", "os/kernel/version": "Kernel", "os/plasma/plasmaVersion": "Plasma",
          "os/plasma/kfVersion": "Frameworks", "os/plasma/qtVersion": "Qt", "os/plasma/windowsystem": "Session", "os/system/uptime": "Up time"}
    last = [p.graph("Disk", {read: "Read", write: "Write"}, [GREEN, LIME], {part + "free": "Free", hw["disk"]["temperature"]: "Temp"})]
    if wifi:
        last.append(p.graph("Wi-Fi", {down: "Receive", up: "Send"}, [BROWN, SAND], {signal: "Signal"}))
    last.append(p.face("textonly", high=pc, labels=pc, colors={k: GREY for k in pc}, title=socket.gethostname().split(".")[0]))
    p.row(*last)
    p.write(pages / "tm-0-overview.page")

    # Processes, with Details as its second tab
    p = Page("Processes", "view-list-details-symbolic", 0, "")
    apps = "appName usage memory ioCharactersActuallyReadRate ioCharactersActuallyWrittenRate netInbound netOutbound gpu_usage gpu_memory".split()
    procs = "name pid username usage memory totalTime numThreads command".split()
    display = lambda cols: json.dumps({c: "textScaled" if c == "usage" else "text" for c in cols})
    settings = dict(sortedColumns=",".join(apps), columnDisplay=display(apps), columnWidths="0.22,0.08,0.10,0.10,0.10,0.10,0.10,0.10,0.10",
                    sortColumn="usage", sortDirection=1, showDetails="true",
                    processSortedColumns=",".join(procs), processColumnDisplay=display(procs), processColumnWidths="0.2,0.08,0.10,0.08,0.10,0.10,0.07,0.27",
                    processSortColumn="name", processSortDirection=0, processUserFilterMode=3)
    p.actions = p.face(build_face.ID, **{**settings, **(kept_settings(keep) if keep else {})})
    p.row(p.actions, height="balanced", background=False, margins=False)
    p.write(pages / "tm-1-processes.page")

    # CPU: one graph per thread, then the total beside its numbers
    p = Page("CPU", "speedometer-symbolic")
    threads = range(hw["cpu"]["threads"])
    for first in threads[::4]:
        p.row(*(p.face("linechart", high=[f"cpu/cpu{n}/usage"], low=[f"cpu/cpu{n}/frequency"],
                       colors={f"cpu/cpu{n}/usage": BLUE, f"cpu/cpu{n}/frequency": GREY}, labels={f"cpu/cpu{n}/usage": f"CPU {n}", f"cpu/cpu{n}/frequency": "Speed"},
                       **{**GRAPH, "showLegend": "true", "showYAxisLabels": "false"}, **PERCENT) for n in threads[first:first + 4]), height="balanced")
    p.row(p.graph("Total utilization", {load: ""}, [BLUE], legend=False, **PERCENT),
          p.info({load: "Utilization", cpu + "user": "Apps", cpu + "system": "System", speed: "Average speed", cpu + "maximumFrequency": "Fastest core", "os/system/uptime": "Up time"},
                 {cpu + "averageTemperature": "Temperature", board["vrm_temperature"]: "VRM temperature", board["cpu_fan"]: "CPU fan", board["case_fans"]: "Case fans",
                  "cpu/loadaverages/loadaverage1": "Load, 1 min", "cpu/loadaverages/loadaverage15": "Load, 15 min"}, {load: BLUE}, names("cpu")))
    p.write(pages / "tm-2-cpu.page")

    # Memory and disk
    p = Page("Memory and Disk", "media-flash-memory-stick-symbolic")
    used, swapped = mem + "usedPercent", swap + "usedPercent"
    p.row(p.graph("Memory usage", {used: "", swapped: ""}, [PURPLE, LILAC], legend=False, **PERCENT),
          p.info({used: "In use", mem + "used": "In use (size)", mem + "application": "Apps", mem + "cache": "Cached", mem + "free": "Available"},
                 {mem + "total": "Usable", swapped: "Swap in use", swap + "used": "Swap (size)", swap + "total": "Swap total", "pressure/memory/some10Sec": "Memory pressure"},
                 {used: PURPLE, swapped: LILAC}, names("memory")))
    p.row(p.graph("Disk transfer rate", {read: "", write: ""}, [GREEN, LIME], legend=False),
          p.info({read: "Read", write: "Write", "pressure/io/some10Sec": "Waiting on disk", hw["disk"]["temperature"]: "Temperature"},
                 {f"disk/{disk}/total": "Capacity", part + "used": "Used", part + "free": "Free", part + "usedPercent": "Full"}, {read: GREEN, write: LIME}, names("disk")))
    bars = {part + "used": GREEN, **({f"disk/{boot}/used": LIME} if boot else {})}
    p.row(p.face("horizontalbars", high=["disk/(?!all).*/used"], colors=bars, title="Storage"), height="minimum")
    p.write(pages / "tm-4-memory.page")

    # GPU
    p = Page("GPU 0", "monitor-symbolic")
    core, vclock = gpu + "coreFrequency", gpu + "memoryFrequency"
    scale = lambda top: dict(rangeAutoY="false", rangeFromY=0, rangeToY=top)
    p.row(p.graph("Utilization", {gpu + "usage": ""}, [BLUE], legend=False, **PERCENT),
          p.info({gpu + "usage": "Utilization", gpu + "usedVram": "Memory in use", gpu + "totalVram": "Memory total", core: "Core clock", vclock: "Memory clock"},
                 {gpu + "temperature": "Temperature", hotspot: "Hotspot", power: "Power draw", gpu + "fan1": "Fan", gpu + "in0": "Core voltage"}, {gpu + "usage": BLUE}, names("gpu")))
    p.row(p.graph("Memory", {gpu + "usedPercent": "Memory in use"}, [PURPLE], **PERCENT),
          p.graph("Temperature", {gpu + "temperature": "Edge", hotspot: "Hotspot"}, [ORANGE, RED], **scale(110)))
    p.row(p.graph("Clock speeds", {core: "Core clock", vclock: "Memory clock"}, [BLUE, SKY], **scale(2000)),
          p.graph("Power", {power: "Power draw"}, [AMBER], **scale(130)))
    p.write(pages / "tm-7-gpu.page")

    # Wi-Fi
    if wifi:
        p = Page("Wi-Fi", "network-wireless-symbolic")
        p.row(p.graph("Receive", {down: "Receive"}, [BROWN], legend=False), p.graph("Send", {up: "Send"}, [SAND], legend=False))
        p.row(p.graph("Signal strength", {signal: "Signal"}, [TEAL], legend=False, **PERCENT),
              p.info({down: "Receive", up: "Send", net + "totalDownload": "Total received", net + "totalUpload": "Total sent", signal: "Signal strength"},
                     {net + "network": "Network", net + "ipv4address": "IPv4 address", net + "ipv4gateway": "Gateway", net + "ipv4dns": "DNS server", net + "ipv4subnet": "Subnet mask"},
                     {down: BROWN, up: SAND, signal: TEAL}, names("wifi")))
        cols = "appName netInbound netOutbound".split()
        p.row(p.face("applicationstable", sortedColumns=",".join(cols), columnDisplay=display(cols), columnWidths="0.6,0.195,0.195", sortColumn="netInbound", sortDirection=1, showDetails="false", showToolBar="false"), margins=False)
        p.write(pages / "tm-6-wifi.page")
    print(f"Built {len(list(pages.glob('*.page')))} pages: disk {disk}, Wi-Fi {wifi or 'not found, so no Wi-Fi page'}")


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    args.add_argument("outdir", type=Path)
    args.add_argument("--keep", type=Path)
    args = args.parse_args()
    build(args.outdir, args.keep)
