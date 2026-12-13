#!/bin/bash
# Remove the pages and show KDE's own pages again. Pages you made yourself are left alone.
set -eu
data=${XDG_DATA_HOME:-$HOME/.local/share}
if pgrep -u "$UID" -x plasma-systemmo >/dev/null; then echo "Close System Monitor first."; exit 1; fi
rm -rf "$data"/plasma-systemmonitor/tm-*.page "$data/ksysguard/sensorfaces/local.taskmanager.processes"
rc() { "k${1}config6" --file systemmonitorrc --group General --key "${@:2}"; }
without() { rc read "$1" | tr , '\n' | grep -vE "$2" | paste -sd, || true; }
rc write pageOrder "$(without pageOrder '^tm-')"
rc write hiddenPages "$(without hiddenPages '^(tm-.*|overview|applications|history|processes)(\.page)?$')"
rc write startPage --delete
rc write lastVisitedPage --delete
echo "Removed. KDE's own pages are back. Earlier setups are in ~/Documents/Backups/system-monitor"
