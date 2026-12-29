"""Local web server: serves the page, evaluates sheets, and saves them. Listens on this computer only."""
import hashlib
import json
import os
import re
import secrets
import select
import subprocess
import sys
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from .codegen import compile_sheet
from .notebook import from_notebook, readable, to_notebook

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "static"
SHEETS = Path(os.environ.get("SYCAMORE_DIR", ROOT / "sheets"))
PORT = int(os.environ.get("SYCAMORE_PORT", "7431"))
LIMIT = float(os.environ.get("SYCAMORE_SECONDS", "20"))
MEMORY_KB = 2_000_000
TOKEN = secrets.token_urlsafe(24)
VERSION = hashlib.sha256(b"".join((STATIC / f).read_bytes() for f in ("app.js", "typing.js", "index.html", "style.css"))).hexdigest()[:12]
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript", ".mjs": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml", ".png": "image/png", ".woff2": "font/woff2"}
CSP = "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; font-src 'self' data:; img-src 'self' data:; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"


class Worker:
    """One SymPy process. Results are kept by content, so unchanged lines are not run again."""
    def __init__(self):
        self.proc, self.lock, self.seen, self.jobs, self.wanted = None, threading.Lock(), {}, {}, {}

    def start(self):
        self.proc = subprocess.Popen([sys.executable, "-m", "sycamore.worker"], cwd=ROOT, stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, bufsize=1)

    def stop(self):
        if self.proc:
            self.proc.kill()
            self.proc.wait()
            self.proc = None

    def ask(self, job):
        if self.proc is None or self.proc.poll() is not None:
            self.start()
        try:
            self.proc.stdin.write(json.dumps(job) + "\n")
            self.proc.stdin.flush()
        except OSError:
            self.stop()
            return {"error": "The SymPy process stopped. Evaluate again."}
        end, looked = time.time() + LIMIT, time.time()
        while True:
            if select.select([self.proc.stdout], [], [], 0.25)[0]:
                line = self.proc.stdout.readline()
                if line:
                    return json.loads(line)
                self.stop()
                return {"error": "The SymPy process stopped while working on this line."}
            now = time.time()
            if now > end:
                self.stop()
                return {"error": f"Stopped after {LIMIT:g} seconds.", "retry": True}
            if now - looked > 1:
                looked = now
                rss = subprocess.run(["ps", "-o", "rss=", "-p", str(self.proc.pid)], capture_output=True, text=True).stdout.strip()
                if rss.isdigit() and int(rss) > MEMORY_KB:
                    self.stop()
                    return {"error": "Stopped because this line used more than 2 GB of memory.", "retry": True}

    def run(self, key, job):
        if key in self.seen and key in self.jobs:
            return self.seen[key]
        self.jobs[key] = job
        res = self.ask(job)
        if "missing" in res:                       # the process was restarted, so run what this line needs again
            for k in res["missing"]:
                self.seen.pop(k, None)
                if k not in self.jobs or not self.run(k, self.jobs[k]).get("ok"):
                    return {"error": "A line this one depends on has no result."}
            res = self.ask(job)
        if not res.get("retry"):
            self.seen[key] = res
        return res


WORKER = Worker()


def evaluate(cells, emit, tab="", turn=0):
    """Run a sheet from top to bottom and emit one record per math cell. The page numbers its requests (turn), since they can arrive out of order."""
    math = [c for c in cells if c["type"] == "math"]
    keys, failed = {}, set()
    turn = turn or WORKER.wanted.get(tab, 0) + 1
    WORKER.wanted[tab] = max(turn, WORKER.wanted.get(tab, 0))
    sheet = compile_sheet(math, lambda i: "eq_" + re.sub(r"\W", "_", i))
    pretty = readable(math)
    for cell in sheet:
        out = {"id": cell["id"], "num": cell.get("num"), "parts": []}
        for r in cell["parts"]:
            res = {k: r.get(k) for k in ("reading", "kind", "ty", "name", "rhs", "error", "choices") if r.get(k) is not None}
            notes = list(r.get("notes", []))
            res["code"] = pretty.get(r["id"], "")
            if "error" not in r and r["code"]:
                if any(c in failed for c in r["deps"].values()):
                    res["error"] = "This depends on a line above that has no result yet."
                else:
                    deps = {n: keys[c] for n, c in r["deps"].items()}
                    key = keys[r["id"]] = hashlib.sha256(json.dumps([r["code"], sorted(deps.items())]).encode()).hexdigest()
                    show = r["defines"][-1] if r["kind"] == "value" else None
                    with WORKER.lock:
                        if turn != WORKER.wanted[tab]:
                            return                 # this tab has sent a newer version of its sheet
                        got = dict(WORKER.run(key, dict(key=key, code=r["code"], deps=deps, defines=r["defines"], show=show)))
                    notes.append(got.pop("says", ""))
                    res.update({k: v for k, v in got.items() if k != "ok" and v is not None})
            res["note"] = " ".join(filter(None, shared(notes)))
            if "error" in res:
                failed.add(r["id"])
            out["parts"].append(res)
        emit(out)


