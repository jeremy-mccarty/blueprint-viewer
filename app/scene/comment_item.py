from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPen
from PySide6.QtWidgets import QGraphicsObject

from app import theme


class CommentItem(QGraphicsObject):
    """Translucent comment box drawn behind nodes."""

    def __init__(self, node):
        super().__init__()
        self.node = node
        self.size = (float(node.width), float(node.height))
        self.setFlags(QGraphicsObject.ItemIsMovable | QGraphicsObject.ItemIsSelectable)
        self.setZValue(-10)
        self.setPos(node.x, node.y)

    def fill_color(self):
        """CommentColor from the export (floats 0-1); neutral dark translucent grey when absent."""
        r, g, b, a = self.node.color or (0.15, 0.15, 0.15, 0.5)
        return QColor.fromRgbF(*(max(0.0, min(1.0, v)) for v in (r, g, b, a)))

    def set_rect(self, x, y, w, h):
        self.prepareGeometryChange()
        self.size = (float(w), float(h))
        self.setPos(x, y)
        self.update()

    def boundingRect(self):
        return QRectF(-2, -2, self.size[0] + 4, self.size[1] + 4)

    def paint(self, painter, option, widget=None):
        t = theme.current()
        w, h = self.size
        th = float(t.get("comment.title_h"))
        painter.setRenderHint(painter.RenderHint.Antialiasing)
        painter.setPen(QPen(t.color("node.border_selected" if self.isSelected() else "comment.border"), 1.5))
        fill = self.fill_color()
        painter.setBrush(fill)
        painter.drawRoundedRect(QRectF(0, 0, w, h), 6, 6)
        bar = QColor(0, 0, 0, 70)  # title bar: slightly darker than the body
        painter.setPen(Qt.NoPen)
        painter.setBrush(bar)
        painter.drawRoundedRect(QRectF(1, 1, w - 2, th), 5, 5)
        painter.setPen(QPen(t.color("comment.border"), 1))
        painter.drawLine(0, th, w, th)
        f = QFont(painter.font())
        f.setBold(True)
        painter.setFont(f)
        # auto-contrast against the (mostly transparent) fill over the dark canvas
        bg = t.color("canvas.bg") if t.get("canvas.bg") else QColor(27, 27, 27)
        lum = 0.299 * (fill.redF() * fill.alphaF() + bg.redF() * (1 - fill.alphaF())) \
            + 0.587 * (fill.greenF() * fill.alphaF() + bg.greenF() * (1 - fill.alphaF())) \
            + 0.114 * (fill.blueF() * fill.alphaF() + bg.blueF() * (1 - fill.alphaF()))
        painter.setPen(QColor(20, 20, 20) if lum > 0.55 else QColor(235, 235, 235))
        painter.drawText(QRectF(8, 0, w - 16, th), Qt.AlignVCenter | Qt.AlignLeft, self.node.display_name)
