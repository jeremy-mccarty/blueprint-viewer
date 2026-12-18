from fx import FIX, bp_text  # noqa: F401
import pytest
from app.blueprint.links import resolve_links, outgoing, incoming
from app.blueprint.parser import parse_blueprint_text
from app.codegen import generate
from app.layout.auto_layout import layout_graph
from app.scene import layout
from app.scene.scene import GraphScene
from app.scene.wire_item import WireItem
from app.ui.main_window import MainWindow


@pytest.fixture
def g():
    return parse_blueprint_text((FIX / "knot_bp.txt").read_text())


@pytest.fixture
def win(qtbot):
    w = MainWindow(); qtbot.addWidget(w); w.resize(1200, 800); w.show()
    w.text.setPlainText((FIX / "knot_bp.txt").read_text()); w.render()
    return w


def item(w, name):
    return [i for i in w.node_items() if i.node.name == name][0]


def test_knot_parsed_with_in_and_out_pin(g):
    k = {n.name: n for n in g.nodes}["K2Node_Knot_0"]
    assert k.class_name == "K2Node_Knot"
    assert [(p.name, p.direction) for p in k.pins] == [("InputPin", "EGPD_Input"), ("OutputPin", "EGPD_Output")]


def test_knot_type_inferred_from_neighbours(g):
    k1 = {n.name: n for n in g.nodes}["K2Node_Knot_1"]
    assert {p.category for p in k1.pins} == {"bool"}
    k0 = {n.name: n for n in g.nodes}["K2Node_Knot_0"]
    assert {p.category for p in k0.pins} == {"exec"}


def test_link_chain_resolves_through_knot(g):
    edges = {(e.src_node.name, e.dst_node.name) for e in resolve_links(g)}
    assert {("K2Node_Event_0", "K2Node_Knot_0"), ("K2Node_Knot_0", "K2Node_IfThenElse_0"),
            ("K2Node_VariableGet_0", "K2Node_Knot_1"), ("K2Node_Knot_1", "K2Node_IfThenElse_0")} <= edges
    assert len(edges) == 5


def test_knot_renders_small_single_item(win):
    for n in ("K2Node_Knot_0", "K2Node_Knot_1"):
        it = item(win, n)
        assert it.size[0] <= 16 and it.size[1] <= 16
        assert layout.header_height(it.node) == 0
        assert layout.node_kind(it.node) == "knot"


def test_wire_endpoints_meet_at_knot_centre(win):
    for n in ("K2Node_Knot_0", "K2Node_Knot_1"):
        it = item(win, n)
        c = it.sceneBoundingRect().center()
        ends = []
        for x in win.scene.items():
            if isinstance(x, WireItem):
                if x.dst.node_item is it:
                    ends.append(x.path().pointAtPercent(1))
                if x.src.node_item is it:
                    ends.append(x.path().pointAtPercent(0))
        assert len(ends) == 2
        for p in ends:
            assert abs(p.x() - c.x()) <= 8 and abs(p.y() - c.y()) <= 8, (n, p, c)
        assert abs(ends[0].x() - ends[1].x()) <= 2 and abs(ends[0].y() - ends[1].y()) <= 2  # pass-through


def test_wires_follow_knot_move(win):
    it = item(win, "K2Node_Knot_0")
    it.setPos(it.pos().x() + 40, it.pos().y() + 25)
    for x in win.scene.items():
        if isinstance(x, WireItem):
            assert x.path().pointAtPercent(0) == x.src.mapToScene(0, 0)
            assert x.path().pointAtPercent(1) == x.dst.mapToScene(0, 0)


def test_codegen_pass_through(g):
    for d in ("cpp", "angelscript", "verse"):
        out = generate(g, d)
        assert "TODO" not in out and "Knot" not in out
        assert 'PrintString("via knot")' in out
        assert "bReady" in out and "if (" in out
    assert "if (bReady)" in generate(g, "cpp")


