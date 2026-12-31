"""Local web server: serves the page, evaluates sheets, and saves them. Listens on this computer only."""
import contextlib
import hashlib
import json
import os
import re
import secrets
import select
import signal
import subprocess
import sys
import threading
import time
import traceback
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from .codegen import compile_sheet
from .find import find, searchable, words as wanted
from .notebook import from_notebook, readable, to_notebook
from .substitution import substituted

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "static"
SHEETS = Path(os.environ.get("SYCAMORE_DIR", ROOT / "sheets"))
PORT = int(os.environ.get("SYCAMORE_PORT", "7431"))
HOST = os.environ.get("SYCAMORE_HOST", "").strip().lower()      # the name under which a proxy on this computer passes the page on, such as tailscale serve
LIMIT = float(os.environ.get("SYCAMORE_SECONDS", "20"))
START = 120                                         # seconds for SymPy to start, on a slow or busy computer
MEMORY_KB = 2_000_000
END = ".sycamore"                                   # a Jupyter notebook with an ending of its own, so that a double-click opens it in Sycamore
TOKEN = secrets.token_urlsafe(24)
VERSION = hashlib.sha256(b"".join((STATIC / f).read_bytes() for f in ("app.js", "typing.js", "keypad.js", "index.html", "style.css"))).hexdigest()[:12]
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
            got = self.line(START, "SymPy did not start in time. Evaluate again.")      # it says that it is ready. That is not part of the time for a line
            if isinstance(got, dict):
                return {**got, "retry": True}
        try:
            self.proc.stdin.write(json.dumps(job) + "\n")
            self.proc.stdin.flush()
        except OSError:
            self.stop()
            return {"error": "The SymPy process stopped. Evaluate again.", "retry": True}
        got = self.line(LIMIT, f"Stopped after {LIMIT:g} seconds.")
        return got if isinstance(got, dict) else json.loads(got)

    def line(self, seconds, late):
        """The next line that the process writes, or a dictionary that says why there is none. Then the process is stopped."""
        end, looked = time.time() + seconds, time.time()
        while True:
            if select.select([self.proc.stdout], [], [], 0.25)[0]:
                if got := self.proc.stdout.readline():
                    return got
                self.stop()
                return {"error": "The SymPy process stopped while working on this line."}
            now = time.time()
            if now > end:
                self.stop()
                return {"error": late, "retry": True}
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


def evaluate(cells, emit, tab="", turn=0, numbers=False):
    """Run a sheet from top to bottom and emit one record per math cell. The page numbers its requests (turn), since they can arrive out of order.
    With numbers, a line also gets its formula with the numbers put in."""
    math = [c for c in cells if c["type"] == "math"]
    keys, failed = {}, set()
    turn = turn or WORKER.wanted.get(tab, 0) + 1
    WORKER.wanted[tab] = max(turn, WORKER.wanted.get(tab, 0))
    sheet = compile_sheet(math, lambda i: "eq_" + re.sub(r"\W", "_", i), substituted if numbers else None)
    pretty = readable(math)
    for cell in sheet:
        out = {"id": cell["id"], "num": cell.get("num"), "top": cell.get("top"), "parts": []}
        for r in cell["parts"]:
            res = {k: r.get(k) for k in ("reading", "kind", "ty", "name", "rhs", "error", "choices", "quiet", "same") if r.get(k) is not None}
            notes = list(r.get("notes", []))
            res["code"] = pretty.get(r["id"], "")
            if "error" not in r and r["code"]:
                if any(c in failed for c in r["deps"].values()):
                    res["error"] = "This depends on a line above that has no result yet."
                else:
                    deps = {n: keys[c] for n, c in [*r["deps"].items(), *((n, c) for n, c in r.get("maybe", {}).items() if c in keys and c not in failed)]}
                    key = keys[r["id"]] = hashlib.sha256(json.dumps([r["code"], sorted(deps.items())]).encode()).hexdigest()
                    show = r["defines"][-1] if r["kind"] == "value" else None
                    with WORKER.lock:
                        if turn != WORKER.wanted[tab]:
                            return                 # this tab has sent a newer version of its sheet
                        got = dict(WORKER.run(key, dict(key=key, code=r["code"], deps=deps, defines=r["defines"], show=show)))
                    notes.append(got.pop("says", ""))
                    res.update({k: v for k, v in got.items() if k != "ok" and v is not None})
                    if (more := r.get("extra")) and "error" not in got and all(c in keys and c not in failed for c in more["deps"].values()):
                        deps = {n: keys[c] for n, c in more["deps"].items()}
                        job = {**more, "deps": deps}
                        key = hashlib.sha256(json.dumps(job, sort_keys=True).encode()).hexdigest()
                        with WORKER.lock:
                            if turn != WORKER.wanted[tab]:
                                return
                            res["numbers"] = WORKER.run(key, dict(job, key=key, defines=[], show=None)).get("numbers")
            res["note"] = " ".join(filter(None, shared(notes)))
            if "error" in res:
                failed.add(r["id"])
            out["parts"].append(res)
        emit(out)


