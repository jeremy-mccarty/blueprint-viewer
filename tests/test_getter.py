from fx import FIX, bp_text  # noqa: F401
import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from app.blueprint.parser import parse_blueprint_text
from app.codegen import generate
from app.scene import layout
from app.scene.scene import GraphScene
from app.scene.wire_item import WireItem
from app.ui.main_window import MainWindow


@pytest.fixture
def win(qtbot):
    w = MainWindow(); qtbot.addWidget(w); w.resize(1200, 800); w.show()
    w.text.setPlainText((FIX / "getter_bp.txt").read_text()); w.render()
    return w


def item(w, name):
    return [i for i in w.node_items() if i.node.name == name][0]


def test_getters_are_pills(win):
    for n in ("K2Node_VariableGet_0", "K2Node_VariableGet_1"):
        assert layout.is_pill(item(win, n).node)
    assert not layout.is_pill(item(win, "K2Node_CallFunction_0").node)
    assert not layout.is_pill(item(win, "K2Node_Event_0").node)


def test_pill_compact_no_header(win):
    for n in ("K2Node_VariableGet_0", "K2Node_VariableGet_1"):
        it = item(win, n)
        assert it.size[1] <= 32
        assert layout.header_height(it.node) == 0
        assert it.size[1] < 40 < item(win, "K2Node_CallFunction_0").size[1]


def test_pill_output_glyph_inside_right_edge_input_inside_left(win):
    for n in ("K2Node_VariableGet_0", "K2Node_VariableGet_1"):
        it = item(win, n)
        body = it.sceneBoundingRect()
        for p in it.pin_items.values():
            g = p.mapRectToScene(p.boundingRect())
            assert body.contains(g.adjusted(0.5, 0.5, -0.5, -0.5)), (n, p.pin.name)
            c = p.scene_anchor()
            if p.pin.direction == "EGPD_Output":
                assert c.x() > body.center().x()
            else:
                assert c.x() < body.center().x()
            assert abs(c.y() - body.center().y()) < 1


def test_plain_getter_has_single_output_pin_item(win):
    it = item(win, "K2Node_VariableGet_0")
    assert [p.pin.name for p in it.pin_items.values()] == ["Health"]


def test_target_getter_has_input_and_output(win):
    it = item(win, "K2Node_VariableGet_1")
    sides = {p.side for p in it.pin_items.values()}
    assert sides == {"left", "right"}


def test_name_not_clipped(win):
    from PySide6.QtGui import QFontMetricsF
    for n in ("K2Node_VariableGet_0", "K2Node_VariableGet_1"):
        it = item(win, n)
        name = layout.outputs(it.node)[0].name
        need = layout.text_width(name, layout.node_font()) + 2 * layout.PILL_INSET
        assert it.size[0] >= need, (n, it.size[0], need)
    long_ = item(win, "K2Node_VariableGet_1")
    short = item(win, "K2Node_VariableGet_0")
    assert long_.size[0] > short.size[0]


def test_getter_wires_attach_to_glyph_centres(win):
    ws = [x for x in win.scene.items() if isinstance(x, WireItem)]
    assert len(ws) == 3
    for x in ws:
        assert x.path().pointAtPercent(0) == x.src.mapToScene(0, 0)
        assert x.path().pointAtPercent(1) == x.dst.mapToScene(0, 0)


def test_tooltips_still_work_on_pill_pins(win):
    p = list(item(win, "K2Node_VariableGet_0").pin_items.values())[0]
    t = p.tooltip_html()
    assert "Health" in t and "Output" in t and "Connected to: PrintString.InString" in t
    q = [p for p in item(win, "K2Node_VariableGet_1").pin_items.values() if p.side == "left"][0]
    assert "Input" in q.tooltip_html() and "Connected to" in q.tooltip_html()
    wire = q.wires[0]
    wire.hoverEnterEvent(None); wire.hoverLeaveEvent(None)
    assert wire.tooltip_text()


def test_undo_move_of_pill(win):
    it = item(win, "K2Node_VariableGet_0")
    p0 = it.pos()
    vp = win.view.viewport()
    c = win.view.mapFromScene(it.sceneBoundingRect().center())
    QTest.mousePress(vp, Qt.LeftButton, Qt.NoModifier, c)
    for k in range(1, 5):
        QTest.mouseMove(vp, c + QPoint(12 * k, 9 * k))
    QTest.mouseRelease(vp, Qt.LeftButton, Qt.NoModifier, c + QPoint(48, 36))
    assert it.pos() != p0
    win.undo_stack.undo()
    assert it.pos() == p0
    for x in win.scene.items():
        if isinstance(x, WireItem):
            assert x.path().pointAtPercent(0) == x.src.mapToScene(0, 0)


def test_delete_pill_and_undo(win):
    it = item(win, "K2Node_VariableGet_0")
    it.setSelected(True)
    win.delete_selected()
    assert len([x for x in win.scene.items() if isinstance(x, WireItem)]) == 2
    win.undo_stack.undo()
    assert len([x for x in win.scene.items() if isinstance(x, WireItem)]) == 3


def test_codegen_uses_getter_as_variable(win):
    g = win.graph
    out = generate(g, "cpp")
    assert "TODO" not in out
    assert 'PrintString(Health)' in out


def test_exports_succeed(win, tmp_path):
    assert win.export_png(str(tmp_path / "g.png")) and (tmp_path / "g.png").stat().st_size > 0
    win.export_svg(str(tmp_path / "g.svg"))
    assert "Health" in (tmp_path / "g.svg").read_text()


def test_format_keeps_pills_left_of_consumers_no_overlap(win):
    win.format_action.trigger()
    its = win.node_items()
    rects = [(i.node.name, i.sceneBoundingRect()) for i in its]
    for k, (a, ra) in enumerate(rects):
        for b, rb in rects[k + 1:]:
            assert not ra.intersects(rb), (a, b)
    assert item(win, "K2Node_VariableGet_0").pos().x() < item(win, "K2Node_CallFunction_0").pos().x()


def test_sample_fixture_getter_is_pill_too(qtbot, bp_text):
    s = GraphScene(); s.load_graph(parse_blueprint_text(bp_text))
    g = [i for i in s.items() if hasattr(i, "node") and i.node.name == "K2Node_VariableGet_0"][0]
    assert layout.is_pill(g.node) and g.size[1] <= 32
