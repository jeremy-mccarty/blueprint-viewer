from fx import bp_text  # noqa: F401
from pathlib import Path
import pytest
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import QApplication
from app.ui.main_window import MainWindow


@pytest.fixture
def win(qtbot):
    w = MainWindow()
    qtbot.addWidget(w)
    w.show()
    return w


def shortcuts(w):
    out = {}
    for a in w.findChildren(QAction):
        for s in a.shortcuts():
            out.setdefault(s.toString(), []).append(a)
    return out


@pytest.mark.parametrize("key", ["Ctrl+F", "Ctrl+Return", "Ctrl+E", "F"])
def test_shortcut_registered(win, key):
    assert key in shortcuts(win), sorted(shortcuts(win))


def test_no_duplicate_shortcut_across_distinct_actions(win):
    for key, acts in shortcuts(win).items():
        assert len({id(a) for a in acts}) == 1, f"{key} bound to multiple actions"


def test_ctrl_return_renders(qtbot, win, bp_text):
    win.text.setPlainText(bp_text)
    act = shortcuts(win)["Ctrl+Return"][0]
    act.trigger()
    assert len(win.node_items()) == 4


def test_ctrl_f_focuses_search(qtbot, win):
    shortcuts(win)["Ctrl+F"][0].trigger()
    assert win.focusWidget() is win.search or win.search.hasFocus()


def test_fit_action_runs(qtbot, win, bp_text):
    win.text.setPlainText(bp_text)
    win.render()
    win.view.scale(5, 5)
    shortcuts(win)["F"][0].trigger()
    vis = win.view.mapToScene(win.view.viewport().rect()).boundingRect()
    assert vis.contains(win.scene.itemsBoundingRect())


def test_window_icon_set_and_asset_exists(win):
    assert (Path(__file__).parents[1] / "assets" / "BlueprintViewer.png").exists()
    assert not win.windowIcon().isNull()
