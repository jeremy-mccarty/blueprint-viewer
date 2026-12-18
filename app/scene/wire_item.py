from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainterPath, QPen
from PySide6.QtWidgets import QGraphicsPathItem

from app import theme


class WireItem(QGraphicsPathItem):
    def __init__(self, src_pin_item, dst_pin_item):
        super().__init__()
        self.src, self.dst = src_pin_item, dst_pin_item
        self.hovered = False
        self.setZValue(-1)
        self.setAcceptHoverEvents(True)
        self.setFlag(QGraphicsPathItem.ItemIsSelectable, False)
        src_pin_item.wires.append(self)
        dst_pin_item.wires.append(self)
        self.update_path()

    def hot(self) -> bool:
        return self.hovered or self.src.node_item.hot() or self.dst.node_item.hot()

    def update_path(self):
        p1, p2 = self.src.scene_anchor(), self.dst.scene_anchor()
        dx = max(40, abs(p2.x() - p1.x()) * 0.5)
        path = QPainterPath(p1)
        path.cubicTo(p1.x() + dx, p1.y(), p2.x() - dx, p2.y(), p2.x(), p2.y())
        self.prepareGeometryChange()
        self.setPath(path)
        self.update()

    def boundingRect(self):
        return super().boundingRect().adjusted(-8, -8, 8, 8)

    def paint(self, painter, option, widget=None):
        t = theme.current()
        cat = self.src.pin.category
        color = t.pin_color(cat)
        width = float(t.get("wire.exec_width" if cat == "exec" else "wire.width"))
        if self.hot():
            width *= 1.5
        glow = int(t.get("wire.glow"))
        painter.setRenderHint(painter.RenderHint.Antialiasing)
        painter.setBrush(Qt.NoBrush)
        if glow:
            g = QColor(color)
            g.setAlpha(glow * (2 if self.hot() else 1))
            painter.setPen(QPen(g, float(t.get("wire.glow_width")), Qt.SolidLine, Qt.RoundCap))
            painter.drawPath(self.path())
        pen = QPen(t.color("hover.color") if self.hovered else color, width)
        pen.setCapStyle(Qt.RoundCap)
        painter.setPen(pen)
        painter.drawPath(self.path())

    def hoverEnterEvent(self, event):
        self.hovered = True
        self.update()

    def hoverLeaveEvent(self, event):
        self.hovered = False
        self.update()
