"""Start a frozen build and wait for its control file, which it writes only after the window is up.

Usage: python tests/smoke_binary.py dist/BlueprintViewer[.exe]
"""
import json
import os
import subprocess
import sys
import tempfile
import time

control = os.path.join(tempfile.mkdtemp(), "control.json")
env = {**os.environ, "QT_QPA_PLATFORM": "offscreen"}
proc = subprocess.Popen([os.path.abspath(sys.argv[1]), "--control", "--control-file", control], env=env)


def ready():  # the file appears before its contents are written
    try:
        with open(control) as f:
            return "port" in json.load(f)
    except (OSError, ValueError):
        return False


deadline = time.time() + 90
while not ready() and proc.poll() is None and time.time() < deadline:
    time.sleep(0.5)
ok = ready() and proc.poll() is None
if ok:  # ask it to quit: killing a onefile bootloader can leave its child running
    subprocess.run([sys.executable, "-m", "app.cli", "send", "app.quit", "--control-file", control], check=True)
try:
    proc.wait(timeout=30)
except subprocess.TimeoutExpired:
    proc.kill()
    ok = False
print("Smoke test OK" if ok else f"Smoke test FAILED (exit {proc.returncode})")
sys.exit(0 if ok else 1)
