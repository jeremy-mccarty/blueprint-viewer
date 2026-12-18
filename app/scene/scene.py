from PySide6.QtCore import QRectF, QLineF, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen

from app import theme
from PySide6.QtWidgets import QGraphicsScene

from app.blueprint.links import resolve_links
from app.scene.comment_item import CommentItem
from app.scene.node_item import NodeItem
from app.scene.wire_item import WireItem


MAX_PIXELS = 16_000_000


class GraphScene(QGraphicsScene):
    items_moved = Signal(list)  # [(item, old_pos, new_pos)] once per drag

    def __init__(self, parent=None):
        super().__init__(parent)
        self.graph = None
        self._press = {}
        self._wires = []
        theme.bus.changed.connect(self._on_theme)

    def movable_selected(self):
        return [i for i in self.selectedItems() if i.flags() & i.GraphicsItemFlag.ItemIsMovable]

    def mousePressEvent(self, event):
        super().mousePressEvent(event)
        self._press = {i: i.pos() for i in self.movable_selected()}

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        moves = [(i, old, i.pos()) for i, old in self._press.items() if i.scene() is self and i.pos() != old]
        self._press = {}
        if moves:
            self.items_moved.emit(moves)

    def select_only(self, items):
        """Replace the selection in one step (single selectionChanged emit)."""
        self.blockSignals(True)
        self.clearSelection()
        for it in items:
            it.setSelected(True)
        self.blockSignals(False)
        self.selectionChanged.emit()

    def dim_except(self, keep):
        """Fade every other wire while a wire/pin is hovered."""
        keep = set(map(id, keep))
        for w in self._wires:
            w.setOpacity(1.0 if id(w) in keep else 0.35)

    def undim(self):
        for w in self._wires:
            w.setOpacity(1.0)

    def connected_component(self, item):
        """All NodeItems reachable through wires from item (upstream + downstream)."""
        seen, stack = {item}, [item]
        while stack:
            cur = stack.pop()
            for pi in cur.pin_items.values():
                for other, _w in pi.linked():
                    if other.node_item not in seen:
                        seen.add(other.node_item)
                        stack.append(other.node_item)
        return seen

    def has_graph(self) -> bool:
        return bool(self.graph and self.graph.nodes)

    def _on_theme(self, _t):
        for item in self.items():
            if isinstance(item, WireItem):
                item.update_path()  # re-reads pen from the theme
        self.update()

    def drawBackground(self, painter, rect):
        t = theme.current()
        painter.fillRect(rect, t.color("canvas.bg"))
        minor, major = int(t.get("grid.step_minor")), int(t.get("grid.step_major"))
        left, top = int(rect.left()) - int(rect.left()) % minor, int(rect.top()) - int(rect.top()) % minor
        for step, key in ((minor, "grid.minor"), (major, "grid.major")):
            lines = []
            x = left - left % step
            while x < rect.right():
                lines.append(QLineF(x, rect.top(), x, rect.bottom()))
                x += step
            y = top - top % step
            while y < rect.bottom():
                lines.append(QLineF(rect.left(), y, rect.right(), y))
                y += step
            painter.setPen(QPen(t.color(key), 0))
            painter.drawLines(lines)
        axis = str(t.get("grid.axis"))
        if axis:
            painter.setPen(QPen(QColor(axis), 2))
            painter.drawLine(QLineF(0, rect.top(), 0, rect.bottom()))
            painter.drawLine(QLineF(rect.left(), 0, rect.right(), 0))

    def load_graph(self, graph):
        self.clear()
        self._wires = []
        self.graph = graph
        items = {}
        for node in graph.nodes:
            if node.class_name == "Comment":
                self.addItem(CommentItem(node))
                continue
            item = NodeItem(node)
            self.addItem(item)
            items[node.name] = item
        for e in resolve_links(graph):
            src = items[e.src_node.name].pin_items.get(id(e.src_pin))
            dst = items[e.dst_node.name].pin_items.get(id(e.dst_pin))
            if src and dst:
                wire = WireItem(src, dst)
                self.addItem(wire)
                self._wires.append(wire)

    def render_png(self, path, scale=2, margin=40):
        src = self.itemsBoundingRect().adjusted(-margin, -margin, margin, margin)
        if src.isEmpty():
            src = QRectF(0, 0, 200, 100)
        scale = min(scale, (MAX_PIXELS / (src.width() * src.height())) ** 0.5)  # cap huge graphs
        img = QImage(int(src.width() * scale), int(src.height() * scale), QImage.Format_ARGB32)
        img.fill(theme.current().color("canvas.bg"))
        p = QPainter(img)
        p.setRenderHint(QPainter.Antialiasing)
        self.render(p, QRectF(img.rect()), src)
        p.end()
        return img.save(str(path))
