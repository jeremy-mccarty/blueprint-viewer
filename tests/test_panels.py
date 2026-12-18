from fx import bp_text, FIX  # noqa: F401
import pytest
from PySide6.QtWidgets import QApplication
from app.blueprint.parser import parse_blueprint_text
from app.ui.main_window import MainWindow


@pytest.fixture
def win(qtbot):
    w = MainWindow()
    qtbot.addWidget(w)
    w.show()
    return w


def load(w, text):
    w.text.setPlainText(text)
    w.render()


def results(w):
    return [w.compiler.list.item(i).text() for i in range(w.compiler.list.count())]


def item(w, name):
    return [i for i in w.node_items() if i.node.name == name][0]


def test_details_updates_on_selection(win, bp_text):
    load(win, bp_text)
    item(win, "K2Node_CallFunction_0").setSelected(True)
    s = win.details.summary.text()
    assert "K2Node_CallFunction" in s and "K2Node_CallFunction_0" in s and "PrintString" in s
    t = win.details.table
    rows = {t.item(r, 0).text(): [t.item(r, c).text() for c in (1, 2, 3)] for r in range(t.rowCount())}
    assert rows["InString (in)"] == ["string", "Hello", "0"]
    assert rows["then (out)"] == ["exec", "", "1"]
    assert "self (in) [hidden]" in rows
    assert t.rowCount() == 5


def test_details_changes_and_clears(win, bp_text):
    load(win, bp_text)
    item(win, "K2Node_CallFunction_0").setSelected(True)
    item(win, "K2Node_CallFunction_0").setSelected(False)
    item(win, "K2Node_IfThenElse_0").setSelected(True)
    assert "K2Node_IfThenElse_0" in win.details.summary.text()
    assert win.details.table.rowCount() == 4
    item(win, "K2Node_IfThenElse_0").setSelected(False)
    assert win.details.table.rowCount() == 0
    assert "Select a node" in win.details.summary.text()


def test_details_multi_selection_shows_placeholder(win, bp_text):
    load(win, bp_text)
    for i in win.node_items():
        i.setSelected(True)
    assert win.details.table.rowCount() == 0


def test_details_cleared_on_rerender(win, bp_text):
    load(win, bp_text)
    item(win, "K2Node_Event_0").setSelected(True)
    load(win, "")
    assert win.details.table.rowCount() == 0


# ---- compiler results
def test_compiler_warns_unresolved_link(win, bp_text):
    load(win, bp_text)  # fixture has a ghost link K2Node_Ghost_9
    r = results(win)
    assert any("K2Node_Ghost_9 FFFF0009" in x and x.startswith("Warning") for x in r)
    assert "1 warning" in r[-1]


def test_compiler_clean_fixture_has_no_warnings(win):
    for f in ("logic_bp.txt", "cycle_bp.txt", "flow_bp.txt"):
        load(win, (FIX / f).read_text())
        r = results(win)
        assert not [x for x in r if x.startswith(("Warning", "Error"))], (f, r)
        assert r[-1].startswith("Compile complete") and "0 warning" in r[-1]


def test_compiler_unparsed_node_warns(win, bp_text):
    extra = 'Begin Object Class=/Script/Engine.SomethingElse Name="X_0"\nNodePosX=1\nEnd Object\n'
    load(win, bp_text + extra)
    assert any("skipped" in x and x.startswith("Warning") for x in results(win))


def test_compiler_error_on_garbage_and_empty(win):
    load(win, "garbage")
    assert results(win)[0].startswith("Error")
    load(win, "")
    assert results(win)[0].startswith("Error")


def test_compiler_summary_counts(win, bp_text):
    load(win, bp_text)
    assert "4 nodes, 3 wires" in results(win)[-1]


def test_compiler_cleared_between_renders(win, bp_text):
    load(win, bp_text)
    n = len(results(win))
    load(win, bp_text)
    assert len(results(win)) == n


# ---- status + zoom
def test_status_bar_node_count_and_zoom(win, bp_text):
    load(win, bp_text)
    s = win.status_label.text()
    assert "4 nodes" in s and "Zoom" in s and "%" in s


def test_status_updates_on_zoom(qtbot, win, bp_text):
    from test_scene import _wheel
    load(win, bp_text)
    before = win.status_label.text()
    with qtbot.waitSignal(win.view.zoom_changed, timeout=1000):
        _wheel(win.view, 120)
    after = win.status_label.text()
    assert after != before
    assert f"{round(win.view.zoom * 100)}%" in after


def test_zoom_label_level_tracks_zoom(win):
    win.view.reset_zoom()
    assert win.view.zoom_level() == 0
    win.view.scale(2, 2); win.view.zoom = 2.0
    assert win.view.zoom_level() == 4
    win.view.zoom = 0.5
    assert win.view.zoom_level() == -4


def test_reset_zoom_emits_and_status(qtbot, win, bp_text):
    load(win, bp_text)
    with qtbot.waitSignal(win.view.zoom_changed, timeout=1000) as sig:
        win.view.reset_zoom()
    assert sig.args == [1.0] and "Zoom 100%" in win.status_label.text()


def test_status_shows_selection(win, bp_text):
    load(win, bp_text)
    item(win, "K2Node_CallFunction_0").setSelected(True)
    assert "Selected: PrintString" in win.status_label.text()


def test_status_shows_theme(win):
    from app import theme
    win.update_status()
    assert theme.current().name in win.status_label.text()


def test_paint_with_watermark_no_crash(win, bp_text):
    load(win, bp_text)
    win.grab()
    win.view.viewport().repaint()
