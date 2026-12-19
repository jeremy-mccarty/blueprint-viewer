import sys

from PySide6.QtWidgets import QApplication

from app import control
from app.ui.main_window import MainWindow


def main():
    app = QApplication(sys.argv)
    win = MainWindow()
    win.show()
    ctl = control.attach(win)  # noqa: F841  (only when BV_CONTROL is set; keep a reference)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
