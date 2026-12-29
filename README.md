<img src="static/icon-large.svg" width="96" alt="">

# Sycamore

The name is a nod to Maple, whose worksheets it follows. A worksheet for exact math, for one person, on one Mac. You type math the way you write it (`/` becomes a stacked fraction as you type), press Return, and get the exact result. A line with `=` is a claim, and the sheet says whether it is true.

## Use it

Open Sycamore in `~/Applications`. It starts the server if it is not running, shows it in a window of its own, saves when you quit, and stops the server it started. `app/build.sh` builds it and puts it there. Without the app, `./sycamore.sh` starts the server and opens http://127.0.0.1:7431/ in the browser.

The first page lists all sheets, the one you opened last at the top. Click a heading to sort by when a sheet was last opened, modified, or created, or by name, and again to reverse it. The time of creation is stored in the sheet, and when each was last opened is in `sheets/.sycamore.json`.

Press `Esc`, then `H`, for the keys. [NOTATION.md](NOTATION.md) says how typing works, what is read, what is assumed, and what is refused. Sheets are ordinary Jupyter notebooks in `sheets/`, and each line keeps the SymPy code it stands for, so nothing is lost without this program.

`python tests/examples.py sheets` adds the example and practice sheets that are missing. It never overwrites one.

## How it works

```
typed math -> LaTeX -> syntax tree -> SymPy code -> result
 (MathLive)          (latex.py)     (codegen.py)   (worker.py, runtime.py)
```

- `static/`: the page. `typing.js` decides when a box ends as you type, and `app.js` does the rest. MathLive 0.111.4 is included in `static/vendor`, so nothing is loaded from the network. One function in it is changed, because the published version loses nested brackets; see `static/vendor/CHANGES.md`.
- `app/`: the Mac app, about 250 lines of Swift around the system's web view. It runs the server from this folder, so only a change in `app/` needs a new build. Its log is `~/Library/Logs/Sycamore.log`.
- `static/icon.svg` is the icon for browser tabs and `static/icon-large.svg` the one with all veins: a sycamore leaf whose midrib and one side vein form a check mark. GPT-6.3 Astra drew it.
- `sycamore/latex.py`: reads the LaTeX. It refuses anything it cannot read in exactly one way.
- `sycamore/codegen.py`: decides what each name stands for on each line, and writes the code.
- `sycamore/runtime.py`: the mathematics that SymPy lacks or gets wrong: sums over numbers x_i and vectors **x**_i, vectors and matrices with letters as sizes, expected values, and the verdicts. A copy goes into each notebook's first cell.
- `sycamore/server.py`: listens on 127.0.0.1 only, and needs the token that it puts in the page.
- `sycamore/worker.py`: runs the code in a separate process, which is stopped after 20 seconds on one line (`SYCAMORE_SECONDS`).

`SYCAMORE_DIR` changes the folder for sheets, and `SYCAMORE_PORT` the port.

## Test it

```sh
tests/all.sh <folder with playwright-core>   # everything, in about 3 minutes
ENGINE=webkit tests/all.sh <the same folder> # the page again, in the engine that Safari and the app use
tests/app.sh                                 # the app, with keys sent to a window off the screen
python tests/check.py                        # about 3,900 lines with known results, including every line that reviews found wrong. Each is run as the page does and as Jupyter does
python tests/quick.py 'x^2+1' '=2'           # try lines without the page
uv run --with numpy python tests/fuzz/VS.py 1 100   # random claims about sums over vectors: a seed, then how many
```

`tests/all.sh` uses its own ports and temporary folders, never your sheets. For the folder, run `npm install playwright-core` in an empty one, and there `npx playwright-core install webkit` for the second line. Without it, the checks that type into the real page in Chrome are skipped.

`tests/fuzz/` holds nine random testers that compare results with numbers found another way, and `lines.py`, which feeds cut-up and spliced lines to the reader to see that no input stops it. The first line of each says what it covers. Most take a seed and a time in seconds, `VS.py` a seed and a number of claims, and `R2.py` a seed only. Change the seed to test something new.

When something is wrong, add the lines to `tests/reviews.py` with the right results, and then fix the program.

## Known problems

As of December 29, 2026:

- With vectors of length n and a sum up to the same n, some gradients are displayed with one entry in place of a vector, as in `\nabla_{\mathbf{w}}\sum_{i=1}^n w_i^2\mathbf{w}^T\mathbf{x}_i`. Use different letters for the two.
- After `x_1 := w`, a claim about `x_j` can be called true without saying that it leaves out j = 1.
- Some conditions that are impossible still give a number, such as `E[θ | X = n + 1]` for a binomial X.
- Not supported: definitions by cases, softmax of a matrix, `E[X | X > 0]`, gradients by a symmetric matrix, and a normal variable with mean **w**ᵀ**x**_i for vectors **x**_i.
- Tried in Chrome and in the engine of Safari. Not tried on an iPad.

The code was written by Claude in one night, December 28 to 29, 2026, and tested by programs and by other agents. No person has read it. Each round of review found wrong verdicts, all recorded in `tests/reviews.py`, so expect more, mostly where names are redefined in the middle of a sheet.
