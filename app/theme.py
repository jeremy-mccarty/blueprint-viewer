"""Theme tokens: flat dotted keys, JSON files in app/themes, runtime switch via bus."""
import json
import sys
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QColor

BASE = {
    "window.bg": "#1e1e1e", "panel.bg": "#252526", "panel.fg": "#dddddd", "panel.border": "#3a3a3a",
    "accent": "#3a7bd5", "accent.fg": "#ffffff", "text.dim": "#888888",
    "input.bg": "#1b1b1b", "input.fg": "#dddddd",
    "font.ui": "Sans Serif", "font.mono": "Monospace", "font.size": 10,
    "canvas.bg": "#222222", "grid.minor": "#282828", "grid.major": "#303030",
    "grid.step_minor": 16, "grid.step_major": 128,
    "node.body": "#444444", "node.border": "#aaaaaa", "node.border_selected": "#ffffff",
    "node.text": "#ffffff", "node.text_dim": "#999999", "node.radius": 6,
    "node.header_h": 34, "node.row_h": 26, "node.font": "Sans Serif", "node.font_size": 9,
    "node.shadow": "#80000000", "header.text": "#ffffff",
    "header.event": "#3C1E1E", "header.function": "#1E3C5C", "header.pure": "#1E4A2E",
    "header.variable": "#1E3C1E", "header.macro": "#3C1E3C", "header.flow": "#4A4A4A",
    "header.material": "#2E4A3C", "header.struct": "#1E6C70", "header.default": "#2A2A2A",
    "pin.exec": "#FFFFFF", "pin.bool": "#E81828", "pin.int": "#0099FF", "pin.float": "#31D843",
    "pin.real": "#31D843", "pin.string": "#FFB000", "pin.name": "#CC66FF", "pin.text": "#E070B0",
    "pin.object": "#00CCFF", "pin.struct": "#FFD700", "pin.vector": "#FFC107", "pin.byte": "#006B5C",
    "pin.default": "#00CCFF", "wire.width": 2, "wire.exec_width": 3,
    "pin.class": "#5800BF", "pin.int64": "#A8E85C", "pin.rotator": "#9DB1FB", "pin.transform": "#FF7000",
    "pin.interface": "#EEFFC7", "pin.delegate": "#FF3838", "pin.material": "#FFFFFF", "pin.wildcard": "#808080",
    "pin.glow": 0, "canvas.watermark": 0, "grid.axis": "", "header.horizontal": 0, "node.comment_bubble": "#C8D8D8D8",
    "node.subtitle": "#B0B0B0", "overlay.text": "#14FFFFFF",
    "pin.inset": 16, "hover": "#3A3A3A", "primary": "#0F6FDA", "panel.alt": "#2A2A2A", "tab.accent": "#0A84FF",
    # optional visuals (0 = off)
    "header.gradient": 0, "shadow.dx": 0, "shadow.dy": 0, "shadow.blur": 0, "select.glow": 0,
    "hover.color": "#ffffff", "pin.shape": "circle", "pin.hollow": 1, "wire.glow": 0, "wire.glow_width": 6,
    # code panel (Visual Studio 2022 Dark)
    "syntax.keyword": "#569CD6",
    "syntax.control": "#D8A0DF",
    "syntax.type": "#4EC9B0",
    "syntax.function": "#DCDCAA",
    "syntax.string": "#D69D85",
    "syntax.number": "#B5CEA8",
    "syntax.comment": "#57A64A",
    "syntax.macro": "#BD63C5",
    "syntax.enum": "#B8D7A3",
    "syntax.bracket.0": "#FFD700",
    "syntax.bracket.1": "#DA70D6",
    "syntax.bracket.2": "#179FFF",
    "code.fg": "#D4D4D4",
    "code.bg": "#1E1E1E",
    "comment.fill": "#266EA8FF", "comment.border": "#806EA8FF", "comment.text": "#EAF2FF", "comment.title_h": 26,
}

THEMES_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).parent.parent)) / "app" / "themes"
if not THEMES_DIR.exists():
    THEMES_DIR = Path(__file__).parent / "themes"


@dataclass(frozen=True)
class Theme:
    name: str
    tokens: dict

    def get(self, key):
        return self.tokens[key]

    def color(self, key) -> QColor:
        return QColor(self.tokens[key])

    def header_for(self, kind) -> QColor:
        return QColor(self.tokens.get("header." + kind, self.tokens["header.default"]))

    def pin_color(self, category) -> QColor:
        return QColor(self.tokens.get("pin." + category, self.tokens["pin.default"]))


class ThemeBus(QObject):
    changed = Signal(object)


bus = ThemeBus()
_themes: dict = {}
_current: Theme | None = None


def load_themes(directory=None) -> dict:
    out = {}
    for f in sorted(Path(directory or THEMES_DIR).glob("*.json")):
        data = json.loads(f.read_text())
        out[f.stem] = Theme(data.get("name", f.stem), {**BASE, **data.get("tokens", {})})
    return out


def themes() -> dict:
    global _themes
    if not _themes:
        _themes = load_themes() or {"base": Theme("Base", dict(BASE))}
    return _themes


def current() -> Theme:
    global _current
    if _current is None:
        t = themes()
        _current = t.get("editor") or next(iter(t.values()))
    return _current


def set_theme(name):
    global _current
    _current = themes()[name]
    bus.changed.emit(_current)


def current_id() -> str:
    return next(k for k, v in themes().items() if v is current())


def families(spec) -> list:
    return [f.strip() for f in str(spec).split(",") if f.strip()]


