"""Which names the server answers to: this computer's own, and the one in SYCAMORE_HOST. Every other name is refused, so that a page elsewhere cannot reach it."""
import http.client
import os
import subprocess
import sys
import tempfile
import time

PORT, bad = 7468, 0
for extra in ("", "Mac.example.ts.net:8451"):
    with tempfile.TemporaryDirectory() as d:
        srv = subprocess.Popen([sys.executable, "-m", "sycamore"], env={**os.environ, "SYCAMORE_DIR": d, "SYCAMORE_PORT": str(PORT), "SYCAMORE_HOST": extra}, stdout=subprocess.DEVNULL)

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
        finally:
            srv.terminate()
            srv.wait()
print(f"{bad} FAILED" if bad else "ALL PASS")
sys.exit(bool(bad))
