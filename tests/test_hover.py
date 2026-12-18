from fx import FIX, bp_text  # noqa: F401
import math
import re
import time
import pytest
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QHelpEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from app import theme
from app.blueprint.graph import BlueprintGraph, Node, Pin
from app.scene.wire_item import WireItem
from app.ui.main_window import MainWindow


def make(qtbot, text):
    w = MainWindow(); qtbot.addWidget(w); w.resize(1200, 800); w.show()
    w.text.setPlainText(text); w.render()
    return w


def node(w, name):
    return [i for i in w.node_items() if i.node.name == name][0]


def pinitem(w, nname, pname):
    return [p for p in node(w, nname).pin_items.values() if p.pin.name == pname][0]


def wires(w):
    return [x for x in w.scene.items() if isinstance(x, WireItem)]


def wire_between(w, a, b):
    return [x for x in wires(w) if (x.src.node_item.node.name, x.dst.node_item.node.name) == (a, b)][0]


def sel(w):
    return {i.node.name for i in w.node_items() if i.isSelected()}


def test_pin_tooltip_exec_connected(qtbot, bp_text):
    t = pinitem(make(qtbot, bp_text), "K2Node_Event_0", "then").tooltip_html()
    assert "then" in t and "Output" in t and "Type: Exec" in t
    assert "Connected to: PrintString.execute" in t and "Default" not in t


def test_pin_tooltip_data_with_default_unconnected(qtbot, bp_text):
    t = pinitem(make(qtbot, bp_text), "K2Node_CallFunction_0", "InString").tooltip_html()
    assert "Input" in t and "Type: String" in t and "Default: Hello" in t and "Not connected" in t


def test_pin_tooltip_bool_connected_data(qtbot, bp_text):
    t = pinitem(make(qtbot, bp_text), "K2Node_IfThenElse_0", "Condition").tooltip_html()
    assert "Type: Boolean" in t and "Connected to:" in t and "bReady" in t


def test_pin_tooltip_unconnected_exec_out(qtbot, bp_text):
    t = pinitem(make(qtbot, bp_text), "K2Node_IfThenElse_0", "then").tooltip_html()
    assert "Not connected" in t and "Output" in t


def many_links_graph(n):
    src = Node("S", display_name="Src", class_name="K2Node_CallFunction",
               pins=[Pin("o", "Out", "EGPD_Output", category="int", pending_links=[f"T{i} i{i}" for i in range(n)])])
    ts = [Node(f"T{i}", display_name=f"Target{i}", class_name="K2Node_CallFunction",
               pins=[Pin(f"i{i}", "In", "EGPD_Input", category="int", pending_links=["S o"])]) for i in range(n)]
    return BlueprintGraph([src] + ts)


def render_graph(qtbot, g):
    w = MainWindow(); qtbot.addWidget(w); w.show()
    w.scene.load_graph(g); w.graph = g
    return w


@pytest.mark.parametrize("n,more", [(5, None), (6, 1), (12, 7)])
def test_pin_tooltip_many_links_truncated(qtbot, n, more):
    w = render_graph(qtbot, many_links_graph(n))
    t = pinitem(w, "S", "Out").tooltip_html()
    assert t.split("Connected to: ")[1].count("Target") == min(n, 5)
    assert ("more" not in t) if more is None else (f"+{more} more" in t)


def test_pin_tooltip_via_real_hover(qtbot, bp_text):
    w = make(qtbot, bp_text)
    p = pinitem(w, "K2Node_CallFunction_0", "InString")
    vp = w.view.viewport()
    pt = w.view.mapFromScene(p.scene_anchor())
    QTest.mouseMove(vp, pt + QPoint(1, 1)); QTest.mouseMove(vp, pt)
    QApplication.processEvents()
    if not p.toolTip():
        pytest.skip("offscreen platform did not deliver hover")
    assert "Default: Hello" in p.toolTip()
    QApplication.sendEvent(vp, QHelpEvent(QEvent.ToolTip, pt, vp.mapToGlobal(pt)))


def test_wire_tooltip_names(qtbot, bp_text):
    w = make(qtbot, bp_text)
    t = wire_between(w, "K2Node_Event_0", "K2Node_CallFunction_0").tooltip_text()
    assert t.startswith("BeginPlay.then") and "PrintString.execute" in t and "(Exec)" in t
    t = wire_between(w, "K2Node_VariableGet_0", "K2Node_IfThenElse_0").tooltip_text()
    assert "bReady" in t and "Branch.Condition" in t and "\u2192" in t
    assert t.endswith("(Boolean)"), t  # regression: was "(Boolean: None)"


