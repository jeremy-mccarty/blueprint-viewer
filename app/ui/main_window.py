import os
import re
from pathlib import Path

from PySide6.QtCore import QEvent, QSettings, Qt
from PySide6.QtCore import QPointF, QVariantAnimation
from PySide6.QtGui import QKeySequence, QUndoStack, QPainter, QPixmap, QPen, QAction, QIcon, QActionGroup, QGuiApplication
from PySide6.QtWidgets import (QApplication, QToolTip, QDockWidget, QFileDialog, QHBoxLayout, QLabel, QTabWidget, QToolButton, QMainWindow, QLineEdit,
                               QPlainTextEdit, QPushButton, QVBoxLayout, QWidget)

from app import theme
from app.blueprint.titles import node_title
from app.blueprint.parser import parse_blueprint_text
from app.ui.code_panel import CodePanel
from app.services.dropload import read_mime
from app.layout.auto_layout import default_pin_y, layout_graph
from app.scene.comment_item import CommentItem
from app.ui.commands import DeleteCommand, FormatCommand, MoveCommand
from app.ui.panels import CompilerPanel, DetailsPanel
from app.services import recent
from app.services.export import export_svg
from app.scene.node_item import NodeItem
from app.scene.scene import GraphScene
from app.scene.view import GraphView


