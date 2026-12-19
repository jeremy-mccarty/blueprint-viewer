"""Every command, as a thin wrapper over MainWindow. Imported for its side effects by registry.load_all()."""
import base64
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPoint, QPointF, Qt, QTimer
from PySide6.QtGui import QTextCursor, QWheelEvent
from PySide6.QtWidgets import QApplication

from app.agent.registry import CommandError, command, describe
from app.blueprint.links import resolve_links
from app.blueprint.titles import node_title
from app.scene.comment_item import CommentItem

PATH = {"type": "string", "description": "File path (~ is expanded)"}


# ---- helpers
def _path(p) -> str:
    return str(Path(p).expanduser())


def _items(win) -> dict:
    return {i.node.name: i for i in win.node_items()}


def _pick(win, names) -> list:
    items = _items(win)
    missing = [n for n in names if n not in items]
    if missing:
        raise CommandError("invalid_params", f"no such node(s): {missing}; valid names: {sorted(items)}")
    return [items[n] for n in names]


def _selected(win) -> list:
    return sorted(i.node.name for i in win.node_items() if i.isSelected())


def _zoom(win) -> dict:
    return {"zoom": round(win.view.zoom, 4)}


def _state(win) -> dict:
    cp = win.code_panel
    return {
        "nodes": len(win.node_items()),
        "comments": sum(isinstance(i, CommentItem) for i in win.scene.items()),
        "wires": len(win.scene._wires),
        "selected": _selected(win),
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


def _pick_value(combo, value, what):
    idx = combo.findData(value)
    if idx < 0:
        raise CommandError("invalid_params", f"{what} {value!r} not in {[combo.itemData(i) for i in range(combo.count())]}")
    combo.setCurrentIndex(idx)


# ---- meta
@command("commands.list", "List every command with its parameters (JSON Schema).", mutates=False)
def commands_list(win):
    return {"commands": describe()}


# ---- graph
@command("graph.load", "Put Blueprint text (inline `text` or a file `path`) in the input box and render it; returns ui.state.",
         {"text": {"type": "string"}, "path": PATH})
def graph_load(win, text=None, path=None):
    if (text is None) == (path is None):
        raise CommandError("invalid_params", "graph.load: give exactly one of 'text' or 'path'")
    win.text.setPlainText(Path(_path(path)).read_text() if path is not None else text)
    win.render()
    return _state(win)


@command("graph.render", "Render the text in the input box (the Render button).", title="Render", shortcut="Ctrl+Return,Ctrl+Enter")
def graph_render(win):
    win.render()


@command("graph.pasteAndRender", "Replace the input text with the clipboard and render it.", title="Paste && render", shortcut="Ctrl+V")
def graph_paste_and_render(win):
    win.paste_and_render()


@command("graph.clearInput", "Clear the input box (the Clear button).")
def graph_clear_input(win):
    win.text.clear()


@command("graph.format", "Auto-layout all nodes, or only the selection when 2+ are selected; one undo step.",
         title="Format nodes", shortcut="Ctrl+Shift+F")
def graph_format(win):
    win.format_nodes()
    return {"message": win.statusBar().currentMessage()}


@command("graph.nodes", "List every node: name, title, kind, position, size, selection, opacity and visible pins.", mutates=False)
def graph_nodes(win):
    return {"nodes": [{"name": n, "title": node_title(i.node), "kind": i.kind, "x": round(i.pos().x(), 1),
                       "y": round(i.pos().y(), 1), "w": round(i.size[0], 1), "h": round(i.size[1], 1),
                       "selected": i.isSelected(), "opacity": i.opacity(),
                       "pins": [p.name for p in i.node.pins if not p.hidden]}
                      for n, i in sorted(_items(win).items())]}


@command("graph.wires", "List every resolved wire as from_node/from_pin -> to_node/to_pin.", mutates=False)
def graph_wires(win):
    edges = resolve_links(win.graph) if win.graph else []
    return {"wires": [{"from_node": e.src_node.name, "from_pin": e.src_pin.name,
                       "to_node": e.dst_node.name, "to_pin": e.dst_pin.name} for e in edges]}


# ---- nodes and edits
@command("node.select", "Select exactly these nodes by name; [] clears the selection.",
         {"names": {"type": "array", "items": {"type": "string"}}}, required=("names",))
def node_select(win, names):
    win.scene.select_only(_pick(win, names))
    return {"selected": _selected(win)}


@command("node.move", "Move a node by dx,dy scene units, recorded on the undo stack like a drag.",
         {"name": {"type": "string"}, "dx": {"type": "number"}, "dy": {"type": "number"}}, required=("name",))
def node_move(win, name, dx=0, dy=0):
    (item,) = _pick(win, [name])
    old = item.pos()
    item.setPos(old + QPointF(dx, dy))
    win.scene.items_moved.emit([(item, old, item.pos())])
    return {"x": item.pos().x(), "y": item.pos().y()}


@command("edit.selectAll", "Select every node.", title="Select all nodes", shortcut="Ctrl+A")
def edit_select_all(win):
    win.select_all_nodes()


@command("edit.delete", "Delete the selected nodes (undoable).", title="Delete selected", shortcut="Delete")
def edit_delete(win):
    win.delete_selected()


@command("edit.undo", "Undo the last edit.", title="Undo", shortcut="Ctrl+Z")
def edit_undo(win):
    win.undo_stack.undo()


@command("edit.redo", "Redo the last undone edit.", title="Redo", shortcut="Ctrl+Shift+Z,Ctrl+Y")
def edit_redo(win):
    win.undo_stack.redo()


@command("search.set", "Type into the search box; matching nodes are selected and the rest dimmed.",
         {"text": {"type": "string"}}, required=("text",))
def search_set(win, text):
    win.search.setText(text)
    matches = sorted(i.node.name for i in win.node_items() if i.opacity() == 1.0) if text.strip() else []
    return {"matches": matches}


# ---- view
@command("view.fit", "Fit the whole graph in the view.", title="Fit to view", shortcut="F")
def view_fit(win):
    win.view.fit()
    return _zoom(win)


@command("view.resetZoom", "Reset zoom to 100%.")
def view_reset_zoom(win):
    win.view.reset_zoom()
    return _zoom(win)


@command("view.zoom", "Zoom with real wheel events on the canvas; positive steps zoom in, negative out.",
         {"steps": {"type": "integer"}}, required=("steps",))
def view_zoom(win, steps):
    vp = win.view.viewport()
    c = vp.rect().center()
    ev = QWheelEvent(QPointF(c), QPointF(vp.mapToGlobal(c)), QPoint(0, 0), QPoint(0, 120 if steps > 0 else -120),
                     Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)
    for _ in range(abs(steps)):
        QApplication.sendEvent(vp, ev)
    return _zoom(win)


@command("view.resetLayout", "Restore the default window and dock layout.", title="Reset layout")
def view_reset_layout(win):
    win.reset_layout()


# ---- code panel
@command("code.setDialect", "Choose the code dialect.", {"value": {"type": "string", "enum": ["cpp", "angelscript", "verse"]}},
         required=("value",))
def code_set_dialect(win, value):
    _pick_value(win.code_panel.combo, value, "dialect")
    return {"dialect": value}


@command("code.setStyle", "Choose the brace style for C++/AngelScript.", {"value": {"type": "string", "enum": ["allman", "attached"]}},
         required=("value",))
def code_set_style(win, value):
    _pick_value(win.code_panel.style_combo, value, "style")
    return {"brace_style": value}


@command("code.get", "Return the generated code, dialect, brace style and the line -> node-names map.", mutates=False)
def code_get(win):
    cp = win.code_panel
    return {"dialect": cp.combo.currentData(), "brace_style": cp.style_combo.currentData(),
            "code": cp.edit.toPlainText(), "line_map": {str(k): v for k, v in cp.line_map.items()}}


@command("code.gotoLine", "Put the code cursor on a 0-based line, as a click would; selects that line's node.",
         {"line": {"type": "integer"}}, required=("line",))
def code_goto_line(win, line):
    edit = win.code_panel.edit
    block = edit.document().findBlockByLineNumber(line)
    if not block.isValid():
        raise CommandError("invalid_params", f"line {line} out of range")
    edit.setTextCursor(QTextCursor(block))
    return {"selected": _selected(win)}


@command("code.copy", "Copy the generated code to the clipboard (the Copy button).")
def code_copy(win):
    win.code_panel.copy()


# ---- files
@command("file.exportPng", "Export the graph as a PNG file.", {"path": PATH}, required=("path",), title="Export PNG...",
         shortcut="Ctrl+E")
def file_export_png(win, path):
    path = _path(path)
    if not win.export_png(path):
        raise CommandError("failed", f"could not write {path}")
    return {"saved": True, "path": path}


@command("file.exportSvg", "Export the graph as an SVG file.", {"path": PATH}, required=("path",), title="Export SVG...")
def file_export_svg(win, path):
    path = _path(path)
    if not win.export_svg(path):
        raise CommandError("failed", f"could not write {path}")
    return {"saved": True, "path": path}


# ---- app
@command("ui.state", "Observable app state: counts, selection, zoom, status, compiler lines, details, code, undo state.",
         mutates=False)
def ui_state(win):
    return _state(win)


@command("ui.screenshot", "Capture the window, canvas or code panel; saves a PNG to `path` or returns it base64-encoded.",
         {"target": {"type": "string", "enum": ["window", "canvas", "code"]}, "path": PATH}, mutates=False)
def ui_screenshot(win, target="window", path=None):
    pm = {"window": win, "canvas": win.view, "code": win.code_panel}[target].grab()
    if path is not None:
        path = _path(path)
        if not pm.save(path):
            raise CommandError("failed", f"could not write {path}")
        return {"path": path}
    data = QByteArray()
    buf = QBuffer(data)
    buf.open(QIODevice.WriteOnly)
    pm.save(buf, "PNG")
    return {"png_base64": base64.b64encode(bytes(data)).decode(), "width": pm.width(), "height": pm.height()}


@command("app.quit", "Quit the app.", title="Quit")
def app_quit(win):
    QTimer.singleShot(0, lambda: (win.close(), QApplication.quit()))