def sheet_path(name):
    if not re.fullmatch(r"[\w][\w .,()'-]{0,120}", name or ""):
        raise ValueError("a name can have letters, numbers, spaces, and . , ( ) ' - only.")
    return SHEETS / f"{name}.ipynb"


def stamp(p):
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else ""


def shared(notes):
    """One sentence for all names that are whole numbers from here on."""
    out, seen = [], {}
    for s in notes:
        m = re.fullmatch(r"From here on, (\$[^$]+\$) is a whole number, (\d) or more\.", s or "")
        if not m:
            out.append(s)
            continue
        if m[2] not in seen:
            seen[m[2]] = (len(out), [])
            out.append("")
        seen[m[2]][1].append(m[1])
    for low, (i, xs) in seen.items():
        out[i] = f"From here on, {xs[0]} is a whole number, {low} or more." if len(xs) == 1 else f"From here on, {', '.join(xs[:-1])} and {xs[-1]} are whole numbers, {low} or more."
    return out


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 128                        # a page load opens many connections at once


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"

    def log_message(self, *a):
        pass

    def head(self, status, ctype):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("X-Version", VERSION)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-store" if "font" not in ctype else "max-age=86400")
        self.end_headers()

    def send(self, obj, status=200):
        self.head(status, "application/json")
        self.wfile.write(json.dumps(obj).encode())

    def allowed(self, api):
        if self.headers.get("Host") not in (f"127.0.0.1:{PORT}", f"localhost:{PORT}"):
            return False
        return not api or secrets.compare_digest(self.headers.get("X-Token", ""), TOKEN)

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n > 20_000_000:
            raise ValueError("That sheet is too large.")
        return json.loads(self.rfile.read(n) or b"{}")

    def do_GET(self):
        path = self.path.split("?")[0]
        if not self.allowed(path.startswith("/api/")):
            return self.send({"error": "Not allowed. Reload the page."}, 403)
        if path == "/":
            self.head(200, TYPES[".html"])
            return self.wfile.write((STATIC / "index.html").read_text().replace("%TOKEN%", TOKEN).replace("%VERSION%", VERSION).encode())
        if path == "/api/sheets":
            SHEETS.mkdir(exist_ok=True, parents=True)
            def age(p):
                try:
                    return -p.stat().st_mtime
                except OSError:                     # renamed or deleted a moment ago
                    return 1
            fs = [p for a, p in sorted((age(p), p) for p in SHEETS.glob("*.ipynb")) if a != 1]
            return self.send({"sheets": [f.stem for f in fs], "folder": str(SHEETS)})
        f = (STATIC / path.lstrip("/")).resolve()
        if STATIC in f.parents and f.is_file() and f.suffix in TYPES:
            self.head(200, TYPES[f.suffix])
            return self.wfile.write(f.read_bytes())
        self.send({"error": "Not found"}, 404)

    def do_POST(self):
        if not self.allowed(True):
            return self.send({"error": "Not allowed. Reload the page."}, 403)
        begun = []
        try:
            b = self.body()
            if self.path == "/api/open":
                p = sheet_path(b["name"])
                nb = json.loads(p.read_text())
                return self.send({"cells": from_notebook(nb), "meta": nb.get("metadata", {}), "stamp": stamp(p)})
            if self.path == "/api/rename":
                p, q = sheet_path(b["name"]), sheet_path(b["to"])
                if q.exists() and not (p.exists() and p.samefile(q)):
                    raise ValueError(f"There is already a sheet called {b['to']}.")
                if p.exists():
                    os.rename(p, q)
                return self.send({"ok": True})
            if self.path == "/api/save":
                p = sheet_path(b["name"])
                now = stamp(p)
                if now != b.get("stamp", ""):
                    return self.send({"conflict": True}, 409)
                SHEETS.mkdir(exist_ok=True, parents=True)
                tmp = p.with_suffix(".tmp")
                tmp.write_text(json.dumps(to_notebook(b["cells"], b.get("results", {}), b.get("meta")), indent=1, ensure_ascii=False))
                os.replace(tmp, p)
                return self.send({"stamp": stamp(p)})
            if self.path == "/api/eval":
                def emit(*rs):
                    if not begun:                   # not before the sheet has been read, so that an error can still be reported
                        self.head(200, "application/x-ndjson")
                        begun.append(True)
                    self.wfile.write(b"".join(json.dumps(r).encode() + b"\n" for r in rs))
                    self.wfile.flush()
                evaluate(b["cells"], emit, str(b.get("tab", "")), int(b.get("turn", 0)))
                return begun or emit()
            self.send({"error": "Not found"}, 404)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except (ValueError, KeyError, OSError) as e:
            self.send({"error": str(e)}, 400)
        except Exception as e:
            traceback.print_exc()
            if not begun:
                self.send({"error": f"There is a mistake in Sycamore ({type(e).__name__}). Your work is still on this page."}, 500)


def main():
    try:
        srv = Server(("127.0.0.1", PORT), Handler)
    except OSError:
        sys.exit(f"Port {PORT} is in use. Sycamore may already be running at http://127.0.0.1:{PORT}/")
    print(f"Sycamore: http://127.0.0.1:{PORT}/   (Ctrl+C to stop)\nsheets:   {SHEETS}", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        WORKER.stop()


if __name__ == "__main__":
    main()
