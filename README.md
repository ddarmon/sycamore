<img src="static/icon-large.svg" width="96" alt="">

# Sycamore

> **This is a beta, version 0.1.** It is a few days old, one person uses it, and no person has read its code. **It can call a false line true.** Every round of testing so far has found wrong answers, and the open ones are under [Known problems](#known-problems). Check anything that matters in some other way. How sheets are stored, and what is read as what, can still change.

Sycamore is a worksheet for exact math that runs on your own computer. You type math the way you write it (`/` becomes a stacked fraction as you type), press Return, and get the exact result. A line with `=` is a claim, and the sheet says whether it is true.

![A sheet: r, with its numbers plugged in, is 5; the derivative of f; "Not always true" with a counterexample for (a+b)² = a² + b²; and "True" for the right expansion.](docs/sheet.png)

The name is a nod to Maple, whose worksheets it follows. Sycamore has no connection to Maplesoft. The math is done by [SymPy](https://www.sympy.org) and the typing by [MathLive](https://mathlive.io).

## Install it

There is nothing to download but this repository. You need [uv](https://docs.astral.sh/uv/) and, for the app, Swift (`xcode-select --install`).

```sh
git clone https://github.com/ddarmon/sycamore.git
cd sycamore
uv sync --no-dev --frozen
app/build.sh              # makes Sycamore.app and puts it in ~/Applications
.venv/bin/python tests/examples.py sheets     # if you like: example and practice sheets
```

Keep the folder: the app runs the server from it. macOS asks once whether Sycamore may use the folder if it is in Documents, and again after each new build. Without the app, `./sycamore.sh` starts the server and opens http://127.0.0.1:7431/ in the browser.

It has been tried on two Macs, both with Apple silicon and macOS 27. The tests also pass on Linux in Chrome, where `./sycamore.sh` starts it, but nobody has used it there by hand. Where Help says Command, press Control. It has not been tried on Windows or an iPad.

## Use it

The app starts the server if it is not running, shows it in a window of its own, saves when you quit, and stops the server it started.

The first page lists all sheets, the one you opened last at the top. Click a heading to sort by when a sheet was last opened, modified, or created, or by name, and again to reverse it. The field above the list looks for sheets by their names and by the text and math in them, with math written as you type it, such as `x^2/2`. Rename in a row (or `F2`) gives a sheet a new name. On the page of a sheet, click its name or press `F2`. Duplicate (or `Command`+`D`) makes a copy next to it. Delete (or `Command`+`Delete`) moves a sheet to the folder `Deleted` inside `sheets/`, and Undo brings it back. Sycamore never empties that folder: do that yourself. To bring back an older one, move its file back to `sheets/`. A sheet that you opened from another folder has Remove instead, which only takes it off the list.

**Numbers plugged in**, at the right end of the toolbar (or `Esc`, then `N`), shows each formula once more with the numbers in place of the names, before it is worked out: `M₁ = 0.9·0 + (1 − 0.9)·1 = 1/10`.

Press `Esc`, then `H`, for the keys. [NOTATION.md](NOTATION.md) says how typing works, what is read, what is assumed, and what is refused.

## Sheets

Sheets are files with the ending `.sycamore` in the folder `sheets/`, which can also be a link to another folder, such as one that is backed up. A double-click on one opens it in Sycamore.app. A sheet can be anywhere else too, such as next to the notes it belongs to: a double-click opens it where it is, and from then on the list shows it with its folder. When each sheet was last opened is in `sheets/.sycamore.json`.

Inside, a sheet is an ordinary Jupyter notebook in which each line keeps the SymPy code it stands for, so nothing is lost without this program: give a copy the ending `.ipynb`, and Jupyter opens and runs it. A notebook with the ending `.sycamore` opens here.

Sycamore does not run the code that is stored in a sheet. It reads the formulas again and writes the code itself. Jupyter does run it, so do that only with a sheet from someone you trust.

## How it works

```
typed math -> LaTeX -> syntax tree -> SymPy code -> result
 (MathLive)          (latex.py)     (codegen.py)   (worker.py, runtime.py)
```

- `static/`: the page. `typing.js` decides when a box ends as you type, and `app.js` does the rest. MathLive 0.111.4 is included in `static/vendor`, so nothing is loaded from the network. One function in it is changed, because the published version loses nested brackets; see `static/vendor/CHANGES.md`.
- `app/`: the Mac app, about 280 lines of Swift around the system's web view. It runs the server from this folder, so only a change in `app/` needs a new build. `app/build.sh` also tells macOS that files ending in `.sycamore` belong to this app. Its log is `~/Library/Logs/Sycamore.log`.
- `static/icon.svg` is the icon for browser tabs and `static/icon-large.svg` the one at the top of this page, now the same drawing: the mottled trunk of a sycamore, on which a green patch of bark is a check mark. Claude drew it.
- `sycamore/latex.py`: reads the LaTeX. It refuses anything it cannot read in exactly one way.
- `sycamore/codegen.py`: decides what each name stands for on each line, and writes the code.
- `sycamore/runtime.py`: the mathematics that SymPy lacks or gets wrong: sums over numbers x_i and vectors **x**_i, vectors and matrices with letters as sizes, expected values, and the verdicts. A copy goes into each notebook's first cell.
- `sycamore/substitution.py`: writes a line again with the numbers plugged in. It works on copies, so it cannot change a result.
- `sycamore/find.py`: looks for words in the text and the math of all sheets.
- `sycamore/server.py`: listens on 127.0.0.1 only, and needs the token that it puts in the page.
- `static/keypad.js`: the keys for math on a phone. They send the same events as a real keyboard.
- `sycamore/worker.py`: runs the code in a separate process, which is stopped after 20 seconds on one line (`SYCAMORE_SECONDS`).

`SYCAMORE_DIR` changes the folder for sheets, `SYCAMORE_PORT` the port, and `SYCAMORE_HOST` allows one more address (see below).

## Use it on a phone

The page also works on a phone, with its own keys for math. Sycamore still runs on your computer, which must be on, and the phone reaches it through a private network such as [Tailscale](https://tailscale.com):

```sh
tailscale serve --bg --https=8451 http://127.0.0.1:7431
SYCAMORE_HOST=<your computer>.<your tailnet>.ts.net:8451 uv run --no-dev --frozen python -m sycamore
```

The port 8451 is only an example. Use any that is free, and the same one in both lines. If Sycamore.app is open, quit it first, because its server uses port 7431 and does not know the address for the phone. Once the command runs, you can open the app again: it uses the server that is there.

Then open `https://<your computer>.<your tailnet>.ts.net:8451` on the phone. Everyone who can open it can read, change, create, and delete sheets, also `.sycamore` files outside the folder for sheets that your account can use, so never put it on the public internet (no `tailscale funnel`). There is no password. If the same sheets are also open on another computer, through a synchronized folder, a page looks for a newer version when you come back to it, and a save that would overwrite one goes to a copy.

It works on one iPhone and in the simulator of an iPhone with iOS 27. Nobody has tried it on Android, or with a proxy other than Tailscale.

## Test it

```sh
tests/all.sh <folder with playwright-core>   # everything, in about 4 minutes
ENGINE=webkit tests/all.sh <the same folder> # the page again, in the engine that Safari and the app use
tests/app.sh                                 # the app, with keys sent to a window off the screen
python tests/check.py                        # about 3,900 lines with known results, including every line that reviews found wrong. Each is run as the page does and as Jupyter does
python tests/substituted.py                  # lines with their numbers plugged in, each read again as a line of its own: it must say the same
python tests/quick.py 'x^2+1' '=2'           # try lines without the page
uv run --with numpy python tests/fuzz/VS.py 1 100   # random claims about sums over vectors: a seed, then how many
```

GitHub runs all of these when the code changes, except the random testers: the math and the page on Linux, the app and the page on a Mac.

`tests/all.sh` uses its own ports and temporary folders, never your sheets. For the folder, run `npm install playwright-core` in an empty one, and there `npx playwright-core install webkit` for the second line. Without it, the checks that type into the real page in Chrome are skipped.

`tests/fuzz/` holds nine random testers that compare results with numbers found another way, and `lines.py`, which feeds cut-up and spliced lines to the reader to see that no input stops it. The first line of each says what it covers. Most take a seed and a time in seconds, `VS.py` a seed and a number of claims, and `R2.py` a seed only. Change the seed to test something new.

When something is wrong, add the lines to `tests/reviews.py` with the right results, and then fix the program. [AGENTS.md](AGENTS.md) has the rules for changing the code.

## Known problems

As of December 29, 2026:

- With vectors of length n and a sum up to the same n, some gradients are displayed with one entry in place of a vector, as in `\nabla_{\mathbf{w}}\sum_{i=1}^n w_i^2\mathbf{w}^T\mathbf{x}_i`. Use different letters for the two.
- After `x_1 := w`, a claim about `x_j` can be called true without saying that it leaves out j = 1.
- Some conditions that are impossible still give a number, such as `E[θ | X = n + 1]` for a binomial X.
- Not supported: definitions by cases, softmax of a matrix, `E[X | X > 0]`, gradients by a symmetric matrix, and a normal variable with mean **w**ᵀ**x**_i for vectors **x**_i.

## Report a wrong answer

Open an [issue](https://github.com/ddarmon/sycamore/issues/new/choose) and choose "A wrong answer". It asks for the lines, what Sycamore said, and what is right. Nothing helps this beta more.

## Who made it

The code was written by Claude in Claude Code on December 28 and 29, 2026, at the request of David Darmon, and tested by programs and by other agents. No person has read it. Each round of review found wrong verdicts, all recorded in `tests/reviews.py`, so expect more, mostly where names are redefined in the middle of a sheet.

## License

MIT, see [LICENSE](LICENSE). `static/vendor` holds [MathLive](https://github.com/arnog/mathlive) 0.111.4 with one change (MIT license, `static/vendor/LICENSE.txt`) and the KaTeX fonts (SIL Open Font License 1.1, `static/vendor/fonts/OFL.txt`).
