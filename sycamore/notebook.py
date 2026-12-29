"""Sheets are stored as ordinary Jupyter notebooks."""
import hashlib
import re
from pathlib import Path
from .codegen import compile_sheet

RUNTIME = (Path(__file__).parent / "runtime.py").read_text()
HEADER = '''# Setup for a sheet written with Sycamore. Run this cell first.
import types
import sympy as sp
ws = types.ModuleType("ws")
exec(compile(%s, "sycamore_runtime.py", "exec"), ws.__dict__)
''' % ("r'''" + RUNTIME.replace("'''", '"""') + "'''")


def strip_refs(tex):
    return re.sub(r"\\htmlData\{ref=[\w-]+\}\{(\([\d?]+\))\}", r"\1", tex)


def compiled(math):
    """The sheet with its results named eq1, eq2, ... as they are numbered on the page."""
    nums = {c["id"]: f"eq{c['num']}" for c in compile_sheet(math, lambda i: "eq_x") if c.get("num")}
    return compile_sheet(math, lambda i: nums.get(i, "value"))


def readable(math):
    """The code for each statement."""
    return {r["id"]: r.get("short", "") for c in compiled(math) for r in c["parts"]}


def mark(src):
    return hashlib.sha256(src.encode()).hexdigest()[:16]


def one_line(s):
    return " ".join(str(s).split())


def to_notebook(cells, results, meta=None, created=None):
    math = [c for c in cells if c["type"] == "math"]
    try:
        sheet = {c["id"]: c for c in compiled(math)}
    except Exception as err:                        # what was typed is saved in any case
        sheet = {c["id"]: dict(id=c["id"], parts=[dict(error=f"a mistake in Sycamore ({type(err).__name__})")]) for c in math}
    out = [dict(cell_type="code", id="setup", metadata={"sycamore": {"setup": True}, "jupyter": {"source_hidden": True}},
                execution_count=None, outputs=[], source=HEADER)]
    for c in cells:
        if c["type"] == "raw":
            out.append(c["cell"])
        elif c["type"] == "text":
            old = c.get("cell") or {}
            out.append({**old, "cell_type": "markdown", "id": c["id"], "metadata": old.get("metadata", {}), "source": c["text"]})
        else:
            cell, src = sheet[c["id"]], ["# " + one_line(strip_refs(c["latex"]))]
            for r in cell["parts"]:
                src += [f"# Not run: {one_line(r['error']) or 'this line is not finished'}"] if "error" in r else [r["short"]] if r["short"] else []
            last = cell["parts"][-1] if cell["parts"] else {}
            if last.get("quiet"):                       # Jupyter shows what the last line gives
                pass
            elif cell.get("num"):
                src.append(f"eq{cell['num']}")
            elif len(cell["parts"]) > 1 and last.get("kind") == "value":
                src.append("value")
            src = "\n".join(src)
            shown = results.get(c["id"])
            outs = [dict(output_type="display_data", metadata={}, data={"image/svg+xml": t["svg"], "text/plain": "plot"} if isinstance(t, dict) else {"text/latex": f"$\\displaystyle {t}$", "text/plain": t})
                    for t in (shown if isinstance(shown, list) else [])]
            out.append(dict(cell_type="code", id=c["id"], metadata={"sycamore": {"latex": c["latex"], "made": mark(src), **({"joined": True} if c.get("joined") else {})}}, execution_count=None, outputs=outs, source=src))
    own = (meta or {}).get("sycamore")
    practice = isinstance(own, dict) and own.get("practice") is True      # results stay hidden on the page
    meta = {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"}, "language_info": {"name": "python"}, **{k: v for k, v in (meta or {}).items() if k != "mathsheet"}, "sycamore": {"version": 2, **({"created": created} if created else {}), **({"practice": True} if practice else {})}}
    return dict(cells=out, metadata=meta, nbformat=4, nbformat_minor=5)


def from_notebook(nb):
    cells, seen = [], set()
    for i, c in enumerate(nb.get("cells", [])):
        meta = c.get("metadata", {})
        meta = meta.get("sycamore", meta.get("mathsheet", {}))      # its name until December 29, 2026
        meta = meta if isinstance(meta, dict) else {}
        cid = re.sub(r"[^\w-]", "", str(c.get("id") or f"n{i}")) or f"n{i}"
        while cid in seen:
            cid += "x"
        seen.add(cid)
        src = c.get("source", "")
        src = src if isinstance(src, str) else "".join(src)
        if meta.get("setup"):
            continue
        if "latex" in meta and meta.get("made", mark(src)) == mark(src):
            cells.append(dict(id=cid, type="math", latex=str(meta["latex"]), **({"joined": True} if meta.get("joined") is True else {})))
        elif "latex" in meta:                       # the code was changed in Jupyter, so the formula no longer describes it
            cells.append(dict(id=cid, type="raw", cell=c, text=src, edited=True))
        elif c.get("cell_type") == "markdown":
            cells.append(dict(id=cid, type="text", text=src, cell={k: v for k, v in c.items() if k != "source"}))
        else:
            cells.append(dict(id=cid, type="raw", cell=c, text=src))
    return cells
