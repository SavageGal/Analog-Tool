"""Analog Design Tool: the app window.

Double-clicking the app runs this file. It starts a small web server that only
this computer can reach, shows ui.html in its own window, and runs the
simulations in amplifier.py, sizing.py, diffpair.py, opamp.py, filter.py, corners.py and
mismatch.py when the window asks.
It stops by itself when the window is closed.

For development:  python app.py --no-window   (prints the address to open)
"""

import json
import math
import os
import secrets
import shutil
import subprocess
import sys
import threading
import time
import traceback
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import amplifier
import corners
import diffpair
import filter as lowpass
import mismatch
import noise
import opamp
import sizing

HERE = Path(__file__).resolve().parent
TOKEN = secrets.token_urlsafe(16)       # keeps other web pages out of our server
one_at_a_time = threading.Lock()        # simulations share the output folder
one_sweep = threading.Lock()            # and so do the ones in corners.py and
                                        # mismatch.py
latest = {}                             # the last design of each tool, for further checks


class Windows:
    """Counts open app windows so we know when to stop."""
    lock = threading.Lock()
    open = 0
    last_change = time.monotonic()

    @classmethod
    def change(cls, by):
        with cls.lock:
            cls.open += by
            cls.last_change = time.monotonic()


def clean(value):
    """JSON has no NaN, so send null instead."""
    if isinstance(value, dict):
        return {k: clean(v) for k, v in value.items()}
    if isinstance(value, list):
        return [clean(v) for v in value]
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):       # there is no console to log to
        pass

    def send(self, status, body, kind="application/json"):
        self.send_response(status)
        self.send_header("Content-Type", f"{kind}; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == f"/{TOKEN}/":
            self.send(200, (HERE / "ui.html").read_bytes(), "text/html")
        elif self.path == f"/{TOKEN}/alive":
            self.stay_alive()
        else:
            self.send(404, b"{}")

    def stay_alive(self):
        """The window holds this open. When it closes, the write below fails."""
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        Windows.change(+1)
        try:
            while True:
                self.wfile.write(b": still here\n\n")
                self.wfile.flush()
                time.sleep(1)
        except OSError:
            pass
        finally:
            Windows.change(-1)

    def check(self, run):
        """Check the design that this page showed last in more ways."""
        try:
            size = min(int(self.headers.get("Content-Length", 0)), 10_000)
            asked = json.loads(self.rfile.read(size))
            number, design, load, rest = latest[asked["tool"]]
            if number != asked["number"]:
                raise KeyError
        except (ValueError, KeyError, TypeError):
            return self.reply({"error": "That design has been replaced."})
        try:
            with one_sweep:
                self.reply(run(asked["tool"], design, load, rest))
        except Exception:
            self.reply({"error": "The simulator could not check this design.",
                        "details": traceback.format_exc()})

    def do_POST(self):
        if self.path == f"/{TOKEN}/everywhere":
            return self.check(lambda tool, design, load, rest:
                              {"rows": corners.sweep(tool, design, load)})
        if self.path == f"/{TOKEN}/mismatch":
            return self.check(lambda tool, design, load, rest:
                              mismatch.check(tool, design, rest))
        if self.path == f"/{TOKEN}/noise":
            return self.check(lambda tool, design, load, rest:
                              noise.check(tool, design, load))
        jobs = {f"/{TOKEN}/design": (("current", "width", "length", "load"),
                                     amplifier.check_limits, amplifier.run_design),
                f"/{TOKEN}/size": (("gain", "bandwidth", "load"),
                                   sizing.check_targets, sizing.run_sizing),
                f"/{TOKEN}/pair": (("gain", "speed", "load", "gmid"),
                                   diffpair.check_targets, diffpair.run_pair),
                f"/{TOKEN}/opamp": (("gain", "speed", "load", "margin", "gmid"),
                                    opamp.check_targets, opamp.run_opamp),
                f"/{TOKEN}/filter": (("cutoff", "q", "cap", "load", "within"),
                                     lowpass.check_targets, lowpass.run_filter)}
        if self.path not in jobs:
            return self.send(404, b"{}")
        names, check, run = jobs[self.path]
        try:
            size = min(int(self.headers.get("Content-Length", 0)), 10_000)
            asked = json.loads(self.rfile.read(size))
            values = [float(asked[name]) for name in names]
            # The sizing pages can also ask for one particular length
            extra = ({"length": float(asked["length"])}
                     if "length" in asked and run in (
                         sizing.run_sizing, diffpair.run_pair, opamp.run_opamp) else {})
            if "offset" in asked and run in (diffpair.run_pair, opamp.run_opamp):
                extra["offset"] = float(asked["offset"])
                if not 0 < extra["offset"] < math.inf:
                    raise ValueError
        except (ValueError, KeyError, TypeError):
            return self.reply({"error": "Every value must be a number greater than zero."})
        problem = check(*values)
        if problem:
            return self.reply({"error": problem})
        try:
            tool = self.path.rsplit("/", 1)[1]
            with one_at_a_time:
                if asked.get("everywhere") is True and tool in corners.TARGETS:
                    with one_sweep:
                        result = corners.design_for_all(
                            tool, run, check, dict(zip(names, values)), extra)
                else:
                    result = run(*values, **extra)
                if result.get("chosen"):
                    number = secrets.token_hex(4)
                    latest[tool] = (number, result["chosen"], values[names.index("load")],
                                    result["sim"].get("vout"))
                    result["number"] = number
        except amplifier.SpiceError as error:
            return self.reply({"error": "The simulator could not run this design.",
                               "details": str(error)})
        except Exception:
            return self.reply({"error": "Something went wrong with this design.",
                               "details": traceback.format_exc()})
        self.reply(result)

    def reply(self, data):
        self.send(200, json.dumps(clean(data)).encode())


def open_window(url):
    """Use Edge (on every Windows 10 and 11 PC) or Chrome as a plain window."""
    roots = [os.environ.get(v) for v in
             ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA")]
    browsers = [Path(root) / name for name in
                ("Microsoft/Edge/Application/msedge.exe",
                 "Google/Chrome/Application/chrome.exe") for root in roots if root]
    browsers += [Path(p) for p in (shutil.which("msedge"), shutil.which("chrome")) if p]
    for browser in browsers:
        if browser.exists():
            subprocess.Popen([str(browser), f"--app={url}", "--window-size=1240,860",
                              f"--user-data-dir={HERE / 'window'}",
                              "--no-first-run", "--no-default-browser-check"])
            return
    webbrowser.open(url)


def main():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}/{TOKEN}/"
    if "--no-window" in sys.argv:
        print(url, flush=True)
    else:
        open_window(url)

    # Stop 5 s after the last window closes, or if none opens in 90 s.
    seen = False
    while True:
        time.sleep(1)
        seen = seen or Windows.open > 0
        idle = time.monotonic() - Windows.last_change
        if Windows.open == 0 and idle > (5 if seen else 90):
            return


if __name__ == "__main__":
    try:
        main()
    except Exception:
        (HERE / "error.log").write_text(traceback.format_exc())
        if os.name == "nt":
            import ctypes
            ctypes.windll.user32.MessageBoxW(
                None, f"The app could not start. Details are in:\n{HERE / 'error.log'}",
                "Analog Design Tool", 0x10)
        raise
