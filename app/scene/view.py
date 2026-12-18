from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QFont, QPainter

import math

from app import theme
from PySide6.QtWidgets import QGraphicsView

from app.scene.minimap import MiniMap


class GraphView(QGraphicsView):
    zoom_changed = Signal(float)

    def __init__(self, scene, parent=None):
        super().__init__(scene, parent)
        self.setRenderHint(QPainter.Antialiasing)
        self.setDragMode(QGraphicsView.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setViewportUpdateMode(QGraphicsView.MinimalViewportUpdate)
        self.zoom = 1.0
        self.minimap = MiniMap(self)

    def wheelEvent(self, event):
        factor = 1.15 if event.angleDelta().y() > 0 else 1 / 1.15
        new = min(4.0, max(0.1, self.zoom * factor))
        factor = new / self.zoom
        self.zoom = new
        self.scale(factor, factor)
        self.zoom_changed.emit(self.zoom)

    def fit(self):
        rect = self.scene().itemsBoundingRect()
        if rect.isEmpty():
            return
        self.fitInView(rect.adjusted(-40, -40, 40, 40), Qt.KeepAspectRatio)
        self.zoom = self.transform().m11()
        self.zoom_changed.emit(self.zoom)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.minimap.place()

    def zoom_level(self) -> int:
        return round(4 * math.log2(max(self.zoom, 1e-3)))

    def paintEvent(self, event):
        super().paintEvent(event)
        t = theme.current()
        if not int(t.get("canvas.watermark")):
            return
        p = QPainter(self.viewport())
        p.setRenderHint(QPainter.TextAntialiasing)
        p.setPen(t.color("overlay.text"))
        r = self.viewport().rect().adjusted(0, 0, -14, -6)
        f = QFont("Roboto, Noto Sans, DejaVu Sans")
        f.setBold(True)
        f.setPixelSize(max(36, min(90, r.height() // 6)))
        p.setFont(f)
        p.drawText(r, Qt.AlignRight | Qt.AlignBottom, "BLUEPRINT")
        f.setPixelSize(28)
        f.setBold(False)
        p.setFont(f)
        p.drawText(self.viewport().rect().adjusted(0, 10, -16, 0), Qt.AlignRight | Qt.AlignTop,
                   f"Zoom {self.zoom_level()}")
        p.end()

    def reset_zoom(self):
        self.resetTransform()
        self.zoom = 1.0
        self.zoom_changed.emit(1.0)
