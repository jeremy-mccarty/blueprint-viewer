import argparse
import sys

from PySide6.QtWidgets import QApplication

from app.ui.main_window import MainWindow


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m app.main")
    ap.add_argument("--control", action="store_true", help="open the authenticated loopback control channel")
    ap.add_argument("--control-file", help="where to write the discovery file (default: per-user runtime dir)")
    args, qt_args = ap.parse_known_args(sys.argv[1:] if argv is None else argv)
    app = QApplication([sys.argv[0], *qt_args])
    win = MainWindow()
    win.show()
    if args.control:
        from app.agent.control import Control
        ctl = Control(win, args.control_file)  # noqa: F841  (keep a reference)
        print(ctl.path, flush=True)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
