"""Which names the server answers to: this computer's own, and the one in SYCAMORE_HOST. Every other name is refused, so that a page elsewhere cannot reach it.
Also saves that come at once, late, or twice."""
import http.client
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

PORT, bad = 7468, 0
for extra in ("", "Mac.example.ts.net:8451"):
    with tempfile.TemporaryDirectory() as d:
        srv = subprocess.Popen([sys.executable, "-m", "sycamore"], env={**os.environ, "SYCAMORE_DIR": d, "SYCAMORE_PORT": str(PORT), "SYCAMORE_HOST": extra}, stdout=subprocess.DEVNULL)

        def post(host, path, body, whole=False):
            c = http.client.HTTPConnection("127.0.0.1", PORT, timeout=10)
            c.request("GET", "/", headers={"Host": f"localhost:{PORT}"})
            token = re.search(r'name="?token"? content="([^"]+)"', c.getresponse().read().decode())[1]
            c = http.client.HTTPConnection("127.0.0.1", PORT, timeout=10)
            c.request("POST", path, json.dumps(body), {"Host": host, "X-Token": token})
            r = c.getresponse()
            return r.status if not whole else (r.status, json.loads(r.read()))

        def ask(host, path="/", token=""):
            c = http.client.HTTPConnection("127.0.0.1", PORT, timeout=10)
            c.request("GET", path, headers={"Host": host, "X-Token": token})
            return c.getresponse().status
        try:
            for _ in range(100):
                try:
                    ask("localhost")
                    break
                except OSError:
                    time.sleep(0.2)
            for host, path, want in ((f"127.0.0.1:{PORT}", "/", 200), (f"localhost:{PORT}", "/", 200), ("mac.example.ts.net:8451", "/", 200 if extra else 403), ("mac.example.ts.net:8451", "/api/sheets", 403),
                                     ("mac.example.ts.net", "/", 403), ("evil.example:8451", "/", 403), ("", "/", 403)):
                got = ask(host, path)
                bad += got != want
                print("ok  " if got == want else "FAIL", repr(extra), repr(host), path, got)
            got, want = post("mac.example.ts.net:8451", "/api/stamp", {"name": "None"}), 200 if extra else 403
            bad += got != want
            print("ok  " if got == want else "FAIL", repr(extra), "with the token", got)
            with ThreadPoolExecutor(2) as two:      # two devices save the same new sheet at once: one of them must hear of the other
                for i in range(20):
                    got = sorted(two.map(lambda t: post(f"localhost:{PORT}", "/api/save", {"name": f"Both {i}", "stamp": "", "cells": [{"id": "a", "type": "text", "text": t}]}), "xy"))
                    if got != [200, 409]:
                        bad += 1
                        print("FAIL two saves at once", got)

            def save(name, text, **more):
                code, j = post(f"localhost:{PORT}", "/api/save", {"name": name, "cells": [{"id": "a", "type": "text", "text": text}], **more}, True)
                return code, j.get("stamp")

            def check(what, got, want):
                global bad
                bad += got != want
                print("ok  " if got == want else "FAIL", what, got)
            s0 = save("Late", "start", stamp="", id="i0")[1]
            s1 = save("Late", "one", stamp=s0, id="i1")[1]      # the page does not get this answer, gives up i2, and goes back to what i1 wrote
            code, s3 = save("Late", "one", stamp=s0, id="i3", after=["i1", "i2"])
            check("the save after a lost answer", (code, s3 == s1), (200, True))
            check("the same request a second time", save("Late", "one", stamp=s0, id="i3", after=["i1", "i2"]), (200, s3))
            check("one that the page gave up arrives late", save("Late", "two", stamp=s0, id="i2", after=["i1"])[0], 409)
            check("another device does not know those saves", save("Late", "other", stamp=s0, id="j1")[0], 409)
            save("Other", "by another device", stamp=save("Other", "start", stamp="", id="k0")[1], id="j2")
            check("a retry does not replace what another device wrote", save("Other", "mine", stamp="x", id="k2", after=["k0", "k1"])[0], 409)
            save("First", "early", stamp="", id="m1")
            save("First", "again", stamp="", id="m2", after=["m1"])
            post(f"localhost:{PORT}", "/api/rename", {"name": "First", "to": "Renamed"})
            check("a late first save does not bring back the old name", save("First", "early", stamp="", id="m1")[0], 409)
        finally:
            srv.terminate()
            srv.wait()
print(f"{bad} FAILED" if bad else "ALL PASS")
sys.exit(bool(bad))
