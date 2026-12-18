"""Find out what is in this PC: sensors, disk, network adapter and names.

Names and sensors can be corrected in hardware/<motherboard>.toml. The first
build writes that file with whatever was detected.
"""
import os
import pwd
import re
import subprocess
import tomllib
from pathlib import Path

FOLDER = Path(__file__).parent / "hardware"


def run(*command):
    try:
        return subprocess.run(command, capture_output=True, text=True, timeout=30).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def read(path, default=""):
    try:
        return Path(path).read_text().strip()
    except OSError:
        return default


def sensors():
    """Ids and names of everything System Monitor can show."""
    found = dict(line.split(" ", 1) for line in run("kstatsviewer", "--list").splitlines() if " " in line)
    if "cpu/all/usage" not in found:
        raise SystemExit("Could not list the sensors. Does `kstatsviewer --list` work?")
    return found


def storage():
    """The disk and file system that hold the home folder, and the /boot partition."""
    source = run("findmnt", "-no", "SOURCE", "-T", pwd.getpwuid(os.getuid()).pw_dir).split("[")[0].strip()
    disk = next((line.split()[0] for line in run("lsblk", "-nsro", "NAME,TYPE", source).splitlines() if line.endswith(" disk")), "")
    boot = next((line.split()[0] for line in run("lsblk", "-nro", "UUID,MOUNTPOINTS").splitlines() if line.split()[1:] == ["/boot"]), "")
    return disk, run("lsblk", "-dno", "UUID", source).strip(), boot


def other_disks(found, disk):
    """{name: model} of the remaining physical disks."""
    names = [d.name for d in sorted(Path("/sys/block").iterdir()) if d.name != disk and (d / "device").exists() and f"disk/{d.name}/read" in found]
    return {n: run("lsblk", "-dno", "MODEL", f"/dev/{n}").strip() or n for n in names}


def networks(found):
    """[(interface, "wifi" or "ethernet")], the adapter in use first and Wi-Fi before cable."""
    cards = [c for c in Path("/sys/class/net").iterdir() if (c / "device").exists() and f"network/{c.name}/download" in found]
    cards.sort(key=lambda c: (read(c / "operstate") != "up", not (c / "wireless").exists(), c.name))
    return [(c.name, "wifi" if (c / "wireless").exists() else "ethernet") for c in cards]


def renamed(found, interfaces=Path("/sys/class/net")):
    """Adapters the sensor service lists under a name that no longer exists: it keeps the name one had when plugged in."""
    names = sorted(s.split("/")[1] for s in found if re.fullmatch(r"network/(?!all/)[^/]+/download", s))
    return [n for n in names if not (interfaces / n).exists()]


def adapter_name(interface):
    info = dict(line.split("=", 1) for line in run("udevadm", "info", "-q", "property", f"/sys/class/net/{interface}").splitlines() if "=" in line)
    model = re.sub(r" PCI Express.*| Controller.*| Adapter.*| *[\[(].*", "", info.get("ID_MODEL_FROM_DATABASE", ""))
    return " ".join([*info.get("ID_VENDOR_FROM_DATABASE", "").split()[:1], model]).strip() or interface


def gpus(found):
    """GPU ids, the one with the most sensors first: that is usually the graphics card."""
    ids = sorted(s.split("/")[1] for s in found if re.fullmatch(r"gpu/gpu\d+/usage", s))
    return sorted(ids, key=lambda g: -sum(s.startswith(f"gpu/{g}/") for s in found))


def batteries(found, supplies=Path("/sys/class/power_supply")):
    """{name: sensor group} of the batteries that run this PC, without those of mice, headsets and the like."""
    ids = sorted(s.split("/")[1] for s in found if re.fullmatch(r"power/[^/]+/chargePercentage", s))
    own = [b for b in (sorted(supplies.iterdir()) if supplies.exists() else []) if read(b / "type") == "Battery" and read(b / "scope").lower() != "device"]
    # KDE names them by serial number, or battery_BAT0 without one
    match = {b.name: next((i for i in ids if i.strip() in (read(b / "serial_number") or None, f"battery_{b.name}")), None) for b in own}
    if not any(match.values()) and len(ids) == len(own):
        match = dict(zip(match, ids))
    return {name: f"power/{i}" for name, i in match.items() if i}