def search_icon(color) -> QIcon:
    pm = QPixmap(16, 16)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(color, 1.6))
    p.drawEllipse(QPointF(6.5, 6.5), 4.5, 4.5)
    p.drawLine(QPointF(10, 10), QPointF(14, 14))
    p.end()
    return QIcon(pm)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Blueprint Viewer")
        self.resize(1100, 750)
        icon = Path(__file__).resolve().parents[2] / "assets" / "BlueprintViewer.png"
        if icon.exists():
            self.setWindowIcon(QIcon(str(icon)))
        self.scene = GraphScene(self)
        self.view = GraphView(self.scene)
        self.tabs = QTabWidget()
        page = QWidget()
        page_lay = QVBoxLayout(page)
        page_lay.setContentsMargins(0, 0, 0, 0)
        page_lay.setSpacing(0)
        crumbs = QWidget()
        crumb_lay = QHBoxLayout(crumbs)
        crumb_lay.setContentsMargins(8, 4, 8, 4)
        self.back_btn = QToolButton(text="\u25C0")
        self.back_btn.setToolTip("Fit to view")
        self.back_btn.clicked.connect(self.view.fit)
        self.fwd_btn = QToolButton(text="\u25B6")
        self.fwd_btn.setToolTip("Reset zoom to 100%")
        self.fwd_btn.clicked.connect(self.view.reset_zoom)
        self.crumb = QLabel("Blueprint  \u203A  Event Graph")
        self.crumb.setProperty("crumb", True)
        for wdg in (self.back_btn, self.fwd_btn, self.crumb):
            crumb_lay.addWidget(wdg)
        crumb_lay.addStretch(1)
        page_lay.addWidget(crumbs)
        page_lay.addWidget(self.view, 1)
        self.tabs.addTab(page, "Event Graph")
        close = QToolButton(text="\u2715")  # grey x, red on hover (see QSS); single graph so it is cosmetic
        close.setProperty("tabclose", True)
        close.setAutoRaise(True)
        self.tabs.tabBar().setTabButton(0, self.tabs.tabBar().ButtonPosition.RightSide, close)
        self.setTabPosition(Qt.AllDockWidgetAreas, QTabWidget.North)
        self.setCentralWidget(self.tabs)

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
            b.setProperty("primary", label == "Render")
            b.clicked.connect(slot)
            row.addWidget(b)
        lay.addLayout(row)
        self.input_dock = QDockWidget("Blueprint text", self)
        self.input_dock.setWidget(box)
        self.addDockWidget(Qt.LeftDockWidgetArea, self.input_dock)
        self.code_panel = CodePanel(self)
        self.details = DetailsPanel(self)
        self.addDockWidget(Qt.RightDockWidgetArea, self.details)
        self.tabifyDockWidget(self.details, self.code_panel)
        self.details.raise_()
        self.compiler = CompilerPanel(self)
        self.addDockWidget(Qt.BottomDockWidgetArea, self.compiler)
        self.compiler.setMaximumHeight(160)
        self.scene.selectionChanged.connect(self.on_selection)
        self.view.zoom_changed.connect(lambda _z: self.update_status())
        self.status_label = QLabel()
        self.statusBar().addPermanentWidget(self.status_label)
        self.graph = None
        self.undo_stack = QUndoStack(self)
        self.scene.items_moved.connect(lambda moves: self.undo_stack.push(MoveCommand(moves)))
        self.view.mime_dropped.connect(self.load_dropped)
        self.code_panel.node_requested.connect(self.select_node_by_name)
        self.setAcceptDrops(True)

        self.settings = QSettings("blueprint-viewer", "app")
        saved = self.settings.value("theme", "")
        if saved in theme.themes():
            theme.set_theme(saved)
        theme.bus.changed.connect(self.apply_theme)

        menu = self.menuBar().addMenu("&File")
        act = QAction("Export PNG...", self)
        act.setShortcut("Ctrl+E")
        act.triggered.connect(lambda: self.export_png())
        menu.addAction(act)
        svg = QAction("Export SVG...", self)
        svg.triggered.connect(lambda: self.export_svg())
        menu.addAction(svg)
        self.recent_menu = menu.addMenu("Recent")
        self.refresh_recent()
        quit_ = QAction("Quit", self)
        quit_.triggered.connect(self.close)
        menu.addAction(quit_)

        edit = self.menuBar().addMenu("&Edit")
        undo = self.undo_stack.createUndoAction(self, "Undo")
        undo.setShortcut(QKeySequence.Undo)
        redo = self.undo_stack.createRedoAction(self, "Redo")
        redo.setShortcuts(["Ctrl+Shift+Z", "Ctrl+Y"])
        self.delete_action = QAction("Delete selected", self)
        self.delete_action.setShortcut("Delete")
        self.delete_action.triggered.connect(self.delete_selected)
        self.format_action = QAction("Format nodes", self)
        self.format_action.setShortcut("Ctrl+Shift+F")
        self.format_action.setToolTip("Auto-organize nodes (selection if 2+ selected)")
        self.format_action.triggered.connect(self.format_nodes)
        select_all = QAction("Select all nodes", self)
        select_all.setShortcut("Ctrl+A")
        select_all.triggered.connect(self.select_all_nodes)
        paste = QAction("Paste && render", self)
        paste.setShortcut("Ctrl+V")
        paste.triggered.connect(self.paste_and_render)
        for a in (undo, redo, None, self.delete_action, self.format_action, select_all, None, paste):
            edit.addSeparator() if a is None else edit.addAction(a)
        self.statusBar().showMessage("Pan: middle/right-drag or Space+drag. Select: drag on empty canvas (Shift/Ctrl adds). Delete removes.", 15000)

        view_menu = self.menuBar().addMenu("&View")
        fit = QAction("Fit to view", self)
        fit.setShortcut("F")
        fit.triggered.connect(self.view.fit)
        view_menu.addAction(fit)
        self.auto_clip = QAction("Auto-render clipboard", self, checkable=True)
        self.auto_clip.setChecked(self.settings.value("auto_clipboard", False, type=bool))
        self.auto_clip.toggled.connect(lambda on: self.settings.setValue("auto_clipboard", on))
        view_menu.addAction(self.auto_clip)

        bar = self.addToolBar("Main")
        render = QAction("Render", self)
        render.setShortcuts(["Ctrl+Return", "Ctrl+Enter"])
        render.triggered.connect(self.render)
        bar.addAction(render)
        bar.addAction(fit)
        bar.addAction(self.format_action)
        self.clip_action = QAction("Render clipboard?", self)
        self.clip_action.triggered.connect(self.paste_and_render)
        self.clip_action.setVisible(False)
        bar.addAction(self.clip_action)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search nodes")
        self.search_action = self.search.addAction(QIcon(), QLineEdit.LeadingPosition)
        self.search.setClearButtonEnabled(True)
        self.search.setMaximumWidth(220)
        self.search.textChanged.connect(self.apply_search)
        self.search.returnPressed.connect(self.center_on_match)
        bar.addWidget(self.search)
        focus_search = QAction("Search", self)
        focus_search.setShortcut("Ctrl+F")
        focus_search.triggered.connect(lambda: (self.search.setFocus(), self.search.selectAll()))
        self.addAction(focus_search)
        self._last_clip = ""
        QGuiApplication.clipboard().dataChanged.connect(self.check_clipboard)
        for dock in (self.input_dock, self.details, self.code_panel, self.compiler):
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

        reset = QAction("Reset layout", self)
        reset.triggered.connect(self.reset_layout)
        view_menu.addAction(reset)
        for obj, name in ((self.input_dock, "inputDock"), (self.details, "detailsDock"), (self.code_panel, "codeDock"),
                          (self.compiler, "compilerDock"), (bar, "mainToolBar")):
            obj.setObjectName(name)
        self._default_geometry, self._default_state = self.saveGeometry(), self.saveState()
        combo = self.code_panel.combo
        idx = combo.findData(self.settings.value("dialect", "cpp"))
        combo.setCurrentIndex(max(0, idx))
        combo.currentIndexChanged.connect(lambda _i: self.settings.setValue("dialect", combo.currentData()))
        geo, state = self.settings.value("geometry"), self.settings.value("state")
        if geo:
            self.restoreGeometry(geo)
        if state:
            self.restoreState(state)  # docks, tab order and the active Details/Code tab

    def reset_layout(self):
        self.restoreGeometry(self._default_geometry)
        self.restoreState(self._default_state)
        for dock in (self.input_dock, self.details, self.code_panel, self.compiler):
            dock.show()
        self.details.raise_()

    def closeEvent(self, event):
        self.settings.setValue("geometry", self.saveGeometry())
        self.settings.setValue("state", self.saveState())
        super().closeEvent(event)

    def apply_theme(self, th):
        app = QApplication.instance()
        if app and app.style().objectName().lower() != "fusion":
            app.setStyle("Fusion")  # once; palette below is per-window so other windows stay cheap
        QToolTip.setPalette(theme.palette(th))  # cheap and global; QSS rule below styles window-parented tips
        self.setPalette(theme.palette(th))
        self.setStyleSheet(theme.build_qss(th))
        self.search_action.setIcon(search_icon(th.color("text.dim")))
        self.update_status()
        self.settings.setValue("theme", theme.current_id())
        self.scene.update()
        self.view.viewport().update()

    def select_node_by_name(self, name):
        item = next((i for i in self.node_items() if i.node.name == name), None)
        if item is None or item.isSelected() and len(self.scene.selectedItems()) == 1:
            return
        self.scene.clearSelection()  # selection handler below skips re-highlighting the code
        self._from_code = True
        item.setSelected(True)
        self._from_code = False
        self.view.centerOn(item)

    def after_edit(self):
        """Model changed by undo/redo/delete: refresh code panel, counts."""
        if self.graph:
            self.code_panel.set_graph(self.graph)
        self.update_status()

    def format_nodes(self):
        """Auto-layout all nodes, or just the selection when 2+ nodes are selected. One undo step."""
        items = {i.node.name: i for i in self.node_items()}
        if not items or not self.graph:
            return
        sel = [i for i in self.scene.selectedItems() if isinstance(i, NodeItem)]
        only = {i.node.name for i in sel} if len(sel) >= 2 else None

        def pin_y(node, pin):
            item = items.get(node.name)
            pi = item.pin_items.get(id(pin)) if item else None
            return pi.pos().y() if pi else default_pin_y(node, pin)
        result = layout_graph(self.graph, {n: i.size for n, i in items.items()}, pin_y, only)
        if only is not None and result.positions:  # selection: keep its top-left where it was
            ox = min(items[n].pos().x() for n in only)
            oy = min(items[n].pos().y() for n in only)
            dx = ox - min(x for x, _ in result.positions.values())
            dy = oy - min(y for _, y in result.positions.values())
            result.positions = {n: (x + dx, y + dy) for n, (x, y) in result.positions.items()}
        moves = [(items[n], items[n].pos(), QPointF(x, y)) for n, (x, y) in result.positions.items()
                 if n in items and items[n].pos() != QPointF(x, y)]
        comp = {i.node.name: i for i in self.scene.items() if isinstance(i, CommentItem)}
        comments = [(comp[n], (comp[n].pos().x(), comp[n].pos().y(), *comp[n].size), r)
                    for n, r in result.comments.items() if n in comp]
        count = len(result.positions)
        if not moves and not comments:
            self.statusBar().showMessage(f"Formatted {count} nodes (already tidy)", 5000)
            return

        def apply(t):
            for item, old, new in moves:
                item.setPos(old + (new - old) * t)
            for item, old, new in comments:
                item.set_rect(*(o + (n - o) * t for o, n in zip(old, new)))

        def finish():
            apply(1.0)
            self.undo_stack.push(FormatCommand(moves, comments))
            if only is None:
                self.view.fit()
            self.statusBar().showMessage(f"Formatted {count} nodes", 5000)
        if os.environ.get("BV_NO_ANIM") or os.environ.get("QT_QPA_PLATFORM") == "offscreen":
            return finish()
        anim = QVariantAnimation(self)
        anim.setDuration(200)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.valueChanged.connect(lambda v: apply(float(v)))
        anim.finished.connect(finish)
        self._format_anim = anim
        anim.start()

    def delete_selected(self):
        items = [i for i in self.scene.selectedItems() if hasattr(i, "node")]
        if items:
            self.undo_stack.push(DeleteCommand(self, items))

    def select_all_nodes(self):
        for i in self.node_items():
            i.setSelected(True)

    def load_dropped(self, mime):
        text, err = read_mime(mime)
        if err:
            self.compiler.list.clear()
            self.compiler.add("Error: " + err, "#E05050")
            self.compiler.show()
            self.compiler.raise_()
            return
        self.text.setPlainText(text)
        self.render()

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls() or event.mimeData().hasText():
            event.acceptProposedAction()

    def dropEvent(self, event):
        event.acceptProposedAction()
        self.load_dropped(event.mimeData())

    def on_selection(self):
        sel = [i for i in self.scene.selectedItems() if isinstance(i, NodeItem)]
        self.details.show_node(sel[0].node if len(sel) == 1 else None, count=len(sel))
        if not getattr(self, "_from_code", False):
            self.code_panel.highlight_nodes([i.node.name for i in sel])
        self.update_status()

    def update_status(self):
        g = getattr(self, "graph", None)
        sel = [i.node for i in self.scene.selectedItems() if isinstance(i, NodeItem)]
        parts = [f"{len(g.nodes)} nodes" if g else "no graph", f"Zoom {round(self.view.zoom * 100)}%",
                 f"Theme: {theme.current().name}"]
        if sel:
            parts.append("Selected: " + (node_title(sel[0]) if len(sel) == 1 else f"{len(sel)} nodes"))
        self.status_label.setText("   |   ".join(parts))

    def render(self):
        text = self.text.toPlainText()
        graph = parse_blueprint_text(text)
        self.compiler.show_results(graph, text, len(re.findall(r"(?m)^Begin Object", text)))
        self.scene.load_graph(graph)
        self.undo_stack.clear()
        self.graph = graph
        self.code_panel.set_graph(graph)
        if graph.nodes:
            recent.add(self.settings, self.text.toPlainText())
            self.refresh_recent()
        self.apply_search(self.search.text())
        self.view.fit()
        self.clip_action.setVisible(False)

    def check_clipboard(self):
        text = QGuiApplication.clipboard().text()
        if (text == self._last_clip or "Begin Object" not in text
                or not ("K2Node_" in text or "MaterialGraphNode" in text)):
            return
        self._last_clip = text
        if self.auto_clip.isChecked():
            self.paste_and_render()
        else:
            self.clip_action.setVisible(True)

    def changeEvent(self, event):
        if event.type() == QEvent.ActivationChange and self.isActiveWindow():
            self.check_clipboard()
        super().changeEvent(event)

    def matches(self, item, q):
        n = item.node
        hay = [n.display_name, node_title(n), n.class_name, n.name] + [p.name for p in n.pins]
        return any(q in h.lower() for h in hay)

    def node_items(self):
        return [i for i in self.scene.items() if isinstance(i, NodeItem)]

    def apply_search(self, text):
        q = text.strip().lower()
        for item in self.node_items():
            hit = not q or self.matches(item, q)
            item.setOpacity(1.0 if hit else 0.2)
            item.setSelected(bool(q) and hit)

    def center_on_match(self):
        q = self.search.text().strip().lower()
        hits = sorted((i for i in self.node_items() if q and self.matches(i, q)),
                      key=lambda i: (i.node.y, i.node.x))
        if hits:
            self.view.centerOn(hits[0])

    def paste_and_render(self):
        self.text.setPlainText(QGuiApplication.clipboard().text())
        self.render()

    def refresh_recent(self):
        self.recent_menu.clear()
        for item in recent.load(self.settings):
            act = self.recent_menu.addAction(item["label"][:60])
            act.triggered.connect(lambda _c=False, t=item["text"]: (self.text.setPlainText(t), self.render()))
        self.recent_menu.setEnabled(not self.recent_menu.isEmpty())

    def export_svg(self, path=None):
        if path is None:
            path, _ = QFileDialog.getSaveFileName(self, "Export SVG", "blueprint.svg", "SVG (*.svg)")
            if not path:
                return False
        return export_svg(self.scene, path)

    def export_png(self, path=None):
        if path is None:
            path, _ = QFileDialog.getSaveFileName(self, "Export PNG", "blueprint.png", "PNG (*.png)")
            if not path:
                return False
        return self.scene.render_png(path)
