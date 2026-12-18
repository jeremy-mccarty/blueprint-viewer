from fx import FIX, bp_text  # noqa: F401
import pytest
from PySide6.QtCore import QPointF
from app.scene.comment_item import CommentItem
from app.scene.wire_item import WireItem
from app.ui.main_window import MainWindow


def make(qtbot, text):
    w = MainWindow(); qtbot.addWidget(w); w.show()
    w.text.setPlainText(text); w.render()
    return w


def pos(w):
    return {i.node.name: i.pos() for i in w.node_items()}


def scramble(w):
    for k, i in enumerate(w.node_items()):
        i.setPos(k * 37 % 500, (k * 91) % 400)
    w.undo_stack.clear()


def wire_ends(w):
    return sorted((x.src.node_item.node.name, x.path().pointAtPercent(0).x(), x.path().pointAtPercent(0).y(),
                   x.path().pointAtPercent(1).x(), x.path().pointAtPercent(1).y())
                  for x in w.scene.items() if isinstance(x, WireItem))


def rect_overlap(w):
    rs = [(i.node.name, i.sceneBoundingRect()) for i in w.node_items()]
    return [(a, b) for k, (a, ra) in enumerate(rs) for b, rb in rs[k + 1:] if ra.intersects(rb)]


def test_format_moves_nodes_wires_follow_and_no_overlap(qtbot, bp_text):
    w = make(qtbot, bp_text)
    scramble(w)
    before, wires0 = pos(w), wire_ends(w)
    w.format_action.trigger()
    after = pos(w)
    assert after != before
    assert wire_ends(w) != wires0
    assert rect_overlap(w) == []
    # every wire endpoint sits on its pin
    for x in w.scene.items():
        if isinstance(x, WireItem):
            assert x.path().pointAtPercent(0) == x.src.scene_anchor()
            assert x.path().pointAtPercent(1) == x.dst.scene_anchor()


def test_exec_wires_straight_after_format(qtbot, bp_text):
    w = make(qtbot, bp_text)
    scramble(w)
    w.format_action.trigger()
    for x in w.scene.items():
        if isinstance(x, WireItem) and x.src.pin.category == "exec":
            assert abs(x.src.scene_anchor().y() - x.dst.scene_anchor().y()) <= 8


def test_one_undo_restores_exactly_and_redo_reapplies(qtbot, bp_text):
    w = make(qtbot, bp_text)
    scramble(w)
    before, wires0 = pos(w), wire_ends(w)
    w.format_action.trigger()
    assert w.undo_stack.count() == 1
    after, wires1 = pos(w), wire_ends(w)
    w.undo_stack.undo()
    assert pos(w) == before and wire_ends(w) == wires0
    w.undo_stack.redo()
    assert pos(w) == after and wire_ends(w) == wires1


def test_undo_text(qtbot, bp_text):
    w = make(qtbot, bp_text); scramble(w)
    w.format_action.trigger()
    assert "Format" in w.undo_stack.undoText()


def test_format_twice_second_is_noop_or_single_step(qtbot, bp_text):
    w = make(qtbot, bp_text); scramble(w)
    w.format_action.trigger()
    p1 = pos(w)
    w.format_action.trigger()
    assert pos(w) == p1
    assert w.undo_stack.count() <= 2


def test_selection_only_leaves_others_untouched(qtbot, bp_text):
    w = make(qtbot, bp_text)
    scramble(w)
    items = {i.node.name: i for i in w.node_items()}
    sel = ["K2Node_Event_0", "K2Node_CallFunction_0"]
    for n in sel:
        items[n].setSelected(True)
    before = pos(w)
    w.format_action.trigger()
    after = pos(w)
    for n in before:
        if n not in sel:
            assert after[n] == before[n], n
    assert w.undo_stack.count() == 1
    # selection keeps its top-left anchor
    assert min(after[n].x() for n in sel) == min(before[n].x() for n in sel)
    w.undo_stack.undo()
    assert pos(w) == before


def test_single_selected_formats_everything(qtbot, bp_text):
    w = make(qtbot, bp_text); scramble(w)
    items = {i.node.name: i for i in w.node_items()}
    items["K2Node_Event_0"].setSelected(True)
    before = pos(w)
    w.format_action.trigger()
    moved = [n for n in before if pos(w)[n] != before[n]]
    assert len(moved) >= 3


def test_format_empty_graph_no_crash(qtbot):
    w = make(qtbot, "")
    w.format_action.trigger()
    assert w.undo_stack.count() == 0


def test_format_clean_graph_reports_tidy(qtbot, bp_text):
    w = make(qtbot, bp_text); scramble(w)
    w.format_action.trigger()
    n = w.undo_stack.count()
    w.format_action.trigger()
    assert w.undo_stack.count() == n and "already tidy" in w.statusBar().currentMessage()


def test_status_message_and_fit(qtbot, bp_text):
    w = make(qtbot, bp_text); scramble(w)
    w.format_action.trigger()
    assert "Formatted 4 nodes" in w.statusBar().currentMessage()
    vis = w.view.mapToScene(w.view.viewport().rect()).boundingRect()
    assert vis.contains(w.scene.itemsBoundingRect())


def test_action_registered_in_toolbar_edit_menu_with_shortcut(qtbot, bp_text):
    w = make(qtbot, bp_text)
    assert "Ctrl+Shift+F" in [s.toString() for s in w.format_action.shortcuts()]
    assert w.format_action in w.findChildren(type(w.format_action))
    tb = [t for t in w.findChildren(type(w.addToolBar("x"))) if w.format_action in t.actions()]
    assert tb
    menus = [m for m in w.menuBar().findChildren(type(w.menuBar().addMenu("y"))) if w.format_action in m.actions()]
    assert menus


COMMENT = ('Begin Object Class=/Script/UnrealEd.EdGraphNode_Comment Name="EdGraphNode_Comment_0"\n'
           '   NodePosX=-100\n   NodePosY=-100\n   NodeWidth=800\n   NodeHeight=300\n   NodeComment="Box"\nEnd Object\n')


def test_comment_box_contains_its_nodes_after_format_and_undo(qtbot, bp_text):
    w = make(qtbot, COMMENT + bp_text)
    comment = [i for i in w.scene.items() if isinstance(i, CommentItem)][0]
    inside_before = {i.node.name for i in w.node_items() if comment.sceneBoundingRect().contains(i.sceneBoundingRect().center())}
    assert inside_before          # fixture sanity: box actually contains something
    box0 = comment.sceneBoundingRect()
    w.format_action.trigger()
    inside_after = {i.node.name for i in w.node_items() if comment.sceneBoundingRect().contains(i.sceneBoundingRect())}
    assert inside_before <= inside_after
    w.undo_stack.undo()
    assert comment.sceneBoundingRect() == box0


def test_format_large_graph_via_ui(qtbot):
    from test_golden_scale import synthetic
    w = make(qtbot, synthetic(120))
    w.format_action.trigger()
    assert rect_overlap(w) == []
