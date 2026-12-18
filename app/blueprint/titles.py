"""Friendly node titles (pure)."""
import re

NICE = {
    "ExecutionSequence": "Sequence", "IfThenElse": "Branch", "ForEachLoop": "For Each Loop",
    "ForEachLoopWithBreak": "For Each Loop (Break)", "ForLoop": "For Loop", "WhileLoop": "While Loop",
    "DoOnce": "Do Once", "DoN": "Do N", "FlipFlop": "Flip Flop", "SpawnActorFromClass": "Spawn Actor From Class",
}


def split_camel(s: str) -> str:
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", s)


def node_title(node) -> str:
    if "Knot" in (node.class_name or ""):
        return "Reroute"
    base = node.display_name or node.name or ""
    if base.startswith("K2Node_"):
        base = base[7:]
    base = re.sub(r"_\d+$", "", base)
    if base in NICE:
        return NICE[base]
    if base == "DynamicCast" or "DynamicCast" in (node.class_name or "") and base in ("", "DynamicCast"):
        for p in node.pins:
            if p.direction == "EGPD_Output" and p.category != "exec" and p.name.startswith("As") \
                    and len(p.name) > 2:
                return "Cast To " + p.name[2:].strip()
        return "Cast"
    return base