def palette(t: Theme):
    from PySide6.QtGui import QPalette
    pal = QPalette()
    for role, key in ((QPalette.Window, "window.bg"), (QPalette.Base, "input.bg"), (QPalette.AlternateBase, "panel.alt"),
                      (QPalette.Button, "panel.bg"), (QPalette.WindowText, "panel.fg"), (QPalette.Text, "input.fg"),
                      (QPalette.ButtonText, "panel.fg"), (QPalette.ToolTipBase, "panel.bg"), (QPalette.ToolTipText, "panel.fg"),
                      (QPalette.Highlight, "accent"), (QPalette.HighlightedText, "accent.fg"),
                      (QPalette.PlaceholderText, "text.dim")):
        pal.setColor(role, t.color(key))
    return pal


def build_qss(t: Theme) -> str:
    g = t.get
    ui = ", ".join(f'"{f}"' for f in families(g("font.ui")))
    mono = ", ".join(f'"{f}"' for f in families(g("font.mono")))
    r = int(g("node.radius") and min(3, int(g("node.radius"))))
    return f"""
QMainWindow, QDialog {{ background: {g('window.bg')}; }}
QWidget {{ color: {g('panel.fg')}; font-family: {ui}; font-size: {g('font.size')}pt; }}
QMainWindow::separator {{ background: {g('panel.border')}; width: 1px; height: 1px; }}
QSplitter::handle {{ background: {g('panel.border')}; }}
QDockWidget, QMenuBar, QMenu, QToolBar, QStatusBar {{ background: {g('panel.bg')}; color: {g('panel.fg')}; }}
QDockWidget {{ border: 1px solid {g('panel.border')}; }}
QDockWidget::title {{ background: {g('window.bg')}; padding: 6px 8px; border-bottom: 2px solid {g('tab.accent')}; }}
QMenuBar {{ background: {g('window.bg')}; }}
QMenu {{ border: 1px solid {g('panel.border')}; }}
QMenu::item {{ padding: 4px 22px; }}
QMenu::item:selected, QMenuBar::item:selected {{ background: {g('hover')}; color: {g('panel.fg')}; }}
QToolBar {{ border: none; border-bottom: 1px solid {g('panel.border')}; padding: 2px; spacing: 4px; }}
QToolButton {{ background: transparent; border: 1px solid transparent; border-radius: {r}px; padding: 3px 8px; }}
QToolButton:hover {{ background: {g('hover')}; }}
QToolButton:pressed, QToolButton:checked {{ background: {g('input.bg')}; }}
QStatusBar {{ background: {g('window.bg')}; border-top: 1px solid {g('panel.border')}; }}
QStatusBar QLabel {{ color: {g('text.dim')}; padding: 0 8px; }}
QPlainTextEdit, QTextEdit, QListWidget, QTableWidget, QTreeWidget {{ background: {g('input.bg')}; color: {g('input.fg')};
  border: 1px solid {g('panel.border')}; font-family: {mono}; selection-background-color: {g('accent')};
  selection-color: {g('accent.fg')}; alternate-background-color: {g('panel.alt')}; }}
QLineEdit, QComboBox {{ background: {g('input.bg')}; color: {g('input.fg')}; border: 1px solid {g('panel.border')};
  border-radius: {r}px; padding: 3px 6px; selection-background-color: {g('accent')}; }}
QLineEdit:focus, QComboBox:focus {{ border: 1px solid {g('tab.accent')}; }}
QComboBox QAbstractItemView {{ background: {g('panel.bg')}; selection-background-color: {g('accent')}; }}
QHeaderView::section {{ background: {g('panel.alt')}; color: {g('text.dim')}; border: none;
  border-right: 1px solid {g('panel.border')}; padding: 3px 6px; }}
QPushButton {{ background: {g('panel.alt')}; border: 1px solid {g('panel.border')}; border-radius: {r}px; padding: 5px 12px; }}
QPushButton:hover {{ background: {g('hover')}; }}
QPushButton:pressed {{ background: {g('input.bg')}; }}
QPushButton[primary="true"] {{ background: {g('primary')}; color: {g('accent.fg')}; border: 1px solid {g('primary')}; }}
QPushButton[primary="true"]:hover {{ background: {g('tab.accent')}; }}
QTabWidget::pane {{ border: none; border-top: 1px solid {g('panel.border')}; }}
QTabBar {{ background: {g('window.bg')}; }}
QTabBar::tab {{ background: {g('window.bg')}; color: {g('text.dim')}; padding: 6px 16px; border-top: 2px solid transparent;
  border-right: 1px solid {g('panel.border')}; }}
QTabBar::tab:selected {{ background: {g('panel.bg')}; color: {g('panel.fg')}; border-top: 2px solid {g('tab.accent')}; }}
QTabBar::tab:hover:!selected {{ background: {g('hover')}; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 0; }}
QScrollBar::handle {{ background: {g('panel.border')}; border-radius: 4px; min-height: 24px; min-width: 24px; }}
QScrollBar::handle:hover {{ background: {g('text.dim')}; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ background: none; border: none; width: 0; height: 0; }}
QToolButton[tabclose="true"] {{ color: {g('text.dim')}; border: none; padding: 0 4px; background: transparent; }}
QToolButton[tabclose="true"]:hover, QToolButton[tabclose="true"]:pressed {{ color: #E05050; background: transparent; }}
QToolTip {{ background: {g('panel.bg')}; color: {g('panel.fg')}; border: 1px solid {g('tab.accent')}; padding: 4px 6px; font-size: {max(8, int(g('font.size')) - 1)}pt; }}
QLabel[crumb="true"] {{ font-size: {int(g('font.size')) + 3}pt; }}
QGraphicsView {{ border: none; }}
QRubberBand {{ border: 1px solid {g('tab.accent')}; background: transparent; }}
"""

