"""Test/automation control channel. Off unless BV_CONTROL=<socket name> is set in the environment.

Protocol: JSON lines over a local (unix) socket. Request  {"cmd": "<name>", ...args}
                                                  Reply    {"ok": true, ...data} | {"ok": false, "error": "..."}
Commands are listed in COMMANDS below and described in TESTING.md. No eval, no shell: fixed verbs only.
"""
import json
import os
from pathlib import Path

from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtNetwork import QLocalServer
from PySide6.QtWidgets import QApplication

from app.blueprint.titles import node_title
from app.scene.comment_item import CommentItem


class Control:
    def __init__(self, win, name):
        self.win = win
        self.server = QLocalServer(win)
        self.server.setSocketOptions(QLocalServer.UserAccessOption)  # owner only
        QLocalServer.removeServer(name)
        if not self.server.listen(name):
            raise RuntimeError(f"control socket {name}: {self.server.errorString()}")
        self.server.newConnection.connect(self._accept)
        self._bufs = {}

    # ---- transport
    def _accept(self):
        while self.server.hasPendingConnections():
            sock = self.server.nextPendingConnection()
            self._bufs[sock] = b""
            sock.readyRead.connect(lambda s=sock: self._read(s))
            sock.disconnected.connect(lambda s=sock: self._bufs.pop(s, None))

    def _read(self, sock):
        self._bufs[sock] = self._bufs.get(sock, b"") + bytes(sock.readAll())
        while b"\n" in self._bufs[sock]:
            line, self._bufs[sock] = self._bufs[sock].split(b"\n", 1)
            if line.strip():
                sock.write(json.dumps(self.handle(line), default=str).encode() + b"\n")
                sock.flush()

    def handle(self, raw) -> dict:
        try:
            req = json.loads(raw)
            fn = COMMANDS.get(req.get("cmd"))
            if fn is None:
                return {"ok": False, "error": f"unknown cmd {req.get('cmd')!r}; known: {sorted(COMMANDS)}"}
            return {"ok": True, **(fn(self.win, req) or {})}
        except Exception as exc:  # report to the caller instead of killing the app
            return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}


# ---- helpers
def _items(win):
    return {i.node.name: i for i in win.node_items()}


def _pick(win, names):
    items = _items(win)
    missing = [n for n in names if n not in items]
    if missing:
        raise KeyError(f"no such node(s): {missing}; have {sorted(items)}")
    return [items[n] for n in names]


def _need_path(req):
    if not req.get("path"):
        raise ValueError("'path' required")
    return str(Path(req["path"]).expanduser())


# ---- commands: fn(win, req) -> dict
def ping(win, req):
    return {"pong": True, "pid": os.getpid()}


def state(win, req):
    items = win.node_items()
    sel = sorted(i.node.name for i in items if i.isSelected())
    cp = win.code_panel
    return {
        "nodes": len(items),
        "comments": sum(isinstance(i, CommentItem) for i in win.scene.items()),
        "wires": len(win.scene._wires),
        "selected": sel,
        "zoom": round(win.view.zoom, 4),
        "status": win.status_label.text(),
        "message": win.statusBar().currentMessage(),
        "compiler": [win.compiler.list.item(i).text() for i in range(win.compiler.list.count())],
        "details": win.details.summary.text(),
        "dialect": cp.combo.currentData(),
        "brace_style": cp.style_combo.currentData(),
        "code": cp.edit.toPlainText(),
        "highlighted_code_lines": sorted(x.cursor.blockNumber() for x in cp.edit.extraSelections()),
        "can_undo": win.undo_stack.canUndo(),
        "can_redo": win.undo_stack.canRedo(),
        "undo_text": win.undo_stack.undoText(),
        "search": win.search.text(),
        "window": [win.width(), win.height()],
        "clipboard_prompt_visible": win.clip_action.isVisible(),
    }


def nodes(win, req):
    return {"nodes": [{"name": n, "title": node_title(i.node), "kind": i.kind, "x": round(i.pos().x(), 1),
                       "y": round(i.pos().y(), 1), "w": round(i.size[0], 1), "h": round(i.size[1], 1),
                       "selected": i.isSelected(), "opacity": i.opacity(),
                       "pins": [p.name for p in i.node.pins if not p.hidden]}
                      for n, i in sorted(_items(win).items())]}


