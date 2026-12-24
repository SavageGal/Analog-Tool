"""Analog Design Tool: the app window.

Double-clicking the app runs this file. It starts a small web server that only
this computer can reach, shows ui.html in its own window, and runs the
simulations in amplifier.py, sizing.py, diffpair.py, opamp.py, filter.py, cascade.py,
mirror.py, folded.py, reference.py, corners.py and mismatch.py when the window asks.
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
import cascade
import change
import charts
import corners
import designs
import diffpair
import filter as lowpass
import folded
import mirror
import mismatch
import noise
import opamp
import reference
import sizing
import tolerance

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


CHECKS = {"mismatch": lambda tool, last: mismatch.check(tool, last["design"], last["sim"].get("vout", 0.9)),
          "noise": lambda tool, last: noise.check(tool, last["design"], last["asked"].get("load", 0)),
          "everywhere": lambda tool, last: {
              "rows": corners.sweep(tool, last["design"], last["asked"].get("load", 0))},
          "tolerance": lambda tool, last: tolerance.sweep(tool, last["design"],
                                                          last["asked"].get("load", 0))}


def check(tool, last, kind):
    """Check a design in one more way, unless that has been done already."""
    with one_sweep:
        if kind not in last["checks"]:
            last["checks"][kind] = CHECKS[kind](tool, last)
        return last["checks"][kind]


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
        elif self.path == f"/{TOKEN}/saved":
            self.reply({"designs": designs.saved(), "folder": str(designs.folder())})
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

    def check(self, kind):
        """Check the design that this page showed last in more ways."""
        try:
            size = min(int(self.headers.get("Content-Length", 0)), 10_000)
            asked = json.loads(self.rfile.read(size))
            last = latest[asked["tool"]]
            if last["number"] != asked["number"]:
                raise KeyError
        except (ValueError, KeyError, TypeError):
            return self.reply({"error": "That design has been replaced."})
        try:
            self.reply(check(asked["tool"], last, kind))
        except Exception:
            self.reply({"error": "The simulator could not check this design.",
                        "details": traceback.format_exc()})

    def change(self):
        """Simulate the design on the page again, with some of its sizes changed."""
        try:
            size = min(int(self.headers.get("Content-Length", 0)), 10_000)
            asked = json.loads(self.rfile.read(size))
            tool, last = asked["tool"], latest[asked["tool"]]
            if last["number"] != asked["number"] or tool not in change.USED:
                raise KeyError
        except (ValueError, KeyError, TypeError):
            return self.reply({"error": "That design has been replaced."})
        try:
            changes = {name: float(value) for name, value in asked["changes"].items()}
        except (ValueError, KeyError, TypeError, AttributeError):
            return self.reply({"error": "Enter a number for every size."})
        problem = change.check_changes(tool, changes)
        if problem:
            return self.reply({"error": problem})
        load = last["asked"].get("load", 0)
        try:
            with one_sweep:
                if "before" not in last:
                    last["before"] = change.simulate(tool, last["design"], load * 1e-12)
                design, sim = change.run_change(tool, last["design"], load, changes)
        except Exception:                   # sizes can be so far off that nothing works
            return self.reply({"error": "The circuit doesn't work with these sizes. Go back "
                               "towards the app's.", "details": traceback.format_exc()})
        last["changed"] = {"design": design, "sim": sim}
        self.reply({"values": change.values(tool, last["design"]), "before": last["before"],
                    "after": sim})

    def chart(self):
        """The curves for one kind of transistor at one width."""
        try:
            size = min(int(self.headers.get("Content-Length", 0)), 10_000)
            asked = json.loads(self.rfile.read(size))
            use, width = str(asked["use"]), float(asked["width"])
        except (ValueError, KeyError, TypeError):
            return self.reply({"error": "Enter a number for the width."})
        problem = charts.check_choice(use, width)
        self.reply({"error": problem} if problem else {"curves": charts.curves(use, width)})

    def keep(self):
        """Save or export the design that a page is showing."""
        try:
            size = min(int(self.headers.get("Content-Length", 0)), 10_000)
            asked = json.loads(self.rfile.read(size))
            last = latest[asked["tool"]]
            if last["number"] != asked["number"]:
                raise KeyError
            name, replace = asked["name"], asked.get("replace") is True
            changed = last["changed"] if asked.get("changed") is True else None
        except (ValueError, KeyError, TypeError):
            return self.reply({"error": "Wait until the results are in, then try again."})
        try:
            if self.path.endswith("/save"):
                path = designs.save(name, asked["tool"], last["asked"], replace)
            elif changed:                           # the checks were for the app's sizes
                path = designs.export(name, asked["tool"], last["asked"], changed["design"],
                                      changed["sim"], {}, replace, changed=True)
            else:
                has = {"everywhere": corners.TARGETS, "mismatch": mismatch.CIRCUITS,
                       "noise": noise.GROUPS, "tolerance": tolerance.PARTS}
                for kind in CHECKS:                 # the report needs all that apply
                    if asked["tool"] in has[kind]:
                        check(asked["tool"], last, kind)
                path = designs.export(name, asked["tool"], last["asked"], last["design"],
                                      last["sim"], last["checks"], replace)
        except designs.Problem as problem:
            return self.reply({"error": str(problem)})
        except Exception:
            return self.reply({"error": "The simulator could not finish checking this design.",
                               "details": traceback.format_exc()})
        self.reply({"file": str(path)} if path else {"taken": True})

    def do_POST(self):
        if self.path in (f"/{TOKEN}/save", f"/{TOKEN}/export"):
            return self.keep()
        if self.path == f"/{TOKEN}/folder":
            try:
                designs.show_folder()
            except OSError:
                return self.reply({"error": f"Could not open {designs.folder()}."})
            return self.reply({})
        for kind in CHECKS:
            if self.path == f"/{TOKEN}/{kind}":
                return self.check(kind)
        if self.path == f"/{TOKEN}/change":
            return self.change()
        if self.path == f"/{TOKEN}/charts":
            return self.chart()
        jobs = {f"/{TOKEN}/design": (("current", "width", "length", "load"),
                                     amplifier.check_limits, amplifier.run_design),
                f"/{TOKEN}/size": (("gain", "bandwidth", "load"),
                                   sizing.check_targets, sizing.run_sizing),
                f"/{TOKEN}/pair": (("gain", "speed", "load", "gmid"),
                                   diffpair.check_targets, diffpair.run_pair),
                f"/{TOKEN}/opamp": (("gain", "speed", "load", "margin", "gmid"),
                                    opamp.check_targets, opamp.run_opamp),
                f"/{TOKEN}/folded": (("gain", "speed", "load", "margin", "gmid"),
                                     folded.check_targets, folded.run_folded),
                f"/{TOKEN}/filter": (("cutoff", "q", "cap", "load", "within", "amp"),
                                     lowpass.check_targets, lowpass.run_filter),
                f"/{TOKEN}/chain": (("kind", "shape", "order", "cutoff", "upper", "within",
                                     "cap", "load", "amp"),
                                    cascade.check_targets, cascade.run_chain),
                f"/{TOKEN}/mirror": (("input", "output", "low", "within", "random", "cascode"),
                                     mirror.check_targets, mirror.run_mirror),
                f"/{TOKEN}/reference": (("supply", "random", "load", "count"),
                                        reference.check_targets, reference.run_reference)}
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
                         sizing.run_sizing, diffpair.run_pair, opamp.run_opamp,
                         folded.run_folded) else {})
            if "offset" in asked and run in (diffpair.run_pair, opamp.run_opamp,
                                             folded.run_folded):
                extra["offset"] = float(asked["offset"])
                if not 0 < extra["offset"] < math.inf:
                    raise ValueError
            quiet = {}                      # the noise limit; noise.py takes care of it
            if "noise" in asked and self.path.rsplit("/", 1)[1] in noise.GROUPS:
                quiet["noise"] = float(asked["noise"])
                if not 0 < quiet["noise"] < math.inf:
                    raise ValueError
        except (ValueError, KeyError, TypeError):
            return self.reply({"error": "Every value must be a number greater than zero."})
        problem = check(*values)
        if problem:
            return self.reply({"error": problem})
        try:
            tool = self.path.rsplit("/", 1)[1]
            if quiet:
                run = noise.within(tool, run, quiet["noise"])
            with one_at_a_time:
                if asked.get("everywhere") is True and corners.TARGETS.get(tool):
                    with one_sweep:
                        result = corners.design_for_all(
                            tool, run, check, dict(zip(names, values)), extra)
                else:
                    result = run(*values, **extra)
                if tool == "design" or result.get("chosen"):
                    result["number"] = secrets.token_hex(4)
                    heard = result.pop("heard", None)
                    latest[tool] = {
                        "number": result["number"], "sim": result["sim"],
                        "checks": {
                            **({"everywhere": {"rows": result["rows"]}} if "rows" in result else {}),
                            **({"noise": heard} if heard else {})},
                        "asked": {**dict(zip(names, values)), **extra, **quiet,
                                  "everywhere": asked.get("everywhere") is True},
                        "design": result.get("chosen") or {
                            "rd": result["hand"]["rd"], "vgs": result["hand"]["vgs"],
                            "each": values[1], "copies": 1, "length": values[2]}}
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
