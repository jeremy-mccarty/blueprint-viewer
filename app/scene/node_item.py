from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPen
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
        self.hovered = False
        self.setAcceptHoverEvents(True)
        for pin in layout.visible_pins(node):
            side, row = layout.pin_slot(node, pin)
            self.pin_items[id(pin)] = PinItem(pin, self, side, row)
        self.setPos(node.x, node.y)

    MARGIN = 16  # room for shadow and glow

    def boundingRect(self):
        w, h = self.size
        m = self.MARGIN
        return QRectF(-m, -m, w + 2 * m, h + 2 * m)

    def hot(self) -> bool:
        return self.hovered or self.isSelected()

    def _touch_wires(self):
        for pi in self.pin_items.values():
            for wire in pi.wires:
                wire.update()
        self.update()

    def hoverEnterEvent(self, event):
        self.hovered = True
        self._touch_wires()

    def hoverLeaveEvent(self, event):
        self.hovered = False
        self._touch_wires()

    def _paint_shadow(self, painter, t, rect, radius):
        dx, dy, blur = float(t.get("shadow.dx")), float(t.get("shadow.dy")), int(t.get("shadow.blur"))
        col = t.color("node.shadow")
        if not (dx or dy or blur) or col.alpha() == 0:
            return
        painter.setPen(Qt.NoPen)
        layers = 4 if blur else 1
        for i in range(layers, 0, -1):  # cheap soft shadow: stacked translucent rects
            grow = blur * i / layers / 2
            c = QColor(col)
            c.setAlpha(max(1, col.alpha() // (layers + 1)) if blur else col.alpha())
            painter.setBrush(c)
            painter.drawRoundedRect(rect.translated(dx, dy).adjusted(-grow, -grow, grow, grow), radius + grow, radius + grow)

    def _paint_glow(self, painter, t, rect, radius):
        glow = int(t.get("select.glow"))
        if not glow:
            return
        col = t.color("node.border_selected")
        painter.setBrush(Qt.NoBrush)
        for i in range(3):
            c = QColor(col)
            c.setAlpha(70 - i * 20)
            painter.setPen(QPen(c, glow * (3 - i) / 3))
            painter.drawRoundedRect(rect, radius, radius)

    def paint(self, painter, option, widget=None):
        t = theme.current()
        w, h = self.size
        hh, rh = layout.metrics()
        radius = float(t.get("node.radius"))
        painter.setRenderHint(painter.RenderHint.Antialiasing)
        body = QRectF(0, 0, w, h)
        self._paint_shadow(painter, t, body, radius)
        if self.isSelected():
            self._paint_glow(painter, t, body, radius)
        key = "node.border_selected" if self.isSelected() else "hover.color" if self.hovered else "node.border"
        painter.setPen(QPen(t.color(key), 2.0 if self.hot() else 1.0))
        painter.setBrush(t.color("node.body"))
        painter.drawRoundedRect(body, radius, radius)
        painter.setPen(Qt.NoPen)
        head = t.header_for(self.kind)
        if int(t.get("header.gradient")):
            grad = QLinearGradient(0, 0, 0, hh)
            grad.setColorAt(0, head.lighter(125))
            grad.setColorAt(1, head)
            painter.setBrush(grad)
        else:
            painter.setBrush(head)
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
        elif change == QGraphicsObject.ItemSelectedHasChanged:
            self._touch_wires()
        return super().itemChange(change, value)