def ready():
    """The folder for sheets can be a link, as to Dropbox. When that leads nowhere, a new folder would hide that the sheets are gone."""
    if SHEETS.is_symlink() and not SHEETS.exists():
        raise ValueError(f"The folder with your sheets is not there: {os.readlink(SHEETS)}")
    SHEETS.mkdir(exist_ok=True, parents=True)


def sheet_path(name, new=False):
    """name is that of a sheet in the folder or, for one that was opened from somewhere else, its path without the ending.
    A file that is there already can have a name that Sycamore would not give it."""
    folder, _, base = name.rpartition("/") if (name := name or "").startswith("/") else (SHEETS, "", name)
    p = Path(folder or "/") / f"{base}{END}"
    if not re.fullmatch(r"""[^\s./\\:*?"<>|\x00-\x1f\x7f-\x9f][^/\\:*?"<>|\x00-\x1f\x7f-\x9f]{0,120}""", base) and (new or not base or base[0] == "." or "/" in base or "\0" in base or not p.exists()):
        raise ValueError("A name cannot start with a period or contain / \\ : * ? \" < > |")
    return p


def name_of(p):
    """What sheet_path reads. A sheet in the folder goes by its name, also when it was opened by its path."""
    p = p.resolve(strict=True)
    if p.suffix.lower() != END:
        raise ValueError(f"{p.name} is not a Sycamore sheet.")
    if p.parent.samefile(SHEETS):
        return next((q.stem for q in SHEETS.glob("*" + END) if q.samefile(p)), p.stem)
    return str(p)[:-len(END)]


def place(p):
    """Where a sheet is, when that is not the folder for sheets."""
    if p.parent == SHEETS:
        return ""
    d, home = str(p.parent), str(Path.home())
    return "~" + d[len(home):] if (d + "/").startswith(home + "/") else d


class Library:
    """What the page with all sheets shows. A save replaces the file, so the file system does not know when a sheet was
    created: that is written into the sheet. When each one was last opened is in .sycamore.json next to them."""
    def __init__(self):
        self.lock, self.known = threading.Lock(), {}

    def about(self, p):
        """(when it was created, its first words, its first formulas, what can be found in it)"""
        st = p.stat()
        if (hit := self.known.get(p)) and hit[0] == (st.st_mtime_ns, st.st_size):
            return hit[1]
        created, words, tex, parts = min(st.st_mtime, getattr(st, "st_birthtime", st.st_mtime)), "", [], []
        try:
            nb = json.loads(p.read_text())
            cells = from_notebook(nb)
            parts = searchable(cells)
            prose = [c["text"] for c in cells if c["type"] == "text"]
            blocks = [b.strip() for t in prose for b in re.split(r"\n\s*\n", re.sub(r"(?m)^#+ .*$", "\n", t)) if b.strip()]
            words = (blocks or [re.sub(r"^#+ ", "", t.strip()) for t in prose] or [""])[0][:400]
            tex = [c["latex"] for c in cells if c["type"] == "math" and c["latex"].strip()][:3]
            created = datetime.fromisoformat(nb["metadata"]["sycamore"]["created"]).timestamp()
        except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
            pass                                    # made elsewhere, or before December 29, 2026
        self.known[p] = (st.st_mtime_ns, st.st_size), (created, words, tex, parts)
        return created, words, tex, parts

    def opened(self):
        try:
            got = json.loads((SHEETS / ".sycamore.json").read_text())["opened"]
            return {k: float(v) for k, v in got.items()}
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return {}

    def touch(self, name, was=None, when=None):
        """name is open now or was opened then, or it is the new name of was."""
        try:
            with self.lock:
                got = self.opened()
                got[name] = when or (got.pop(was, None) if was else None) or time.time()
                tmp = SHEETS / ".sycamore.tmp"
                tmp.write_text(json.dumps({"opened": {k: v for k, v in got.items() if (SHEETS / f"{k}{END}").exists()}}, indent=1, ensure_ascii=False))
                os.replace(tmp, SHEETS / ".sycamore.json")
        except OSError:                             # no reason to refuse the sheet
            pass

    def forget(self, name):
        try:
            with self.lock:
                got = self.opened()
                if got.pop(name, None) is not None:
                    tmp = SHEETS / ".sycamore.tmp"
                    tmp.write_text(json.dumps({"opened": got}, indent=1, ensure_ascii=False))
                    os.replace(tmp, SHEETS / ".sycamore.json")
        except OSError:                             # the sheet has been moved all the same
            pass

    def paths(self, opened):
        here = {p.stem: p for p in SHEETS.glob("*" + END) if p.name[0] != "."}
        return {**here, **{k: Path(k + END) for k in opened if k[0] == "/"}}      # and those opened from elsewhere

    def find(self, q):
        """The sheets that have all these words in their names, text, or math, each with the first place that has them."""
        want, out = wanted(q), {}
        for name, p in self.paths(self.opened()).items():
            try:
                if (hit := find(want, name, self.about(p)[3])) is not None:
                    out[name] = hit
            except OSError:
                pass
        return out

    def items(self):
        ready()
        opened, out = self.opened(), []
        for name, p in self.paths(opened).items():
            try:
                created, words, tex, _ = self.about(p)
                out.append(dict(name=name, place=place(p), modified=p.stat().st_mtime, created=created, opened=opened.get(name), words=words, tex=tex))
            except OSError:                         # renamed or deleted a moment ago
                pass
        return sorted(out, key=lambda x: (-x["modified"], x["name"]))


