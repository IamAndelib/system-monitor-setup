#!/bin/bash
# Remove the pages and show KDE's own pages again.
set -eu
data=${XDG_DATA_HOME:-$HOME/.local/share}
if pgrep -u "$UID" -x plasma-systemmo >/dev/null; then echo "Close System Monitor first."; exit 1; fi
rm -rf "$data"/plasma-systemmonitor/tm-*.page "$data/ksysguard/sensorfaces/local.taskmanager.processes"
for key in pageOrder hiddenPages startPage lastVisitedPage; do kwriteconfig6 --file systemmonitorrc --group General --key "$key" --delete; done
echo "Removed. KDE's own pages are back."
