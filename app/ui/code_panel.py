from PySide6.QtCore import QTimer, Signal
from PySide6.QtGui import QColor, QFontDatabase, QGuiApplication, QTextCursor, QTextFormat
from PySide6.QtWidgets import (QCheckBox, QComboBox, QTextEdit, QDockWidget, QHBoxLayout, QPlainTextEdit, QPushButton,
                               QVBoxLayout, QWidget)

from app import theme
from app.codegen import dialects, fmt
from app.codegen.walker import generate_with_map
from app.ui.syntax import CodeHighlighter


class CodePanel(QDockWidget):
    node_requested = Signal(str)  # user clicked a code line that came from this node

    def __init__(self, parent=None):
        super().__init__("Code", parent)
        self.graph = None
        self.line_map = {}
        self._busy = False
        box = QWidget()
        lay = QVBoxLayout(box)
        row = QHBoxLayout()
        self.combo = QComboBox()
        for key, label in dialects.LABELS.items():
            self.combo.addItem(label, key)
        self.style_combo = QComboBox()  # brace placement for the C-like dialects
        for key, label in dialects.STYLES.items():
            self.style_combo.addItem(label, key)
        self.style_combo.setToolTip("Brace style for C++ / AngelScript")
        self.copy_btn = QPushButton("Copy")
        row.addWidget(self.combo, 1)
        row.addWidget(self.style_combo)
        self.clang = QCheckBox("clang-format")  # optional: only offered when the tool is installed
        self.clang.setToolTip("Format the C++ with clang-format (uses the selected brace style)")
        self.clang.setVisible(fmt.clang_format_path() is not None)
        row.addWidget(self.clang)
        row.addWidget(self.copy_btn)
        self.edit = QPlainTextEdit()
        self.edit.setReadOnly(True)
        self.edit.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.edit.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))
        self.highlighter = CodeHighlighter(self.edit.document(), "cpp")
        theme.bus.changed.connect(self.apply_code_theme)
        self.apply_code_theme()
        lay.addLayout(row)
        lay.addWidget(self.edit)
        self.setWidget(box)
        self.combo.currentIndexChanged.connect(self.refresh)
        self.style_combo.currentIndexChanged.connect(self.refresh)
        self.clang.toggled.connect(self.refresh)
        self.copy_btn.clicked.connect(self.copy)
        self.edit.cursorPositionChanged.connect(self._cursor_moved)

    def apply_code_theme(self):
        t = theme.current()
        self.edit.setStyleSheet(f"QPlainTextEdit {{ background: {t.get('code.bg')}; color: {t.get('code.fg')}; }}")
        self.highlighter.recolor()

    def set_graph(self, graph):
        self.graph = graph
        self.refresh()

    def refresh(self):
        if self.graph is None:
            self.edit.setPlainText("")
            return
        self.highlighter.set_dialect(self.combo.currentData())
        dialects.set_brace_style(self.style_combo.currentData())
        self.style_combo.setEnabled(self.combo.currentData() != "verse")
        try:
            text, self.line_map = generate_with_map(self.graph, self.combo.currentData())
        except Exception as exc:  # heuristic codegen must never crash the UI
            text, self.line_map = f"// codegen failed: {exc}", {}
        if self.clang.isChecked() and self.combo.currentData() == "cpp":
            pretty = fmt.clang_format(text, self.style_combo.currentData())  # None -> keep the built-in formatting
            if pretty is not None:
                if len(pretty.splitlines()) != len(text.splitlines()):
                    self.line_map = {}  # line numbers no longer match the graph
                text = pretty
        self._busy = True
        self.edit.setPlainText(text)
        self._busy = False

    def highlight_nodes(self, names):
        """Highlight (and scroll to) the code lines produced by the given node names."""
        names = set(names)
        sels, first = [], None
        color = QColor(theme.current().get("tab.accent"))
        color.setAlpha(70)
        for line, owners in sorted(self.line_map.items()):
            if names & set(owners):
                cur = QTextCursor(self.edit.document().findBlockByLineNumber(line))
                sel = QTextEdit.ExtraSelection()
                sel.cursor = cur
                sel.format.setBackground(color)
                sel.format.setProperty(QTextFormat.FullWidthSelection, True)
                sels.append(sel)
                first = cur if first is None else first
        self.edit.setExtraSelections(sels)
        if first is not None:
            self._busy = True
            self.edit.setTextCursor(first)
            self.edit.ensureCursorVisible()
            self._busy = False

    def _cursor_moved(self):
        if self._busy:
            return
        owners = self.line_map.get(self.edit.textCursor().blockNumber())
        if owners:
            self.node_requested.emit(owners[0])

    def copy(self):
        QGuiApplication.clipboard().setText(self.edit.toPlainText())
        self.copy_btn.setText("Copied")
        QTimer.singleShot(1500, lambda: self.copy_btn.setText("Copy"))
