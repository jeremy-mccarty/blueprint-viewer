from fx import FIX, bp_text  # noqa: F401
import json
import pytest
from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QFont, QFontMetricsF
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt
from app import theme
from app.blueprint.parser import parse_blueprint_text
from app.layout.auto_layout import layout_graph, default_pin_y
from app.scene import layout
from app.scene.scene import GraphScene
from app.scene.wire_item import WireItem
from app.ui.main_window import MainWindow

FILES = ["sample_bp.txt", "logic_bp.txt", "flow_bp.txt", "cycle_bp.txt", "sample_mat.txt"]
TIDS = list(theme.themes())


@pytest.fixture(params=TIDS)
def themed(request):
    theme.set_theme(request.param)
    return request.param


def scene_for(f):
    s = GraphScene()
    s.load_graph(parse_blueprint_text((FIX / f).read_text()))
    return s


def nodes_of(s):
    return [i for i in s.items() if hasattr(i, "pin_items") and hasattr(i, "node")]


@pytest.mark.parametrize("f", sorted(theme.THEMES_DIR.glob("*.json")), ids=lambda f: f.stem)
def test_inset_token_in_every_theme_and_numeric(f):
    v = json.loads(f.read_text())["tokens"].get("pin.inset", theme.BASE["pin.inset"])
    assert isinstance(v, (int, float)) and 0 <= v <= 40
    assert isinstance(theme.themes()[f.stem].tokens["pin.inset"], (int, float))


@pytest.mark.parametrize("f", sorted(theme.THEMES_DIR.glob("*.json")), ids=lambda f: f.stem)
def test_inset_defined_in_theme_file_itself(f):
    assert "pin.inset" in json.loads(f.read_text())["tokens"], "theme relies on BASE fallback"


@pytest.mark.parametrize("f", FILES)
def test_glyph_rect_fully_inside_node(qtbot, themed, f):
    s = scene_for(f)
    for n in nodes_of(s):
        body = n.sceneBoundingRect()
        for pi in n.pin_items.values():
            g = pi.mapRectToScene(pi.boundingRect())
            assert body.contains(g) or (body.adjusted(-0.01, -0.01, 0.01, 0.01).contains(g)), (n.node.name, pi.pin.name, g, body)


@pytest.mark.parametrize("f", FILES)
def test_glyph_center_is_inset_from_edge(qtbot, themed, f):
    s = scene_for(f)
    inset = layout.pin_inset()
    for n in nodes_of(s):
        if layout.is_pill(n.node):
            continue
        w = n.size[0]
        for pi in n.pin_items.values():
            x = pi.pos().x()
            assert x == (inset if pi.side == "left" else w - inset)


@pytest.mark.parametrize("f", FILES)
def test_wire_endpoints_equal_glyph_centers(qtbot, themed, f):
    s = scene_for(f)
    ws = [x for x in s.items() if isinstance(x, WireItem)]
    assert ws
    for x in ws:
        assert x.path().pointAtPercent(0) == x.src.mapToScene(0, 0)
        assert x.path().pointAtPercent(1) == x.dst.mapToScene(0, 0)
        assert x.src.side == "right" and x.dst.side == "left"


def test_wire_endpoints_after_move_and_undo(qtbot, bp_text):
    w = MainWindow(); qtbot.addWidget(w); w.show()
    w.text.setPlainText(bp_text); w.render()
    item = [i for i in w.node_items() if i.node.name == "K2Node_CallFunction_0"][0]
    check = lambda: [(x.path().pointAtPercent(0) == x.src.mapToScene(0, 0), x.path().pointAtPercent(1) == x.dst.mapToScene(0, 0))
                     for x in w.scene.items() if isinstance(x, WireItem)]
    p0 = item.pos()
    vp = w.view.viewport()
    c = w.view.mapFromScene(item.sceneBoundingRect().center())
    QTest.mousePress(vp, Qt.LeftButton, Qt.NoModifier, c)
    for k in range(1, 5):
        QTest.mouseMove(vp, c + __import__("PySide6.QtCore", fromlist=["QPoint"]).QPoint(15 * k, 10 * k))
    QTest.mouseRelease(vp, Qt.LeftButton, Qt.NoModifier, c + __import__("PySide6.QtCore", fromlist=["QPoint"]).QPoint(60, 40))
    assert item.pos() != p0
    assert all(a and b for a, b in check())
    w.undo_stack.undo()
    assert item.pos() == p0 and all(a and b for a, b in check())
    w.undo_stack.redo()
    assert all(a and b for a, b in check())


@pytest.mark.parametrize("f", FILES)
def test_width_covers_inset_and_labels(qtbot, themed, f):
    s = scene_for(f)
    inset = layout.pin_inset()
    f_ = QFont()
    for n in nodes_of(s):
        if layout.is_pill(n.node):
            continue
        ins, outs = layout.inputs(n.node), layout.outputs(n.node)
        lw = max([layout.text_width(layout.pin_label(p), f_) for p in ins] + [0])
        rw = max([layout.text_width(layout.pin_label(p), f_) for p in outs] + [0])
        assert n.size[0] >= 2 * inset + lw + rw, (n.node.name, n.size[0])


