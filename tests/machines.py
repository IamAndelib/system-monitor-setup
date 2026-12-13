#!/usr/bin/python3
"""Build pages and sensor readings for made-up PCs, to look at with render.sh. usage: tests/machines.py OUTDIR

Then, for each PC:  SENSORS=OUTDIR/laptop/sensors.json tests/render.sh OUTDIR/laptop/build SHOTS start tm-3-cpu.page
"""
import json
import re
import socket
import sys
from pathlib import Path

from gi.repository import Gio

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import build  # noqa: E402
import build_face  # noqa: E402
import hardware  # noqa: E402

GB = 1024 ** 3
WATT_HOUR = 800   # KSysGuard::UnitWattHour
PERCENT, HERTZ, WATT, VOLT, CELSIUS, RPM = "cpu/all/usage", "cpu/cpu0/frequency", "gpu/gpu0/power1", "gpu/gpu0/in0", "cpu/all/averageTemperature", "lmsensors/it8689-isa-0a40/fan1"


def real_info():
    """Names, units and ranges of this PC's sensors, used as patterns for the made-up ones."""
    service = Gio.DBusProxy.new_for_bus_sync(Gio.BusType.SESSION, 0, None, "org.kde.ksystemstats1", "/org/kde/ksystemstats1", "org.kde.ksystemstats1", None)
    return {k: list(v) for k, v in service.call_sync("allSensors", None, 0, 5000, None).unpack()[0].items()}


REAL = real_info()


class PC:
    def __init__(self, host, threads, speed, memory, disks, temperatures=True, fans=False, busy=0.3):
        self.host, self.sensors, self.nets, self.disks, self.names, self.batteries = host, {}, [], disks, {}, {}
        add = self.add
        for s, v in {"name": "Fedora Linux", "version": "45 (KDE Plasma)", "prettyName": "Fedora Linux 45", "uptime": "uptime"}.items():
            add(f"os/system/{s}", v)
        add("os/kernel/version", "7.3.6-200.fc45.x86_64")
        for s, v in {"plasmaVersion": "6.8.4", "kfVersion": "6.32.0", "qtVersion": "6.11.2", "windowsystem": "Wayland"}.items():
            add(f"os/plasma/{s}", v)
        for n in range(threads):
            add(f"cpu/cpu{n}/usage", [2, 100 * busy * 1.8, True], PERCENT)
            add(f"cpu/cpu{n}/frequency", [speed * 0.5, speed, True], HERTZ)
        add("cpu/all/usage", [5, 100 * busy * 1.5, True])
        add("cpu/all/user", [4, 100 * busy, True])
        add("cpu/all/system", [1, 8, True])
        add("cpu/all/averageFrequency", [speed * 0.5, speed, True])
        add("cpu/all/maximumFrequency", [speed * 0.9, speed, True])
        if temperatures:
            add("cpu/all/averageTemperature", [42, 68, True])
        add("cpu/loadaverages/loadaverage1", 1.4)
        add("cpu/loadaverages/loadaverage15", 0.9)
        used = memory * 0.45
        for s, v in {"total": memory, "used": used, "free": memory - used, "application": used * 0.8, "cache": memory * 0.3}.items():
            add(f"memory/physical/{s}", v * GB)
        add("memory/physical/usedPercent", [43, 49, True])
        for s, v in {"total": 8, "used": 0.4}.items():
            add(f"memory/swap/{s}", v * GB)
        add("memory/swap/usedPercent", 5)
        add("pressure/memory/some10Sec", 0)
        add("pressure/io/some10Sec", [0, 2, True])
        sample, part = hardware.storage()[:2]
        for n, (disk, (model, size, full, rate)) in enumerate(disks.items()):
            for s, v in {"read": [0, rate, False], "write": [0, rate * 0.6, False], "total": size}.items():
                add(f"disk/{disk}/{s}", v if s != "total" else v * GB, f"disk/{sample}/{s}")
            for s, v in {"total": size, "used": size * full, "free": size * (1 - full)}.items():
                add(f"disk/part{n}/{s}", v * GB, f"disk/{part}/{s}")
                self.sensors[f"disk/part{n}/{s}"]["info"][0] = f"{('system', 'games', 'backup')[n]} {s.title()} Space"
                self.sensors[f"disk/part{n}/{s}"]["info"][6] = size * GB
            add(f"disk/part{n}/usedPercent", full * 100, f"disk/{part}/usedPercent")
        if fans:
            add("lmsensors/chip/fan1", [900, 1300, True], RPM)
            add("lmsensors/chip/fan2", [700, 950, True], RPM)
            add("lmsensors/nvme-pci-0100/temp1", [38, 46, True], CELSIUS)

    def add(self, sensor, value, like=None):
        info = REAL.get(like or sensor)
        if not info:
            raise SystemExit(f"No pattern for {sensor} on this PC")
        top = max(info[6], value[1]) if isinstance(value, list) and info[6] else info[6]
        self.sensors[sensor] = {"info": [info[0], *info[1:5], 0, top], "value": value}

    def gpu(self, n, name, vram, watts, full=True):
        g, like = f"gpu/gpu{n}/", "gpu/gpu0/"
        values = {"usage": [0, 70, True], "coreFrequency": [400, 2600, True]}
        if full:
            values |= {"usedVram": vram * 0.2 * GB, "totalVram": vram * GB, "usedPercent": [17, 24, True], "temperature": [40, 66, True], "memoryFrequency": [400, 2400, True], "fan1": [0, 1500, True]}
            self.add(g + "power", [12, watts, True], WATT)
        for s, v in values.items():
            self.add(g + s, v, like + s)
        self.add(f"gpu/gpu{n}", None, "gpu/gpu0")
        self.sensors[f"gpu/gpu{n}"]["info"][0] = f"Chip [{name}]"
        return self

    def net(self, interface, kind, name, rate):
        self.nets.append((interface, kind))
        self.names[interface] = name
        sample = next(s.split("/")[1] for s in REAL if re.fullmatch(r"network/(?!all).*/download", s))
        values = {"download": 0, "downloadBits": [0, rate, False], "uploadBits": [0, rate / 8, False], "totalDownload": 3.1 * GB, "totalUpload": 0.4 * GB,
                  "network": "Home" if kind == "wifi" else "Wired connection", "ipv4address": "192.0.2.15", "ipv4gateway": "192.0.2.1", "ipv4dns": "192.0.2.1", "ipv4subnet": "255.255.255.0"}
        if kind == "wifi":
            values["signal"] = [68, 84, True]
        for s, v in values.items():
            self.add(f"network/{interface}/{s}", v, f"network/{sample}/{s}")
        return self

    def battery(self, name, new, health):
        full = new * health / 100
        for s, v, like in (("chargePercentage", 74, PERCENT), ("chargeRate", [-19, -9, True], WATT), ("health", health, PERCENT),
                           ("charge", full * 0.74, WATT), ("capacity", full, WATT), ("design", new, WATT)):
            self.add(f"power/BAT0/{s}", v, like)
            if like == WATT and s != "chargeRate":
                self.sensors[f"power/BAT0/{s}"]["info"][4] = WATT_HOUR
        self.batteries["BAT0"], self.names["BAT0"] = "power/BAT0", name
        return self


