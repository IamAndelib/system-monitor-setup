#!/usr/bin/python3
"""Build the pages for made-up PCs and check that they fit. usage: tests/simulate.py [OUTDIR]

Starts from the sensors of the PC it runs on and adds or removes hardware.
"""
import json
import re
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import build  # noqa: E402
import build_face  # noqa: E402
import hardware  # noqa: E402

REAL = {k: v for k, v in hardware.sensors().items() if not re.match(r"(gpu/gpu|cpu/cpu|network/(?!all)|power/)", k)}


def supplies(folder, **devices):
    """A stand-in for /sys/class/power_supply."""
    for name, files in devices.items():
        (folder / name).mkdir(parents=True)
        for file, text in files.items():
            (folder / name / file).write_text(text + "\n")
    return folder


def check_batteries(folder):
    mouse = dict(type="Battery", scope="Device", model_name="Mouse")
    sensors = lambda *ids: {f"power/{i}/chargePercentage": "x" for i in ids}
    find = lambda name, ids, **devices: hardware.batteries(sensors(*ids), supplies(folder / name, **devices))
    assert find("serial", ["1234", "mouse"], BAT0=dict(type="Battery", serial_number=" 1234"), AC=dict(type="Mains"), hid=mouse) == {"BAT0": "power/1234"}
    assert find("no-serial", ["battery_BAT1"], BAT1=dict(type="Battery", serial_number="")) == {"BAT1": "power/battery_BAT1"}
    assert find("two", ["22", "11"], BAT0=dict(type="Battery", serial_number="11"), BAT1=dict(type="Battery", serial_number="22")) == {"BAT0": "power/11", "BAT1": "power/22"}
    assert find("odd-serial", ["?7"], BAT0=dict(type="Battery", serial_number="é7")) == {"BAT0": "power/?7"}
    assert find("desktop", ["mouse"], hid=mouse) == {}
    assert hardware.battery_name("BAT0", folder / "two") == {"name": "Battery", "detail": ""}
    print("ok: batteries of mice and headsets left out\n")


def check_network(pages):
    """Adapters get renamed, after sleep for one, so no page may depend on the name of one."""
    text = "".join(f.read_text() for f in pages)
    assert not (named := set(re.findall(r"network/([\w-]+)/", text)) - {"all"}), named
    patterns = set(re.findall(r'"(network/[^"]*\([^"]+)"', text))
    for sensor in ("wlan0/signal", "wlp9s0f3u4/signal", "enp4s0/ipv4address"):
        assert any(re.fullmatch(p, f"network/{sensor}") for p in patterns), (sensor, patterns)
    # The app puts a warning on the page for a pattern without a match, so each needs one on cable and offline too
    offline = [f"network/all/{s}" for s in ("download", "upload", "downloadBits", "uploadBits", "totalDownload", "totalUpload")]
    assert all(any(re.fullmatch(p, s) for s in offline) for p in patterns), patterns


def pc(threads=8, gpus=(), nets=(), battery=False, hwmon=True, disks=()):
    found = {k: v for k, v in REAL.items() if hwmon or not k.startswith("lmsensors/")}
    found |= {f"cpu/cpu{n}/{s}": "x" for n in range(threads) for s in ("usage", "frequency")}
    for n, extra in enumerate(gpus):
        found |= {f"gpu/gpu{n}": f"Chip [Example {n}]"} | {f"gpu/gpu{n}/{s}": "x" for s in ("usage", *extra)}
    for name, kind in nets:
        found |= {f"network/{name}/{s}": "x" for s in ("download", "downloadBits", "uploadBits", "network", "ipv4address", *(["signal"] if kind == "wifi" else []))}
    if battery:
        found |= {f"power/battery_BAT0/{s}": "x" for s in ("chargePercentage", "chargeRate", "charge", "capacity", "design", "health")}
        found |= {"power/mouse_dev_1/chargePercentage": "x"}
    found |= {f"disk/{d}/{s}": "x" for d in disks for s in ("read", "write")}
    return found, {d: f"Disk {d}" for d in disks}


FULL = "usedVram totalVram usedPercent temperature coreFrequency memoryFrequency power fan1 temp2".split()
CASES = {  # name: (PC, number of pages, cards in the Overview rows)
    "laptop": (pc(16, [["usedVram", "coreFrequency"]], [("wlan0", "wifi")], True, False), 7, [4, 3]),
    "desktop on cable": (pc(32, [FULL], [("eth0", "ethernet")], disks=["sdx", "sdy"]), 7, [3, 3]),
    "two GPUs, two adapters": (pc(20, [["usedVram"], FULL], [("wlan0", "wifi"), ("eth0", "ethernet")], True), 8, [4, 4]),
    "virtual machine": (pc(2, hwmon=False), 5, [3, 2]),
}


def check(name, case, out, pages, cards):
    found, disks = case
    hardware.FOLDER = out / "hardware"
    hardware.FOLDER.mkdir(parents=True)
    hardware.sensors = lambda: found
    hardware.other_disks = lambda *_: disks
    build.build(out / "build")
    files = sorted((out / "build/plasma-systemmonitor").glob("*.page"))
    assert len(files) == pages, (name, [f.name for f in files])
    for file in files:
        text = file.read_text()
        for line in re.findall(r"PrioritySensorIds=(.*)", text):
            missing = [s for s in json.loads(line.replace("\\\\", "\\")) if "(" not in s and s not in found]
            assert not missing, (name, file.name, missing)
        assert set(re.findall(r"^face=(.+)$", text, re.M)) == set(re.findall(r"^\[(Face-\d+)\]\[Appearance\]$", text, re.M)), (name, file.name)
    overview = files[0].read_text()
    assert [len(re.findall(rf"^\[page\]\[row-{r}\]\[column-\d+\]$", overview, re.M)) for r in (0, 1)] == cards, (name, "Overview cards")
    check_network(files)
    hardware.load(found, "x")   # the file written by the first build has to read back
    print(f"ok: {name}\n")
    return files


if __name__ == "__main__":
    base = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tempfile.mkdtemp())
    check_batteries(base / "supplies")
    real = hardware.batteries
    hardware.batteries = lambda found: real(found, laptop)
    laptop = supplies(base / "laptop-supplies", BAT0=dict(type="Battery"), hid=dict(type="Battery", scope="Device"))
    for name, (case, pages, cards) in CASES.items():
        check(name, case, base / name.replace(" ", "-").replace(",", ""), pages, cards)
    # A Plasma version whose tables cannot be patched: two pages, with the user's settings kept in both directions
    stock, tabs = build_face.STOCK, base / "tabs"
    case = CASES["virtual machine"][0]
    check("with tabs", case, tabs, 5, [3, 2])
    page = tabs / "build/plasma-systemmonitor/tm-1-processes.page"
    page.write_text(page.read_text().replace("processSortColumn=name", "processSortColumn=pid").replace("\nsortColumn=usage", "\nsortColumn=memory"))
    build_face.STOCK = Path("/nonexistent")
    build.build(base / "plain", page.parent)
    apps, procs = build.kept_settings(base / "plain/plasma-systemmonitor")
    assert (base / "plain/plasma-systemmonitor/tm-2-details.page").exists() and not (base / "plain/ksysguard/sensorfaces" / build_face.ID).exists()
    assert (apps["sortColumn"], procs["sortColumn"]) == ("memory", "pid")
    build_face.STOCK = stock
    build.build(base / "again", base / "plain/plasma-systemmonitor")
    assert build.kept_settings(base / "again/plasma-systemmonitor") == build.kept_settings(page.parent)
    print("ok: older Plasma, and back to tabs")