def test_larger_inset_widens_nodes(qtbot, bp_text):
    t = theme.current()
    s1 = scene_for("sample_bp.txt")
    w1 = {n.node.name: n.size[0] for n in nodes_of(s1)}
    saved = t.tokens["pin.inset"]
    try:
        t.tokens["pin.inset"] = saved + 30
        s2 = scene_for("sample_bp.txt")
        w2 = {n.node.name: n.size[0] for n in nodes_of(s2)}
    finally:
        t.tokens["pin.inset"] = saved
    assert all(w2[k] >= w1[k] for k in w1) and any(w2[k] > w1[k] for k in w1)


def test_exec_rows_first_under_header(qtbot):
    s = scene_for("logic_bp.txt")
    for n in nodes_of(s):
        exec_ys = [p.pos().y() for p in n.pin_items.values() if p.pin.category == "exec"]
        data_ys = [p.pos().y() for p in n.pin_items.values() if p.pin.category != "exec"]
        if exec_ys and data_ys and not layout.is_pill(n.node):
            same_side = lambda side: ([p.pos().y() for p in n.pin_items.values() if p.pin.category == "exec" and p.side == side],
                                      [p.pos().y() for p in n.pin_items.values() if p.pin.category != "exec" and p.side == side])
            for side in ("left", "right"):
                e, d = same_side(side)
                if e and d:
                    assert max(e) < min(d), (n.node.name, side)


def test_exports_succeed_and_svg_has_all_nodes(qtbot, bp_text, tmp_path):
    import xml.etree.ElementTree as ET
    w = MainWindow(); qtbot.addWidget(w); w.show()
    w.text.setPlainText(bp_text); w.render()
    assert w.export_png(str(tmp_path / "a.png")) and (tmp_path / "a.png").stat().st_size > 0
    w.export_svg(str(tmp_path / "a.svg"))
    body = (tmp_path / "a.svg").read_text()
    assert ET.parse(tmp_path / "a.svg").getroot().tag.endswith("svg")
    # one <text> per node title at least; all titles present
    for title in ("BeginPlay", "PrintString", "Branch"):
        assert title in body
    assert body.count("<g") >= len(w.node_items())


@pytest.mark.parametrize("f", ["sample_bp.txt", "logic_bp.txt", "flow_bp.txt"])
def test_auto_layout_exec_lane_straight_with_item_pin_y(qtbot, f):
    s = scene_for(f)
    items = {i.node.name: i for i in nodes_of(s)}
    pin_y = lambda node, pin: items[node.name].pin_items[id(pin)].pos().y()
    res = layout_graph(s.graph, {n: i.size for n, i in items.items()}, pin_y)
    from app.blueprint.links import resolve_links
    for e in resolve_links(s.graph):
        if e.src_pin.category == "exec" and e.src_node.name in res.positions:
            ys = res.positions[e.src_node.name][1] + pin_y(e.src_node, e.src_pin)
            yd = res.positions[e.dst_node.name][1] + pin_y(e.dst_node, e.dst_pin)
            first = [x for x in resolve_links(s.graph) if x.src_node is e.src_node and x.src_pin.category == "exec"][0]
            if e is first and len([x for x in resolve_links(s.graph) if x.dst_node is e.dst_node and x.dst_pin is e.dst_pin]) == 1:
                assert abs(ys - yd) <= 8, (e.src_node.name, e.dst_node.name, ys, yd)


def test_format_in_window_keeps_exec_wires_straight(qtbot, bp_text):
    w = MainWindow(); qtbot.addWidget(w); w.show()
    w.text.setPlainText(bp_text); w.render()
    for k, i in enumerate(w.node_items()):
        i.setPos(k * 41, k * 97)
    w.format_action.trigger()
    for x in w.scene.items():
        if isinstance(x, WireItem) and x.src.pin.category == "exec":
            assert abs(x.src.scene_anchor().y() - x.dst.scene_anchor().y()) <= 8


def test_glyph_hit_testing_hover_and_tooltip(qtbot, bp_text):
    w = MainWindow(); qtbot.addWidget(w); w.show()
    w.text.setPlainText(bp_text); w.render()
    for n in w.node_items():
        for pi in n.pin_items.values():
            c = pi.scene_anchor()
            assert pi in w.scene.items(c), (n.node.name, pi.pin.name)
            assert pi.contains(QPointF(0, 0)) or pi.boundingRect().contains(QPointF(0, 0))
            assert pi.tooltip_html()
    p = [p for i in w.node_items() for p in i.pin_items.values() if p.pin.name == "InString"][0]
    far = p.scene_anchor() + QPointF(-40, 0)
    assert p not in w.scene.items(far)


def test_minimap_still_shows_scene(qtbot, bp_text):
    w = MainWindow(); qtbot.addWidget(w); w.resize(1000, 700); w.show()
    w.text.setPlainText(bp_text); w.render()
    mm = w.view.minimap
    qtbot.waitUntil(lambda: mm.isVisible(), timeout=2000)
    assert w.view.viewport().rect().contains(mm.geometry())
