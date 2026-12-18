from fx import bp_text, mat_text  # noqa: F401
from app.blueprint.graph import BlueprintGraph, Node, Pin
from app.blueprint.links import resolve_links, incoming, outgoing, build_index
from app.blueprint.parser import parse_blueprint_text


def names(edges):
    return {(e.src_node.name, e.src_pin.name, e.dst_node.name, e.dst_pin.name) for e in edges}


def test_bp_edges_once_and_oriented(bp_text):
    g = parse_blueprint_text(bp_text)
    edges = resolve_links(g)
    assert names(edges) == {
        ("K2Node_Event_0", "then", "K2Node_CallFunction_0", "execute"),
        ("K2Node_CallFunction_0", "then", "K2Node_IfThenElse_0", "execute"),
        ("K2Node_VariableGet_0", "bReady", "K2Node_IfThenElse_0", "Condition"),
    }
    assert len(edges) == 3  # both ends list each other; deduped, ghost link skipped
    for e in edges:
        assert e.src_pin.direction == "EGPD_Output"
        assert e.dst_pin.direction == "EGPD_Input"


def test_material_edges(mat_text):
    edges = resolve_links(parse_blueprint_text(mat_text))
    assert len(edges) == 1
    assert edges[0].src_node.name == "MaterialGraphNode_0"
    assert edges[0].dst_pin.name == "A"


def test_incoming_outgoing(bp_text):
    g = parse_blueprint_text(bp_text)
    n = {x.name: x for x in g.nodes}
    cond = n["K2Node_IfThenElse_0"].pins[1]
    e = incoming(g, n["K2Node_IfThenElse_0"], cond)
    assert e.src_node.name == "K2Node_VariableGet_0"
    assert incoming(g, n["K2Node_Event_0"], n["K2Node_Event_0"].pins[0]) is None
    assert len(outgoing(g, n["K2Node_VariableGet_0"], n["K2Node_VariableGet_0"].pins[0])) == 1
    assert outgoing(g, n["K2Node_IfThenElse_0"], n["K2Node_IfThenElse_0"].pins[2]) == []


def test_empty_graph():
    assert resolve_links(BlueprintGraph()) == []


def test_same_pin_id_on_different_nodes_not_ambiguous():
    a = Node("A", pins=[Pin("1", "o", "EGPD_Output", pending_links=["B 1"])])
    b = Node("B", pins=[Pin("1", "i", "EGPD_Input", pending_links=["A 1"])])
    c = Node("C", pins=[Pin("1", "i", "EGPD_Input")])
    edges = resolve_links(BlueprintGraph([a, b, c]))
    assert len(edges) == 1 and edges[0].dst_node is b


def test_one_sided_link_still_resolves():
    a = Node("A", pins=[Pin("1", "o", "EGPD_Output", pending_links=["B 2"])])
    b = Node("B", pins=[Pin("2", "i", "EGPD_Input")])
    assert len(resolve_links(BlueprintGraph([a, b]))) == 1


def test_fanout():
    a = Node("A", pins=[Pin("1", "o", "EGPD_Output", pending_links=["B 2", "C 3"])])
    b = Node("B", pins=[Pin("2", "i", "EGPD_Input")])
    c = Node("C", pins=[Pin("3", "i", "EGPD_Input")])
    g = BlueprintGraph([a, b, c])
    assert len(outgoing(g, a, a.pins[0])) == 2


def test_same_direction_and_malformed_links_skipped():
    a = Node("A", pins=[Pin("1", "o", "EGPD_Output", pending_links=["B 2", "garbage", "", "Z 9"])])
    b = Node("B", pins=[Pin("2", "o2", "EGPD_Output")])
    assert resolve_links(BlueprintGraph([a, b])) == []


def test_node_name_with_space():
    a = Node("My Node", pins=[Pin("1", "o", "EGPD_Output", pending_links=["Other One 2"])])
    b = Node("Other One", pins=[Pin("2", "i", "EGPD_Input")])
    assert len(resolve_links(BlueprintGraph([a, b]))) == 1


def test_build_index(bp_text):
    idx = build_index(parse_blueprint_text(bp_text))
    n, p = idx[("K2Node_CallFunction_0", "BBBB0004")]
    assert p.name == "InString"
