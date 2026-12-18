# System Monitor setup

Makes KDE System Monitor look and work like the Windows Task Manager. It only uses the graphs and tables System Monitor already has, and it fits the pages to the PC you install it on.

![Overview page with graphs for CPU, memory, GPU, disk and network, and a card with system information](screenshots/overview.png)

| | |
|---|---|
| ![Processes page with the Processes and Details tabs](screenshots/processes.png) | ![CPU page with one graph per thread](screenshots/cpu.png) |
| ![Memory and Disk page](screenshots/memory-and-disk.png) | ![GPU page](screenshots/gpu.png) |

## Install

You need KDE Plasma 6 and Python 3.11 or newer.

```bash
git clone https://github.com/IamAndelib/system-monitor-setup
cd system-monitor-setup
./install.sh
```

Nothing is installed system-wide, and your current setup is backed up to `~/Documents/Backups/system-monitor/` first. KDE's own pages are hidden, not deleted. `./uninstall.sh` brings them back.

## How it fits your PC

| Page | What it adapts to |
|---|---|
| **Overview**, opens first | A card for each part you have: CPU, memory, up to two GPUs, disk, network and battery, plus system information under your PC's name, with battery capacity and health on laptops |
| **Processes** | Two tabs: Processes lists apps, Details lists every process |
| **CPU** | One graph per thread, arranged by how many there are |
| **Memory and Disk** | The disk your home folder is on and all partitions. With more than one disk, a separate Disks page has a graph for each |
| **GPU** | One page per GPU, none if there isn't one |
| **Network** | Whatever is connected, Wi-Fi or cable. Switching between them or renaming an adapter needs no new install |
| **Battery** | Charge, power and health, only on laptops. Batteries of mice and headsets are ignored |

The same Overview on three other PCs. The hardware and readings are made up, from `tests/machines.py`.

| Laptop | Gaming laptop, two GPUs | Workstation on cable |
|---|---|---|
| ![Overview on a laptop, with a battery card](screenshots/overview-laptop.png) | ![Overview on a gaming laptop, with two GPU cards and a battery card](screenshots/overview-gaming-laptop.png) | ![Overview on a workstation with a wired connection](screenshots/overview-workstation.png) |

Readings your PC doesn't have, such as fan speeds on many laptops, are left out.

The first install writes what it found to `hardware/<your motherboard>.toml`. Open it to correct a name or pick another sensor, then run `./install.sh` again. `hardware/b550m-k.toml` is an example.

## Run it again after

- a Plasma update, so the Processes page picks up KDE's changes
- changing hardware, other than network adapters

Columns, sorting and the details panel stay as you left them in the app. `./install.sh --fresh` resets them. Changes made with **Edit Page** are overwritten, so make those in `build.py`.

## What has been tested

It runs daily on one desktop: Plasma 6.8, AMD CPU and GPU, Wi-Fi. Laptops, cable connections, two GPUs and virtual machines have only been tested with made-up sensor lists, so please [open an issue](https://github.com/IamAndelib/system-monitor-setup/issues) if a page looks wrong on yours.

The tabs need Plasma 6.8. On other versions where they don't fit, Processes and Details become two separate pages.

## Files

- `build.py`: the pages
- `hardware.py`: finds out what is in the PC
- `build_face.py`: makes the tabbed table out of KDE's two tables
- `faces/`: the list in the system card
- `settings.sh`: sidebar order and start page
- `tests/simulate.py`: builds the pages for made-up PCs and checks them
- `tests/render.sh`: takes screenshots in a separate virtual session, of this PC or of the made-up ones from `tests/machines.py`

## License

GPL-3.0. The tabbed table it builds is based on KDE's, which is LGPL-2.0-or-later. Not affiliated with KDE or Microsoft.
