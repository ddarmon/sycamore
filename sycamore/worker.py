"""Runs generated SymPy code in its own process, so a stuck calculation can be stopped."""
import json
import sys
import sympy as sp
from . import runtime as ws
from .substitution import fill


def main():
    store, out = {}, sys.stdout
    sys.stdout = sys.stderr
    out.write("ready\n")
    out.flush()
    for line in sys.stdin:
        job = json.loads(line)
        ns = {"sp": sp, "ws": ws}
        ws.NOTES.clear()
        try:
            missing = [k for k in job["deps"].values() if k not in store]
            if missing:
                res = {"missing": missing}
            else:
                for name, key in job["deps"].items():
                    ns[name] = store[key][name]
                exec(compile(job["code"], "cell", "exec"), ns)
                store[job["key"]] = {n: ns[n] for n in job["defines"] if n in ns}
                res = {"ok": True}
                if job.get("template"):
                    res["numbers"] = fill(job["template"], job["names"], job["written"], ns["values_"], ws.tex)
                if job["show"]:
                    res.update(ws.show(ns[job["show"]]))
                res["says"] = " ".join([*ws.NOTES, *filter(None, [res.get("says")])])
        except ws.MathError as e:
            res = {"error": str(e), **({"finding": True} if isinstance(e, ws.Finding) else {})}
        except Exception as e:
            res = {"error": "This divides by zero." if "'nan' is not comparable" in str(e) else "Something in this maximum or minimum has no real value here." if "is not comparable" in str(e) else f"SymPy could not do this ({type(e).__name__}: {str(e)[:200].replace('$', '')})"}
        out.write(json.dumps(ws.texts(res)) + "\n")
        out.flush()


main()