def fixed(name, detail):
    return {"name": name, "detail": detail}


MACHINES = {
    "laptop": (PC("laptop", 22, 4800, 32, {"nvme0n1": ("Samsung PM9B1", 954, 0.41, 9e7)}).gpu(0, "Intel Arc Graphics", 0, 0, full=False).net("wlp1s0", "wifi", "Intel Wi-Fi 7 BE200", 6e7).battery("LGC L22M4PC1", 75, 94),
               {"cpu": fixed("Intel Core Ultra 7 155H", "16 cores, 22 threads")}),
    "gaming-laptop": (PC("gaming-laptop", 20, 5000, 16, {"nvme0n1": ("WD Black SN770", 954, 0.72, 2e8)}).gpu(0, "Iris Xe Graphics", 0, 0, full=False).gpu(1, "GeForce RTX 4060 Mobile", 8, 115)
                      .net("wlp2s0", "wifi", "Intel Wi-Fi 6 AX211", 6e7).net("enp3s0", "ethernet", "Realtek RTL8111", 9e7).battery("ASUS C41N2202", 90, 88),
                      {"cpu": fixed("Intel Core i7-13700H", "14 cores, 20 threads")}),
    "workstation": (PC("workstation", 32, 5700, 64, {"nvme0n1": ("Samsung 990 PRO", 1863, 0.38, 4e8), "nvme1n1": ("Crucial T500", 1863, 0.81, 2e8), "sda": ("Seagate IronWolf", 7452, 0.55, 1.2e8)}, fans=True)
                    .gpu(0, "Radeon RX 7900 XTX", 24, 355).net("enp5s0", "ethernet", "Intel I226-V", 5e8), {"cpu": fixed("AMD Ryzen 9 9950X", "16 cores, 32 threads")}),
    "virtual-machine": (PC("virtual-machine", 4, 3000, 8, {"vda": ("Virtual disk", 60, 0.35, 5e7)}, temperatures=False).net("enp1s0", "ethernet", "Red Hat Virtio", 4e7), {"cpu": fixed("QEMU Virtual CPU", "4 threads")}),
}


def make(out, pc, names, stock=None):
    found = {k: v["info"][0] for k, v in pc.sensors.items()}
    first, *others = pc.disks
    (out / "hardware").mkdir(parents=True)
    hardware.FOLDER = out / "hardware"
    hardware.sensors, hardware.networks, hardware.adapter_name = lambda: found, lambda _: pc.nets, lambda i: pc.names[i]
    hardware.storage, hardware.other_disks = lambda: (first, "part0", ""), lambda *_: {d: pc.disks[d][0] for d in others}
    hardware.batteries, hardware.battery_name = lambda _: pc.batteries, lambda b: fixed(pc.names[b], "Li-ion")
    socket.gethostname = lambda: pc.host
    real_detect = hardware.detect

    def detect(found, disk):
        hw = real_detect(found, disk)
        hw["cpu"].update(names["cpu"])
        hw["memory"]["detail"] = f"{round(pc.sensors['memory/physical/total']['value'] / GB)} GB"
        hw["disk"]["name"] = pc.disks[first][0]
        return hw
    hardware.detect = detect
    real_stock, build_face.STOCK = build_face.STOCK, stock or build_face.STOCK
    try:
        build.build(out / "build")
    finally:
        hardware.detect, build_face.STOCK = real_detect, real_stock
    (out / "sensors.json").write_text(json.dumps(pc.sensors, indent=1))


if __name__ == "__main__":
    base = Path(sys.argv[1])
    storage = hardware.storage
    for name, (pc, names) in MACHINES.items():
        make(base / name, pc, names)
    make(base / "older-plasma", *MACHINES["laptop"], stock=Path("/nonexistent"))