def offset_point(wire, d, pct=0.5):
    p = wire.path().pointAtPercent(pct)
    ang = math.radians(wire.path().angleAtPercent(pct))
    return QPointF(p.x() - d * math.sin(ang), p.y() - d * math.cos(ang))


def test_wire_hit_stroke_wide_but_not_too_wide(qtbot, bp_text):
    w = make(qtbot, bp_text)
    x = wire_between(w, "K2Node_Event_0", "K2Node_CallFunction_0")
    assert x.contains(x.mapFromScene(x.path().pointAtPercent(0.5)))
    for d in (3, -3):
        assert x.contains(x.mapFromScene(offset_point(x, d)))
    for d in (30, -30):
        assert not x.contains(x.mapFromScene(offset_point(x, d)))


def test_wire_hit_scales_with_zoom(qtbot, bp_text):
    w = make(qtbot, bp_text)
    x = wire_between(w, "K2Node_Event_0", "K2Node_CallFunction_0")
    w.view.scale(0.25, 0.25)
    assert x.contains(x.mapFromScene(offset_point(x, 6)))
    w.view.resetTransform(); w.view.scale(4, 4)
    assert not x.contains(x.mapFromScene(offset_point(x, 6)))


def test_scene_items_at_point_3px_vs_30px(qtbot, bp_text):
    w = make(qtbot, bp_text)
    x = wire_between(w, "K2Node_Event_0", "K2Node_CallFunction_0")
    assert x in w.scene.items(offset_point(x, 3))
    assert x not in w.scene.items(offset_point(x, 30))


def test_wire_hover_highlights_and_dims_others(qtbot, bp_text):
    w = make(qtbot, bp_text)
    ws = wires(w)
    x = wire_between(w, "K2Node_Event_0", "K2Node_CallFunction_0")
    x.hoverEnterEvent(None)
    assert x.hovered and x.src.highlight and x.dst.highlight and x.opacity() == 1.0
    others = [y for y in ws if y is not x]
    assert others and all(abs(y.opacity() - 0.35) < 0.05 for y in others)
    x.hoverLeaveEvent(None)
    assert not (x.hovered or x.src.highlight or x.dst.highlight)
    assert all(y.opacity() == 1.0 for y in ws)


def test_pin_hover_dims_all_but_its_wires(qtbot, bp_text):
    w = make(qtbot, bp_text)
    p = pinitem(w, "K2Node_IfThenElse_0", "Condition")
    p.hoverEnterEvent(None)
    kept = [x for x in wires(w) if x.opacity() == 1.0]
    assert kept == [wire_between(w, "K2Node_VariableGet_0", "K2Node_IfThenElse_0")]
    assert all(x.opacity() < 0.5 for x in wires(w) if x not in kept)
    p.hoverLeaveEvent(None)
    assert all(x.opacity() == 1.0 for x in wires(w))


def test_pin_hover_unconnected_dims_everything(qtbot, bp_text):
    w = make(qtbot, bp_text)
    p = pinitem(w, "K2Node_CallFunction_0", "InString")
    p.hoverEnterEvent(None)
    assert all(x.opacity() < 0.5 for x in wires(w))
    p.hoverLeaveEvent(None)
    assert all(x.opacity() == 1.0 for x in wires(w))


def test_real_mouse_hover_over_wire(qtbot, bp_text):
    w = make(qtbot, bp_text)
    x = wire_between(w, "K2Node_Event_0", "K2Node_CallFunction_0")
    vp = w.view.viewport()
    pt = w.view.mapFromScene(x.path().pointAtPercent(0.5))
    QTest.mouseMove(vp, pt + QPoint(5, 5)); QTest.mouseMove(vp, pt)
    QApplication.processEvents()
    if not x.hovered:
        pytest.skip("offscreen platform did not deliver hover")
    assert x.toolTip() == x.tooltip_text()
    QTest.mouseMove(vp, pt + QPoint(0, 200)); QApplication.processEvents()
    assert not x.hovered and all(y.opacity() == 1.0 for y in wires(w))


def test_click_wire_selects_exactly_both_nodes(qtbot, bp_text):
    w = make(qtbot, bp_text)
    node(w, "K2Node_IfThenElse_0").setSelected(True)
    x = wire_between(w, "K2Node_Event_0", "K2Node_CallFunction_0")
    QTest.mouseClick(w.view.viewport(), Qt.LeftButton, Qt.NoModifier, w.view.mapFromScene(x.path().pointAtPercent(0.5)))
    assert sel(w) == {"K2Node_Event_0", "K2Node_CallFunction_0"}
    assert "2 nodes selected" in w.details.summary.text()


