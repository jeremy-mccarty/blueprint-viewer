from fx import bp_text, mat_text  # noqa: F401
import pytest
from PIL import Image
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QWheelEvent
from app.blueprint.parser import parse_blueprint_text
from app.blueprint.graph import Node, Pin
from app.scene import layout
from app.scene.node_item import NodeItem
from app.scene.wire_item import WireItem
from app.scene.scene import GraphScene
from app.ui.main_window import MainWindow


def kinds(scene):
    return ([i for i in scene.items() if isinstance(i, NodeItem)],
            [i for i in scene.items() if isinstance(i, WireItem)])


def test_load_graph_counts(qtbot, bp_text):
    s = GraphScene()
    s.load_graph(parse_blueprint_text(bp_text))
    nodes, wires = kinds(s)
    assert len(nodes) == 4 and len(wires) == 3


def test_load_graph_replaces_previous(qtbot, bp_text, mat_text):
    s = GraphScene()
    s.load_graph(parse_blueprint_text(bp_text))
    s.load_graph(parse_blueprint_text(mat_text))
    nodes, wires = kinds(s)
    assert len(nodes) == 2 and len(wires) == 1


def test_load_empty(qtbot):
    s = GraphScene()
    s.load_graph(parse_blueprint_text(""))
    assert kinds(s) == ([], [])


def test_node_positions(qtbot, bp_text):
    s = GraphScene()
    s.load_graph(parse_blueprint_text(bp_text))
    nodes, _ = kinds(s)
    got = {(n.node.name): (n.pos().x(), n.pos().y()) for n in nodes}
    assert got["K2Node_VariableGet_0"] == (300, -150)


def test_moving_node_moves_wire_endpoint(qtbot, bp_text):
    s = GraphScene()
    s.load_graph(parse_blueprint_text(bp_text))
    nodes, wires = kinds(s)
    ev = [n for n in nodes if n.node.name == "K2Node_Event_0"][0]
    w = [w for w in wires if w.src.node_item is ev][0]
    before = w.path().pointAtPercent(0)
    ev.setPos(ev.pos() + QPointF(50, 70))
    after = w.path().pointAtPercent(0)
    assert (after.x() - before.x(), after.y() - before.y()) == (50, 70)


def test_hidden_pin_not_laid_out():
    n = Node("a", pins=[Pin("1", "self", "EGPD_Input", hidden=True), Pin("2", "x", "EGPD_Input")])
    assert [p.name for p in layout.inputs(n)] == ["x"]


def test_node_size_height_and_min_width():
    ins = [Pin(str(i), f"i{i}", "EGPD_Input") for i in range(3)]
    n = Node("a", display_name="A", pins=ins + [Pin("9", "o", "EGPD_Output")])
    w, h = layout.node_size(n)
    hh, rh = layout.metrics()
    assert h == hh + 3 * rh + layout.PAD + layout.PAD_BOTTOM
    assert w >= layout.MIN_W


def test_pin_slot_sides():
    i, o = Pin("1", "i", "EGPD_Input"), Pin("2", "o", "EGPD_Output")
    n = Node("a", pins=[i, o])
    assert layout.pin_slot(n, i) == ("left", 0)
    assert layout.pin_slot(n, o) == ("right", 0)


@pytest.mark.parametrize("cls,pins,kind", [
    ("K2Node_Event", [], "event"), ("K2Node_CustomEvent", [], "event"),
    ("K2Node_VariableGet", [], "variable"), ("K2Node_VariableSet", [], "variable"),
    ("K2Node_MacroInstance", [], "macro"), ("K2Node_IfThenElse", [], "flow"),
    ("K2Node_ExecutionSequence", [], "flow"), ("K2Node_SwitchName", [], "flow"),
    ("MaterialExpressionAdd", [], "material"),
    ("K2Node_CallFunction", [Pin("1", "execute", "EGPD_Input", category="exec")], "function"),
    ("K2Node_CallFunction", [Pin("1", "A", "EGPD_Input", category="float")], "pure"),
    ("K2Node_Whatever", [], "default"), ("", [], "default"),
])
def test_node_kind(cls, pins, kind):
    assert layout.node_kind(Node("n", class_name=cls, pins=pins)) == kind


def test_png_export_nonempty_and_opens(qtbot, bp_text, tmp_path):
    s = GraphScene()
    s.load_graph(parse_blueprint_text(bp_text))
    p = tmp_path / "o.png"
    assert s.render_png(p)
    assert p.stat().st_size > 0
    im = Image.open(p)
    assert im.size[0] > 100 and im.size[1] > 50
    assert im.convert("RGB").getcolors(1 << 20) and len(im.convert("RGB").getcolors(1 << 20)) > 3  # not a flat fill


def test_png_scale(qtbot, bp_text, tmp_path):
    s = GraphScene()
    s.load_graph(parse_blueprint_text(bp_text))
    s.render_png(tmp_path / "a.png", scale=1)
    s.render_png(tmp_path / "b.png", scale=2)
    a, b = Image.open(tmp_path / "a.png"), Image.open(tmp_path / "b.png")
    assert abs(b.size[0] - 2 * a.size[0]) <= 2


def test_png_empty_scene(qtbot, tmp_path):
    s = GraphScene()
    assert s.render_png(tmp_path / "e.png")
    assert (tmp_path / "e.png").stat().st_size > 0


def test_window_render_flow(qtbot, bp_text):
    w = MainWindow()
    qtbot.addWidget(w)
    w.text.setPlainText(bp_text)
    w.render()
    nodes, wires = kinds(w.scene)
    assert (len(nodes), len(wires)) == (4, 3)
    w.text.setPlainText("garbage")
    w.render()
    assert kinds(w.scene) == ([], [])


def test_window_export_png(qtbot, bp_text, tmp_path):
    w = MainWindow()
    qtbot.addWidget(w)
    w.text.setPlainText(bp_text)
    w.render()
    out = tmp_path / "x.png"
    assert w.export_png(str(out))
    assert out.stat().st_size > 0


def _wheel(view, dy):
    pos = QPointF(50, 50)
    ev = QWheelEvent(pos, view.viewport().mapToGlobal(pos), QPoint(0, 0), QPoint(0, dy),
                     Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)
    view.wheelEvent(ev)


def test_zoom_in_out_and_clamp(qtbot, bp_text):
    w = MainWindow()
    qtbot.addWidget(w)
    v = w.view
    z0 = v.transform().m11()
    _wheel(v, 120)
    assert v.transform().m11() > z0
    for _ in range(60):
        _wheel(v, 120)
    assert v.transform().m11() == pytest.approx(4.0)
    for _ in range(120):
        _wheel(v, -120)
    assert v.transform().m11() == pytest.approx(0.05)


def test_fit(qtbot, bp_text):
    w = MainWindow()
    qtbot.addWidget(w)
    w.show()
    w.text.setPlainText(bp_text)
    w.render()
    w.view.fit()
    vis = w.view.mapToScene(w.view.viewport().rect()).boundingRect()
    assert vis.contains(w.scene.itemsBoundingRect())
    w.scene.clear()
    w.view.fit()  # empty: no crash
