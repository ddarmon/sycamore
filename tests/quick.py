"""Compile and run lines without a browser, both ways: one namespace per line (as the app does) and as one program (as Jupyter does)."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import sympy as sp
from sycamore import runtime as ws
from sycamore.codegen import compile_sheet


def plain(res):
    if res.get("checks"):
        return ";".join(c["status"] for c in res["checks"])
    return res["tex"] if "tex" in res else "plot"


def run(lines, verbose=False):
    """One result per line: LaTeX, a verdict (true, false, open), a kind (decl, rule), or "REFUSED: ..." / "ERROR: ...". Several statements are joined with |."""
    cells = [{"id": f"c{i}", "latex": l} for i, l in enumerate(lines)]
    lab = lambda i: "eq_" + i.replace(".", "_")
    out, store, jup = [], {}, {"sp": sp, "ws": ws}
    ws.TYPED.clear()
    ws.SLOPES.clear()
    for c, cell in zip(cells, compile_sheet(cells, lab)):
        got = []
        for r in cell["parts"]:
            if "error" in r:
                res = "REFUSED: " + r["error"] + "".join(f" [{x['label']}]" for x in r["choices"])
            else:
                names, note, d = {"sp": sp, "ws": ws}, "", {}
                ws.NOTES.clear()
                try:
                    for n, k in r["deps"].items():
                        names[n] = store[k][n]
                    for n, k in r.get("maybe", {}).items():
                        if n in store.get(k, {}):
                            names[n] = store[k][n]
                    exec(r["code"], names)
                    store[r["id"]] = {n: names[n] for n in r["defines"]}
                    d = ws.texts(ws.show(names[lab(r["id"])])) if r["kind"] == "value" else {}
                    res = plain(d) if d else r["kind"]
                    note = " ".join([*r["notes"], *ws.NOTES, d.get("says", "")]).strip()
                except ws.MathError as e:
                    res = f"ERROR: {e}"
                except KeyError as e:
                    res = f"NO VALUE: {e}"
                except Exception as e:
                    res = "ERROR: This divides by zero." if "'nan' is not comparable" in str(e) else "ERROR: Something in this maximum or minimum has no real value here." if "is not comparable" in str(e) else f"CRASH: {type(e).__name__}: {e}"
                try:
                    exec(r["short"], jup)
                    again = plain(ws.texts(ws.show(jup[lab(r["id"])]))) if r["kind"] == "value" else r["kind"]
                    if r["kind"] == "value" and hasattr(jup[lab(r["id"])], "_repr_latex_") and any(m in (jup[lab(r["id"])]._repr_latex_() or "") + str(jup[lab(r["id"])]) for m in (ws.OPEN, ws.BOUND)):
                        again = "PLACEHOLDER"
                except ws.MathError as e:
                    again = f"ERROR: {e}"
                except Exception as e:
                    again = "ERROR: This divides by zero." if "'nan' is not comparable" in str(e) else "ERROR: Something in this maximum or minimum has no real value here." if "is not comparable" in str(e) else f"CRASH: {type(e).__name__}: {e}"
                if again != res:
                    res += f"   <<< JUPYTER GIVES {again}"
            got.append(res)
            if verbose:
                print(c["latex"], "\n     read:", r.get("reading"), "\n     code:", (r.get("code") or "").replace("\n", " ; "), "\n     =>", res, "\n     says:", "; ".join(" ".join(filter(None, (c["status"], c.get("tex"), c.get("note")))) for c in d.get("checks") or []) if "error" not in r else "", "\n     note:", "" if "error" in r else note)
        out.append(" | ".join(got))
    return out


if __name__ == "__main__":
    run(sys.argv[1:], True)
