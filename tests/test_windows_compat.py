"""Windows lacks os.getuid and (before Python 3.13) os.fchmod: the control channel must not need them."""
import json
import os

from app.agent import client
from app.agent.control import Control
from app.ui.main_window import MainWindow


def test_control_starts_without_fchmod(qtbot, tmp_path, monkeypatch):
    monkeypatch.delattr(os, "fchmod", raising=False)
    win = MainWindow()
    qtbot.addWidget(win)
    ctl = Control(win, str(tmp_path / "control.json"))
    try:
        assert "port" in json.loads((tmp_path / "control.json").read_text())
    finally:
        ctl.close()


def test_default_path_without_getuid(monkeypatch):
    monkeypatch.delattr(os, "getuid", raising=False)
    monkeypatch.delenv("XDG_RUNTIME_DIR", raising=False)
    assert client.default_path().name == "control.json"
