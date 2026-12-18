from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QFont, QPen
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
        painter.setBrush(t.color("comment.fill"))
        painter.drawRoundedRect(QRectF(0, 0, w, h), 6, 6)
        painter.drawLine(0, th, w, th)
        f = QFont(painter.font())
        f.setBold(True)
        painter.setFont(f)
        painter.setPen(t.color("comment.text"))
        painter.drawText(QRectF(8, 0, w - 16, th), Qt.AlignVCenter | Qt.AlignLeft, self.node.display_name)
