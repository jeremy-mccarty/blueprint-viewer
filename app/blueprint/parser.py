import re
from app.blueprint.titles import split_camel
from app.blueprint.graph import BlueprintGraph, Node, Pin

# regular expressions for simple fields; pin blocks require balanced-paren handling
PIN_REGEX = r"CustomProperties Pin \((.*?)\)"  # kept for backward compatibility but not used
LINKEDTO_REGEX = r"LinkedTo=\(([^)]+)\)"


def _extract_pin_blocks(block: str) -> list[str]:
    """
    Return a list of pin definitions from a node block.

    The Blueprints format embeds parentheses in several places (e.g. NSLOCTEXT and structures),
    so a naive regex will stop at the first closing parenthesis. This helper scans for
    "CustomProperties Pin (" and then collects text until the matching closing paren at the same nesting level.
    """
    # Improved: Use explicit state tracking for balanced parentheses
    blocks = []
    start_idx = 0
    marker = "CustomProperties Pin ("
    while True:
        idx = block.find(marker, start_idx)
        if idx == -1:
            break
        pos = idx + len(marker)
        depth = 1
        i = pos
        while i < len(block) and depth > 0:
            if block[i] == "(":
                depth += 1
            elif block[i] == ")":
                depth -= 1
            i += 1
        # text between pos and i-1 is the interior of the pin tuple
        blocks.append(block[pos:i-1])
        start_idx = i
    return blocks

def _parse_comment(block: str):
    """Comment box: NodeComment text, position and size."""
    name = re.search(r'Name="([^"]+)"', block)
    if not name:
        return None
    num = lambda key: int(m.group(1)) if (m := re.search(key + r'=(-?\d+)', block)) else 0
    text = re.search(r'NodeComment="((?:[^"\\]|\\.)*)"', block)
    return Node(name=name.group(1), display_name=text.group(1).replace('\\"', '"') if text else "Comment",
                class_name="Comment", x=num("NodePosX"), y=num("NodePosY"),
                width=num("NodeWidth") or 400, height=num("NodeHeight") or 200, color=_comment_color(block))


def _comment_color(block):
    m = re.search(r"CommentColor=\(R=([\d.eE+-]+),G=([\d.eE+-]+),B=([\d.eE+-]+),A=([\d.eE+-]+)\)", block)
    return tuple(float(v) for v in m.groups()) if m else None


def _member(block):
    """-> (MemberName, owner class) of the node's Function/Variable/Event reference."""
    ref = re.search(r"(?:Function|Variable|Event)Reference=\((.*?)\)(?=\s|$)", block)
    body = ref.group(1) if ref else ""
    name = re.search(r'MemberName="([^"]*)"', body)
    parent = re.search(r'MemberParent="?([^",)]*)', body)
    owner = re.split(r"[./]", parent.group(1).rstrip("'"))[-1] if parent else ""
    return (name.group(1) if name else ""), (owner[:-2] if owner.endswith("_C") else owner)


