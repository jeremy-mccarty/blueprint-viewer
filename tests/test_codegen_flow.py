from fx import FIX  # noqa: F401
import pytest
from app.blueprint.graph import BlueprintGraph, Node, Pin
from app.blueprint.parser import parse_blueprint_text
from app.codegen import generate


@pytest.fixture
def flow():
    return parse_blueprint_text((FIX / "flow_bp.txt").read_text())


@pytest.mark.parametrize("d", ["cpp", "angelscript", "verse"])
def test_no_todo_for_supported_kinds(flow, d):
    out = generate(flow, d)
    assert "TODO" not in out
    assert "Cast<MyPawn>" in out
    assert "ForEachLoop_ArrayElement" in out
    assert "Delay(1.0)" in out or "Sleep(1.0)" in out
    assert out.count('PrintString("fail")') == 2  # cast-failed branch + switch case A


def test_cpp_structure(flow):
    out = generate(flow, "cpp")
    assert out.count("{") == out.count("}")
    assert "if (auto* DynamicCast_AsMyPawn = Cast<MyPawn>(" in out and "} else {" in out
    assert "for (auto& ForEachLoop_ArrayElement" in out
    assert "switch (" in out and out.count("break;") == 2 and "case A:" in out
    # loop body precedes the Completed-pin switch; both inside the cast-success branch
    assert out.index("for (") < out.index("switch (") < out.index("} else {")


def test_verse_structure(flow):
    out = generate(flow, "verse")
    assert "{" not in out and "}" not in out
    assert "A =>" in out and "else:" in out


def test_unsupported_node_gets_readable_todo():
    n = Node("K2Node_Weird_0", display_name="Weird", class_name="K2Node_Weird",
             pins=[Pin("1", "execute", "EGPD_Input", category="exec")])
    e = Node("E", display_name="BeginPlay", class_name="K2Node_Event",
             pins=[Pin("2", "then", "EGPD_Output", category="exec", pending_links=["K2Node_Weird_0 1"])])
    out = generate(BlueprintGraph([e, n]), "cpp")
    assert "TODO:" in out and "Weird" in out


def test_cast_without_failed_pin_or_links_does_not_crash():
    e = Node("E", display_name="Go", class_name="K2Node_CustomEvent",
             pins=[Pin("1", "then", "EGPD_Output", category="exec", pending_links=["C 2"])])
    c = Node("C", display_name="DynamicCast", class_name="K2Node_DynamicCast",
             pins=[Pin("2", "execute", "EGPD_Input", category="exec")])
    out = generate(BlueprintGraph([e, c]), "cpp")
    assert "Cast<" in out and out.count("{") == out.count("}")


def test_loop_cycle_terminates():
    t = (FIX / "flow_bp.txt").read_text()
    # make Delay.then feed back into the loop's execute
    t = t.replace('PinName="then",Direction="EGPD_Output",PinType.PinCategory="exec",PersistentGuid=0,)\nEnd Object\nBegin Object Class=/Script/BlueprintGraph.K2Node_SwitchName',
                  'PinName="then",Direction="EGPD_Output",PinType.PinCategory="exec",LinkedTo=(K2Node_MacroInstance_0 F1),PersistentGuid=0,)\nEnd Object\nBegin Object Class=/Script/BlueprintGraph.K2Node_SwitchName')
    for d in ("cpp", "verse"):
        assert len(generate(parse_blueprint_text(t), d)) < 5000
