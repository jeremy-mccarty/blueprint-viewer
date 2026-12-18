from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPolygonF
from PySide6.QtWidgets import QGraphicsItem

from app.scene import layout
from app import theme


class PinItem(QGraphicsItem):
    def __init__(self, pin, node_item, side, row):
        super().__init__(node_item)
        self.pin, self.node_item, self.side, self.row = pin, node_item, side, row
        self.wires = []
        r = layout.PIN_R
        w = node_item.size[0]
        cx = 0 if side == "left" else w
        hh, rh = layout.metrics()
        cy = hh + layout.PAD + row * rh + rh / 2
        self.setPos(cx, cy)
        self._rect = QRectF(-r - 2, -r - 2, 2 * r + 4, 2 * r + 4)

    def boundingRect(self):
        return self._rect

    def scene_anchor(self) -> QPointF:
        return self.mapToScene(0, 0)

    def paint(self, painter, option, widget=None):
        r = layout.PIN_R
        col = theme.current().pin_color(self.pin.category)
        painter.setPen(col)
        painter.setBrush(col if self.wires else Qt.NoBrush)
        if self.pin.category == "exec":
            painter.drawPolygon(QPolygonF([QPointF(-r, -r), QPointF(r, 0), QPointF(-r, r)]))
        else:
            painter.drawEllipse(QPointF(0, 0), r - 1, r - 1)