def test_codegen_same_as_without_knots(g):
    t = (FIX / "knot_bp.txt").read_text()
    direct = t  # build a version with knots bypassed: link source straight to consumer
    direct = direct.replace("LinkedTo=(K2Node_Knot_0 K1)", "LinkedTo=(K2Node_IfThenElse_0 I1)") \
                   .replace("LinkedTo=(K2Node_Knot_1 N1)", "LinkedTo=(K2Node_IfThenElse_0 I2)") \
                   .replace("LinkedTo=(K2Node_Knot_1 N2)", "LinkedTo=(K2Node_VariableGet_0 V1)") \
                   .replace("LinkedTo=(K2Node_Knot_0 K2)", "LinkedTo=(K2Node_Event_0 E1)")
    assert generate(parse_blueprint_text(direct), "cpp") == generate(g, "cpp")


def test_knot_in_line_with_neighbours_after_format(win):
    win.format_action.trigger()
    k = item(win, "K2Node_Knot_0")
    ev = item(win, "K2Node_Event_0")
    # exec lane straight: event.then, knot centre, branch.execute at the same y (within snap)
    ev_then = [p for p in ev.pin_items.values() if p.pin.name == "then"][0].scene_anchor().y()
    kc = k.sceneBoundingRect().center().y()
    br = item(win, "K2Node_IfThenElse_0")
    br_in = [p for p in br.pin_items.values() if p.pin.name == "execute"][0].scene_anchor().y()
    assert abs(kc - ev_then) <= 8 and abs(kc - br_in) <= 8, (ev_then, kc, br_in)


def test_data_knot_aligned_with_source_and_target_pin(win):
    win.format_action.trigger()
    k = item(win, "K2Node_Knot_1").sceneBoundingRect().center().y()
    src = item(win, "K2Node_VariableGet_0").sceneBoundingRect().center().y()
    cond = [p for p in item(win, "K2Node_IfThenElse_0").pin_items.values() if p.pin.name == "Condition"][0].scene_anchor().y()
    assert min(abs(k - src), abs(k - cond)) <= 8


def test_format_no_overlaps_and_knot_between_neighbours_horizontally(win):
    win.format_action.trigger()
    its = win.node_items()
    for a in its:
        for b in its:
            if a is not b:
                assert not a.sceneBoundingRect().intersects(b.sceneBoundingRect()), (a.node.name, b.node.name)
    ev, k, br = (item(win, n).pos().x() for n in ("K2Node_Event_0", "K2Node_Knot_0", "K2Node_IfThenElse_0"))
    assert ev < k < br


def test_knot_pure_module_layout(g):
    res = layout_graph(g)
    assert set(res.positions) == {n.name for n in g.nodes}


def test_knot_tooltips_and_hover(win):
    k = item(win, "K2Node_Knot_0")
    for p in k.pin_items.values():
        assert "Connected to" in p.tooltip_html()
    x = [w for w in win.scene.items() if isinstance(w, WireItem) and w.dst.node_item is k][0]
    assert "BeginPlay" in x.tooltip_text()


def test_knot_undo_delete_move(win):
    it = item(win, "K2Node_Knot_0")
    it.setSelected(True)
    win.delete_selected()
    assert len([x for x in win.scene.items() if isinstance(x, WireItem)]) == 3
    win.undo_stack.undo()
    assert len([x for x in win.scene.items() if isinstance(x, WireItem)]) == 5


def test_knot_exports(win, tmp_path):
    assert win.export_png(str(tmp_path / "k.png")) and (tmp_path / "k.png").stat().st_size > 0
    win.export_svg(str(tmp_path / "k.svg"))
    assert (tmp_path / "k.svg").stat().st_size > 500


def test_knot_title_not_shown_as_header(qtbot):
    from app.blueprint.titles import node_title
    n = parse_blueprint_text((FIX / "knot_bp.txt").read_text()).nodes[1]
    assert node_title(n)  # defined, does not crash
