# System Monitor setup

Makes KDE System Monitor look and work like the Windows Task Manager, using the parts System Monitor ships with.

| Page | What it shows |
|---|---|
| Overview (opens first) | CPU, memory, GPU, disk and Wi-Fi graphs, plus system information (versions and up time) |
| Processes | Two tabs: **Processes** lists apps, **Details** lists every process |
| CPU | One graph per thread, and the total |
| Memory and Disk | Memory, disk speed and storage |
| GPU 0 | Use, memory, temperature, clock speeds and power |
| Wi-Fi | Speed, signal, addresses and the apps using the network |

## Install or rebuild

```bash
./install.sh
```

Run it again after:

- **a Plasma update**, so the Processes page picks up KDE's changes to its tables
- **plugging the Wi-Fi adapter into another port**, because its name depends on the port
- **a reinstall or new hardware**, after updating the names in `hardware.toml`

It backs up the current setup to `~/Documents/Backups/system-monitor/` first. Columns, sorting and the details panel stay as you left them in the app; `./install.sh --fresh` resets them. Changes made with **Edit Page** are overwritten, so make those in `build.py`.

`./uninstall.sh` brings KDE's own pages back.

## Files

- `hardware.toml`: names and sensors of this PC. The disk, partitions and Wi-Fi adapter are found automatically.
- `build.py`: the pages.
- `build_face.py`: the tabbed table, patched from KDE's installed tables. If KDE changes a line it patches, it stops with a message and nothing is installed.
- `settings.sh`: sidebar order and start page.
- `tests/render.sh`: takes screenshots in a separate virtual session, without touching the real one:

  ```bash
  ./build.py /tmp/out && tests/render.sh /tmp/out /tmp/shots start tm-1-processes.page
  ```

Made for Plasma 6.8. To see a page's sensor ids, run `kstatsviewer --list`.

## License

GPL-3.0. The table it builds is based on KDE's, which is LGPL-2.0-or-later.
