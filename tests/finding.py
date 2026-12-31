"""What the field above the list of sheets finds. Usage: finding.py"""
import sys
import time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sycamore.find import find, searchable, typed, words      # noqa: E402

bad = 0


def check(what, got, want):
    global bad
    bad += got != want
    print("ok  " if got == want else "FAIL", what, "" if got == want else f"got {got!r} want {want!r}")


for tex, want in ((r"\frac{1}{x^{2}}", "1/x^2"), (r"\frac12", "1/2"), (r"\frac1{x}", "1/x"), (r"\sum_{i=1}^{n}x_{i}", "sum_i=1^nx_i"), (r"\frac{\frac{a}{b}}{c_{1}}", "a/b/c_1"), (r"e^{-\frac{x^{2}}{2}}", "e^-x^2/2"),
                  (r"\frac{\partial\ln p}{\partial\theta}", "partiallnp/partialtheta"), (r"\theta^{k+a-1}\left(1-\theta\right)^{n-k}", "theta^k+a-11-theta^n-k"), (r"\mathbf{w}^{\top}\mathbf{x}_{i}", "w^tx_i"),
                  (r"x\le\infty", "x<=inf"), (r"X\sim N\left(\mu,\sigma^{2}\right)", "x~nmu,sigma^2"), (r"\operatorname{Var}\left\lbrack X\right\rbrack", "var[x]"), ("}{\\", ""), (r"\frac", "")):
    check(tex, typed(tex), want)
cells = [{"type": "text", "text": "# Ridge\n\nThe Lagrangian is $\\frac{\\lambda}{2}$ here, isn't it?\n\nLast words"}, {"type": "math", "latex": r"\ell\left(\mathbf{w}\right):=\frac{1}{2n}\left\|\mathbf{X}\mathbf{w}\right\|^{2}"},
         {"type": "raw", "text": "print(77)"}, {"type": "math", "latex": ""}]
for q, want in (("lagrangian", "text"), ("LAGRANGIAN words", "text"), ("isn't", "text"), ("lambda/2", "text"), ("1/(2n)", "math"), ("\\ell", "math"), ("print(77)", "raw"), ("ridge ell", "text"), ("notes", None), ("notes 1/2n", "math"), ("nothing", 0), ("lagrangian nothing", 0), ("frac", 0)):
    hit = find(words(q), "My notes", searchable(cells))
    check(f"find {q}", 0 if hit is None else hit.get("type"), want)
t = time.time()
for x in ("{" * 50000, "\\frac{1}{2}" * 10000, "\\frac" * 50000, "$" * 50001, "\\(" * 20000):
    typed(x), searchable([{"type": "text", "text": x}])
check("long and broken input is no problem", time.time() - t < 5, True)
print(f"{bad} FAILED" if bad else "ALL PASS")
sys.exit(bool(bad))
