"""Command registry, UI parity with it, the headless CLI, the MCP server and the control channel's auth."""
import json
import os
import socket
import stat
import subprocess
import sys
from pathlib import Path

import pytest
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QMenu

from app.agent import registry
from app.agent.plans import Session
from app.ui.main_window import MainWindow

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "tests" / "fixtures" / "sample_bp.txt"


@pytest.fixture
def win(qtbot):
    w = MainWindow()
    qtbot.addWidget(w)
    w.show()
    return w


def cli(*args, stdin=None):
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    return subprocess.run([sys.executable, "-m", "app.cli", *args], cwd=ROOT, env=env, input=stdin,
                          capture_output=True, text=True, timeout=120)


# ---- registry
def test_every_command_documented_and_named():
    registry.load_all()
    assert registry.REGISTRY
    for cid, c in registry.REGISTRY.items():
        assert c.id == cid and c.doc.strip(), cid
        area, _, verb = cid.partition(".")
        assert area.isalpha() and verb.isalpha(), cid
        assert set(c.required) <= set(c.params), cid


def test_describe_is_json_serialisable_and_sorted():
    d = json.loads(json.dumps(registry.describe()))
    assert [c["id"] for c in d] == sorted(c["id"] for c in d)
    assert all(c["params"]["type"] == "object" for c in d)


@pytest.mark.parametrize("cid, params, code", [
    ("no.such", {}, "unknown_command"),
    ("graph.render", {"bogus": 1}, "invalid_params"),
    ("node.select", {}, "invalid_params"),
    ("node.select", {"names": "a"}, "invalid_params"),
    ("node.select", {"names": [1]}, "invalid_params"),
    ("view.zoom", {"steps": "2"}, "invalid_params"),
    ("view.zoom", {"steps": True}, "invalid_params"),
    ("code.setDialect", {"value": "cobol"}, "invalid_params"),
    ("graph.load", {}, "invalid_params"),
    ("graph.load", {"path": "/nonexistent/x.txt"}, "failed"),
])
def test_run_rejects_bad_requests(win, cid, params, code):
    with pytest.raises(registry.CommandError) as e:
        registry.run(win, cid, params)
    assert e.value.code == code


def test_run_returns_dict(win):
    assert registry.run(win, "graph.load", {"path": str(SAMPLE)})["nodes"] == 4
    assert registry.run(win, "graph.render") == {}


# ---- UI parity
def _reachable_actions(win):
    acts = []

    def walk(menu):
        for a in menu.actions():
            if a.menu():
                walk(a.menu())
            elif not a.isSeparator():
                acts.append(a)
    for a in win.menuBar().actions():
        walk(a.menu())
    bar = win.findChild(type(win.addToolBar("x")), "mainToolBar")
    acts += [a for a in bar.actions() if not a.isSeparator()]
    return acts, bar


def test_every_menu_and_toolbar_action_runs_a_command(win):
    registry.load_all()
    acts, bar = _reachable_actions(win)
    docks = {win.input_dock.toggleViewAction(), win.details.toggleViewAction(),
             win.code_panel.toggleViewAction(), win.compiler.toggleViewAction()}
    allowed = docks | {win.auto_clip}
    for a in acts:
        if a in allowed or bar.widgetForAction(a) is win.search:
            continue
        assert a.property("command") in registry.REGISTRY, a.text()
    assert {a.property("command") for a in acts} >= {"graph.format", "file.exportPng", "edit.undo", "view.resetLayout"}


def test_format_action_matches_command(qtbot, win):
    def positions(w):
        return {i.node.name: (i.pos().x(), i.pos().y()) for i in w.node_items()}
    registry.run(win, "graph.load", {"path": str(SAMPLE)})
    registry.run(win, "node.move", {"name": "K2Node_Event_0", "dx": 300, "dy": 200})
    win.format_action.trigger()
    via_action = positions(win)
    registry.run(win, "edit.undo")
    registry.run(win, "graph.format")
    assert positions(win) == via_action


def test_undo_action_text_follows_stack(win):
    registry.run(win, "graph.load", {"path": str(SAMPLE)})
    undo = win.cmd_actions["edit.undo"]
    assert not undo.isEnabled()
    registry.run(win, "node.move", {"name": "K2Node_Event_0", "dx": 5})
    assert undo.isEnabled() and undo.text() == "Undo Move 1 node"


def test_menu_shortcuts_unchanged(win):
    keys = {s.toString() for a in win.findChildren(QAction) for s in a.shortcuts()}
    assert {"Ctrl+E", "Ctrl+Z", "Ctrl+Shift+Z", "Ctrl+Y", "Ctrl+Shift+F", "Ctrl+A", "Ctrl+V", "Del", "F",
            "Ctrl+Return", "Ctrl+Enter"} <= keys
    assert isinstance(win.recent_menu, QMenu)


