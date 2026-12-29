#!/bin/sh
# Start Sycamore and open it in the browser. Ctrl+C stops it.
cd "$(dirname "$0")" || exit 1
[ "$(uname)" = Darwin ] && show=open || show=xdg-open
(sleep 1.5; $show "http://127.0.0.1:${SYCAMORE_PORT:-7431}/") &
exec uv run --no-dev --frozen python -m sycamore
