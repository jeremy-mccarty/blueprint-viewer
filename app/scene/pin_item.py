from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPen, QPolygonF
from PySide6.QtWidgets import QGraphicsItem

from app import theme
from app.blueprint.titles import node_title
from app.scene import layout


class PinItem(QGraphicsItem):
    def __init__(self, pin, node_item, side, row):
        super().__init__(node_item)
        self.pin, self.node_item, self.side, self.row = pin, node_item, side, row
        self.wires = []
        self.highlight = False
        self.setAcceptHoverEvents(True)
        self.setCursor(Qt.PointingHandCursor)
        r = layout.PIN_R
        w = node_item.size[0]
        inset = layout.pin_inset()
        cx = inset if side == "left" else w - inset
        hh, rh = layout.header_height(node_item.node), layout.metrics()[1]
        cy = node_item.size[1] / 2 if layout.is_pill(node_item.node) else hh + layout.PAD + row * rh + rh / 2
        if layout.is_pill(node_item.node):
            cx = layout.PILL_INSET if side == "left" else w - layout.PILL_INSET
        if layout.is_knot(node_item.node):  # both pins sit at the dot centre; the dot itself is the node
            cx, cy = node_item.size[0] / 2, node_item.size[1] / 2
            self.setAcceptedMouseButtons(Qt.NoButton)
            self.setAcceptHoverEvents(False)
        self.setPos(cx, cy)
        self._rect = QRectF(-r - 2, -r - 2, 2 * r + 4, 2 * r + 4)

    def boundingRect(self):
        return self._rect

    def scene_anchor(self) -> QPointF:
        return self.mapToScene(0, 0)

    def paint(self, painter, option, widget=None):
        if layout.is_knot(self.node_item.node):
            return
        t = theme.current()
        r = layout.PIN_R
        col = t.pin_color(self.pin.category)
        connected = any(w.scene() for w in self.wires) or self.highlight
        halo = QColor(col)
        painter.setPen(Qt.NoPen)
        if self.pin.category == "exec":
            halo = QColor(140, 140, 140, 150 if connected else 90)
            painter.setBrush(halo)
            painter.drawEllipse(QPointF(0, 0), r, r)
            a = r * 0.5
            poly = QPolygonF([QPointF(-a * 0.7, -a), QPointF(a, 0), QPointF(-a * 0.7, a)])
            painter.setPen(QPen(col, 1.5))
            painter.setBrush(col if connected else Qt.NoBrush)
            painter.drawPolygon(poly)
            return
        halo.setAlpha(70)
        painter.setBrush(halo)
        painter.drawEllipse(QPointF(0, 0), r, r)
        painter.setPen(QPen(col, 1.6))
        painter.setBrush(col if connected else Qt.NoBrush)
        painter.drawEllipse(QPointF(0, 0), r * 0.62, r * 0.62)

    # ---- links come straight from the wires built at render time (no recompute per mouse move)
    def linked(self):
        """[(other PinItem, WireItem)]"""
        return [(w.dst if w.src is self else w.src, w) for w in self.wires if w.scene() is self.scene()]

    TYPE_NAMES = {"exec": "Exec", "bool": "Boolean", "int": "Integer", "int64": "Integer64", "real": "Float",
                  "float": "Float", "string": "String", "name": "Name", "text": "Text", "object": "Object Reference",
                  "class": "Class Reference", "struct": "Structure", "byte": "Byte", "delegate": "Delegate",
                  "wildcard": "Wildcard", "interface": "Interface"}

    def type_text(self):
        pin = self.pin
        base = self.TYPE_NAMES.get(pin.category, pin.category.title() or "Unknown")
        sub = pin.subtype
        if pin.category in ("real", "float") and sub in ("double", "float", ""):
            return "Float"
        return f"{base}: {sub}" if sub and pin.category != "exec" else base

    def tooltip_html(self):
        pin = self.pin
        d = "Output" if pin.direction == "EGPD_Output" else "Input"
        rows = [f"<b>{pin.name or '(unnamed)'}</b> &nbsp;<span style='color:#999'>{d}</span>",
                f"Type: {self.type_text()}"]
        if pin.default_value and pin.category != "exec":
            rows.append(f"Default: {pin.default_value}")
        links = self.linked()
        if not links:
            rows.append("Not connected")
        else:
            names = [f"{node_title(o.node_item.node)}.{o.pin.name}" for o, _w in links]
            rows.append("Connected to: " + ", ".join(names[:5]) + (f" +{len(names) - 5} more" if len(names) > 5 else ""))
        return "<br>".join(rows)

    def hoverEnterEvent(self, event):
        self.highlight = True
        self.setToolTip(self.tooltip_html())
        sc = self.scene()
        if sc is not None and hasattr(sc, "dim_except"):
            sc.dim_except([w for _o, w in self.linked()])
        self.update()

    def hoverLeaveEvent(self, event):
        self.highlight = False
        sc = self.scene()
        if sc is not None and hasattr(sc, "undim"):
            sc.undim()
        self.update()

    def mousePressEvent(self, event):
        event.accept()  # needed to receive the double click

    def mouseDoubleClickEvent(self, event):
        sc = self.scene()
        items = [self.node_item] + [o.node_item for o, _w in self.linked()]
        sc.select_only(items)
        event.accept()