def load(win, req):
    """text | path -> put in the input box and Render."""
    text = req["text"] if "text" in req else Path(_need_path(req)).read_text()
    win.text.setPlainText(text)
    win.render()
    return state(win, {})


def select(win, req):
    win.scene.select_only(_pick(win, req.get("names", [])))
    return {"selected": sorted(i.node.name for i in win.node_items() if i.isSelected())}


def select_all(win, req):
    win.select_all_nodes()
    return {}


def search(win, req):
    win.search.setText(req.get("text", ""))
    return {"matches": sorted(i.node.name for i in win.node_items() if i.opacity() == 1.0 and req.get("text"))}


def move(win, req):
    """Drag-equivalent: move a node by dx,dy and record it on the undo stack."""
    (item,) = _pick(win, [req["name"]])
    old = item.pos()
    item.setPos(old + QPointF(req.get("dx", 0), req.get("dy", 0)))
    win.scene.items_moved.emit([(item, old, item.pos())])
    return {"x": item.pos().x(), "y": item.pos().y()}


def wheel(win, req):
    """Zoom with a real wheel event on the canvas; steps>0 in, <0 out."""
    vp = win.view.viewport()
    c = vp.rect().center()
    ev = QWheelEvent(QPointF(c), QPointF(vp.mapToGlobal(c)), QPoint(0, 0), QPoint(0, 120 if req.get("steps", 1) > 0 else -120),
                     Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)
    for _ in range(abs(int(req.get("steps", 1)))):
        QApplication.sendEvent(vp, ev)
    return {"zoom": win.view.zoom}


def set_dialect(win, req):
    cb = win.code_panel.combo
    idx = cb.findData(req["value"])
    if idx < 0:
        raise ValueError(f"dialect {req['value']!r} not in {[cb.itemData(i) for i in range(cb.count())]}")
    cb.setCurrentIndex(idx)
    return {"dialect": cb.currentData()}


def set_style(win, req):
    cb = win.code_panel.style_combo
    idx = cb.findData(req["value"])
    if idx < 0:
        raise ValueError(f"style {req['value']!r} not in {[cb.itemData(i) for i in range(cb.count())]}")
    cb.setCurrentIndex(idx)
    return {"brace_style": cb.currentData()}


def code_line(win, req):
    """Put the code cursor on 0-based line N (as a click would) and report which node got selected."""
    cp = win.code_panel
    block = cp.edit.document().findBlockByLineNumber(int(req["line"]))
    if not block.isValid():
        raise ValueError("line out of range")
    from PySide6.QtGui import QTextCursor
    cp.edit.setTextCursor(QTextCursor(block))
    return {"selected": sorted(i.node.name for i in win.node_items() if i.isSelected())}


def screenshot(win, req):
    """target: window (default) | canvas | code"""
    target = {"window": win, "canvas": win.view, "code": win.code_panel}[req.get("target", "window")]
    path = _need_path(req)
    ok = target.grab().save(path)
    return {"path": path, "saved": ok}


def export_png(win, req):
    return {"saved": bool(win.export_png(_need_path(req)))}


def export_svg(win, req):
    return {"saved": bool(win.export_svg(_need_path(req)))}


def simple(method):
    return lambda win, req: (getattr(win, method)() or {})


def view_call(method):
    return lambda win, req: (getattr(win.view, method)() or {"zoom": win.view.zoom})


def undo(win, req):
    win.undo_stack.undo()
    return {}


def redo(win, req):
    win.undo_stack.redo()
    return {}


def quit_(win, req):
    QApplication.instance().quit()
    return {}


COMMANDS = {
    "ping": ping, "state": state, "nodes": nodes, "load": load, "render": simple("render"),
    "clear_input": lambda w, r: w.text.clear(), "select": select, "select_all": select_all, "search": search,
    "move": move, "format": simple("format_nodes"), "delete": simple("delete_selected"), "undo": undo, "redo": redo,
    "fit": view_call("fit"), "reset_zoom": view_call("reset_zoom"), "wheel": wheel,
    "set_dialect": set_dialect, "set_style": set_style, "code_line": code_line,
    "screenshot": screenshot, "export_png": export_png, "export_svg": export_svg, "quit": quit_,
}


def attach(win):
    """Start the control server when BV_CONTROL is set; returns it (or None)."""
    name = os.environ.get("BV_CONTROL")
    return Control(win, name) if name else None
