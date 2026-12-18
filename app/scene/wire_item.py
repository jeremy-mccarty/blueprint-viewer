from PySide6.QtCore import Qt
from PySide6.QtGui import QPainterPath, QPen, QColor
from PySide6.QtWidgets import QGraphicsPathItem

WIRE_COLORS = {"exec": "#FFFFFF", "bool": "#E81828", "int": "#0099FF", "float": "#31D843",
               "real": "#31D843", "string": "#FFB000", "object": "#00CCFF", "struct": "#FFD700"}


class WireItem(QGraphicsPathItem):
    def __init__(self, src_pin_item, dst_pin_item):
        super().__init__()
        self.src, self.dst = src_pin_item, dst_pin_item
        self.setZValue(-1)
        self.setFlag(QGraphicsPathItem.ItemIsSelectable, False)
        src_pin_item.wires.append(self)
        dst_pin_item.wires.append(self)
        self.update_path()

    def update_path(self):
        p1, p2 = self.src.scene_anchor(), self.dst.scene_anchor()
        dx = max(40, abs(p2.x() - p1.x()) * 0.5)
        path = QPainterPath(p1)
        path.cubicTo(p1.x() + dx, p1.y(), p2.x() - dx, p2.y(), p2.x(), p2.y())
        self.setPath(path)
        cat = self.src.pin.category
        pen = QPen(QColor(WIRE_COLORS.get(cat, "#00CCFF")), 3 if cat == "exec" else 2)
        pen.setCapStyle(Qt.RoundCap)
        self.setPen(pen)
