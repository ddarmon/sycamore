"""What the field above the list of sheets finds. Usage: finding.py"""
import sys
import time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sycamore.find import find, searchable, split, typed, words      # noqa: E402

bad = 0


def check(what, got, want):
    global bad
    bad += got != want
    print("ok  " if got == want else "FAIL", what, "" if got == want else f"got {got!r} want {want!r}")


for tex, want in ((r"\frac{1}{x^{2}}", "1/x^2"), (r"\frac12", "1/2"), (r"\frac1{x}", "1/x"), (r"\sum_{i=1}^{n}x_{i}", "sum_i=1^nx_i"), (r"\frac{\frac{a}{b}}{c_{1}}", "a/b/c_1"), (r"e^{-\frac{x^{2}}{2}}", "e^-x^2/2"),
                  (r"\frac{\partial\ln p}{\partial\theta}", "partiallnp/partialtheta"), (r"\theta^{k+a-1}\left(1-\theta\right)^{n-k}", "theta^k+a-11-theta^n-k"), (r"\mathbf{w}^{\top}\mathbf{x}_{i}", "w^tx_i"),
                  (r"x\le\infty", "x<=inf"), (r"e^{\imaginaryI\pi}", "e^iipi"), (r"2\mathrm{i}", "2ii"), (r"X\sim N\left(\mu,\sigma^{2}\right)", "x~nmu,sigma^2"), (r"\operatorname{Var}\left\lbrack X\right\rbrack", "var[x]"), ("}{\\", ""), (r"\frac", ""), (r"\frac{\bar{x}}{s}", "xbar/s"), (r"\hat{\mathbf{w}}", "what"), (r"f^{\prime}(x)", "f'x"), (r"\mathbf{w}\in\mathbb{R}^{d}", "winrr^d"), (r"\left\|x\right\|_2", "||x||_2")):
    check(tex, typed(tex)[0], want)
cells = [{"type": "text", "text": "# Ridge\n\nThe Lagrangian is $\\frac{\\lambda}{2}$ here, isn't it?\n\nLast words"}, {"type": "math", "latex": r"\ell\left(\mathbf{w}\right):=\frac{1}{2n}\left\|\mathbf{X}\mathbf{w}\right\|^{2}"},
         {"type": "raw", "text": "print(77)"}, {"type": "math", "latex": ""}]
more = [{"type": "text", "text": "Ren\u00e9 on \u03b8"}, {"type": "math", "latex": r"\frac{\hat{\mu}}{2}+\nabla_{\mathbf{w}}\lVert\mathbf{w}\rVert"}, {"type": "math", "latex": r"\theta\in\mathbb{R}^d"}]
for q, want in (("lagrangian", "text"), ("LAGRANGIAN words", "text"), ("isn't", "text"), ("lambda/2", "text"), ("1/(2n)", "math"), ("\\ell", "math"), ("print(77)", "raw"), ("ridge ell", "text"), ("notes", None), ("notes 1/2n", "math"), ("nothing", 0), ("lagrangian nothing", 0), ("frac", 0), ("rené", "text2"), ("Rene", "text2"), ("theta", "text2"), ("hat mu/2", "math2"), ("muhat/2", "math2"), ("grad_w", "math2"), ("norm(w)", "math2"), ("( mu", "math2"), ("RR^d", "math2")):
    hit = find(words(q), "My notes", searchable(more if str(want).endswith("2") else cells))
    check(f"find {q}", 0 if hit is None else hit.get("type"), want.rstrip("2") if want else want)
t = time.time()
check("formulas side by side", split("a $x$$y$ words $z$ and \\(w\\) $$v$$ $5"), ("a    words   and     $5", ["x", "y", "z", "w", "v"]))
for q, tex, there in (("x≠0", r"x\ne0", True), ("x≠0", "x=0", False), ("x!=0", r"x\neq0", True), ("ℝ^d", r"\mathbb{R}^{d}", True), ("ℕ", r"x\ne0", False), ("x∉A", r"x\notin A", True), ("x∈A", r"x\notin A", False)):
    check(f"find {q} in {tex}", find(words(q), "", searchable([{"type": "math", "latex": tex}])) is not None, there)
check("find signs in text", [find(words(q), "", searchable([{"type": "text", "text": "where x ≠ 0 in ℝ^d"}])) is not None for q in ("!=", "RR^d", "≠")], [True] * 3)
check("find eta, not in theta", find(words("eta"), "", searchable(more[2:])), None)
for x in ("{" * 50000, "\\frac{1}{2}" * 10000, "\\frac" * 50000, "$" * 50001, "\\(" * 20000, "\\bar{" * 20000, "a$" * 50001, "a" + "\u0315\u0300" * 50000):
    typed(x), searchable([{"type": "text", "text": x}])
check("long and broken input is no problem", time.time() - t < 5, True)
print(f"{bad} FAILED" if bad else "ALL PASS")
sys.exit(bool(bad))
