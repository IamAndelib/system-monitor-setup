#!/bin/bash
# Point System Monitor at the pages: sidebar order, hidden originals, Overview as the start page.
# usage: settings.sh [PAGES_DIR]
set -eu
pages=${1:-${XDG_DATA_HOME:-$HOME/.local/share}/plasma-systemmonitor}
stock=overview.page,applications.page,history.page,processes.page
order=
for p in tm-0-overview tm-1-processes tm-2-cpu tm-4-memory tm-7-gpu tm-6-wifi; do
    if [ -f "$pages/$p.page" ]; then order+=$p.page,; fi
done
put() { kwriteconfig6 --file systemmonitorrc --group General --key "$1" "$2"; }
put pageOrder "$order$stock"
put hiddenPages "$stock"
put startPage tm-0-overview.page
put lastVisitedPage tm-0-overview.page
