from fx import bp_text, FIX  # noqa: F401
import pytest
from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QGuiApplication
from app.codegen import generate
from app.scene.node_item import NodeItem
from app.ui.main_window import MainWindow
from app.ui.code_panel import CodePanel


@pytest.fixture(autouse=True)
def isolate(tmp_path):
    QSettings.setPath(QSettings.NativeFormat, QSettings.UserScope, str(tmp_path))
    QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, str(tmp_path))


@pytest.fixture
def win(qtbot, bp_text):
    w = MainWindow()
    qtbot.addWidget(w)
    w.text.setPlainText(bp_text)
    w.render()
    return w


def test_panel_matches_generate_for_each_dialect(win):
    cp = win.code_panel
    assert cp.combo.count() >= 3
    for i in range(cp.combo.count()):
        cp.combo.setCurrentIndex(i)
        assert cp.edit.toPlainText() == generate(win.graph, cp.combo.currentData())


def test_dialect_switch_changes_text(win):
    cp = win.code_panel
    cp.combo.setCurrentIndex(cp.combo.findData("cpp"))
    a = cp.edit.toPlainText()
    cp.combo.setCurrentIndex(cp.combo.findData("verse"))
    assert cp.edit.toPlainText() != a and "{" not in cp.edit.toPlainText()


def test_panel_updates_on_rerender(win):
    win.text.setPlainText("")
    win.render()
    assert win.code_panel.edit.toPlainText().startswith("//")
    assert "BeginPlay" not in win.code_panel.edit.toPlainText()


def test_panel_readonly(win):
    assert win.code_panel.edit.isReadOnly()


def test_copy_button(qtbot, win):
    cp = win.code_panel
    QGuiApplication.clipboard().setText("old")
    qtbot.mouseClick(cp.copy_btn, Qt.LeftButton)
    assert QGuiApplication.clipboard().text() == cp.edit.toPlainText() != "old"
    assert cp.copy_btn.text() == "Copied"
    qtbot.waitUntil(lambda: cp.copy_btn.text() == "Copy", timeout=3000)


def test_panel_toggle_action_in_view_menu(win):
    acts = [a for m in win.menuBar().findChildren(type(win.menuBar().addMenu("x"))) for a in m.actions()]
    assert win.code_panel.toggleViewAction() in acts


def test_panel_without_graph(qtbot):
    p = CodePanel()
    qtbot.addWidget(p)
    p.refresh()
    assert p.edit.toPlainText() == ""


# ---- search
def opacities(win):
    return {i.node.name: i.opacity() for i in win.node_items()}


def test_search_dims_non_matches(win):
    win.search.setText("print")
    op = opacities(win)
    assert op["K2Node_CallFunction_0"] == 1.0
    assert op["K2Node_Event_0"] < 1.0 and op["K2Node_IfThenElse_0"] < 1.0
    sel = {i.node.name for i in win.node_items() if i.isSelected()}
    assert sel == {"K2Node_CallFunction_0"}


def test_search_matches_pin_names_and_class_case_insensitive(win):
    win.search.setText("BREADY")
    assert opacities(win)["K2Node_VariableGet_0"] == 1.0
    win.search.setText("ifthenelse")
    assert opacities(win)["K2Node_IfThenElse_0"] == 1.0


def test_search_clear_restores(win):
    win.search.setText("print")
    win.search.setText("")
    assert set(opacities(win).values()) == {1.0}
    assert not any(i.isSelected() for i in win.node_items())


def test_search_no_match_dims_all(win):
    win.search.setText("zzzzqq")
    assert all(o < 1.0 for o in opacities(win).values())


def test_search_persists_across_render(win):
    win.search.setText("print")
    win.render()
    assert opacities(win)["K2Node_Event_0"] < 1.0


def test_return_centers_on_match(qtbot, win):
    win.show()
    win.search.setText("bready")
    win.search.returnPressed.emit()
    item = [i for i in win.node_items() if i.node.name == "K2Node_VariableGet_0"][0]
    vis = win.view.mapToScene(win.view.viewport().rect()).boundingRect()
    assert vis.intersects(item.sceneBoundingRect())


# ---- clipboard detection
def test_clipboard_detect_shows_action_not_autorender(qtbot, bp_text):
    w = MainWindow()
    qtbot.addWidget(w)
    w.auto_clip.setChecked(False)
    w._last_clip = ""
    QGuiApplication.clipboard().setText(bp_text)
    w.check_clipboard()
    assert w.clip_action.isVisible()
    assert w.node_items() == []


def test_clipboard_non_blueprint_ignored(qtbot):
    w = MainWindow()
    qtbot.addWidget(w)
    QGuiApplication.clipboard().setText("hello world")
    w._last_clip = ""
    w.check_clipboard()
    assert w._last_clip == ""


def test_clipboard_autorender(qtbot, bp_text):
    w = MainWindow()
    qtbot.addWidget(w)
    w.auto_clip.setChecked(True)
    w._last_clip = ""
    QGuiApplication.clipboard().setText(bp_text)
    w.check_clipboard()
    assert len(w.node_items()) == 4
    assert w.text.toPlainText() == bp_text


def test_render_fits_view(qtbot, bp_text):
    w = MainWindow()
    qtbot.addWidget(w)
    w.show()
    w.text.setPlainText(bp_text)
    w.render()
    vis = w.view.mapToScene(w.view.viewport().rect()).boundingRect()
    assert vis.contains(w.scene.itemsBoundingRect())
