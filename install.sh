#!/bin/bash
# Build the pages for this PC and install them. Safe to run again at any time.
# usage: ./install.sh [--fresh]     --fresh = forget column, sorting and panel changes made in the app
set -eu
here=$(dirname "$(readlink -f "$0")")
data=${XDG_DATA_HOME:-$HOME/.local/share}; config=${XDG_CONFIG_HOME:-$HOME/.config}
pages=$data/plasma-systemmonitor; faces=$data/ksysguard/sensorfaces
backup=$HOME/Documents/Backups/system-monitor/$(date +%Y%m%d-%H%M%S)
for tool in plasma-systemmonitor kstatsviewer kreadconfig6 kwriteconfig6 lsblk findmnt; do
    command -v "$tool" >/dev/null || { echo "This needs $tool, which is not installed."; exit 1; }
done
/usr/bin/python3 -c 'import tomllib' 2>/dev/null || { echo "This needs Python 3.11 or newer."; exit 1; }
running() { pgrep -u "$UID" -x plasma-systemmo >/dev/null; }

# The app writes its pages when it closes, which would undo the install
if running; then
    echo "Close System Monitor to continue (waiting up to 10 minutes)..."
    for _ in $(seq 600); do running || break; sleep 1; done
    if running; then echo "Still open, so nothing was changed."; exit 1; fi
    sleep 1
fi

new=$(mktemp -d); trap 'rm -rf "$new"' EXIT
if [ "${1:-}" = --fresh ]; then "$here/build.py" "$new"; else "$here/build.py" "$new" --keep "$pages"; fi

mkdir -p "$backup" "$pages" "$faces"
cp -r "$pages" "$faces" "$backup/"
if [ -f "$config/systemmonitorrc" ]; then cp "$config/systemmonitorrc" "$backup/"; fi

rm -rf "$pages"/tm-*.page "$faces/local.taskmanager.processes" "$faces/local.applicationstable.bottomdetails"
cp "$new"/plasma-systemmonitor/tm-*.page "$pages/"
cp -r "$new"/ksysguard/sensorfaces/. "$faces/"
"$here/settings.sh" "$pages"
echo "Installed. The previous setup is in $backup"
