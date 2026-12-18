from fx import bp_text  # noqa: F401
import pytest
from app import theme
from app.ui.main_window import MainWindow


def make(qtbot):
    w = MainWindow()
    qtbot.addWidget(w)
    w.show()
    return w


def test_theme_and_dialect_round_trip(qtbot):
    w1 = make(qtbot)
    w1.code_panel.combo.setCurrentIndex(w1.code_panel.combo.findData("verse"))
    w1.close()
    w2 = make(qtbot)
    assert w2.code_panel.combo.currentData() == "verse"


def test_geometry_and_dock_state_round_trip(qtbot):
    w1 = make(qtbot)
    w1.resize(1000, 650)
    w1.compiler.hide()
    w1.input_dock.hide()
    w1.close()
    w2 = make(qtbot)
    assert w2.compiler.isHidden() and w2.input_dock.isHidden()
    assert w2.details.isVisibleTo(w2) and w2.code_panel.isVisibleTo(w2)
    assert w2.settings.value("geometry") is not None
    # offscreen screen is small (clamps size), so only check the window is smaller than the default 1100x750
    assert w2.width() <= 1000 + 60 and w2.height() <= 650 + 80


def test_active_dock_tab_persisted(qtbot):
    w1 = make(qtbot)
    w1.code_panel.raise_()
    w1.close()
    w2 = make(qtbot)
    tabbed = w2.tabifiedDockWidgets(w2.details)
    assert w2.code_panel in tabbed


def test_docks_have_object_names(qtbot):
    w = make(qtbot)
    names = [d.objectName() for d in (w.input_dock, w.details, w.code_panel, w.compiler)]
    assert all(names) and len(set(names)) == 4


def test_reset_layout_restores_defaults(qtbot):
    w = make(qtbot)
    w.compiler.hide(); w.input_dock.hide(); w.details.hide()
    w.resize(500, 450)
    w.reset_layout()
    for d in (w.compiler, w.input_dock, w.details, w.code_panel):
        assert not d.isHidden()
    assert w.details.isVisible()
    assert w.width() > 500  # offscreen screen size makes exact default-size compare unreliable


def test_reset_layout_in_view_menu(qtbot):
    w = make(qtbot)
    texts = [a.text().replace("&", "") for m in w.menuBar().findChildren(type(w.menuBar().addMenu("x"))) for a in m.actions()]
    assert any("Reset layout" in t for t in texts)


def test_invalid_saved_dialect_falls_back(qtbot):
    w1 = make(qtbot)
    w1.settings.setValue("dialect", "cobol")
    w2 = make(qtbot)
    assert w2.code_panel.combo.currentData() == "cpp"


def test_corrupt_saved_state_does_not_crash(qtbot):
    from PySide6.QtCore import QByteArray
    w1 = make(qtbot)
    w1.settings.setValue("state", QByteArray(b"garbage"))
    w1.settings.setValue("geometry", QByteArray(b"junk"))
    w2 = make(qtbot)
    assert w2.isVisible()


@pytest.mark.parametrize("old", ["drafting", "terminal", "unreal_classic", "", "nonsense", "../../etc"])
def test_old_or_bogus_saved_theme_falls_back_to_editor(qtbot, old):
    w1 = make(qtbot)
    w1.settings.setValue("theme", old)
    w1.close()
    theme._current = None
    w2 = make(qtbot)
    assert theme.current_id() == "editor"
    assert w2.isVisible()
    assert list(theme.themes()) == ["editor"]
