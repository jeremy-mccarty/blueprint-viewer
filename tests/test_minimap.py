from fx import bp_text  # noqa: F401
from PySide6.QtCore import QPoint, QPointF, Qt
from app.blueprint.parser import parse_blueprint_text
from app.scene.minimap import MiniMap
from app.ui.main_window import MainWindow


def _mm(w):
    return w.view.findChild(MiniMap)


def test_minimap_hidden_when_empty_shown_when_loaded(qtbot, bp_text):
    w = MainWindow()
    qtbot.addWidget(w)
    w.show()
    mm = _mm(w)
    assert mm is not None
    assert mm.isHidden()
    w.text.setPlainText(bp_text)
    w.render()
    qtbot.waitUntil(lambda: mm.isVisible(), timeout=2000)
    w.text.setPlainText("")
    w.render()
    qtbot.waitUntil(lambda: mm.isHidden(), timeout=2000)


def test_minimap_placed_bottom_right_within_viewport(qtbot, bp_text):
    w = MainWindow()
    qtbot.addWidget(w)
    w.show()
    w.text.setPlainText(bp_text)
    w.render()
    mm = _mm(w)
    mm.place()
    vp = w.view.viewport().rect()
    assert vp.contains(mm.geometry())
    assert mm.geometry().right() > vp.width() // 2 and mm.geometry().bottom() > vp.height() // 2


def test_minimap_click_recenters_main_view(qtbot, bp_text):
    w = MainWindow()
    qtbot.addWidget(w)
    w.show()
    w.text.setPlainText(bp_text)
    w.render()
    mm = _mm(w)
    r = mm.scene().itemsBoundingRect()
    w.view.scale(3, 3)
    center = lambda: w.view.mapToScene(w.view.viewport().rect().center())
    qtbot.mouseClick(mm.viewport(), Qt.LeftButton, pos=mm.mapFromScene(QPointF(r.left() + 10, r.center().y())))
    left = center().x()
    qtbot.mouseClick(mm.viewport(), Qt.LeftButton, pos=mm.mapFromScene(QPointF(r.right() - 10, r.center().y())))
    assert center().x() > left + 50
