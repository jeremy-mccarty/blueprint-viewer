#!/usr/bin/env python3
"""Drive a real, running Blueprint Viewer process (stdlib only; for agents, CI and humans).

  bvctl.py start [--session NAME] [--display]   launch the app (offscreen unless --display); prints session info
  bvctl.py send  [--session NAME] '<json>'      one command -> one JSON reply   e.g. '{"cmd":"state"}'
  bvctl.py plan  [--session NAME] FILE...       run JSON test plans against a fresh app each (exit 1 on failure)
  bvctl.py stop  [--session NAME]               quit the app

Sessions live in $TMPDIR/bvctl-<name>/ (pid file, isolated config dir, app log). The app never touches the
user's real settings: XDG_CONFIG_HOME points into the session dir. See TESTING.md for commands and plan format.
"""
import argparse
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _dir(name):
    return Path(tempfile.gettempdir()) / f"bvctl-{name}"


def _sock_path(name):
    return str(_dir(name) / "ctl")  # QLocalServer on unix: the name is a path under the temp dir


class Session:
    """Context manager: launch the real app, talk to it, kill it."""

    def __init__(self, name="default", display=False, python=None):
        self.name, self.display = name, display
        self.python = python or (str(ROOT / "venv/bin/python") if (ROOT / "venv/bin/python").exists() else sys.executable)
        self.dir, self.proc = _dir(name), None

    def start(self, timeout=20):
        self.dir.mkdir(parents=True, exist_ok=True)
        cfg = self.dir / "config"
        shutil.rmtree(cfg, ignore_errors=True)  # fresh QSettings every launch: no saved dialect/layout leaks in
        cfg.mkdir()
        env = dict(os.environ, BV_CONTROL=str(self.dir / "ctl"), XDG_CONFIG_HOME=str(cfg), BV_NO_ANIM="1")
        if not self.display:
            env["QT_QPA_PLATFORM"] = "offscreen"
        log = open(self.dir / "app.log", "wb")
        self.proc = subprocess.Popen([self.python, "-m", "app.main"], cwd=ROOT, env=env, stdout=log, stderr=log)
        (self.dir / "pid").write_text(str(self.proc.pid))
        end = time.time() + timeout
        while time.time() < end:
            if self.proc.poll() is not None:
                raise RuntimeError(f"app exited ({self.proc.returncode}); log:\n{(self.dir / 'app.log').read_text()}")
            try:
                if self.send({"cmd": "ping"}).get("ok"):
                    return self
            except OSError:
                time.sleep(0.1)
        raise TimeoutError("app did not open its control socket")

    def send(self, req, timeout=30):
        s = socket.socket(socket.AF_UNIX)
        s.settimeout(timeout)
        s.connect(_sock_path(self.name))
        try:
            s.sendall(json.dumps(req).encode() + b"\n")
            buf = b""
            while not buf.endswith(b"\n"):
                chunk = s.recv(65536)
                if not chunk:
                    break
                buf += chunk
            return json.loads(buf)
        finally:
            s.close()

    def stop(self):
        pid = self.proc.pid if self.proc else int((self.dir / "pid").read_text())
        try:
            if self.proc is None:
                os.kill(pid, signal.SIGTERM)
            else:
                self.proc.terminate()
                self.proc.wait(timeout=10)
        except (ProcessLookupError, FileNotFoundError, subprocess.TimeoutExpired):
            if self.proc:
                self.proc.kill()

    def __enter__(self):
        return self.start()

    def __exit__(self, *exc):
        self.stop()


# ---- plans: {"name", "steps": [{"cmd":..., ...args, "expect": {"dotted.path": check}}]}
def _get(obj, path):
    for part in path.split("."):
        obj = obj[int(part)] if isinstance(obj, list) else obj[part]
    return obj


def check(actual, want):
    """want: literal (==) or one operator dict: gte lte gt lt ne contains not_contains matches len."""
    if not isinstance(want, dict):
        return actual == want
    (op, v), = want.items()
    return {"gte": lambda: actual >= v, "lte": lambda: actual <= v, "gt": lambda: actual > v,
            "lt": lambda: actual < v, "ne": lambda: actual != v, "contains": lambda: v in actual,
            "not_contains": lambda: v not in actual, "matches": lambda: re.search(v, actual) is not None,
            "len": lambda: len(actual) == v}[op]()


def run_plan(sess, plan, base=ROOT):
    """-> list of failure strings (empty = pass). `path` args and `$ROOT` resolve against the repo / tmp dir."""
    fails = []
    for n, step in enumerate(plan["steps"], 1):
        req = {k: v for k, v in step.items() if k not in ("expect", "note")}
        for k, v in req.items():
            if isinstance(v, str):
                req[k] = v.replace("$ROOT", str(base)).replace("$TMP", str(sess.dir))
        reply = sess.send(req)
        want = step.get("expect", {"ok": True})
        want = {"ok": True, **want} if "ok" not in want else want
        for path, w in want.items():
            try:
                got = _get(reply, path)
                good = check(got, w)
            except (KeyError, IndexError, TypeError, ValueError) as exc:
                got, good = f"<{type(exc).__name__}: {exc}>", False
            if not good:
                shown = got if not isinstance(got, str) or len(got) < 200 else got[:200] + "..."
                fails.append(f"{plan['name']} step {n} {req.get('cmd')}: {path} expected {w!r}, got {shown!r}")
    return fails


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("verb", choices=["start", "send", "plan", "stop"])
    ap.add_argument("rest", nargs="*")
    ap.add_argument("--session", default="default")
    ap.add_argument("--display", action="store_true", help="use the real display instead of offscreen")
    a = ap.parse_intermixed_args(argv)
    if a.verb == "start":
        s = Session(a.session, a.display).start()
        print(json.dumps({"session": a.session, "pid": s.proc.pid, "dir": str(s.dir), "log": str(s.dir / "app.log")}))
        s.proc = None  # leave it running
        return 0
    if a.verb == "send":
        print(json.dumps(Session(a.session).send(json.loads(a.rest[0]))))
        return 0
    if a.verb == "stop":
        Session(a.session).stop()
        return 0
    failed = 0
    for f in a.rest:
        plan = json.loads(Path(f).read_text())
        with Session(f"{a.session}-plan", a.display) as s:
            fails = run_plan(s, plan)
        print(("FAIL " if fails else "ok   ") + plan["name"])
        for line in fails:
            print("   ", line)
        failed += bool(fails)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
