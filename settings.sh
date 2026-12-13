#!/bin/bash
# Point System Monitor at the pages: sidebar order, hidden originals, Overview as the start page.
# Pages you made yourself keep their place after these, and stay hidden if they were.
# usage: settings.sh [PAGES_DIR]
set -eu
pages=${1:-${XDG_DATA_HOME:-$HOME/.local/share}/plasma-systemmonitor}
get() { kreadconfig6 --file systemmonitorrc --group General --key "$1"; }
put() { kwriteconfig6 --file systemmonitorrc --group General --key "$1" "$2"; }
# join the lists, without repeats or pages of ours that no longer exist
list() {
    local IFS=, seen=, p
    for p in $*; do
        [ -n "$p" ] || continue
        case $p in tm-*) [ -f "$pages/$p" ] || continue ;; esac
        case $seen in *,"$p",*) ;; *) seen+=$p, ;; esac
    done
    seen=${seen#,}; echo "${seen%,}"
}
stock=overview.page,applications.page,history.page,processes.page
ours=$(cd "$pages"; printf '%s,' tm-*.page)
put pageOrder "$(list "$ours" "$(get pageOrder)" "$stock")"
put hiddenPages "$(list "$stock" "$(get hiddenPages)")"
put startPage tm-0-overview.page
put lastVisitedPage tm-0-overview.page
