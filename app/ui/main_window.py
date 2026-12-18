from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QAction, QActionGroup, QGuiApplication
from PySide6.QtWidgets import (QDockWidget, QFileDialog, QHBoxLayout, QMainWindow, QPlainTextEdit,
                               QPushButton, QVBoxLayout, QWidget)

from app import theme
from app.blueprint.parser import parse_blueprint_text
from app.ui.code_panel import CodePanel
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
        self.code_panel = CodePanel(self)
        self.addDockWidget(Qt.RightDockWidgetArea, self.code_panel)

        self.settings = QSettings("blueprint-viewer", "app")
        saved = self.settings.value("theme", "")
        if saved in theme.themes():
            theme.set_theme(saved)
        theme.bus.changed.connect(self.apply_theme)

        menu = self.menuBar().addMenu("&File")
        act = QAction("Export PNG...", self)
        act.triggered.connect(lambda: self.export_png())
        menu.addAction(act)
        quit_ = QAction("Quit", self)
        quit_.triggered.connect(self.close)
        menu.addAction(quit_)

        view_menu = self.menuBar().addMenu("&View")
        for dock in (self.input_dock, self.code_panel):
            view_menu.addAction(dock.toggleViewAction())
        theme_menu = view_menu.addMenu("Theme")
        group = QActionGroup(self)
        for tid, th in theme.themes().items():
            a = QAction(th.name, self, checkable=True)
            a.setChecked(th is theme.current())
            a.triggered.connect(lambda _c=False, tid=tid: theme.set_theme(tid))
            group.addAction(a)
            theme_menu.addAction(a)
        self.apply_theme(theme.current())

    def apply_theme(self, th):
        self.setStyleSheet(theme.build_qss(th))
        self.settings.setValue("theme", theme.current_id())
        self.scene.update()
        self.view.viewport().update()

    def render(self):
        graph = parse_blueprint_text(self.text.toPlainText())
        self.scene.load_graph(graph)
        self.graph = graph
        self.code_panel.set_graph(graph)

    def paste_and_render(self):
        self.text.setPlainText(QGuiApplication.clipboard().text())
        self.render()

    def export_png(self, path=None):
        if path is None:
            path, _ = QFileDialog.getSaveFileName(self, "Export PNG", "blueprint.png", "PNG (*.png)")
            if not path:
                return False
        return self.scene.render_png(path)
