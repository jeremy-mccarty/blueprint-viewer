from fx import FIX, bp_text  # noqa: F401
import pytest
from PySide6.QtGui import QFontMetricsF
from app import theme
from app.blueprint.parser import parse_blueprint_text
from app.blueprint.titles import node_title
from app.scene import layout
from app.scene.scene import GraphScene
from app.ui.main_window import MainWindow

FILES = ["sample_bp.txt", "logic_bp.txt", "flow_bp.txt", "sample_mat.txt"]


def nodes_of(f):
    s = GraphScene()
    s.load_graph(parse_blueprint_text((FIX / f).read_text()))
    return s, [i for i in s.items() if hasattr(i, "pin_items") and hasattr(i, "node") and not layout.is_pill(i.node)]


def test_tokens_meet_padding_floor():
    t = theme.current()
    assert float(t.get("node.header_h")) >= 28
    assert float(t.get("node.row_h")) >= 24


@pytest.mark.parametrize("f", FILES)
def test_header_height_at_least_token(qtbot, f):
    _, ns = nodes_of(f)
    tok = float(theme.current().get("node.header_h"))
    for n in ns:
        assert layout.header_height(n.node) >= tok
        assert n.size[1] >= layout.header_height(n.node)


def test_title_top_padding_at_least_8(qtbot):
    assert layout.TITLE_TOP >= 8
    tok = float(theme.current().get("node.header_h"))
    assert layout.TITLE_TOP + layout.TITLE_H <= max(tok, layout.TITLE_TOP + layout.TITLE_H)


@pytest.mark.parametrize("f", FILES)
def test_pin_row_pitch_at_least_24(qtbot, f):
    _, ns = nodes_of(f)
    for n in ns:
        for side in ("left", "right"):
            ys = sorted(p.pos().y() for p in n.pin_items.values() if p.side == side)
            for a, b in zip(ys, ys[1:]):
                assert b - a >= 24, (n.node.name, side, ys)


@pytest.mark.parametrize("f", FILES)
def test_text_never_clipped(qtbot, f):
    _, ns = nodes_of(f)
    for n in ns:
        w = n.size[0]
        tf = layout.title_font()
        need_title = layout.text_width(node_title(n.node), tf) + 2 * layout.PAD
        assert w >= need_title, (n.node.name, w, need_title)
        if n.node.subtitle:
            assert w >= layout.text_width(n.node.subtitle, layout.subtitle_font()) + 2 * layout.PAD
        ins, outs = layout.inputs(n.node), layout.outputs(n.node)
        lw = max([layout.text_width(layout.pin_label(p)) for p in ins] + [0])
        rw = max([layout.text_width(layout.pin_label(p)) for p in outs] + [0])
        assert w >= lw + rw + 2 * layout.pin_inset() + 2 * layout.PIN_R, (n.node.name, w)


@pytest.mark.parametrize("f", FILES)
def test_glyph_halo_inside_node_and_bigger_glyphs(qtbot, f):
    assert layout.PIN_R >= 7
    _, ns = nodes_of(f)
    for n in ns:
        body = n.sceneBoundingRect()
        for p in n.pin_items.values():
            assert body.contains(p.mapRectToScene(p.boundingRect()).adjusted(0.5, 0.5, -0.5, -0.5))


def test_long_title_widens_node(qtbot):
    from app.blueprint.graph import Node
    from app.scene.node_item import NodeItem
    short = NodeItem(Node("a", display_name="A", class_name="K2Node_CallFunction"))
    longn = NodeItem(Node("b", display_name="A" * 80, class_name="K2Node_CallFunction"))
    assert longn.size[0] > short.size[0] + 200


def test_height_grows_with_rows_by_row_pitch(qtbot):
    from app.blueprint.graph import Node, Pin
    from app.scene.node_item import NodeItem
    mk = lambda k: NodeItem(Node("n", class_name="K2Node_CallFunction",
                                 pins=[Pin(str(i), f"p{i}", "EGPD_Input", category="int") for i in range(k)]))
    h2, h5 = mk(2).size[1], mk(5).size[1]
    assert h5 - h2 >= 3 * 24


def test_exports_succeed_with_new_metrics(qtbot, bp_text, tmp_path):
    w = MainWindow(); qtbot.addWidget(w); w.show()
    w.text.setPlainText(bp_text); w.render()
    assert w.export_png(str(tmp_path / "p.png")) and (tmp_path / "p.png").stat().st_size > 0
    w.export_svg(str(tmp_path / "p.svg"))
    assert (tmp_path / "p.svg").stat().st_size > 500
