from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPolygonF
from PySide6.QtWidgets import QGraphicsItem

from app import theme
from app.scene import layout


class PinItem(QGraphicsItem):
    def __init__(self, pin, node_item, side, row):
        super().__init__(node_item)
        self.pin, self.node_item, self.side, self.row = pin, node_item, side, row
        self.wires = []
        r = layout.PIN_R
        w = node_item.size[0]
        cx = 0 if side == "left" else w
        hh, rh = layout.header_height(node_item.node), layout.metrics()[1]
        cy = node_item.size[1] / 2 if layout.is_pill(node_item.node) else hh + layout.PAD + row * rh + rh / 2
        if layout.is_pill(node_item.node):
            cx = w - r - 4
        self.setPos(cx, cy)
        self._rect = QRectF(-r - 2, -r - 2, 2 * r + 4, 2 * r + 4)

    def boundingRect(self):
        return self._rect

    def scene_anchor(self) -> QPointF:
        return self.mapToScene(0, 0)

    def paint(self, painter, option, widget=None):
        t = theme.current()
        r = layout.PIN_R
        col = t.pin_color(self.pin.category)
        glow = int(t.get("pin.glow"))
        if glow:
            gc = type(col)(col)
            gc.setAlpha(glow)
            painter.setPen(Qt.NoPen)
            painter.setBrush(gc)
            painter.drawEllipse(QPointF(0, 0), r + 1.5, r + 1.5)
        painter.setPen(col)
        filled = any(w.scene() for w in self.wires) or not int(t.get("pin.hollow"))
        painter.setBrush(col if filled else Qt.NoBrush)
        if self.pin.category == "exec":
            painter.drawPolygon(QPolygonF([QPointF(-r, -r), QPointF(r, 0), QPointF(-r, r)]))
            return
        shape, d = t.get("pin.shape"), r - 1
        if shape == "diamond":
            painter.drawPolygon(QPolygonF([QPointF(0, -r), QPointF(r, 0), QPointF(0, r), QPointF(-r, 0)]))
        elif shape == "square":
            painter.drawRect(QRectF(-d, -d, 2 * d, 2 * d))
        else:
            painter.drawEllipse(QPointF(0, 0), d, d)
