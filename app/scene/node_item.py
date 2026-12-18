from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPen
from PySide6.QtWidgets import QGraphicsObject

from app.scene import layout
from app.scene.pin_item import PinItem

HEADERS = {"event": "#3C1E1E", "function": "#1E3C5C", "variable": "#1E3C1E", "macro": "#3C1E3C",
           "default": "#2A2A2A"}


class NodeItem(QGraphicsObject):
    def __init__(self, node):
        super().__init__()
        self.node = node
        self.kind = layout.node_kind(node)
        self.size = layout.node_size(node)
        self.setFlags(QGraphicsObject.ItemIsMovable | QGraphicsObject.ItemIsSelectable
                      | QGraphicsObject.ItemSendsGeometryChanges)
        self.pin_items = {}
        for pin in layout.visible_pins(node):
            side, row = layout.pin_slot(node, pin)
            self.pin_items[id(pin)] = PinItem(pin, self, side, row)
        self.setPos(node.x, node.y)

    def boundingRect(self):
        w, h = self.size
        return QRectF(-2, -2, w + 4, h + 4)

    def paint(self, painter, option, widget=None):
        w, h = self.size
        painter.setRenderHint(painter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor("#fff" if self.isSelected() else "#aaa"), 1.5))
        painter.setBrush(QColor("#444"))
        painter.drawRoundedRect(QRectF(0, 0, w, h), 6, 6)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(HEADERS.get(self.kind, HEADERS["default"])))
        painter.drawRoundedRect(QRectF(1, 1, w - 2, layout.HEADER_H), 5, 5)
        painter.setPen(QColor("white"))
        painter.drawText(QRectF(layout.PAD, 0, w - 2 * layout.PAD, layout.HEADER_H),
                         Qt.AlignVCenter | Qt.AlignLeft, self.node.display_name or self.node.name)
        for pi in self.pin_items.values():
            text = layout.pin_label(pi.pin)
            y = pi.pos().y() - layout.ROW_H / 2
            if pi.side == "left":
                rect = QRectF(layout.PIN_R + 6, y, w, layout.ROW_H)
                painter.drawText(rect, Qt.AlignVCenter | Qt.AlignLeft, text)
            else:
                rect = QRectF(0, y, w - layout.PIN_R - 6, layout.ROW_H)
                painter.drawText(rect, Qt.AlignVCenter | Qt.AlignRight, text)

    def itemChange(self, change, value):
        if change == QGraphicsObject.ItemPositionHasChanged:
            for pi in self.pin_items.values():
                for wire in pi.wires:
                    wire.update_path()
        return super().itemChange(change, value)