def test_double_click_pin_selects_linked_nodes(qtbot, bp_text):
    w = make(qtbot, bp_text)
    p = pinitem(w, "K2Node_IfThenElse_0", "Condition")
    vp = w.view.viewport()
    pt = w.view.mapFromScene(p.scene_anchor())
    QTest.mouseClick(vp, Qt.LeftButton, Qt.NoModifier, pt)
    QTest.mouseDClick(vp, Qt.LeftButton, Qt.NoModifier, pt)
    assert sel(w) == {"K2Node_IfThenElse_0", "K2Node_VariableGet_0"}


def test_double_click_pin_method_fanout(qtbot):
    w = render_graph(qtbot, many_links_graph(4))
    pinitem(w, "S", "Out").mouseDoubleClickEvent(type("E", (), {"accept": lambda s: None})())
    assert sel(w) == {"S", "T0", "T1", "T2", "T3"}


def two_components(bp_text):
    other = (FIX / "cycle_bp.txt").read_text()
    other = other.replace("K2Node_Event_0", "K2Node_Event_9").replace("K2Node_CallFunction_0", "K2Node_CallFunction_8") \
                 .replace("K2Node_CallFunction_1", "K2Node_CallFunction_7")
    return bp_text + other


def test_alt_click_selects_whole_component_only(qtbot, bp_text):
    w = make(qtbot, two_components(bp_text))
    assert len(w.node_items()) == 7
    for n in ("K2Node_Event_9", "K2Node_CallFunction_8", "K2Node_CallFunction_7"):
        node(w, n).setPos(5000, 5000 + 200 * int(n[-1]))
    t = node(w, "K2Node_Event_0")
    QTest.mouseClick(w.view.viewport(), Qt.LeftButton, Qt.AltModifier, w.view.mapFromScene(t.sceneBoundingRect().center()))
    assert sel(w) == {"K2Node_Event_0", "K2Node_CallFunction_0", "K2Node_IfThenElse_0", "K2Node_VariableGet_0"}


def test_connected_component_method(qtbot, bp_text):
    w = make(qtbot, two_components(bp_text))
    comp = w.scene.connected_component(node(w, "K2Node_Event_9"))
    assert {i.node.name for i in comp} == {"K2Node_Event_9", "K2Node_CallFunction_8", "K2Node_CallFunction_7"}


@pytest.mark.parametrize("tid", list(theme.themes()))
def test_hover_and_tooltips_all_themes(qtbot, bp_text, tid):
    from PySide6.QtCore import qInstallMessageHandler
    msgs = []
    old = qInstallMessageHandler(lambda t, c, m: msgs.append(m))
    try:
        theme.set_theme(tid)
        w = make(qtbot, bp_text)
        x = wire_between(w, "K2Node_Event_0", "K2Node_CallFunction_0")
        x.hoverEnterEvent(None); w.grab(); x.hoverLeaveEvent(None)
        p = pinitem(w, "K2Node_CallFunction_0", "InString")
        p.hoverEnterEvent(None); w.grab(); p.hoverLeaveEvent(None)
        assert p.tooltip_html() and x.tooltip_text()
    finally:
        qInstallMessageHandler(old)
    assert [m for m in msgs if "stylesheet" in m.lower() or "parse" in m.lower()] == []


def test_hover_on_300_nodes_cheap_no_link_recompute(qtbot, monkeypatch):
    from test_golden_scale import synthetic
    w = make(qtbot, synthetic(300))
    import app.blueprint.links as links
    calls = {"n": 0}
    orig = links.resolve_links
    monkeypatch.setattr(links, "resolve_links", lambda g: (calls.__setitem__("n", calls["n"] + 1), orig(g))[1])
    ws = wires(w)
    assert len(ws) == 299
    pins = list(node(w, "K2Node_CallFunction_150").pin_items.values())
    t = time.perf_counter()
    for x in ws[:50]:
        x.hoverEnterEvent(None); x.hoverLeaveEvent(None)
    for p in pins:
        p.hoverEnterEvent(None); p.tooltip_html(); p.hoverLeaveEvent(None)
    per = (time.perf_counter() - t) / (50 + len(pins))
    assert calls["n"] == 0 and per < 0.05, per
