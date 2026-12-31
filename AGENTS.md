# Working on Sycamore

For coding agents, and for anyone else who changes the code. Read [README.md](README.md) first (how it works, how to test it, known problems), and [NOTATION.md](NOTATION.md) before changing what is read. If this folder has a `HANDOFF.md`, read that too: it holds the maintainer's private notes, git ignores it, and nothing from it belongs in the repository.

## Rules

1. **A wrong verdict is the worst failure.** "True" needs a proof, "Not always true" needs a counterexample that was checked, and everything else is "Not proved". When a line can be read in two ways, or a case is not handled, refuse it with a message that says what to write instead.
2. **Test first, then fix.** Try the lines with `tests/quick.py`, add them to `tests/reviews.py` with the right results, see them fail, and then change the program. Fix the kind of mistake, not only the reported line.
3. **Never test on real sheets.** `sheets/` can be a link to someone's own work. Set `SYCAMORE_DIR` to a temporary folder and `SYCAMORE_PORT` to a free port. The scripts in `tests/` do this themselves.
4. **Work in a copy.** A running Sycamore serves `static/` straight from its folder, so an edit there reaches an open page at once. Change a clone, and bring the result over when the tests pass.
5. **Old sheets must keep opening,** with the same results. A sheet stays an ordinary Jupyter notebook, and Sycamore never runs the code stored in one.
6. **Everything stays on this computer, unless its owner says otherwise.** The server listens on 127.0.0.1 only and needs its token, and the page loads nothing from the network. The one way in from outside is a proxy on this computer under the one name in `SYCAMORE_HOST`, which is not set by default. Never listen on another address, and never accept every name.
7. **Keep personal things out:** no sheets, no paths from your own computer.

## What to run

| Changed | Run | Then |
|---|---|---|
| `latex.py`, `codegen.py`, `runtime.py` | `tests/check.py`, `tests/substituted.py`, and the testers in `tests/fuzz/` that cover it, with new seeds | restart Sycamore |
| `static/` | `tests/all.sh` in Chrome, and again with `ENGINE=webkit` | reload the page |
| `server.py`, `notebook.py`, `worker.py` | `tests/all.sh` and `tests/app.sh` | restart Sycamore |
| `app/` | `tests/app.sh` | `app/build.sh`, with the app closed. macOS then asks again about the Documents folder |

GitHub runs the tests after a push to `main` or `ci` and for pull requests. Use `ci` to try something on Linux and on a Mac without touching `main`.

## Good to know

- Each line is worked out in two ways, one name space per line as in the page and one program as in Jupyter, and the tests compare them.
- `runtime.py` is copied into the first cell of every notebook, so it can only import what a plain Jupyter with SymPy has.
- A second function with the same name replaces the first one without a word, and these files are long, so `tests/check.py` looks for doubles in `runtime.py`, `latex.py`, and `codegen.py`.
- MathLive is changed in one function, see `static/vendor/CHANGES.md`. Work around other faults of it in `static/app.js` or `static/typing.js`.
- Some proofs stop after a number of seconds, so a verdict can depend on how busy the computer is. Do not run the math tests next to other heavy work.
- `PATIENCE=3` makes the page tests wait longer on a slow computer.
