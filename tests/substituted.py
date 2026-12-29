"""The line with the numbers put in must say the same as the line itself. Every line of every case is written that way, read again as a line of its own just below, and compared.
Then the same for random lines about names that stand for numbers. Usage: python tests/substituted.py [k n [show]]  (part k of n)"""
import random
import re
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import sympy as sp
import reviewed
import reviews
from cases import CASES
from sycamore import runtime as ws
from sycamore.codegen import compile_sheet
from sycamore.substitution import fill, substituted

lab = lambda i: "eq_" + i.replace(".", "_")
spell = lambda s: reviewed.long(re.sub(r"(?<=[A-Za-z0-9{])(?<!operatorname\{)(Var|Cov|E)\[", lambda m: r"\operatorname{%s}[" % m[1], s) if r"\operatorname{E" not in s else s)


def results(lines, extra=None):
    """{id: (value, status, the line with its numbers)}"""
    cells = [{"id": f"c{i}", "latex": l} for i, l in enumerate(lines)]
    out, store, sheet = {}, {}, compile_sheet(cells, lab, extra)
    ws.TYPED.clear()
    ws.SLOPES.clear()
    for r in (r for c in sheet for r in c["parts"]):
        if "error" in r:
            out[r["id"]] = None, "REFUSED: " + r["error"], None
            continue
        names = {"sp": sp, "ws": ws}
        try:
            for n, k in r["deps"].items():
                names[n] = store[k][n]
            exec(r["code"], names)
            store[r["id"]] = {n: names[n] for n in r["defines"]}
            x = names[lab(r["id"])] if r["kind"] == "value" else None
            d = ws.show(x) if x is not None else {}
            said = ";".join(c["status"] for c in d["checks"]) if d.get("checks") else d.get("tex", r["kind"])
        except Exception as e:
            out[r["id"]] = None, f"ERROR: {e}", None
            continue
        got = None
        if more := r.get("extra"):
            here = {"sp": sp, "ws": ws, **{n: store[k][n] for n, k in more["deps"].items()}}
            exec(more["code"], here)
            got = fill(more["template"], more["names"], more["written"], here["values_"], ws.tex)
        out[r["id"]] = x, said, got
    return out, sheet


def alike(a, b, near):
    if a[1] == b[1]:
        return True
    x, y = a[0], b[0]
    if isinstance(x, ws.Check) or isinstance(y, ws.Check) or x is None or y is None:
        return near and isinstance(x, ws.Check)     # rounded numbers are equal only nearly
    try:
        x, y = (sp.Matrix(v) if ws.is_mat(v) else sp.Matrix([v]) for v in (x, y))
        d = x - y
        return x.shape == y.shape and all(abs(sp.N(v)) < 1e-4 * (1 + abs(sp.N(u))) if near else sp.simplify(v) == 0 for u, v in zip(x, d))
    except Exception:
        return False


SETUP = [r"a:=-2,b:=0.25,c:=\frac{2}{3},s:=1+\sqrt{2},r:=-\sqrt{3},n:=3,\eta:=10^{-2},u:=0", r"p\in\mathbb{R}", r"q:=p+1", r"\mathbf{x}:=\begin{bmatrix}1\\-2\\0.5\end{bmatrix}", r"\mathbf{w}:=\begin{bmatrix}-1\\4\\\frac{1}{3}\end{bmatrix}",
         r"\mathbf{A}:=\begin{bmatrix}1&-2&0\\0.5&3&1\\0&1&-1\end{bmatrix}", r"f(t):=t^2-3t", r"g(t,v):=\frac{t-v}{1+v^2}", r"h(t):=a\cdot f(t)-t", r"M_0:=1", r"M_t:=0.9M_{t-1}+(1-0.9)x_t", r"L(\mathbf{v}):=\mathbf{v}^T\mathbf{v}-a", r"k_i:=\frac{i}{2}-1"]