LIBRARY = Library()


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


DELETED = SHEETS / "Deleted"                        # deleted sheets are only moved here, so that they can come back
SAVING = threading.Lock()                          # of two saves at once, the second must see what the first one wrote
SAVED = {}                                         # the last saves, by the id that the page gave them, with the stamp of what they wrote. None: the page has given that one up, and it must not be done if it still arrives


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
        host = (self.headers.get("Host") or "").lower()
        if not host or host not in (f"127.0.0.1:{PORT}", f"localhost:{PORT}", HOST):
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
            try:
                items = LIBRARY.items()
            except (ValueError, OSError) as e:
                return self.send({"error": str(e)}, 500)
            return self.send({"sheets": [x["name"] for x in items], "items": items, "folder": str(SHEETS)})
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
                name = b["name"]
                if name[:1] == "/":
                    name = name_of(sheet_path(name))
                p = sheet_path(name)
                nb = json.loads(p.read_text())
                LIBRARY.touch(name)
                return self.send({"name": name, "place": place(p), "cells": from_notebook(nb), "meta": nb.get("metadata", {}), "stamp": stamp(p)})
            if self.path == "/api/stamp":           # has the file changed since the page read it?
                return self.send({"stamp": stamp(sheet_path(b["name"]))})
            if self.path == "/api/rename":
                p, q = sheet_path(b["name"]), sheet_path(b["to"], new=True)
                if p.parent != q.parent:
                    raise ValueError("A new name cannot move a sheet to another folder.")
                with SAVING:
                    if q.exists() and not (p.exists() and p.samefile(q)):
                        raise ValueError(f"There is already a sheet called {q.stem}.")
                    if p.exists():
                        os.rename(p, q)
                        LIBRARY.touch(b["to"], b["name"])
                return self.send({"ok": True})
            if self.path == "/api/find":
                return self.send({"found": LIBRARY.find(str(b["q"])[:400])})
            if self.path == "/api/duplicate":
                name = b["name"]
                with SAVING:
                    p = sheet_path(name)
                    if not p.exists():
                        raise ValueError(f"There is no sheet called {name}.")
                    text = p.read_bytes()
                    try:                            # it is a sheet of its own, made now
                        nb = json.loads(text)
                        nb["metadata"]["sycamore"]["created"] = datetime.now().astimezone().isoformat(timespec="seconds")
                        text = json.dumps(nb, indent=1, ensure_ascii=False).encode()
                    except (ValueError, KeyError, TypeError, RecursionError):       # damaged: as it is
                        pass
                    folder, slash, base = name.rpartition("/")
                    to, k = f"{folder}{slash}{base[:110]} copy", 2
                    while os.path.lexists(q := p.with_name(to.rpartition("/")[2] + END)):
                        to, k = f"{folder}{slash}{base[:110]} copy {k}", k + 1
                    tmp = p.with_name(f".sycamore-{secrets.token_hex(4)}.tmp")
                    try:
                        tmp.write_bytes(text)
                        with contextlib.suppress(OSError):              # not every disk has permissions
                            tmp.chmod(p.stat().st_mode & 0o777)
                        os.replace(tmp, q)
                    finally:
                        tmp.unlink(missing_ok=True)
                    LIBRARY.touch(to)               # so that it is at the top of the list
                return self.send({"name": to})
            if self.path == "/api/delete":
                name, kept = b["name"], ""
                with SAVING:
                    p = sheet_path(name)
                    if name[0] != "/":              # otherwise its file is not in our folder, and only the list forgets it
                        if not p.exists():
                            raise ValueError(f"There is no sheet called {name}.")
                        DELETED.mkdir(exist_ok=True)
                        kept, k = name, 2
                        while (DELETED / f"{kept}{END}").exists():
                            kept, k = f"{name} {k}", k + 1
                        os.rename(p, DELETED / f"{kept}{END}")
                    LIBRARY.forget(name)
                return self.send({"kept": kept})
            if self.path == "/api/restore":
                name, kept = b["name"], b["kept"]
                with SAVING:
                    if name[:1] == "/":
                        p = sheet_path(name)
                    else:
                        if any(not n or n[0] == "." or "/" in n or "\0" in n for n in (name, kept)):
                            raise ValueError("That is not the name of a deleted sheet.")
                        p, q = SHEETS / f"{name}{END}", DELETED / f"{kept}{END}"
                        if p.exists():
                            raise ValueError(f"There is already a sheet called {name}.")
                        os.rename(q, p)
                    if (when := b.get("opened")) and isinstance(when, (int, float)) and 0 < when < 1e11:
                        LIBRARY.touch(name, when=when)
                return self.send({"ok": True})
            if self.path == "/api/save":
                p = sheet_path(b["name"])
                with SAVING:
                    # What is there can also be from a save of this page whose answer got lost
                    now, mine, after = stamp(p), str(b.get("id") or ""), [str(x) for x in b.get("after") or []]
                    conflict = mine in SAVED or now != b.get("stamp", "") and now not in [SAVED.get(x) for x in after]
                    for x in after:
                        SAVED.setdefault(x, None)
                    if mine in SAVED and now and SAVED[mine] == now:      # the same request again: it is done
                        conflict, reply = False, {"stamp": now}
                    elif conflict:
                        reply = {"conflict": True}
                    else:
                        ready()
                        tmp = p.with_name(f".sycamore-{secrets.token_hex(4)}.tmp")
                        if new := not p.exists():
                            sheet_path(b["name"], new=True)
                        created = datetime.fromtimestamp(time.time() if new else LIBRARY.about(p)[0]).astimezone().isoformat(timespec="seconds")
                        try:
                            tmp.write_text(json.dumps(to_notebook(b["cells"], b.get("results", {}), b.get("meta"), created), indent=1, ensure_ascii=False))
                            os.replace(tmp, p)
                        finally:
                            tmp.unlink(missing_ok=True)
                        if new:
                            LIBRARY.touch(b["name"])
                        reply = {"stamp": stamp(p)}
                        if mine:
                            SAVED[mine] = reply["stamp"]
                    while len(SAVED) > 1000:
                        del SAVED[next(iter(SAVED))]
                return self.send(reply, 409 if conflict else 200)
            if self.path == "/api/eval":
                def emit(*rs):
                    if not begun:                   # not before the sheet has been read, so that an error can still be reported
                        self.head(200, "application/x-ndjson")
                        begun.append(True)
                    self.wfile.write(b"".join(json.dumps(r).encode() + b"\n" for r in rs))
                    self.wfile.flush()
                evaluate(b["cells"], emit, str(b.get("tab", "")), int(b.get("turn", 0)), bool(b.get("numbers")))
                return begun or emit()
            self.send({"error": "Not found"}, 404)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except (ValueError, KeyError, OSError) as e:
            stopped = isinstance(e, PermissionError) and e.errno == 1
            self.send({"error": "macOS does not let Sycamore use this file or its folder. If the file is not locked, allow it in System Settings, under Privacy & Security, Files & Folders." if stopped else str(e)}, 400)
        except Exception as e:
            traceback.print_exc()
            if not begun:
                self.send({"error": f"There is a mistake in Sycamore ({type(e).__name__}). Your work is still on this page."}, 500)


def main():
    try:
        srv = Server(("127.0.0.1", PORT), Handler)
    except OSError:
        sys.exit(f"Port {PORT} is in use. Sycamore may already be running at http://127.0.0.1:{PORT}/")
    signal.signal(signal.SIGTERM, lambda *_: sys.exit())        # so that a calculation under way is stopped too
    if parent := int(os.environ.get("SYCAMORE_PARENT", "0")):   # started by Sycamore.app: do not outlive it, even if it crashes
        def watch():
            while os.getppid() == parent:
                time.sleep(1)
            os.kill(os.getpid(), signal.SIGTERM)
        threading.Thread(target=watch, daemon=True).start()
    print(f"Sycamore: http://127.0.0.1:{PORT}/   (Ctrl+C to stop)\nsheets:   {SHEETS}", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        WORKER.stop()


if __name__ == "__main__":
    main()
