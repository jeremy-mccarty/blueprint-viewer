from PySide6.QtCore import QRectF, QSize
from PySide6.QtGui import QPainter
from PySide6.QtSvg import QSvgGenerator


def export_svg(scene, path, margin=40):
    src = scene.itemsBoundingRect().adjusted(-margin, -margin, margin, margin)
    if src.isEmpty():
        src = QRectF(0, 0, 200, 100)
    gen = QSvgGenerator()
    gen.setFileName(str(path))
    gen.setSize(QSize(int(src.width()), int(src.height())))
    gen.setViewBox(QRectF(0, 0, src.width(), src.height()))
    p = QPainter(gen)
    scene.render(p, QRectF(0, 0, src.width(), src.height()), src)
    p.end()
    return True
