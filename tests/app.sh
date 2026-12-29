#!/bin/bash
# Check Sycamore.app with key events in a window off the screen. Usage: tests/app.sh [folder for pictures]. Uses port 7470, a temporary folder, and for a moment the clipboard.
cd "$(dirname "$0")/.." || exit 1
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; mkdir "$T/sheets"
WINDOW=selftest.swift app/build.sh "$T" > /dev/null || exit 1
SYCAMORE_PICTURES=${1:+$(cd "$1" && pwd)} SYCAMORE_DIR="$T/sheets" SYCAMORE_PORT=7470 "$T/Sycamore.app/Contents/MacOS/Sycamore" > "$T/out" 2> "$T/err" & P=$!
( sleep 80; kill -9 $P 2> /dev/null ) & K=$!; wait $P 2> /dev/null; { kill $K; wait $K; } 2> /dev/null; cat "$T/out"; bad=0
grep -q "ALL PASS" "$T/out" || { bad=1; tail -5 "$T/err"; }
grep -q "77+x" "$T/sheets/Sheet 1.ipynb" && echo "ok   quitting saves what was typed last" || { bad=1; echo "FAIL quitting saves what was typed last"; }
S=$(sed -n 's/^server //p' "$T/out"); ps -p "${S:-0}" > /dev/null 2>&1 && { bad=1; echo "FAIL quitting stops the server"; } || echo "ok   quitting stops the server"
exit $bad
