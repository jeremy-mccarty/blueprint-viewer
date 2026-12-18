from fx import FIX, bp_text  # noqa: F401
import pytest
from PySide6.QtGui import QTextCursor
from app.blueprint.parser import parse_blueprint_text
from app.codegen import generate
from app.codegen.walker import generate_with_map
from app.ui.main_window import MainWindow

DIALECTS = ["cpp", "angelscript", "verse"]
FILES = ["logic_bp.txt", "flow_bp.txt", "sample_bp.txt", "cycle_bp.txt"]


@pytest.mark.parametrize("d", DIALECTS)
@pytest.mark.parametrize("f", FILES)
def test_line_map_valid(f, d):
    g = parse_blueprint_text((FIX / f).read_text())
    text, lm = generate_with_map(g, d)
    names = {n.name for n in g.nodes}
    n_lines = len(text.splitlines())
    assert text == generate(g, d)                       # map variant emits identical text
    for line, owners in lm.items():
        assert 0 <= line < n_lines
        assert owners and set(owners) <= names


@pytest.mark.parametrize("d", DIALECTS)
def test_logic_every_statement_line_mapped(d):
    g = parse_blueprint_text((FIX / "logic_bp.txt").read_text())
    text, lm = generate_with_map(g, d)
    lines = text.splitlines()
    for key, owner in (("PrintString", "K2Node_CallFunction_0"), ("Score", "K2Node_VariableSet_0"),
                       ("Tick", "K2Node_Event_0")):
        i = next(i for i, l in enumerate(lines) if key in l)
        assert owner in lm.get(i, []), (d, key, i, lm.get(i))
    i = next(i for i, l in enumerate(lines) if l.strip().startswith("if"))
    assert "K2Node_IfThenElse_0" in lm[i]


def test_header_and_blank_lines_unmapped():
    g = parse_blueprint_text((FIX / "logic_bp.txt").read_text())
    _, lm = generate_with_map(g, "cpp")
    assert 0 not in lm and 1 not in lm


def test_empty_graph_map():
    from app.blueprint.graph import BlueprintGraph
    text, lm = generate_with_map(BlueprintGraph(), "cpp")
    assert lm == {} and text.startswith("//")


@pytest.fixture
def win(qtbot):
    w = MainWindow(); qtbot.addWidget(w); w.show()
    w.text.setPlainText((FIX / "logic_bp.txt").read_text())
    w.render()
    w.code_panel.combo.setCurrentIndex(w.code_panel.combo.findData("cpp"))
    return w


def item(w, name):
    return [i for i in w.node_items() if i.node.name == name][0]


def hl_lines(w):
    return sorted(s.cursor.blockNumber() for s in w.code_panel.edit.extraSelections())


def test_selecting_node_highlights_its_line(win):
    item(win, "K2Node_CallFunction_0").setSelected(True)
    lines = win.code_panel.edit.toPlainText().splitlines()
    hl = hl_lines(win)
    assert len(hl) == 1 and "PrintString" in lines[hl[0]]
    assert win.code_panel.edit.textCursor().blockNumber() == hl[0]


def test_selecting_node_with_many_lines(win):
    item(win, "K2Node_ExecutionSequence_0").setSelected(True)
    lines = win.code_panel.edit.toPlainText().splitlines()
    hl = hl_lines(win)
    assert len(hl) == 2 and all("Then " in lines[i] for i in hl)


def test_multi_select_and_deselect(win):
    item(win, "K2Node_CallFunction_0").setSelected(True)
    item(win, "K2Node_VariableSet_0").setSelected(True)
    assert len(hl_lines(win)) == 2
    for i in win.node_items():
        i.setSelected(False)
    assert hl_lines(win) == []


def test_node_without_code_clears_highlight(win):
    item(win, "K2Node_PromotableOperator_0").setSelected(True)  # inlined into the if line
    assert len(hl_lines(win)) == 1
    item(win, "K2Node_PromotableOperator_0").setSelected(False)
    assert hl_lines(win) == []


def test_highlight_follows_dialect_change(win):
    item(win, "K2Node_VariableSet_0").setSelected(True)
    win.code_panel.combo.setCurrentIndex(win.code_panel.combo.findData("verse"))
    win.code_panel.highlight_nodes(["K2Node_VariableSet_0"])
    lines = win.code_panel.edit.toPlainText().splitlines()
    assert [("set Score" in lines[i]) for i in hl_lines(win)] == [True]


def go_to_line(w, n):
    c = QTextCursor(w.code_panel.edit.document().findBlockByLineNumber(n))
    w.code_panel.edit.setTextCursor(c)


def test_cursor_on_line_selects_node(win):
    lines = win.code_panel.edit.toPlainText().splitlines()
    go_to_line(win, next(i for i, l in enumerate(lines) if "Score = 5" in l))
    assert [i.node.name for i in win.node_items() if i.isSelected()] == ["K2Node_VariableSet_0"]
    assert "K2Node_VariableSet_0" in win.details.summary.text()


def test_cursor_on_line_does_not_loop_or_wipe_highlight(win):
    lines = win.code_panel.edit.toPlainText().splitlines()
    go_to_line(win, next(i for i, l in enumerate(lines) if "PrintString" in l))
    assert win.undo_stack.count() == 0


def test_cursor_on_unmapped_lines_no_crash_selection_kept(win):
    item(win, "K2Node_CallFunction_0").setSelected(True)
    total = win.code_panel.edit.document().blockCount()
    unmapped = [n for n in range(total) if n not in win.code_panel.line_map]
    assert unmapped, "fixture should have header/blank/brace lines with no owning node"
    for n in unmapped:
        go_to_line(win, n)
    assert [i.node.name for i in win.node_items() if i.isSelected()] == ["K2Node_CallFunction_0"]


def test_cursor_past_end_and_no_graph(qtbot):
    w = MainWindow(); qtbot.addWidget(w); w.show()
    w.code_panel.edit.setPlainText("abc\ndef")
    go_to_line(w, 1)
    w.code_panel.highlight_nodes(["nope"])
    assert w.code_panel.edit.extraSelections() == []


def test_stale_node_name_ignored(win):
    win.select_node_by_name("does_not_exist")
    assert not any(i.isSelected() for i in win.node_items())


def test_delete_then_refresh_keeps_map_consistent(win):
    item(win, "K2Node_CallFunction_0").setSelected(True)
    win.delete_selected()
    names = {n.name for n in win.graph.nodes}
    for owners in win.code_panel.line_map.values():
        assert set(owners) <= names
