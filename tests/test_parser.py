from fx import bp_text, mat_text  # noqa: F401

from app.blueprint.parser import parse_blueprint_text


def by_name(g):
    return {n.name: n for n in g.nodes}


def test_blueprint_nodes_and_display_names(bp_text):
    g = parse_blueprint_text(bp_text)
    n = by_name(g)
    assert len(g.nodes) == 4
    assert n["K2Node_Event_0"].display_name == "BeginPlay"
    assert n["K2Node_CallFunction_0"].display_name == "PrintString"
    assert n["K2Node_IfThenElse_0"].display_name == "Branch"
    assert n["K2Node_VariableGet_0"].display_name == "Get"
    assert n["K2Node_IfThenElse_0"].class_name == "K2Node_IfThenElse"


def test_positions_including_negative(bp_text):
    n = by_name(parse_blueprint_text(bp_text))
    assert (n["K2Node_CallFunction_0"].x, n["K2Node_CallFunction_0"].y) == (300, 0)
    assert n["K2Node_VariableGet_0"].y == -150


def test_pin_fields(bp_text):
    n = by_name(parse_blueprint_text(bp_text))
    pins = {p.name: p for p in n["K2Node_CallFunction_0"].pins}
    assert set(pins) == {"execute", "then", "self", "InString", "Text"}
    assert pins["execute"].direction == "EGPD_Input"
    assert pins["then"].direction == "EGPD_Output"
    assert pins["InString"].default_value == "Hello"
    assert pins["InString"].category == "string"
    assert pins["self"].hidden is True
    assert pins["InString"].hidden is False
    assert pins["execute"].pin_id == "BBBB0001"


def test_nested_parens_in_default_value_do_not_truncate_pin(bp_text):
    n = by_name(parse_blueprint_text(bp_text))
    text = [p for p in n["K2Node_CallFunction_0"].pins if p.name == "Text"][0]
    assert text.category == "text"
    assert "Hi (there)" in text.default_value or text.default_value.startswith("NSLOCTEXT")


def test_linkedto_single_and_multiple(bp_text):
    n = by_name(parse_blueprint_text(bp_text))
    ev_then = n["K2Node_Event_0"].pins[0]
    assert ev_then.pending_links == ["K2Node_CallFunction_0 BBBB0001"]
    out = n["K2Node_VariableGet_0"].pins[0]
    assert out.pending_links == ["K2Node_IfThenElse_0 CCCC0002", "K2Node_Ghost_9 FFFF0009"]
    assert n["K2Node_IfThenElse_0"].pins[2].pending_links == []


def test_material_nodes(mat_text):
    g = parse_blueprint_text(mat_text)
    assert len(g.nodes) == 2
    c, m = g.nodes
    assert c.class_name == "MaterialExpressionConstant"
    
    
    assert c.display_name == "MaterialExpressionConstant_0"
    assert m.class_name == "MaterialExpressionMultiply"
    assert (c.x, c.y) == (-300, -20)
    assert c.pins[0].direction == "EGPD_Output"
    assert m.pins[0].direction == "EGPD_Input"
    assert m.pins[1].direction == "EGPD_Output"


def test_parser_silent(bp_text, mat_text, capsys):
    parse_blueprint_text(bp_text)
    parse_blueprint_text(mat_text)
    assert capsys.readouterr().out == ""


def test_empty_and_whitespace():
    assert parse_blueprint_text("").nodes == []
    assert parse_blueprint_text("  \n\n").nodes == []


def test_garbage():
    for t in ["hello world", "Begin Object\nfoo", "End Object\nEnd Object", "\x00\xff{}()", "CustomProperties Pin ((((("]:
        assert parse_blueprint_text(t).nodes == []


def test_non_k2_object_ignored():
    t = 'Begin Object Class=/Script/Engine.Foo Name="Foo_0"\nNodePosX=1\nEnd Object\n'
    assert parse_blueprint_text(t).nodes == []


def test_unterminated_block_is_dropped(bp_text):
    cut = bp_text.rsplit("End Object", 1)[0]
    assert len(parse_blueprint_text(cut).nodes) == 3


def test_node_without_pins_or_position():
    t = 'Begin Object Class=/Script/BlueprintGraph.K2Node_CallFunction Name="K2Node_CallFunction_7"\nEnd Object\n'
    g = parse_blueprint_text(t)
    assert len(g.nodes) == 1
    assert (g.nodes[0].x, g.nodes[0].y, g.nodes[0].pins) == (0, 0, [])
    # characterization: no FunctionReference -> raw object name kept
    assert g.nodes[0].display_name == "K2Node_CallFunction_7"


def test_crlf_input(bp_text):
    assert len(parse_blueprint_text(bp_text.replace("\n", "\r\n")).nodes) == 4


def test_operator_names():
    t = ('Begin Object Class=/Script/BlueprintGraph.K2Node_PromotableOperator Name="K2Node_PromotableOperator_0"\n'
         '   FunctionReference=(MemberName="Greater_DoubleDouble")\n   OperationName="Greater"\nEnd Object\n')
    assert parse_blueprint_text(t).nodes[0].display_name == ">"


import pytest


def test_material_inner_class_and_clean_name(mat_text):
    c, m = parse_blueprint_text(mat_text).nodes
    assert m.class_name == "MaterialExpressionMultiply"
    assert c.display_name == "MaterialExpressionConstant_0"


def test_pin_subcategory_object_none_is_empty():
    """UE writes PinSubCategoryObject=None for non-object pins; that must not become subtype 'None'."""
    t = ('Begin Object Class=/Script/BlueprintGraph.K2Node_CallFunction Name="K2Node_CallFunction_0"\n'
         '   CustomProperties Pin (PinId=AA,PinName="Cond",PinType.PinCategory="bool",PinType.PinSubCategory="",'
         'PinType.PinSubCategoryObject=None,)\nEnd Object\n')
    assert parse_blueprint_text(t).nodes[0].pins[0].subtype == ""
