from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QFont, QKeyEvent, QPainter, QPen

import math

from app import theme
from PySide6.QtWidgets import QGraphicsView

from app.scene.minimap import MiniMap


class GraphView(QGraphicsView):
    zoom_changed = Signal(float)
    mime_dropped = Signal(object)

    def __init__(self, scene, parent=None):
        super().__init__(scene, parent)
        self.setRenderHint(QPainter.Antialiasing)
        self.setDragMode(QGraphicsView.RubberBandDrag)
        self.setAcceptDrops(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)  # pan by drag/Space/middle; no bars like UE
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._panning, self._space, self._pan_pos, self._shift_keep = False, False, None, []
        self._drag_over = False
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setViewportUpdateMode(QGraphicsView.MinimalViewportUpdate)
        self.zoom = 1.0
        self.minimap = MiniMap(self)

    # -- pan: middle/right drag, or Space + left drag. Left drag on empty canvas = rubber band.
    def _pan_start(self, event):
        self._panning, self._pan_pos = True, event.position()
        self.viewport().setCursor(Qt.ClosedHandCursor)

    def mousePressEvent(self, event):
        b = event.button()
        if b in (Qt.MiddleButton, Qt.RightButton) or (b == Qt.LeftButton and self._space):
            self._pan_start(event)
            event.accept()
            return
        if b == Qt.LeftButton and event.modifiers() & Qt.ShiftModifier and not self.itemAt(event.position().toPoint()):
            self._shift_keep = self.scene().selectedItems()  # Shift = add to selection
        else:
            self._shift_keep = []
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._panning:
            d = event.position() - self._pan_pos
            self._pan_pos = event.position()
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - int(d.x()))
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() - int(d.y()))
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._panning:
            self._panning = False
            self.viewport().setCursor(Qt.OpenHandCursor if self._space else Qt.ArrowCursor)
            event.accept()
            return
        super().mouseReleaseEvent(event)
        for it in self._shift_keep:
            it.setSelected(True)
        self._shift_keep = []

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Space and not event.isAutoRepeat():
            self._space = True
            self.viewport().setCursor(Qt.OpenHandCursor)
        super().keyPressEvent(event)

    def keyReleaseEvent(self, event):
        if event.key() == Qt.Key_Space and not event.isAutoRepeat():
            self._space = False
            self.viewport().setCursor(Qt.ArrowCursor)
        super().keyReleaseEvent(event)

    def contextMenuEvent(self, event):
        event.accept()  # right button is for panning

    # -- drag and drop of text / text files
    @staticmethod
    def _wants(mime):
        return mime.hasUrls() or mime.hasText()

    def dragEnterEvent(self, event):
        if self._wants(event.mimeData()):
            self._drag_over = True
            event.acceptProposedAction()
            self.viewport().update()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        event.acceptProposedAction()

    def dragLeaveEvent(self, event):
        self._drag_over = False
        self.viewport().update()

    def dropEvent(self, event):
        self._drag_over = False
        event.acceptProposedAction()
        self.mime_dropped.emit(event.mimeData())
        self.viewport().update()

    def wheelEvent(self, event):
        factor = 1.15 if event.angleDelta().y() > 0 else 1 / 1.15
        new = min(4.0, max(0.05, self.zoom * factor))
        factor = new / self.zoom
        self.zoom = new
        self.scale(factor, factor)
        self.zoom_changed.emit(self.zoom)

    def fit(self):
        rect = self.scene().itemsBoundingRect()
        if rect.isEmpty():
            return
        pad = 40  # screen px on every side
        vp = self.viewport().rect()
        sc = min((vp.width() - 2 * pad) / max(rect.width(), 1), (vp.height() - 2 * pad) / max(rect.height(), 1))
        sc = max(0.02, min(sc, 1.0))  # always show everything; 2% floor only avoids degenerate scales
        m = max(rect.width(), rect.height(), 2000)
        self.scene().setSceneRect(rect.adjusted(-m, -m, m, m))  # room to centre with padding, no clamping
        self.resetTransform()
        self.scale(sc, sc)
        self.centerOn(rect.center())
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
        empty = not self.scene().has_graph()
        mark = int(t.get("canvas.watermark"))
        if not (mark or empty or self._drag_over):
            return
        p = QPainter(self.viewport())
        p.setRenderHint(QPainter.TextAntialiasing)
        p.setPen(t.color("overlay.text"))
        vp = self.viewport().rect()
        r = vp.adjusted(0, 0, -14, -6)
        f = QFont("Roboto, Noto Sans, DejaVu Sans")
        f.setBold(True)
        f.setPixelSize(max(36, min(90, r.height() // 6)))
        if mark or empty:
            p.setFont(f)
            p.drawText(r, Qt.AlignRight | Qt.AlignBottom, "BLUEPRINT")
        f.setBold(False)
        f.setPixelSize(28)
        p.setFont(f)
        if mark and not empty:
            p.drawText(vp.adjusted(0, 10, -16, 0), Qt.AlignRight | Qt.AlignTop, f"Zoom {round(self.zoom * 100)}%")
        if empty:
            f.setPixelSize(18)
            p.setFont(f)
            c = t.color("text.dim")
            c.setAlpha(150)
            p.setPen(c)
            p.drawText(vp, Qt.AlignCenter, "Paste Blueprint text (Ctrl+V) or drop a .txt file here")
        if self._drag_over:
            p.setPen(QPen(t.color("tab.accent"), 4))
            p.setBrush(Qt.NoBrush)
            p.drawRect(vp.adjusted(2, 2, -2, -2))
        p.end()

    def reset_zoom(self):
        self.resetTransform()
        self.zoom = 1.0
        self.zoom_changed.emit(1.0)
