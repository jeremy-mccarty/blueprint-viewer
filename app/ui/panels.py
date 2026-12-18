from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QDockWidget, QHeaderView, QLabel, QListWidget, QListWidgetItem, QTableWidget, QTableWidgetItem,
                               QVBoxLayout, QWidget)

from app.blueprint.links import resolve_links, unresolved
from app.blueprint.titles import node_title


class DetailsPanel(QDockWidget):
    """Properties of the selected node: class, name, position, pins."""

    def __init__(self, parent=None):
        super().__init__("Details", parent)
        box = QWidget()
        lay = QVBoxLayout(box)
        self.summary = QLabel("Select a node to see its details.")
        self.summary.setWordWrap(True)
        self.summary.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Pin", "Type", "Default", "Links"])
        hdr = self.table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.Stretch)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(2, QHeaderView.Stretch)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.table.setTextElideMode(Qt.ElideRight)
        self.table.setWordWrap(False)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        lay.addWidget(self.summary)
        lay.addWidget(self.table)
        self.setWidget(box)

    def show_node(self, node, graph=None, count=None):
        self.table.setRowCount(0)
        if count and count > 1:
            self.summary.setText(f"{count} nodes selected")
            return
        if node is None:
            self.summary.setText("Select a node to see its details.")
            return
        self.summary.setText(f"<b>{node_title(node)}</b><br>Class: {node.class_name}<br>Name: {node.name}"
                             f"<br>Position: {node.x}, {node.y}" + (f"<br>{node.subtitle}" if node.subtitle else ""))
        for pin in node.pins:
            row = self.table.rowCount()
            self.table.insertRow(row)
            arrow = "out" if pin.direction == "EGPD_Output" else "in"
            vals = [f"{pin.name} ({arrow})" + (" [hidden]" if pin.hidden else ""), pin.category,
                    pin.default_value, str(len(pin.pending_links))]
            for c, v in enumerate(vals):
                self.table.setItem(row, c, QTableWidgetItem(v))


class CompilerPanel(QDockWidget):
    """Parse results, shown like UE's Compiler Results."""

    def __init__(self, parent=None):
        super().__init__("Compiler Results", parent)
        self.list = QListWidget()
        self.setWidget(self.list)

    def add(self, text, color=None):
        item = QListWidgetItem(text)
        if color:
            item.setForeground(QColor(color))
        self.list.addItem(item)

    def show_results(self, graph, source_text, blocks):
        self.list.clear()
        warnings = 0
        skipped = blocks - len(graph.nodes)
        if skipped > 0:
            warnings += 1
            self.add(f"Warning: {skipped} object block(s) skipped (unsupported node class).", "#E5A00D")
        for node, pin, link in unresolved(graph):
            warnings += 1
            self.add(f"Warning: [{node_title(node)}] pin '{pin.name}' links to unknown target: {link}", "#E5A00D")
        for node in graph.nodes:
            if not node.pins and node.class_name != "Comment":
                warnings += 1
                self.add(f"Warning: [{node_title(node)}] has no pins.", "#E5A00D")
        if not graph.nodes:
            self.add("Error: no nodes found. Paste text starting with 'Begin Object Class='.", "#E05050")
            return
        self.add(f"Compile complete: {len(graph.nodes)} nodes, {len(resolve_links(graph))} wires, "
                 f"{warnings} warning(s).", "#5CC85C" if not warnings else "#E5A00D")
