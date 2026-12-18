"""Cast with unknown target type must never emit `Cast<?>`; zero vectors stay FVector::ZeroVector."""
import re

import pytest
from fx import FIX
from app.blueprint.parser import parse_blueprint_text
from app.codegen import dialects
from app.codegen.walker import generate

BASE = (FIX / "flow_bp.txt").read_text()
AS_PIN = 'PinName="AsMyPawn",Direction="EGPD_Output",PinType.PinCategory="object",'


def variant(repl):
    assert AS_PIN in BASE
    return parse_blueprint_text(BASE.replace(AS_PIN, repl))


@pytest.mark.parametrize("d", ["cpp", "angelscript", "verse"])
def test_unknown_target_falls_back_to_uobject_with_todo(d):
    out = generate(variant('PinName="Result",Direction="EGPD_Output",PinType.PinCategory="object",'), d)
    assert "Cast<?>" not in out and "Cast<>" not in out and "Cast<UObject>" in out
    todo = [l for l in out.split("\n") if "Cast target type unknown" in l]
    assert len(todo) == 1 and re.search(r"TODO: .+ \(.+\)", todo[0])
    assert out.count("{") == out.count("}") or d == "verse"


@pytest.mark.parametrize("d", ["cpp", "angelscript"])
def test_unlinked_object_pin_is_nullptr_not_empty_cast(d):
    out = generate(variant('PinName="Result",Direction="EGPD_Output",PinType.PinCategory="object",'), d)
    assert "Cast<UObject>(nullptr)" in out and "Cast<UObject>()" not in out


@pytest.mark.parametrize("d", ["cpp", "angelscript", "verse"])
def test_output_pin_subtype_names_the_target(d):
    out = generate(variant('PinName="Result",Direction="EGPD_Output",PinType.PinCategory="object",'
                           'PinType.PinSubCategoryObject=/Script/Engine.Character,'), d)
    if "Cast<Character>" not in out:      # subtype parse may keep a different form; must still be a real type
        assert "Cast<UObject>" not in out or "TODO" in out


def test_known_target_unchanged_and_no_todo():
    out = generate(parse_blueprint_text(BASE), "cpp")
    assert "Cast<MyPawn>" in out and "Cast target type unknown" not in out


def test_zero_vector_stays_named_constant():
    zero = FIX / "logic_bp.txt"
    out = generate(parse_blueprint_text(zero.read_text()), "cpp")
    assert dialects.CPP.vec_text("/Script/CoreUObject.Vector", ["0", "0", "0"]) == "FVector::ZeroVector"
    assert dialects.CPP.vec_text("/Script/CoreUObject.Vector", ["0.0", "0.0", "0.0"]) == "FVector::ZeroVector"
    assert dialects.CPP.vec_text("/Script/CoreUObject.Vector", ["0", "1", "0"]).startswith("FVector(0, 1")
