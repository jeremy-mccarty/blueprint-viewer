from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QGuiApplication
from PySide6.QtWidgets import (QDockWidget, QFileDialog, QHBoxLayout, QMainWindow, QPlainTextEdit,
                               QPushButton, QVBoxLayout, QWidget)

from app.blueprint.parser import parse_blueprint_text
from app.scene.scene import GraphScene
from app.scene.view import GraphView


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Blueprint Viewer")
        self.resize(1100, 750)
        self.scene = GraphScene(self)
        self.view = GraphView(self.scene)
        self.setCentralWidget(self.view)

        self.text = QPlainTextEdit()
        self.text.setPlaceholderText("Paste Unreal Blueprint text here")
        self.text.setLineWrapMode(QPlainTextEdit.NoWrap)
        box = QWidget()
        lay = QVBoxLayout(box)
        lay.addWidget(self.text)
        row = QHBoxLayout()
        for label, slot in (("Render", self.render), ("Paste && Render", self.paste_and_render),
                            ("Clear", self.text.clear)):
            b = QPushButton(label)
            b.clicked.connect(slot)
            row.addWidget(b)
        lay.addLayout(row)
        self.input_dock = QDockWidget("Blueprint text", self)
        self.input_dock.setWidget(box)
        self.addDockWidget(Qt.LeftDockWidgetArea, self.input_dock)

        menu = self.menuBar().addMenu("&File")
        act = QAction("Export PNG...", self)
        act.triggered.connect(lambda: self.export_png())
        menu.addAction(act)
        quit_ = QAction("Quit", self)
        quit_.triggered.connect(self.close)
        menu.addAction(quit_)

    def render(self):
        graph = parse_blueprint_text(self.text.toPlainText())
        self.scene.load_graph(graph)
        self.graph = graph

    def paste_and_render(self):
        self.text.setPlainText(QGuiApplication.clipboard().text())
        self.render()

    def export_png(self, path=None):
        if path is None:
            path, _ = QFileDialog.getSaveFileName(self, "Export PNG", "blueprint.png", "PNG (*.png)")
            if not path:
                return False
        return self.scene.render_png(path)