def line(R, d, i=False):
    """A random formula. i: inside a sum over i."""
    e = lambda: line(R, d - 1, i)
    leaf = lambda: R.choice(["a", "b", "c", "s", "r", "n", r"\eta", "u", "p", "q", "x_1", "x_2", "x_3", "w_2", "M_1", "M_2", "M_3", "k_3", "2", "0.5", "7", r"\mathbf{w}^T\mathbf{x}", r"\mathbf{x}^T\mathbf{A}\mathbf{w}"] + ["x_i", "k_i", "i", "x_iw_i"] * 4 * i)
    if d <= 0:
        return leaf()
    k = R.randrange(17 if not i else 15)
    return ([lambda: leaf(), lambda: f"{e()}+{e()}", lambda: f"{e()}-{e()}", lambda: rf"{e()}\cdot {e()}", lambda: rf"\left({e()}\right)\left({e()}\right)", lambda: rf"\frac{{{e()}}}{{\left({e()}\right)^2+1}}",
             lambda: rf"\left({e()}\right)^{{{R.choice('23')}}}", lambda: f"{leaf()}^2", lambda: rf"-\left({e()}\right)", lambda: rf"\sqrt{{\left({e()}\right)^2+1}}", lambda: rf"f\left({e()}\right)", lambda: rf"g\left({e()},{e()}\right)",
             lambda: rf"\left|{e()}\right|", lambda: rf"h\left({leaf()}\right)", lambda: rf"-{leaf()}\cdot {leaf()}^2", lambda: rf"\sum_{{i=1}}^{{{R.choice(['3', 'n', '2'])}}}\left({line(R, d - 1, True)}\right)", lambda: rf"\sum_{{i=1}}^{{n}}x_i\cdot {line(R, 0, True)}+{leaf()}"][k])()


if __name__ == "__main__":
    k, n = map(int, sys.argv[1:3]) if len(sys.argv) > 2 else (0, 1)
    bad = seen = 0
    MANY = 60
    for title, rows in list({**CASES, **reviewed.CASES, **{t: [(spell(l), w) for l, w in rows] for t, rows in reviews.SHEETS}}.items())[k::n] + [(f"random {j}", [(l, 0) for l in SETUP] + [(line(random.Random(f"{j} {i}"), 1 + i % 3), 0) for i in range(12)]) for j in range(MANY)][k::n]:
        lines = [l for l, _ in rows]
        first, sheet = results(lines, substituted)
        assert [p.get("code") for c in sheet for p in c["parts"]] == [p.get("code") for c in compile_sheet([{"id": f"c{i}", "latex": l} for i, l in enumerate(lines)], lab) for p in c["parts"]], f"{title}: the option changes the code"
        ids, mixed, at = {}, [], {}
        nums = {c["num"]: c["id"] for c in sheet if c.get("num")}
        for i, l in enumerate(lines):
            ids[f"c{i}"] = f"c{len(mixed)}"
            mixed.append(re.sub(r"ref=(c\d+)", lambda m: "ref=" + ids.get(m[1], m[1]), l))
            if (got := first.get(f"c{i}")) and got[2]:
                at[i] = len(mixed)
                tex = re.sub(r"\\(ln|exp|sin|cos|log)\{\\left\((.*?)\\right\)\}", r"\\\1\\left(\2\\right)", got[2]["tex"])
                tex = re.sub(r"\((\d+)\)", lambda m: rf"\htmlData{{ref={ids[nums[int(m[1])]]}}}{{({m[1]})}}" if int(m[1]) in nums and l.lstrip().startswith("=") else m[0], tex)
                mixed.append(re.sub(r"\\left\|(\\begin\{bmatrix\}(?:(?!\\end).)*\\end\{bmatrix\}(\^\{-1\})?)\\right\|", r"\\det(\1)", tex))      # bars around a matrix that is written out are read as a length
        many = results(mixed)[0] if at else {}
        for i, j in at.items():
            got, near = first[f"c{i}"], first[f"c{i}"][2]["near"]
            seen += 1
            again = many.get(f"c{j}") or (None, "NOTHING", None)
            if not (good := alike(got, again, near)):       # the lines in between can change a later line
                own = [re.sub(r"ref=(c\d+)", lambda m: "ref=" + {v: k for k, v in ids.items()}.get(m[1], m[1]), mixed[j])]
                again = results(lines[:i + 1] + own)[0].get(f"c{i + 1}") or (None, "NOTHING", None)
                good = alike(got, again, near)
            bad += not good
            if not good or len(sys.argv) > 3:
                print("" if good else "DIFFERS ", f"[{title}] {lines[i]}\n    numbers {got[2]['tex']}{'  (rounded)' if near else ''}\n    line    {got[1][:200]}\n    again   {again[1][:200]}")
    print(f"part {k}: {seen - bad} of {seen} lines with their numbers put in say the same")
    sys.exit(bool(bad))
