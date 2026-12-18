from fx import bp_text, FIX  # noqa: F401
import pytest
from PySide6.QtCore import QMimeData, QPoint, QPointF, QRectF, Qt, QUrl
from PySide6.QtGui import QDropEvent
from PySide6.QtTest import QTest
from app.ui.main_window import MainWindow


@pytest.fixture
def win(qtbot, bp_text):
    w = MainWindow()
    qtbot.addWidget(w)
    w.resize(1200, 800)
    w.show()
    w.text.setPlainText(bp_text)
    w.render()
    return w


def it(w, name):
    return [i for i in w.node_items() if i.node.name == name][0]


def center_px(w, item):
    return w.view.mapFromScene(item.sceneBoundingRect().center())


def drag(w, item, dx, dy):
    vp = w.view.viewport()
    p = center_px(w, item)
    QTest.mousePress(vp, Qt.LeftButton, Qt.NoModifier, p)
    for k in range(1, 6):
        QTest.mouseMove(vp, p + QPoint(dx * k // 5, dy * k // 5))
    QTest.mouseRelease(vp, Qt.LeftButton, Qt.NoModifier, p + QPoint(dx, dy))


def wire_start(w, name):
    return [x for x in w.scene.items() if hasattr(x, "src") and x.src.node_item.node.name == name][0].path().pointAtPercent(0)


def test_move_undo_redo(win):
    ev = it(win, "K2Node_Event_0")
    p0 = ev.pos()
    w0 = wire_start(win, "K2Node_Event_0")
    drag(win, ev, 60, 40)
    assert ev.pos() != p0
    p1, w1 = ev.pos(), wire_start(win, "K2Node_Event_0")
    assert w1 != w0
    win.undo_stack.undo()
    assert ev.pos() == p0 and wire_start(win, "K2Node_Event_0") == w0
    win.undo_stack.redo()
    assert ev.pos() == p1 and wire_start(win, "K2Node_Event_0") == w1


def test_group_move_is_one_step(win):
    a, b = it(win, "K2Node_Event_0"), it(win, "K2Node_CallFunction_0")
    pa, pb = a.pos(), b.pos()
    a.setSelected(True); b.setSelected(True)
    drag(win, a, 50, 30)
    assert a.pos() != pa and b.pos() != pb
    assert win.undo_stack.count() == 1
    win.undo_stack.undo()
    assert a.pos() == pa and b.pos() == pb


def test_click_without_move_pushes_nothing(win):
    drag(win, it(win, "K2Node_Event_0"), 0, 0)
    assert win.undo_stack.count() == 0


def test_delete_and_undo_restores_nodes_and_wires(win):
    from app.scene.wire_item import WireItem
    wires = lambda: [i for i in win.scene.items() if isinstance(i, WireItem)]
    n0 = len(win.graph.nodes)
    it(win, "K2Node_CallFunction_0").setSelected(True)
    win.delete_selected()
    assert len(win.node_items()) == 3 and len(win.graph.nodes) == n0 - 1
    assert len(wires()) == 1                     # only VariableGet->Branch survives
    win.undo_stack.undo()
    assert len(win.node_items()) == 4 and len(win.graph.nodes) == n0
    assert len(wires()) == 3
    assert [n.name for n in win.graph.nodes].index("K2Node_CallFunction_0") == 1  # original order
    win.undo_stack.redo()
    assert len(win.node_items()) == 3


def test_delete_updates_code_panel_and_undo_restores(win):
    before = win.code_panel.edit.toPlainText()
    it(win, "K2Node_CallFunction_0").setSelected(True)
    win.delete_selected()
    assert "PrintString" not in win.code_panel.edit.toPlainText()
    win.undo_stack.undo()
    assert win.code_panel.edit.toPlainText() == before


def test_delete_nothing_selected(win):
    win.delete_selected()
    assert win.undo_stack.count() == 0


def test_edit_menu_text_and_shortcuts(win):
    menu = [m for m in win.menuBar().findChildren(type(win.menuBar().addMenu("x"))) if m.title().replace("&", "") == "Edit"][0]
    undo = [a for a in menu.actions() if a.text().startswith("Undo")][0]
    redo = [a for a in menu.actions() if a.text().startswith("Redo")][0]
    assert not undo.isEnabled()
    drag(win, it(win, "K2Node_Event_0"), 40, 0)
    assert undo.isEnabled() and "Move 1 node" in undo.text()
    undo.trigger()
    assert redo.isEnabled() and "Move 1 node" in redo.text()
    keys = {s.toString() for a in (undo, redo) for s in a.shortcuts()}
    assert {"Ctrl+Z", "Ctrl+Shift+Z", "Ctrl+Y"} <= keys


def test_rerender_clears_undo(win, bp_text):
    drag(win, it(win, "K2Node_Event_0"), 40, 0)
    win.render()
    assert win.undo_stack.count() == 0


# ---- selection
def test_rubber_band_selects_only_enclosed(win):
    ev, fn = it(win, "K2Node_Event_0"), it(win, "K2Node_CallFunction_0")
    vp = win.view.viewport()
    r = win.view.mapFromScene(ev.sceneBoundingRect()).boundingRect().adjusted(-8, -8, 8, 8)
    start, end = r.topLeft(), r.bottomRight()
    assert win.view.itemAt(start) is None  # starts on empty canvas
    QTest.mousePress(vp, Qt.LeftButton, Qt.NoModifier, start)
    for k in range(1, 6):
        QTest.mouseMove(vp, start + (end - start) * k / 5)
    QTest.mouseRelease(vp, Qt.LeftButton, Qt.NoModifier, end)
    assert {i.node.name for i in win.node_items() if i.isSelected()} == {"K2Node_Event_0"}


def test_ctrl_a_selects_all_and_details_count(win):
    acts = [a for a in win.findChildren(type(win.delete_action)) if "Ctrl+A" in [s.toString() for s in a.shortcuts()]]
    assert acts
    acts[0].trigger()
    assert all(i.isSelected() for i in win.node_items())
    assert "4 nodes selected" in win.details.summary.text()
    assert win.details.table.rowCount() == 0


def test_shift_rubber_band_adds(win):
    it(win, "K2Node_VariableGet_0").setSelected(True)
    ev = it(win, "K2Node_Event_0")
    vp = win.view.viewport()
    r = win.view.mapFromScene(ev.sceneBoundingRect()).boundingRect().adjusted(-8, -8, 8, 8)
    QTest.mousePress(vp, Qt.LeftButton, Qt.ShiftModifier, r.topLeft())
    QTest.mouseMove(vp, r.center())
    QTest.mouseMove(vp, r.bottomRight())
    QTest.mouseRelease(vp, Qt.LeftButton, Qt.ShiftModifier, r.bottomRight())
    assert {i.node.name for i in win.node_items() if i.isSelected()} == {"K2Node_Event_0", "K2Node_VariableGet_0"}


# ---- drop
def mime_file(path):
    m = QMimeData()
    m.setUrls([QUrl.fromLocalFile(str(path))])
    return m


def errors(w):
    return [w.compiler.list.item(i).text() for i in range(w.compiler.list.count())]


def test_drop_text_file_renders(qtbot):
    w = MainWindow(); qtbot.addWidget(w)
    w.load_dropped(mime_file(FIX / "logic_bp.txt"))
    assert w.text.toPlainText() == (FIX / "logic_bp.txt").read_text()
    assert len(w.node_items()) == 7


def test_drop_plain_text(qtbot, bp_text):
    w = MainWindow(); qtbot.addWidget(w)
    m = QMimeData(); m.setText(bp_text)
    w.load_dropped(m)
    assert len(w.node_items()) == 4


def test_drop_via_real_drop_event(qtbot, bp_text):
    w = MainWindow(); qtbot.addWidget(w); w.show()
    m = mime_file(FIX / "sample_bp.txt")
    ev = QDropEvent(QPointF(50, 50), Qt.CopyAction, m, Qt.LeftButton, Qt.NoModifier)
    w.view.dropEvent(ev)
    assert len(w.node_items()) == 4


def test_drop_binary_rejected(qtbot, tmp_path):
    f = tmp_path / "x.bin"; f.write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00" + bytes(range(256)) * 4)
    w = MainWindow(); qtbot.addWidget(w)
    w.text.setPlainText("keep")
    w.load_dropped(mime_file(f))
    assert errors(w)[0].startswith("Error") and "binary" in errors(w)[0]
    assert w.text.toPlainText() == "keep" and w.node_items() == []


def test_drop_oversize_rejected(qtbot, tmp_path):
    f = tmp_path / "big.txt"
    with open(f, "wb") as fh:
        fh.truncate(5 * 1024 * 1024 + 10)
    w = MainWindow(); qtbot.addWidget(w)
    w.load_dropped(mime_file(f))
    assert "larger than 5 MB" in errors(w)[0]


def test_drop_missing_dir_remote_and_empty(qtbot, tmp_path):
    w = MainWindow(); qtbot.addWidget(w)
    w.load_dropped(mime_file(tmp_path))  # directory
    assert errors(w)[0].startswith("Error")
    m = QMimeData(); m.setUrls([QUrl("http://example.com/x.txt")])
    w.load_dropped(m)
    assert errors(w)[0].startswith("Error")
    w.load_dropped(QMimeData())
    assert errors(w)[0].startswith("Error")
    m = mime_file(tmp_path / "nope.txt")
    w.load_dropped(m)
    assert errors(w)[0].startswith("Error")


def test_drop_utf16_file(qtbot, tmp_path, bp_text):
    f = tmp_path / "u.txt"; f.write_bytes(b"\xff\xfe" + bp_text.encode("utf-16-le"))
    w = MainWindow(); qtbot.addWidget(w)
    w.load_dropped(mime_file(f))
    assert len(w.node_items()) == 4


# ---- empty state
def test_empty_state_changes_with_graph(qtbot, bp_text):
    w = MainWindow(); qtbot.addWidget(w); w.show()
    assert not w.scene.has_graph()
    empty_img = w.view.viewport().grab().toImage()
    w.text.setPlainText(bp_text); w.render()
    assert w.scene.has_graph()
    assert w.view.viewport().grab().toImage() != empty_img
    w.text.setPlainText(""); w.render()
    assert not w.scene.has_graph()