def battery_name(name, supplies=Path("/sys/class/power_supply")):
    known = lambda file: "" if (text := read(supplies / name / file)).lower() in ("unknown", "0") else text
    return {"name": " ".join(filter(None, (known("manufacturer"), known("model_name")))) or "Battery", "detail": known("technology")}


def detect(found, disk):
    cpu = read("/proc/cpuinfo")
    name = re.search(r"model name\s*: (.*)", cpu)
    name = re.sub(r"\((R|TM)\)| CPU| @.*| \d+-Core Processor| Processor| w/ .*| with .*", "", name[1]).strip() if name else "Processor"
    cores = len(set(re.findall(r"physical id\s*: (\d+)\n(?:.*\n)*?core id\s*: (\d+)", cpu)))
    threads = len([s for s in found if re.fullmatch(r"cpu/cpu\d+/usage", s)])
    memory = int(re.search(r"MemTotal:\s+(\d+)", read("/proc/meminfo"))[1]) / 1024 ** 2
    first = lambda pattern: next((s for s in sorted(found) if re.fullmatch(pattern, s)), "")
    nvme = disk.startswith("nvme")
    hw = {
        "cpu": {"name": name, "detail": f"{cores} cores, {threads} threads" if cores else f"{threads} threads",
                "fan": first(r"lmsensors/.*/fan1"), "case_fans": first(r"lmsensors/.*/fan2"), "board_temperature": "", "board_temperature_label": "Board temperature"},
        "memory": {"name": "Memory", "detail": f"{round(memory)} GB"},
        "disk": {"name": run("lsblk", "-dno", "MODEL", f"/dev/{disk}").strip() or disk,
                 "detail": "NVMe SSD" if nvme else "Hard disk" if read(f"/sys/block/{disk}/queue/rotational") == "1" else "SSD",
                 "temperature": first(r"lmsensors/nvme-.*/temp1") if nvme else ""},
    }
    for interface, kind in networks(found):
        hw.setdefault(kind, {"name": adapter_name(interface), "detail": "Wi-Fi" if kind == "wifi" else "Ethernet"})
    for battery in batteries(found):
        hw[battery] = battery_name(battery)
    for gpu in gpus(found):
        has = lambda sensor: sensor if f"gpu/{gpu}/{sensor}" in found else ""
        hw[gpu] = {"name": found.get(f"gpu/{gpu}", "").split("[")[-1].rstrip("]").split(" / ")[0] or "Graphics", "detail": "",
                   "power": has("power1") or "power", "hotspot": has("temp2"), "clock_max": 0, "power_max": 0}
    return hw


def load(found, disk):
    """Detected values, with the ones in this PC's file on top."""
    hw = detect(found, disk)
    board = re.sub(r"[^a-z0-9]+", "-", read("/sys/class/dmi/id/board_name").lower()).strip("-") or "this-pc"
    file = FOLDER / f"{board}.toml"
    if file.exists():
        for section, values in tomllib.loads(file.read_text()).items():
            hw.setdefault(section, {}).update(values)
    else:
        quote = lambda v: str(v) if isinstance(v, int) else '"' + v.replace("\\", "\\\\").replace('"', '\\"') + '"'
        file.write_text("# Detected names and sensors. Correct them here, then run ./install.sh again.\n# Sensor ids: kstatsviewer --list. A maximum of 0 lets the graph choose its own scale.\n"
                        + "".join(f"\n[{s}]\n" + "".join(f"{k} = {quote(v)}\n" for k, v in d.items()) for s, d in hw.items()))
        print(f"Wrote {file}. Check the names in it, then run this again if you change any.")
    return hw
