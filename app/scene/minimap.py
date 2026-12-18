from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QGraphicsView

from app import theme


class MiniMap(QGraphicsView):
    """Overlay in the bottom-right of a GraphView; click/drag recenters the main view."""
    W, H, MARGIN = 180, 120, 12

    def __init__(self, main_view):
        super().__init__(main_view.scene(), main_view)  # child of the view, not the viewport: scrolling moves viewport children
        self.main = main_view
        self.setFixedSize(self.W, self.H)
        self.setInteractive(False)
        self.setRenderHint(QPainter.Antialiasing)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        main_view.scene().changed.connect(self.refit)
        main_view.horizontalScrollBar().valueChanged.connect(self.viewport().update)
        main_view.verticalScrollBar().valueChanged.connect(self.viewport().update)
        self.refit()
        self.place()

    def place(self):
        vp = self.main.viewport()
        self.move(vp.x() + self.MARGIN, vp.y() + vp.height() - self.H - self.MARGIN)
        self.raise_()

    def refit(self, *_):
        rect = self.scene().itemsBoundingRect()
        if rect.isEmpty():
            self.hide()
            return
        self.show()
        self.fitInView(rect.adjusted(-40, -40, 40, 40), Qt.KeepAspectRatio)

    def drawForeground(self, painter, rect):
        vis = self.main.mapToScene(self.main.viewport().rect()).boundingRect()
        painter.setPen(QPen(theme.current().color("accent"), 0))
        painter.setBrush(QColor(255, 255, 255, 30))
        painter.drawRect(vis)

    def _recenter(self, event):
        self.main.centerOn(self.mapToScene(event.position().toPoint()))
        self.viewport().update()

    def mousePressEvent(self, event):
        self._recenter(event)

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.LeftButton:
            self._recenter(event)
