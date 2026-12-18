from PySide6.QtCore import QTimer
from PySide6.QtGui import QFontDatabase, QGuiApplication
from PySide6.QtWidgets import (QComboBox, QDockWidget, QHBoxLayout, QPlainTextEdit, QPushButton,
                               QVBoxLayout, QWidget)

from app.codegen import dialects, generate


class CodePanel(QDockWidget):
    def __init__(self, parent=None):
        super().__init__("Code", parent)
        self.graph = None
        box = QWidget()
        lay = QVBoxLayout(box)
        row = QHBoxLayout()
        self.combo = QComboBox()
        for key, label in dialects.LABELS.items():
            self.combo.addItem(label, key)
        self.copy_btn = QPushButton("Copy")
        row.addWidget(self.combo, 1)
        row.addWidget(self.copy_btn)
        self.edit = QPlainTextEdit()
        self.edit.setReadOnly(True)
        self.edit.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.edit.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))
        lay.addLayout(row)
        lay.addWidget(self.edit)
        self.setWidget(box)
        self.combo.currentIndexChanged.connect(self.refresh)
        self.copy_btn.clicked.connect(self.copy)

    def set_graph(self, graph):
        self.graph = graph
        self.refresh()

    def refresh(self):
        if self.graph is None:
            self.edit.setPlainText("")
            return
        try:
            text = generate(self.graph, self.combo.currentData())
        except Exception as exc:  # heuristic codegen must never crash the UI
            text = f"// codegen failed: {exc}"
        self.edit.setPlainText(text)

    def copy(self):
        QGuiApplication.clipboard().setText(self.edit.toPlainText())
        self.copy_btn.setText("Copied")
        QTimer.singleShot(1500, lambda: self.copy_btn.setText("Copy"))
