#!/bin/bash
# Check Sycamore.app with key events in a window off the screen. Usage: tests/app.sh [folder for pictures]. PATIENCE=3 in front waits three times as long for a slow computer. Uses ports 7470 and 7471, a temporary folder, and for a moment the clipboard.
cd "$(dirname "$0")/.." || exit 1
T=$(mktemp -d); trap '/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister -u "$T/Sycamore.app" 2> /dev/null; rm -rf "$T"' EXIT; mkdir "$T/sheets" "$T/sheets2" "$T/away"; bad=0; pictures=${1:+$(cd "$1" && pwd)}
WINDOW=selftest.swift app/build.sh "$T" > /dev/null || exit 1
try() {      # its name, port, folder for sheets, then what the app is started with
  n=$1; port=$2; dir=$3; shift 3
  SYCAMORE_PICTURES=$pictures SYCAMORE_DIR="$dir" SYCAMORE_PORT=$port "$T/Sycamore.app/Contents/MacOS/Sycamore" "$@" > "$T/$n.out" 2> "$T/$n.err" & P=$!
  ( sleep $((80 * ${PATIENCE:-1})); kill -9 $P 2> /dev/null ) & K=$!; wait $P 2> /dev/null; { kill $K; wait $K; } 2> /dev/null
}
sheet() { echo '{"cells": [{"cell_type": "markdown", "id": "a", "metadata": {}, "source": "A sheet"}], "metadata": {}, "nbformat": 4, "nbformat_minor": 5}' > "$1.sycamore"; }
sheet "$T/away/50% of β, #1"; sheet "$T/away/v1.2"; sheet "$T/sheets2/In the folder"
try keys 7470 "$T/sheets" & A=$!; SYCAMORE_FILES="$T/away" try files 7471 "$T/sheets2" "$T/away/50% of β, #1.sycamore" & B=$!; wait $A $B
for n in keys files; do
  echo "--- $n"; cat "$T/$n.out"; grep -q "ALL PASS" "$T/$n.out" || { bad=1; tail -5 "$T/$n.err"; }
  S=$(sed -n 's/^server //p' "$T/$n.out"); ps -p "${S:-0}" > /dev/null 2>&1 && { bad=1; echo "FAIL quitting stops the server"; } || echo "ok   quitting stops the server"
done
for x in "77+x $T/sheets/Sheet 1" "22+x $T/away/v1.2"; do grep -q "${x%% *}" "${x#* }.sycamore" && echo "ok   quitting saves what was typed last" || { bad=1; echo "FAIL quitting saves what was typed last: ${x#* }"; }; done
[ "$(ls "$T/away" | wc -l)" -eq 2 ] && echo "ok   nothing else is written next to those sheets" || { bad=1; ls -A "$T/away"; }
exit $bad
