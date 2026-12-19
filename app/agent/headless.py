"""An offscreen MainWindow for the CLI and the MCP server: no display, no access to the user's settings."""
import os
import tempfile


def open_window():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ["BV_NO_ANIM"] = "1"
    os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="bv-headless-cfg-")  # QSettings stays out of the real config
    from PySide6.QtWidgets import QApplication

    from app.ui.main_window import MainWindow
    QApplication.instance() or QApplication(["blueprint-viewer"])
    return MainWindow()


def run(win, cmd, params=None) -> dict:
    """Run a registry command, then let Qt settle. Raises registry.CommandError."""
    from PySide6.QtWidgets import QApplication

    from app.agent import registry
    try:
        return registry.run(win, cmd, params)
    finally:
        QApplication.processEvents()
