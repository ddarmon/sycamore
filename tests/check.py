"""Run the cases: python tests/check.py [k n]  (part k of n). Exits with 1 if any fails."""
import ast
import os
import re
import sys
import reviewed
import reviews
from cases import CASES
from quick import run
from sycamore.notebook import from_notebook

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def spell(s):
    """The shorthand of reviewed.py, also for Var[ and Cov[ inside a formula."""
    return reviewed.long(re.sub(r"(?<=[A-Za-z0-9{])(?<!operatorname\{)(Var|Cov|E)\[", lambda m: r"\operatorname{%s}[" % m[1], s) if r"\operatorname{E" not in s else s)


def ok(want, got, failed):
    """failed: a line above gave an error, so a later line may have no value."""
    if failed and got.startswith("NO VALUE"):
        return True
    if want == 0:
        return not got.startswith(("CRASH", "NO VALUE")) and "mistake in Sycamore" not in got
    if "<<< JUPYTER" in got or got.startswith("CRASH") or "mistake in Sycamore" in got or got.startswith("NO VALUE"):
        return False
    if want and want[0] == "!":
        return got != want[1:]
    return want is None and not got.startswith(("REFUSED", "ERROR")) or want is not None and (got.startswith(want[:-1]) if want.endswith("*") else got == want)


for file in ("runtime", "latex", "codegen"):          # a function defined twice replaces the first one without a word
    tree = ast.parse(open(f"{ROOT}/sycamore/{file}.py").read())
    for scope in [tree, *[x for x in tree.body if isinstance(x, ast.ClassDef)]]:
        names = [x.name for x in scope.body if isinstance(x, (ast.FunctionDef, ast.ClassDef))]
        names += [y.id for x in scope.body if isinstance(x, ast.Assign) for t in x.targets for y in (t.elts if isinstance(t, ast.Tuple) else [t]) if isinstance(y, ast.Name) and y.id != "_repr_latex_"]
        assert len(names) == len(set(names)), f"{file}.py defines {sorted({x for x in names if names.count(x) > 1})} twice"
    whole = {x.name for x in tree.body if isinstance(x, ast.FunctionDef)}
    for f in ast.walk(tree):                             # a local variable with the name of a function hides the function. A local function may
        if isinstance(f, ast.FunctionDef):
            mine = [x for x in ast.walk(f) if isinstance(x, ast.Name)]
            hidden = {x.id for x in mine if isinstance(x.ctx, ast.Store)} & whole & {c.func.id for c in ast.walk(f) if isinstance(c, ast.Call) and isinstance(c.func, ast.Name)} - {t.id for x in ast.walk(f) if isinstance(x, ast.Assign) and isinstance(x.value, (ast.Lambda, ast.IfExp, ast.Dict)) for t in x.targets if isinstance(t, ast.Name)}
            assert not hidden, f"{file}.py, {f.name}: {sorted(hidden)} is a variable here and a function outside"
old = {"cells": [{"id": "a", "cell_type": "code", "metadata": {"mathsheet": {"setup": True}}, "source": ""}, {"id": "b", "cell_type": "code", "metadata": {"mathsheet": {"latex": "x^2"}}, "source": "x**2"}]}
assert from_notebook(old) == [dict(id="b", type="math", latex="x^2")], "a sheet saved under the old name, mathsheet, is not read"
k, n = map(int, sys.argv[1:3]) if len(sys.argv) > 2 else (0, 1)
bad = total = 0
for title, lines in list({**CASES, **reviewed.CASES, **{t: [(spell(l), w) for l, w in rows] for t, rows in reviews.SHEETS}}.items())[k::n]:
    failed = False
    for (src, want), got in zip(lines, run([l for l, _ in lines])):
        total += 1
        good, failed = ok(want, got, failed), failed or got.startswith("ERROR")
        if not good:
            bad += 1
            print(f"[{title}] {src}\n    want {want}\n    got  {got[:700]}")
print(f"part {k}: {total - bad} of {total} as expected")
sys.exit(bool(bad))
