"""Run JSON test plans against a real, offscreen app process (stdlib only).

Plan: {"name", "description", "steps": [{"cmd": "node.select", "params": {...}, "expect": {"dotted.path": check}, "note": ""}]}
`expect` is checked against the flattened reply: {"ok": true, **result} or {"ok": false, "error": {"code", "message"}}.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from app.agent import client

ROOT = Path(__file__).resolve().parents[2]


class Session:
    """Context manager: launch the real app with a control channel, talk to it, stop it."""

    def __init__(self, name="default", display=False):
        self.name, self.display = name, display
        self.dir = Path(tempfile.gettempdir()) / f"blueprint-viewer-session-{name}"
        self.control_file = self.dir / "control.json"
        self.proc, self.conn = None, None

    def start(self, timeout=30):
        shutil.rmtree(self.dir, ignore_errors=True)  # fresh QSettings every launch: nothing saved leaks in
        (self.dir / "config").mkdir(parents=True, mode=0o700)
        env = dict(os.environ, XDG_CONFIG_HOME=str(self.dir / "config"), BV_NO_ANIM="1")
        if not self.display:
            env["QT_QPA_PLATFORM"] = "offscreen"
        log = open(self.dir / "app.log", "wb")
        self.proc = subprocess.Popen([sys.executable, "-m", "app.main", "--control", "--control-file", str(self.control_file)],
                                     cwd=ROOT, env=env, stdout=log, stderr=log)
        end = time.time() + timeout
        while time.time() < end:
            if self.proc.poll() is not None:
                raise RuntimeError(f"app exited ({self.proc.returncode}); log:\n{(self.dir / 'app.log').read_text()}")
            try:
                self.conn = client.discover(self.control_file)
                if self.call("commands.list").get("ok"):
                    return self
            except (ConnectionError, KeyError):
                time.sleep(0.1)
        self.stop()
        raise TimeoutError("app did not open its control channel")

    def call(self, cmd, params=None, timeout=30) -> dict:
        return client.call(cmd, params, conn=self.conn, timeout=timeout)

    def stop(self):
        if not self.proc:
            return
        try:
            if self.proc.poll() is None:
                try:
                    self.call("app.quit", timeout=5)
                    self.proc.wait(timeout=5)
                except (ConnectionError, subprocess.TimeoutExpired):
                    self.proc.terminate()
                    self.proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()

    def __enter__(self):
        return self.start()

    def __exit__(self, *exc):
        self.stop()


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


def _subst(value, base, tmp):
    if isinstance(value, str):
        return value.replace("$ROOT", str(base)).replace("$TMP", str(tmp))
    if isinstance(value, list):
        return [_subst(v, base, tmp) for v in value]
    if isinstance(value, dict):
        return {k: _subst(v, base, tmp) for k, v in value.items()}
    return value


def run_plan(sess, plan, base=ROOT):
    """-> list of failure strings (empty = pass). `$ROOT` = repo, `$TMP` = the session dir."""
    fails = []
    for n, step in enumerate(plan["steps"], 1):
        reply = sess.call(step["cmd"], _subst(step.get("params", {}), base, sess.dir))
        flat = {"ok": True, **reply["result"]} if reply["ok"] else {"ok": False, "error": reply["error"]}
        want = step.get("expect", {"ok": True})
        want = {"ok": True, **want} if "ok" not in want else want
        for path, w in want.items():
            try:
                got = _get(flat, path)
                good = check(got, w)
            except (KeyError, IndexError, TypeError, ValueError) as exc:
                got, good = f"<{type(exc).__name__}: {exc}>", False
            if not good:
                shown = got if not isinstance(got, str) or len(got) < 200 else got[:200] + "..."
                fails.append(f"{plan['name']} step {n} {step['cmd']}: {path} expected {w!r}, got {shown!r}")
    return fails
