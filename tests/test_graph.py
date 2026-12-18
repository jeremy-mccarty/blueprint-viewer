from app.blueprint.graph import BlueprintGraph, Node, Pin


def test_defaults():
    g = BlueprintGraph()
    assert g.nodes == []
    n = Node(name="a")
    assert (n.display_name, n.class_name, n.x, n.y, n.pins, n.width) == ("", "", 0, 0, [], 120)
    p = Pin(pin_id="1", name="x", direction="EGPD_Input")
    assert p.hidden is False and p.pending_links == [] and p.default_value == ""


def test_mutable_defaults_not_shared():
    a, b = Node(name="a"), Node(name="b")
    a.pins.append(Pin("1", "x", "EGPD_Input"))
    assert b.pins == []
    p, q = Pin("1", "x", "EGPD_Input"), Pin("2", "y", "EGPD_Input")
    p.pending_links.append("n 1")
    assert q.pending_links == []
    assert BlueprintGraph().nodes is not BlueprintGraph().nodes
