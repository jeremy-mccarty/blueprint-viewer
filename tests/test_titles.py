from fx import bp_text  # noqa: F401
import pytest
from PIL import Image
from PySide6.QtGui import QFont, QFontMetricsF
from app.blueprint.graph import Node, Pin
from app.blueprint.parser import parse_blueprint_text
from app.blueprint.titles import node_title, split_camel
from app.scene import layout
from app.scene.node_item import NodeItem
from app.scene.scene import GraphScene


@pytest.mark.parametrize("name,disp,cls,exp", [
    ("K2Node_ExecutionSequence_0", "ExecutionSequence", "K2Node_ExecutionSequence", "Sequence"),
    ("n", "IfThenElse", "", "Branch"),
    ("n", "ForEachLoop", "", "For Each Loop"),
    ("n", "K2Node_Foo_12", "", "Foo"),
    ("n", "PrintString", "", "PrintString"),
    ("n", "", "", "n"),
])
def test_titles(name, disp, cls, exp):
    assert node_title(Node(name, display_name=disp, class_name=cls)) == exp


def test_cast_title_uses_output_pin():
    n = Node("c", display_name="DynamicCast", class_name="K2Node_DynamicCast",
             pins=[Pin("1", "AsMyCharacter", "EGPD_Output", category="object")])
    assert node_title(n) == "Cast To MyCharacter"
    assert node_title(Node("c", display_name="DynamicCast", class_name="K2Node_DynamicCast")) == "Cast"


def test_split_camel():
    assert split_camel("DoOnceThing") == "Do Once Thing"


@pytest.mark.parametrize("disp", ["ExecutionSequence", "A" * 60, "SpawnActorFromClass", "Get Player Controller With Long Name"])
def test_title_not_clipped(qtbot, disp):
    n = Node("n", display_name=disp, class_name="K2Node_CallFunction")
    w, _ = layout.node_size(n)
    f = layout.node_font(); f.setBold(True)
    need = QFontMetricsF(f).horizontalAdvance(node_title(n)) + 2 * layout.PAD
    assert w >= need


def test_node_item_rect_fits_title(qtbot, bp_text):
    s = GraphScene()
    s.load_graph(parse_blueprint_text(bp_text))
    for it in [i for i in s.items() if isinstance(i, NodeItem)]:
        f = layout.node_font(); f.setBold(True)
        assert it.boundingRect().width() >= QFontMetricsF(f).horizontalAdvance(node_title(it.node)) + 2 * layout.PAD


def test_wide_pin_labels_widen_node(qtbot):
    short = Node("a", pins=[Pin("1", "x", "EGPD_Input"), Pin("2", "y", "EGPD_Output")])
    long_ = Node("a", pins=[Pin("1", "x" * 40, "EGPD_Input"), Pin("2", "y" * 40, "EGPD_Output")])
    assert layout.node_size(long_)[0] > layout.node_size(short)[0]


def test_png_pixel_cap(qtbot, tmp_path):
    from app.scene import scene as sc
    s = GraphScene()
    nodes = "".join(
        f'Begin Object Class=/Script/BlueprintGraph.K2Node_CallFunction Name="K2Node_CallFunction_{i}"\n'
        f'   NodePosX={i*4000}\n   NodePosY={i*3000}\nEnd Object\n' for i in range(4))
    s.load_graph(parse_blueprint_text(nodes))
    p = tmp_path / "h.png"
    assert s.render_png(p, scale=2)
    w, h = Image.open(p).size
    assert w * h <= sc.MAX_PIXELS * 1.05