def parse_blueprint_text(text: str) -> BlueprintGraph:
    graph = BlueprintGraph()
    if m := re.search(r"/([\w\-]+)\.[\w\-]+:([\w\-]+)\.", text):
        graph.asset = m.group(1)
        graph.name = f"{m.group(1)}:{m.group(2)}"
    # Split only top-level Begin Object blocks
    node_blocks = []
    lines = text.splitlines()
    current_block = []
    depth = 0
    for line in lines:
        if line.strip().startswith("Begin Object"):
            if depth == 0:
                current_block = [line]
            else:
                current_block.append(line)
            depth += 1
        elif line.strip().startswith("End Object"):
            depth -= 1
            if depth == 0:
                current_block.append(line)
                node_blocks.append("\n".join(current_block))
                current_block = []
            elif depth > 0:
                current_block.append(line)
        else:
            if depth > 0:
                current_block.append(line)

    for block in node_blocks:
        # Accept BlueprintGraph nodes and Material nodes
        is_blueprint_node = "Class=/Script/BlueprintGraph.K2Node" in block
        is_material_node = re.search(r'Class=/Script/UnrealEd\.MaterialGraphNode', block) is not None
        if re.search(r'Class=/Script/\w+\.(EdGraphNode_Comment|K2Node_Comment)\b', block):
            node = _parse_comment(block)
            if node:
                graph.nodes.append(node)
            continue
        if not (is_blueprint_node or is_material_node):
            continue

        # Node basic info
        name_match = re.search(r'Name="([^"]+)"', block)
        x_match = re.search(r'NodePosX=([-]?\d+)', block)
        y_match = re.search(r'NodePosY=([-]?\d+)', block)

        if not name_match:
            continue

        # Isolate Material node logic
        if is_material_node:
            # Extract inner MaterialExpression class and name, even if on separate lines
            expr_class = None
            expr_name = None
            found_inner = False
            for line in block.splitlines():
                if not found_inner:
                    class_match = re.search(r'Begin Object Class=/Script/Engine\.(MaterialExpression\w+)', line)
                    if class_match:
                        expr_class = class_match.group(1)
                        found_inner = True
                        same_line = re.search(r'Name="([^"]+)"', line)
                        if same_line:
                            expr_name = same_line.group(1)
                            break
                elif expr_class and expr_name is None:
                    name_match_inner = re.search(r'Name="([^"]+)"', line)
                    if name_match_inner:
                        expr_name = name_match_inner.group(1)
                        break
            # If not found, try MaterialExpression= line
            if not expr_class or not expr_name:
                mat_expr_match = re.search(r'MaterialExpression="/Script/Engine\.(MaterialExpression\w+)\'([^"\']+)', block)
                if mat_expr_match:
                    expr_class = mat_expr_match.group(1)
                    expr_name = mat_expr_match.group(2)
            if expr_class and expr_name:
                class_name = expr_class
                node_name = expr_name
            else:
                node_name = name_match.group(1)
                class_name = "MaterialGraphNode"
        else:
            # Use CustomFunctionName if present, otherwise Name
            custom_name_match = re.search(r'CustomFunctionName="([^"]*)"', block)
            node_name = name_match.group(1)
            if custom_name_match and custom_name_match.group(1).strip():
                node_name = custom_name_match.group(1)

            # Simplify names based on class
            class_name = ""
            class_match = re.search(r'Class=/Script/BlueprintGraph\.([^ ]+)', block)
            if class_match:
                class_name = class_match.group(1)
                if class_name == "K2Node_VariableGet":
                    node_name = "Get"
                elif class_name == "K2Node_VariableSet":
                    node_name = "Set"
                elif class_name == "K2Node_Event":
                    event_match = re.search(r'EventReference=\([^)]*MemberName="([^"]+)"', block)
                    if event_match and event_match.group(1):
                        member_name = event_match.group(1)
                        if member_name.startswith("Receive"):
                            node_name = member_name[7:]  # remove "Receive"
                        else:
                            node_name = member_name
                elif class_name == "K2Node_MacroInstance":
                    macro_match = re.search(r'MacroGraph="([^"]+)"', block)
                    if macro_match and macro_match.group(1):
                        full_path = macro_match.group(1)
                        node_name = full_path.split(':')[-1].rstrip("'")
                elif class_name == "K2Node_CallMacro":
                    macro_match = re.search(r'MacroName="([^"]+)"', block)
                    if macro_match and macro_match.group(1):
                        node_name = macro_match.group(1)
                elif class_name == "K2Node_CallFunction":
                    func_match = re.search(r'FunctionReference=\([^)]*MemberName="([^"]+)"', block)
                    if func_match and func_match.group(1):
                        node_name = func_match.group(1)
                elif class_name == "K2Node_SwitchName":
                    node_name = "Switch"
                elif class_name == "K2Node_PromotableOperator":
                    op_match = re.search(r'OperationName="([^"]+)"', block)
                    if op_match and op_match.group(1):
                        op = op_match.group(1)
                        if op == "Greater":
                            node_name = ">"
                        elif op == "Less":
                            node_name = "<"
                        elif op == "Equal":
                            node_name = "=="
                        elif op == "NotEqual":
                            node_name = "!="
                        else:
                            node_name = op
                # Fallback for other K2Node_ or K2_ prefixes
                else:
                    if node_name.startswith("K2Node_"):
                        node_name = node_name[7:]  # remove "K2Node_"
                    elif node_name.startswith("K2_"):
                        node_name = node_name[3:]  # remove "K2_"
                    # Strip trailing _number
                    if "_" in node_name and node_name.split("_")[-1].isdigit():
                        node_name = "_".join(node_name.split("_")[:-1])

            if node_name == "VSize":
                node_name = "VectorLength"
            elif node_name == "IfThenElse":
                node_name = "Branch"

        node = Node(
            name=name_match.group(1),
            display_name=node_name,
            class_name=class_name,
            x=int(x_match.group(1)) if x_match else 0,
            y=int(y_match.group(1)) if y_match else 0,
            pins=[]
        )
        node.func, node.owner = _member(block)
        if m := re.search(r'OperationName="([^"]+)"', block):
            node.op = m.group(1)
        cm = re.search(r'NodeComment="((?:[^"\\]|\\.)*)"', block)
        if cm:
            node.comment = cm.group(1).replace('\\"', '"')
        if class_name == "K2Node_CallFunction":
            parent = re.search(r"MemberParent=[^,)]*\.(\w+)'", block)
            if parent and not parent.group(1).endswith(("Library", "Statics")) and parent.group(1) != "Class":
                node.subtitle = "Target is " + split_camel(parent.group(1))

        # Parse pins (balanced parentheses extraction handles nested tuples)
        for pin_block in _extract_pin_blocks(block):
            pin_id_match = re.search(r"PinId=([\w\d]+)", pin_block)
            pin_name_match = re.search(r'PinName="([^"]+)"', pin_block)
            direction_match = re.search(r'Direction="([^"]+)"', pin_block)
            default_value_match = re.search(r'DefaultValue="((?:[^"\\]|\\.)*)"', pin_block)
            pin_category_match = re.search(r'PinType\.PinCategory="([^"]+)"', pin_block)
            hidden_match = re.search(r'bHidden=(True|False)', pin_block)
            sub_obj = re.search(r"PinType\.PinSubCategoryObject=[^,)]*?([\w\-]+)'?\"?(?:,|$)", pin_block)
            sub_cat = re.search(r'PinType\.PinSubCategory="([^"]*)"', pin_block)
            subtype = (sub_obj.group(1) if sub_obj else "") or (sub_cat.group(1) if sub_cat else "")
            if subtype.strip("'\" ").lower() == "none":  # UE writes PinSubCategoryObject=None for "no object"
                subtype = (sub_cat.group(1) if sub_cat and sub_cat.group(1).lower() != "none" else "")

            # Material node pin direction inference
            if is_material_node:
                # If pin name is 'Output' or Direction is EGPD_Output, treat as output
                pin_name = pin_name_match.group(1) if pin_name_match else ""
                if direction_match and direction_match.group(1):
                    direction = direction_match.group(1)
                elif pin_name.lower() == "output":
                    direction = "EGPD_Output"
                else:
                    direction = "EGPD_Input"
            else:
                direction = direction_match.group(1) if direction_match else "EGPD_Input"

            pin = Pin(
                pin_id=pin_id_match.group(1) if pin_id_match else "",
                name=pin_name_match.group(1) if pin_name_match else "",
                direction=direction,
                category=pin_category_match.group(1) if pin_category_match else "",
                default_value=default_value_match.group(1) if default_value_match else "",
                hidden=(hidden_match.group(1) == "True") if hidden_match else False,
                subtype=subtype,
                pending_links=[]
            )

            # Robustly extract LinkedTo for wires
            linked_matches = re.findall(LINKEDTO_REGEX, pin_block)
            for lm in linked_matches:
                cleaned = lm.strip().rstrip(',')
                for part in cleaned.split(','):
                    part = part.strip()
                    if part:
                        pin.pending_links.append(part)

            if pin.hidden and pin.pending_links:
                pin.hidden = False  # a linked pin is always shown
            elif class_name == "K2Node_Event" and pin.name == "OutputDelegate":
                pin.hidden = True
            node.pins.append(pin)

        graph.nodes.append(node)

    _resolve_knot_types(graph)
    return graph


def _resolve_knot_types(graph):
    """Reroute pins are wildcards in the file; they take the type of whatever they connect to."""
    knots = [n for n in graph.nodes if "Knot" in (n.class_name or "")]
    if not knots:
        return
    from app.blueprint.links import resolve_links  # local import: links imports graph only
    edges = resolve_links(graph)
    for _ in range(len(knots) + 1):  # knot chains: propagate until stable
        changed = False
        for k in knots:
            cat = ""
            for e in edges:
                for mine, other in ((e.src_node, e.dst_pin), (e.dst_node, e.src_pin)):
                    if mine is k and other.category not in ("", "wildcard"):
                        cat = other.category
            if cat:
                for p in k.pins:
                    if p.category != cat:
                        p.category, changed = cat, True
        if not changed:
            break
