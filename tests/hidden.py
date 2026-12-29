"""A semicolon hides the result of what stands before it, as in MATLAB: on the page, in the file, and in Jupyter. Errors, verdicts, and plots are never hidden."""
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sycamore.codegen import compile_sheet
from sycamore.notebook import from_notebook, to_notebook
from quick import run

# a line, which of its statements are hidden (1), and whether the last line of its code shows a result in Jupyter
LINES = [
    (r"a:=1", "0", True), (r"a:=2;", "1", False), (r"a+1;", "1", False), (r"a+1\;", "0", True), (r"a+1;\;", "1", False), (r"a+1;;", "1", False),
    (r"b:=3,c:=4;", "11", False), (r"b:=3;c:=4", "10", True), (r"b:=3;c:=4;", "11", False), (r"b:=3;c:=4,d:=5", "100", True), (r"b,c:=3,4;", "11", False), (r"b:=c:=0;", "11", False),
    (r"\mathbf{u},\mathbf{v}\in\mathbb{R}^3;", "0", False), (r"\mathbf{s}:=\mathbf{u}+\mathbf{v},\mathbf{d}:=\mathbf{u}-\mathbf{v};", "11", False), (r"f(x):=x^2;", "1", False), (r"\operatorname{solve}(z^2=4,z);", "1", False),
    (r"(x+y)^2=x^2+y^2;", "0", True), (r"x^2\geq0;", "0", True), (r"\operatorname{plot}(x^2,x\in[-1,1]);", "0", True), (r"1/0;", "-", False), (r";", "", False), (r"[1;2];", "-", False),
]
bad = 0


def ok(name, got, want):
    global bad
    bad += got != want
    print("ok  " if got == want else "FAIL", name, "" if got == want else f"got {got!r} want {want!r}")


cells = [dict(id=f"c{i}", type="math", latex=l) for i, (l, _, _) in enumerate(LINES)]
code = {c["id"]: c["source"].splitlines()[-1] for c in to_notebook(cells, {})["cells"][1:]}
for cell, (line, want, shown) in zip(compile_sheet(cells, lambda i: "eq_" + i.replace(".", "_")), LINES):
    ok(line, "".join("-" if "error" in p else str(int(p["quiet"])) for p in cell["parts"]), want)
    last = code[cell["id"]]
    ok(f"{line} in Jupyter", last == "value" or last[:2] == "eq" and last[2:].isdigit(), shown)
ok("the values are the same with and without", run([l + ";" for l in ("a:=2", "a^2", "a^2=5")]), run(["a:=2", "a^2", "a^2=5"]))
ok("a hidden result can be used below", run([r"a:=2,b:=a+1;", "b", "b+1;", "=4"])[1:], ["3", "4", "true"])
# which claims have the same thing on both sides, as they are read
G = r"\nabla_{\mathbf{x}}(\mathbf{x}^T\mathbf{A}\mathbf{x})"
CLAIMS = [(r"\mathbf{x}\in\mathbb{R}^d", None), (r"\mathbf{A}\in\mathbb{R}^{d\times d}", None), (G + "=" + G, [True]), (G + ";", None), ("=" + G, [True]), (r"=(\mathbf{A}+\mathbf{A}^T)\mathbf{x}", [False]), (r"=(\mathbf{A}+\mathbf{A}^T)\mathbf{x}", [True]),
          (r"=\mathbf{A}\mathbf{x}+\mathbf{A}^T\mathbf{x}", [False]), ("J:=1+2", None), ("=1+2", [True]), ("=3", [False]), ("1=1=2-1", [True, False]), ("1<1", [False])]
got = compile_sheet([dict(id=f"s{i}", latex=l) for i, (l, _) in enumerate(CLAIMS)], lambda i: "eq_" + i)
for cell, (line, want) in zip(got, CLAIMS):
    ok(f"the same on both sides: {line}", cell["parts"][0].get("same"), want)
ok("practice is kept with the sheet", [to_notebook([], {}, m)["metadata"]["sycamore"].get("practice") for m in ({"sycamore": {"practice": True}}, {"sycamore": {"practice": False}}, {"sycamore": 3}, {}, None)], [True, None, None, None, None])
nb = to_notebook(cells, {})
ok("the lines come back from the file", [c["latex"] for c in from_notebook(json.loads(json.dumps(nb)))], [l for l, _, _ in LINES])
print(f"{bad} FAILED" if bad else "ALL PASS")
sys.exit(bool(bad))
