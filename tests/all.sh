#!/bin/bash
# Run every check, about 4 minutes: first the ones in a browser, in two groups, then the math on all processors but two. Usage: tests/all.sh [folder that has playwright-core in its node_modules]
# With ENGINE=webkit in front, only the browser checks run, in the engine of Safari and of Sycamore.app.
# With PART=browser, PART=math, or PART=rest (Jupyter, and what happens when Sycamore itself fails) in front, only those run. JOBS=2 runs two at once, and PATIENCE=3 waits three times as long for a slow computer.
# Without the folder, the browser checks are skipped. Needs Chrome and node for those, and uvx (it fetches nbconvert the first time) for the Jupyter check.
# Uses ports 7450 to 7459, 7468, and 7469 and temporary folders. It never touches your sheets.
cd "$(dirname "$0")/.." || exit 1
PW=${1:+$(cd "$1" && pwd)}; T=$(mktemp -d); PY=${PYTHON:-.venv/bin/python}; export PYTHONDONTWRITEBYTECODE=1
trap 'exec 2> /dev/null; kill $(cat "$T"/*.pid 2>/dev/null) 2>/dev/null; rm -rf "$T"' EXIT
run() { n=$1; shift; while [ "$JOBS" ] && [ "$(jobs -rp | wc -l)" -ge "$JOBS" ]; do sleep 0.3; done; ("$@" > "$T/$n.out" 2>&1; echo $? > "$T/$n.rc") & W="$W $!"; }
serve() { mkdir -p "$T/s$1"; SYCAMORE_SECONDS=${2:-20} SYCAMORE_DIR="$T/s$1" SYCAMORE_PORT=745$1 "$PY" -m sycamore > "$T/s$1.log" 2>&1 & echo $! > "$T/$1.pid"; disown; }
[ "$ENGINE" = webkit ] && PART=browser            # the math does not depend on the browser
if [ "$PW" ] && [ "${PART:-browser}" = browser ]; then
  for i in 0 1 2 3 4 5 6 8 9; do serve $i; done; serve 7 4; u=http://127.0.0.1:745
  for i in 0 1 2 3 4 5 6 7 8 9; do curl -s -o /dev/null --retry 90 --retry-delay 1 --retry-connrefused $u$i/ || echo "server $i does not answer"; done
  node tests/warm.mjs "$PW" ${u}1/                # the first start of a browser can be slow
  cat > "$T/start.sh" <<X
cd "$PWD"; SYCAMORE_SECONDS=4 SYCAMORE_DIR="$T/s7" SYCAMORE_PORT=7457 nohup "$PY" -m sycamore > "$T/s7.log" 2>&1 & echo \$! > "$T/7.pid"
X
  run keys node tests/keys.mjs "$PW" ${u}1/ "$T"; run browser node tests/browser.mjs "$PW" ${u}2/ "$T"; run browser2 node tests/browser2.mjs "$PW" ${u}3/ "$T"
  run files node tests/files.mjs "$PW" ${u}4/ "$T" "$T/s4"; run library node tests/library.mjs "$PW" ${u}9/ "$T" "$T/s9"; run numbers node tests/numbers.mjs "$PW" ${u}8/
  run practice node tests/practice.mjs "$PW" ${u}6/ "$T" "$T/s6"; run undo node tests/undo.mjs "$PW" ${u}5/ "$T"
  wait $W; W=                                     # a dozen browsers at once are too many
  for k in 1 2 3; do run typing$k node tests/typing.mjs "$PW" ${u}8/ $k/3; done; run verdicts node tests/verdicts.mjs "$PW" ${u}8/
  run blocks node tests/blocks.mjs "$PW" ${u}1/ "$T"; run random node tests/random.mjs "$PW" ${u}5/ "$T"; run monkey node tests/monkey.mjs "$PW" ${u}6/ "$T/s6" $RANDOM
  run slow bash -c 'node tests/slow.mjs "$0" "$1" "$2/s0" && for t in preview bold transpose; do node tests/$t.mjs "$0" "$1" "$2" || exit 1; done' "$PW" ${u}0/ "$T"; run recover node tests/recover.mjs "$PW" ${u}7/ "$T" "kill \$(cat $T/7.pid)" "bash $T/start.sh"
  wait $W; W=; for k in 1 2 3; do run keypad$k env KEYPAD=1 node tests/typing.mjs "$PW" ${u}8/ $k/3; done; run phone node tests/phone.mjs "$PW" ${u}9/
  run phonelinux env PLATFORM=Linux node tests/phone.mjs "$PW" ${u}4/; run phonewindows env PLATFORM=Windows node tests/phone.mjs "$PW" ${u}5/      # MathLive has other keyboard layouts there
  wait $W; W=                                     # these depend on time, so the math must not compete with them
fi
if [ "${PART:-math}" = math ]; then
  parts=$(( $(getconf _NPROCESSORS_ONLN) - 2 )); [ $parts -lt 4 ] && parts=4      # two processors stay free for other work
  for k in $(seq 0 $((parts - 1))); do run cases$k "$PY" tests/check.py $k $parts; done
  wait $W; W=; for k in $(seq 0 $((parts - 1))); do run numbers$k "$PY" tests/substituted.py $k $parts; done
fi
if [ "${PART:-rest}" = rest ]; then
  run finding "$PY" tests/finding.py; run hosts "$PY" tests/hosts.py; run contained "$PY" tests/contained.py; run hidden "$PY" tests/hidden.py
  "$PY" tests/examples.py "$T/nb" > /dev/null
  run jupyter bash -c "cd '$T/nb' && for f in *.sycamore; do mv \"\$f\" \"\${f%.sycamore}.ipynb\"; done && uvx --quiet --from nbconvert --with ipykernel --with sympy==1.14.0 jupyter-nbconvert --to notebook --execute --output-dir out Example*.ipynb"
fi
wait $W; bad=0
for x in "$T"/*.rc; do n=$(basename "$x" .rc); c=$(cat "$x"); l=$(grep -v '^ *$' "$T/$n.out" | tail -1 | cut -c1-110); [ "$c" = 0 ] && ! grep -q "FAIL\|DIFFERS \|REFUSED$" "$T/$n.out" && echo "ok    $n: $l" || { bad=1; echo "FAIL  $n"; tail -15 "$T/$n.out"; }; done
exit $bad
