from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPen
from PySide6.QtWidgets import QGraphicsObject

from app import theme
from app.blueprint.titles import node_title
from app.scene import layout
from app.scene.pin_item import PinItem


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
        t = theme.current()
        w, h = self.size
        hh, rh = layout.metrics()
        radius = float(t.get("node.radius"))
        painter.setRenderHint(painter.RenderHint.Antialiasing)
        border = t.color("node.border_selected" if self.isSelected() else "node.border")
        painter.setPen(QPen(border, 2.0 if self.isSelected() else 1.0))
        painter.setBrush(t.color("node.body"))
        painter.drawRoundedRect(QRectF(0, 0, w, h), radius, radius)
        painter.setPen(Qt.NoPen)
        painter.setBrush(t.header_for(self.kind))
        painter.drawRoundedRect(QRectF(1, 1, w - 2, hh), radius - 1, radius - 1)
        font = layout.node_font()
        painter.setFont(font)
        painter.setPen(t.color("header.text"))
        bold = QFont(font)
        bold.setBold(True)
        painter.setFont(bold)
        painter.drawText(QRectF(layout.PAD, 0, w - 2 * layout.PAD, hh),
                         Qt.AlignVCenter | Qt.AlignLeft, node_title(self.node))
        painter.setFont(font)
        for pi in self.pin_items.values():
            pin = pi.pin
            text = layout.pin_label(pin)
            y = pi.pos().y() - rh / 2
            if pi.side == "left":
                painter.setPen(t.color("node.text"))
                painter.drawText(QRectF(layout.PIN_R + 6, y, w, rh), Qt.AlignVCenter | Qt.AlignLeft, text)
                if not pi.wires and pin.category != "exec" and pin.default_value:
                    x = layout.PIN_R + 10 + layout.text_width(text, font)
                    painter.setPen(t.color("node.text_dim"))
                    painter.drawText(QRectF(x, y, w - x, rh), Qt.AlignVCenter | Qt.AlignLeft,
                                     pin.default_value)
            else:
                painter.setPen(t.color("node.text"))
                painter.drawText(QRectF(0, y, w - layout.PIN_R - 6, rh), Qt.AlignVCenter | Qt.AlignRight, text)

    def itemChange(self, change, value):
        if change == QGraphicsObject.ItemPositionHasChanged:
            for pi in self.pin_items.values():
                for wire in pi.wires:
                    wire.update_path()
        return super().itemChange(change, value)
