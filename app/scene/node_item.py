from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPen, QPolygonF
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
        top = m + (22 if self.node.comment else 0)
        return QRectF(-m, -top, w + 2 * m, h + m + top)

    def hot(self) -> bool:
        return self.hovered or self.isSelected()

    def _touch_wires(self):
        for pi in self.pin_items.values():
            for wire in pi.wires:
                wire.update()
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and event.modifiers() & Qt.AltModifier and self.scene():
            self.scene().select_only(self.scene().connected_component(self))  # Alt+click: whole chain
            self._alt_select = True
            event.accept()
            return
        self._alt_select = False
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if getattr(self, "_alt_select", False):  # default release would collapse the selection to this node
            self._alt_select = False
            event.accept()
            return
        super().mouseReleaseEvent(event)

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
        hh, rh = layout.header_height(self.node), layout.metrics()[1]
        radius = float(t.get("node.radius"))
        painter.setRenderHint(painter.RenderHint.Antialiasing)
        body = QRectF(0, 0, w, h)
        if layout.is_knot(self.node):
            return self._paint_knot(painter, t, body)
        if layout.is_pill(self.node):
            return self._paint_pill(painter, t, body)
        self._paint_shadow(painter, t, body, radius)
        if self.isSelected():
            self._paint_glow(painter, t, body, radius)
        key = "node.border_selected" if self.isSelected() else "hover.color" if self.hovered else "node.border"
        painter.setPen(QPen(t.color(key), 2.0 if self.hot() else 1.5))
        painter.setBrush(t.color("node.body"))
        painter.drawRoundedRect(body, radius, radius)
        painter.setPen(Qt.NoPen)
        head = t.header_for(self.kind)
        if int(t.get("header.gradient")):
            horiz = int(t.get("header.horizontal"))
            grad = QLinearGradient(0, 0, w if horiz else 0, 0 if horiz else hh)
            if horiz:  # UE: full color fading toward the right
                fade = QColor(head)
                fade.setAlpha(60)
                grad.setColorAt(0, head)
                grad.setColorAt(1, fade)
            else:
                grad.setColorAt(0, head.lighter(125))
                grad.setColorAt(1, head)
            painter.setBrush(grad)
        else:
            painter.setBrush(head)
        painter.drawRoundedRect(QRectF(1, 1, w - 2, hh), radius - 1, radius - 1)
        hl = t.color("node.border").lighter(150)
        hl.setAlpha(120)
        painter.setPen(QPen(hl, 1))
        painter.drawLine(QPointF(radius, hh + 0.5), QPointF(w - radius, hh + 0.5))
        if self.node.comment:
            self._paint_bubble(painter, t)
        font = layout.node_font()
        icon = layout.kind_icon(self.node)
        tx = layout.PAD + (layout.ICON_W if icon else 0)
        title_cy = layout.TITLE_TOP + layout.TITLE_H / 2
        if icon:
            self._paint_icon(painter, icon, layout.PAD + 6, title_cy, t)
        painter.setFont(layout.title_font())
        painter.setPen(t.color("header.text"))
        painter.drawText(QRectF(tx, layout.TITLE_TOP, w - tx - layout.PAD, layout.TITLE_H),
                         Qt.AlignVCenter | Qt.AlignLeft, node_title(self.node))
        if self.node.subtitle:
            painter.setFont(layout.subtitle_font())
            painter.setPen(t.color("node.subtitle"))
            painter.drawText(QRectF(layout.PAD + 2, layout.TITLE_TOP + layout.TITLE_H + 3, w - 2 * layout.PAD,
                                    layout.SUBTITLE_H - 3), Qt.AlignVCenter | Qt.AlignLeft, self.node.subtitle)
        painter.setFont(font)
        inset = layout.pin_inset()
        gap = layout.PIN_R + layout.LABEL_GAP
        for pi in self.pin_items.values():
            pin = pi.pin
            text = layout.pin_label(pin)
            y = pi.pos().y() - rh / 2
            painter.setPen(t.color("node.text"))
            if pi.side == "left":
                painter.drawText(QRectF(inset + gap, y, w, rh), Qt.AlignVCenter | Qt.AlignLeft, text)
                if not pi.wires and pin.category != "exec" and pin.default_value:
                    x = inset + gap + layout.text_width(text, font) + 8
                    painter.setPen(t.color("node.text_dim"))
                    painter.drawText(QRectF(x, y, w - x, rh), Qt.AlignVCenter | Qt.AlignLeft, pin.default_value)
            else:
                painter.drawText(QRectF(0, y, w - inset - gap, rh), Qt.AlignVCenter | Qt.AlignRight, text)

    def _paint_icon(self, painter, icon, cx, cy, t):
        col = t.color("header.text")
        painter.setPen(QPen(col, 1.4))
        painter.setBrush(Qt.NoBrush)
        if icon == "event":
            painter.setBrush(col)
            painter.drawPolygon(QPolygonF([QPointF(cx - 4, cy - 5), QPointF(cx + 5, cy), QPointF(cx - 4, cy + 5)]))
        elif icon == "macro":
            painter.drawRect(QRectF(cx - 4, cy - 4, 8, 8))
        elif icon == "struct":
            painter.drawEllipse(QPointF(cx, cy), 4, 4)
        elif icon == "cast":
            painter.drawLine(QPointF(cx - 4, cy - 4), QPointF(cx + 1, cy))
            painter.drawLine(QPointF(cx + 1, cy), QPointF(cx - 4, cy + 4))
            painter.drawLine(QPointF(cx + 2, cy - 4), QPointF(cx + 5, cy))
            painter.drawLine(QPointF(cx + 5, cy), QPointF(cx + 2, cy + 4))
        else:  # function: italic f
            f = QFont(layout.node_font())
            f.setItalic(True)
            f.setBold(True)
            painter.setFont(f)
            painter.setPen(col)
            painter.drawText(QRectF(cx - 6, cy - 8, 12, 16), Qt.AlignCenter, "f")

    def _paint_knot(self, painter, t, body):
        cat = "wildcard"
        for pi in self.pin_items.values():
            for other, _w in pi.linked():
                cat = other.pin.category
        col = t.pin_color(cat)
        painter.setBrush(col)
        painter.setPen(QPen(t.color("node.border_selected"), 2.0) if self.isSelected() else Qt.NoPen)
        painter.drawEllipse(body.center(), 5, 5)

    def _paint_pill(self, painter, t, body):
        pin = layout.outputs(self.node)[0]
        col = t.pin_color(pin.category)
        r = body.height() / 2
        self._paint_shadow(painter, t, body, r)
        painter.setBrush(QColor(22, 22, 22, 215))
        painter.setPen(QPen(t.color("node.border_selected") if self.isSelected()
                            else t.color("hover.color") if self.hovered else col, 2.0 if self.hot() else 1.5))
        painter.drawRoundedRect(body, r, r)
        painter.setFont(layout.node_font())
        painter.setPen(QColor("white"))
        w = body.width()
        edge = layout.PILL_INSET + layout.PIN_R + 6
        tgt = layout.pill_target(self.node)
        if tgt is not None:
            painter.drawText(QRectF(edge, 0, w, body.height()), Qt.AlignVCenter | Qt.AlignLeft,
                             "Target" if tgt.name.lower() in ("self", "target") else tgt.name)
        painter.drawText(QRectF(0, 0, w - edge, body.height()), Qt.AlignVCenter | Qt.AlignRight, pin.name)

    def _paint_bubble(self, painter, t):
        small = QFont(layout.node_font())
        small.setPointSizeF(max(5.5, small.pointSizeF() - 2))
        painter.setFont(small)
        text = self.node.comment
        w = min(self.size[0] + 60, layout.text_width(text, small) + 12)
        rect = QRectF(0, -20, w, 16)
        painter.setPen(QPen(QColor("#555555"), 1))
        painter.setBrush(t.color("node.comment_bubble"))
        painter.drawRoundedRect(rect, 2, 2)
        painter.setPen(QColor("#202020"))
        painter.drawText(rect.adjusted(5, 0, -3, 0), Qt.AlignVCenter | Qt.AlignLeft,
                         painter.fontMetrics().elidedText(text, Qt.ElideRight, int(w - 8)))

    def itemChange(self, change, value):
        if change == QGraphicsObject.ItemPositionHasChanged:
            for pi in self.pin_items.values():
                for wire in pi.wires:
                    wire.update_path()
        elif change == QGraphicsObject.ItemSelectedHasChanged:
            self._touch_wires()
        return super().itemChange(change, value)
