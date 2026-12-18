from fx import bp_text  # noqa: F401
import pytest
from PySide6.QtCore import QSettings, QtMsgType, qInstallMessageHandler
from app import theme
from app.ui.main_window import MainWindow


@pytest.fixture
def qt_msgs():
    msgs = []
    old = qInstallMessageHandler(lambda t, c, m: msgs.append((t, m)))
    yield msgs
    qInstallMessageHandler(old)


@pytest.mark.parametrize("tid", list(theme.themes()))
def test_qss_parses_cleanly_and_theme_renders(qtbot, qt_msgs, bp_text, tid):
    w = MainWindow()
    qtbot.addWidget(w)
    w.show()
    theme.set_theme(tid)
    w.text.setPlainText(bp_text)
    w.render()
    w.grab()
    bad = [m for t, m in qt_msgs if "stylesheet" in m.lower() or "parse" in m.lower()]
    assert bad == []
    assert len(w.node_items()) == 4


def test_settings_are_isolated(qtbot):
    w = MainWindow()
    qtbot.addWidget(w)
    assert "/.config/blueprint-viewer" not in w.settings.fileName(), w.settings.fileName()
    assert QSettings.defaultFormat() == QSettings.IniFormat