# ---- headless CLI
@pytest.mark.e2e
def test_cli_run_code_get_and_png(tmp_path):
    png = tmp_path / "x.png"
    r = cli("run", str(SAMPLE), "--cmd", "code.get", "--out", str(png))
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout)
    assert "void ABP::BeginPlay" in out[0]["result"]["code"]
    assert png.stat().st_size > 0


@pytest.mark.e2e
def test_cli_run_stops_at_first_failure():
    r = cli("run", str(SAMPLE), "--cmd", "no.such", "--cmd", "graph.format")
    assert r.returncode == 1
    out = json.loads(r.stdout)
    assert len(out) == 1 and out[0]["error"]["code"] == "unknown_command"
    assert json.loads(r.stderr)["ok"] is False


@pytest.mark.e2e
def test_cli_list_json():
    r = cli("list", "--json")
    assert r.returncode == 0
    assert "graph.format" in {c["id"] for c in json.loads(r.stdout)}


@pytest.mark.e2e
def test_cli_batch(tmp_path):
    src, out = tmp_path / "in", tmp_path / "out"
    src.mkdir()
    for n in ("a", "b"):
        (src / f"{n}.txt").write_text(SAMPLE.read_text())
    actions = tmp_path / "actions.json"
    actions.write_text(json.dumps([{"cmd": "graph.format"}]))
    r = cli("batch", "--actions", str(actions), "--in", str(src), "--out", str(out))
    assert r.returncode == 0, r.stderr
    assert len(r.stdout.strip().splitlines()) == 2
    for n in ("a", "b"):
        assert (out / f"{n}.png").stat().st_size > 0 and json.loads((out / f"{n}.json").read_text())


# ---- MCP
@pytest.mark.e2e
def test_mcp_headless_session():
    lines = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "graph_load", "arguments": {"path": str(SAMPLE)}}},
        {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "ui_state", "arguments": {}}},
        {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "ui_screenshot", "arguments": {}}},
        {"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "view_zoom", "arguments": {"steps": "x"}}},
        {"jsonrpc": "2.0", "id": 7, "method": "nope"},
    ]
    r = cli("mcp", stdin="\n".join(json.dumps(m) for m in lines) + "\n")
    assert r.returncode == 0, r.stderr
    replies = {m["id"]: m for m in map(json.loads, r.stdout.splitlines())}
    assert len(replies) == 7  # the notification got no reply
    assert replies[1]["result"]["capabilities"] == {"tools": {}}
    names = {t["name"] for t in replies[2]["result"]["tools"]}
    assert {"graph_load", "ui_screenshot"} <= names
    assert json.loads(replies[4]["result"]["content"][0]["text"])["nodes"] == 4
    assert [c["type"] for c in replies[5]["result"]["content"]] == ["text", "image"]
    assert replies[6]["result"]["isError"] is True
    assert replies[7]["error"]["code"] == -32601


# ---- control channel
@pytest.mark.e2e
def test_control_auth_and_discovery_file():
    with Session("pytest-auth") as s:
        mode = stat.S_IMODE(os.stat(s.control_file).st_mode)
        assert mode == 0o600
        assert s.conn["host"] == "127.0.0.1"
        for token in ("wrong", None):
            req = {"id": 7, "cmd": "commands.list"}
            if token:
                req["token"] = token
            with socket.create_connection((s.conn["host"], s.conn["port"]), timeout=10) as sock:
                sock.sendall(json.dumps(req).encode() + b"\n")
                buf = b""
                while chunk := sock.recv(65536):  # recv returns b"" once the server closes the connection
                    buf += chunk
            reply = json.loads(buf)
            assert reply["ok"] is False and reply["error"]["code"] == "unauthorized" and reply["id"] == 7
        with socket.create_connection((s.conn["host"], s.conn["port"]), timeout=10) as sock:
            sock.sendall(b"not json\n")
            assert json.loads(sock.recv(65536))["error"]["code"] == "bad_request"
        assert s.call("commands.list")["ok"]  # the real token still works
        port = s.conn["port"]
        listeners = subprocess.run(["ss", "-ltnH"], capture_output=True, text=True).stdout
        mine = [ln for ln in listeners.splitlines() if f":{port} " in ln + " "]
        assert mine and all(ln.split()[3].startswith("127.0.0.1:") for ln in mine)
    assert not s.control_file.exists()  # removed on quit
