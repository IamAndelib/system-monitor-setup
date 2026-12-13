#!/bin/bash
# Screenshot pages in a separate virtual session. Never touches the real desktop, its settings or the installed pages.
# usage: tests/render.sh BUILD_DIR SHOTS_DIR page...    (page = file name, or "start" for what the app opens by default)
# env:   W H = window size, WAIT = seconds before each shot, QUIT=1 = close the app normally so it saves, KEEP_PAGES=DIR = copy the pages there afterwards
#        SENSORS=FILE = readings of a made-up PC, from machines.py
set -u
build=$(realpath "$1"); shots=$(realpath -m "$2"); shift 2; mkdir -p "$shots"
here=$(dirname "$(readlink -f "$0")"); box=$(mktemp -d "${TMPDIR:-/tmp}/sysmon-test.XXXXXX"); trap 'rm -rf "$box"' EXIT
mkdir -p "$box"/{config,data,cache,run,services}; chmod 700 "$box/run"
cp -r "$build"/. "$box/data/"; cp ~/.config/kdeglobals "$box/config/"
grep -v SystemdService "$(grep -l ksystemstats1 /usr/share/dbus-1/services/* | head -1)" > "$box/services/ksystemstats.service"
if [ -n "${SENSORS:-}" ]; then sed -i "s|^Exec=.*|Exec=/usr/bin/python3 $here/fake-sensors.py $(realpath "$SENSORS")|" "$box/services/ksystemstats.service"; fi
sed "s|@SERVICES@|$box/services|" "$here/bus.conf.in" > "$box/bus.conf"
printf '[Windows]\nPlacement=Maximizing\n' > "$box/config/kwinrc"
XDG_CONFIG_HOME=$box/config "$here/../settings.sh" "$box/data/plasma-systemmonitor"
env -i PATH=/usr/bin LANG=C.UTF-8 HOME="$box" USER="$USER" XDG_CONFIG_HOME="$box/config" XDG_DATA_HOME="$box/data" XDG_CACHE_HOME="$box/cache" XDG_RUNTIME_DIR="$box/run" \
 XDG_DATA_DIRS=/usr/share XDG_CURRENT_DESKTOP=KDE KDE_FULL_SESSION=true KDE_SESSION_VERSION=6 QT_NO_XDG_DESKTOP_PORTAL=1 KWIN_SCREENSHOT_NO_PERMISSION_CHECKS=1 QT_FORCE_STDERR_LOGGING=1 \
 here="$here" plasma="$(plasmashell --version 2>/dev/null | cut -d" " -f2)" box="$box" shots="$shots" W="${W:-1236}" H="${H:-742}" WAIT="${WAIT:-25}" QUIT="${QUIT:-}" dbus-run-session --config-file="$box/bus.conf" -- bash -c '
  kwin_wayland --virtual --no-lockscreen --width $W --height $H --socket sysmon-test >$box/kwin.log 2>&1 & compositor=$!
  /usr/bin/python3 "$here/plasmashell-version.py" "$plasma" & stub=$!
  sleep 4; export WAYLAND_DISPLAY=sysmon-test QT_QPA_PLATFORM=wayland LIBGL_ALWAYS_SOFTWARE=1
  for page in "$@"; do
    if [ "$page" = start ]; then plasma-systemmonitor >>$box/app.log 2>&1 & else plasma-systemmonitor --page-id "$page" >>$box/app.log 2>&1 & fi; app=$!
    sleep $WAIT; timeout 20 spectacle -b -n -f -o "$shots/${page%.page}.png" >>$box/shot.log 2>&1
    if [ -n "$QUIT" ]; then
      echo "workspace.windowList().filter(w => w.resourceClass.includes(\"systemmonitor\")).forEach(w => w.closeWindow())" >$box/close.js
      kwin="busctl --user call org.kde.KWin /Scripting org.kde.kwin.Scripting"
      $kwin loadScript s $box/close.js >/dev/null; $kwin start; sleep 3; kill -0 $app 2>/dev/null && echo "TEST: window did not close" >>$box/app.log
    fi
    kill $app 2>/dev/null; wait $app 2>/dev/null
  done; kill $compositor $stub; wait $compositor 2>/dev/null' _ "$@" 2>"$box/bus.log"
[ -n "${KEEP_PAGES:-}" ] && mkdir -p "$KEEP_PAGES" && cp "$box"/data/plasma-systemmonitor/*.page "$KEEP_PAGES/"
echo "-- messages from the app"; sort "$box/app.log" | uniq -c
