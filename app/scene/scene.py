from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QGraphicsScene

from app.blueprint.links import resolve_links
from app.scene.node_item import NodeItem
from app.scene.wire_item import WireItem


class GraphScene(QGraphicsScene):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setBackgroundBrush(QColor("#222"))
        self.graph = None

    def load_graph(self, graph):
        self.clear()
        self.graph = graph
        items = {}
        for node in graph.nodes:
            item = NodeItem(node)
            self.addItem(item)
            items[node.name] = item
        for e in resolve_links(graph):
            src = items[e.src_node.name].pin_items.get(id(e.src_pin))
            dst = items[e.dst_node.name].pin_items.get(id(e.dst_pin))
            if src and dst:
                self.addItem(WireItem(src, dst))

    def render_png(self, path, scale=2, margin=40):
        src = self.itemsBoundingRect().adjusted(-margin, -margin, margin, margin)
        if src.isEmpty():
            src = QRectF(0, 0, 200, 100)
        img = QImage(int(src.width() * scale), int(src.height() * scale), QImage.Format_ARGB32)
        img.fill(QColor("#222"))
        p = QPainter(img)
        p.setRenderHint(QPainter.Antialiasing)
        self.render(p, QRectF(img.rect()), src)
        p.end()
        return img.save(str(path))
