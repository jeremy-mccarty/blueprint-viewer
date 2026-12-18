from fx import bp_text, FIX  # noqa: F401
import pytest
from PySide6.QtGui import QFont, QFontMetricsF
from app import theme
from app.blueprint.graph import Node, Pin
from app.blueprint.parser import parse_blueprint_text
from app.blueprint.titles import node_title
from app.scene import layout
from app.scene.node_item import NodeItem
from app.scene.scene import GraphScene
from app.ui.main_window import MainWindow

PURE = Node("p", display_name="Add", class_name="K2Node_CallFunction",
            pins=[Pin("1", "A", "EGPD_Input", category="float"), Pin("2", "ReturnValue", "EGPD_Output", category="float")])
EVENT = Node("e", display_name="BeginPlay", class_name="K2Node_Event",
             pins=[Pin("1", "then", "EGPD_Output", category="exec")])


@pytest.mark.parametrize("tid", list(theme.themes()))
def test_header_token_wiring(qtbot, tid):
    theme.set_theme(tid)
    t = theme.current()
    pi, ei = NodeItem(PURE), NodeItem(EVENT)
    assert pi.kind == "pure" and ei.kind == "event"
    assert t.header_for(pi.kind) == t.color("header.pure")
    assert t.header_for(ei.kind) == t.color("header.event")
    assert t.color("header.pure") != t.color("header.event")


def test_unreal_classic_pure_is_green(qtbot):
    c = theme.themes()["unreal_classic"].color("header.pure")
    assert c.green() > c.red() and c.green() > c.blue()


def test_kind_from_parsed_fixture(qtbot, bp_text):
    s = GraphScene()
    s.load_graph(parse_blueprint_text(bp_text))
    kinds = {i.node.name: i.kind for i in s.items() if isinstance(i, NodeItem)}
    assert kinds["K2Node_Event_0"] == "event"
    assert kinds["K2Node_VariableGet_0"] == "variable"
    assert kinds["K2Node_IfThenElse_0"] == "flow"
    assert kinds["K2Node_CallFunction_0"] == "function"


@pytest.mark.parametrize("tid", list(theme.themes()))
def test_width_covers_title_all_themes(qtbot, tid, bp_text):
    theme.set_theme(tid)
    s = GraphScene()
    s.load_graph(parse_blueprint_text(bp_text + (FIX / "flow_bp.txt").read_text()))
    f = QFont(); f.setBold(True)
    for i in [i for i in s.items() if isinstance(i, NodeItem)]:
        need = QFontMetricsF(f).horizontalAdvance(node_title(i.node)) + 2 * layout.PAD
        assert i.boundingRect().width() >= need, (tid, i.node.name)


def test_details_columns_nonzero(qtbot, bp_text):
    w = MainWindow(); qtbot.addWidget(w); w.show()
    w.text.setPlainText(bp_text); w.render()
    [i for i in w.node_items() if i.node.name == "K2Node_CallFunction_0"][0].setSelected(True)
    h = w.details.table.horizontalHeader()
    for c in range(w.details.table.columnCount()):
        assert h.sectionSize(c) > 0
    assert w.details.table.rowCount() == 5
    assert w.details.table.horizontalHeader().isVisible()

