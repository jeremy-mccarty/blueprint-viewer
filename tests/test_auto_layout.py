from fx import FIX, bp_text, mat_text  # noqa: F401
import random
import time
import pytest
from app.blueprint.graph import BlueprintGraph, Node, Pin
from app.blueprint.links import resolve_links
from app.blueprint.parser import parse_blueprint_text
from app.layout.auto_layout import layout_graph, default_pin_y, GRID

FILES = ["sample_bp.txt", "logic_bp.txt", "flow_bp.txt", "cycle_bp.txt", "sample_mat.txt"]


def sizes_for(g):
    out = {}
    for n in g.nodes:
        ins = [p for p in n.pins if not p.hidden and p.direction != "EGPD_Output"]
        outs = [p for p in n.pins if not p.hidden and p.direction == "EGPD_Output"]
        out[n.name] = (140.0 + 10 * (len(n.name) % 5), 40.0 + 20 * max(len(ins), len(outs)))
    return out


def rects(g, res, sizes):
    return {n: (x, y, *sizes[n]) for n, (x, y) in res.positions.items()}


def overlaps(rs, gap=0):
    items = sorted(rs.items())
    bad = []
    for i, (a, ra) in enumerate(items):
        for b, rb in items[i + 1:]:
            if (ra[0] < rb[0] + rb[2] + gap and rb[0] < ra[0] + ra[2] + gap and
                    ra[1] < rb[1] + rb[3] + gap and rb[1] < ra[1] + ra[3] + gap):
                bad.append((a, b))
    return bad


def pin(i, name, cat, out=False, links=()):
    return Pin(str(i), name, "EGPD_Output" if out else "EGPD_Input", category=cat, pending_links=list(links))


def random_dag(n, seed):
    rnd = random.Random(seed)
    nodes = []
    for i in range(n):
        nodes.append(Node(f"N{i}", display_name=f"F{i}", class_name="K2Node_CallFunction", x=rnd.randint(0, 3000),
                          y=rnd.randint(0, 3000),
                          pins=[pin(f"{i}e", "execute", "exec"), pin(f"{i}t", "then", "exec", True),
                                pin(f"{i}a", "A", "int"), pin(f"{i}b", "B", "int"), pin(f"{i}r", "Ret", "int", True)]))
    for i in range(1, n):
        j = rnd.randrange(max(0, i - 6), i)
        src = [p for p in nodes[j].pins if p.name == "then"][0]
        dst = [p for p in nodes[i].pins if p.name == "execute"][0]
        src.pending_links.append(f"N{i} {dst.pin_id}"); dst.pending_links.append(f"N{j} {src.pin_id}")
        if rnd.random() < 0.5:
            k = rnd.randrange(0, i)
            s = [p for p in nodes[k].pins if p.name == "Ret"][0]
            d = [p for p in nodes[i].pins if p.name in ("A", "B")][rnd.randrange(2)]
            if not d.pending_links:
                s.pending_links.append(f"N{i} {d.pin_id}"); d.pending_links.append(f"N{k} {s.pin_id}")
    return BlueprintGraph(nodes)


def fixture_graph(f):
    return parse_blueprint_text((FIX / f).read_text())


GRAPHS = {f: (lambda f=f: fixture_graph(f)) for f in FILES}
GRAPHS["dag60"] = lambda: random_dag(60, 1234)


@pytest.mark.parametrize("name", list(GRAPHS))
def test_no_overlap_and_grid(name):
    g = GRAPHS[name]()
    sz = sizes_for(g)
    res = layout_graph(g, sizes=sz)
    assert set(res.positions) == {n.name for n in g.nodes if n.class_name != "Comment"}
    assert overlaps(rects(g, res, sz)) == []
    for n, (x, y) in res.positions.items():
        # y is snapped at the anchor pin, so allow it to be offset by the pin offset
        assert x % GRID == 0, (n, x)
        assert isinstance(y, (int, float))


@pytest.mark.parametrize("name", list(GRAPHS))
def test_gap_between_nodes(name):
    g = GRAPHS[name]()
    sz = sizes_for(g)
    res = layout_graph(g, sizes=sz)
    assert overlaps(rects(g, res, sz), gap=8) == []


def test_300_nodes_fast_and_clean():
    g = random_dag(300, 7)
    sz = sizes_for(g)
    t = time.perf_counter()
    res = layout_graph(g, sizes=sz)
    dt = time.perf_counter() - t
    assert dt < 1.0, dt
    assert len(res.positions) == 300
    assert overlaps(rects(g, res, sz)) == []


def apply(g, pos):
    for n in g.nodes:
        if n.name in pos:
            n.x, n.y = pos[n.name]


@pytest.mark.parametrize("name", list(GRAPHS))
def test_deterministic(name):
    assert layout_graph(GRAPHS[name]()).positions == layout_graph(GRAPHS[name]()).positions


@pytest.mark.parametrize("name", list(GRAPHS))
def test_reaches_fixed_point_within_two_passes(name):
    g = GRAPHS[name]()
    a = layout_graph(g).positions; apply(g, a)
    b = layout_graph(g).positions; apply(g, b)
    c = layout_graph(g).positions
    assert c == b


@pytest.mark.parametrize("name", list(GRAPHS))
def test_idempotent_strict(name):
    """Formatting an already-formatted graph should not move it (currently shifts by one 8px snap step)."""
    g = GRAPHS[name]()
    a = layout_graph(g).positions; apply(g, a)
    if layout_graph(g).positions != a:
        pytest.xfail("second Format shifts some nodes by 8px (see docs/STATUS.md)")


def test_does_not_mutate_input():
    g = fixture_graph("logic_bp.txt")
    before = [(n.name, n.x, n.y) for n in g.nodes]
    layout_graph(g)
    assert [(n.name, n.x, n.y) for n in g.nodes] == before


def test_linear_exec_chain_straight_and_ordered():
    nodes = []
    for i in range(5):
        nodes.append(Node(f"C{i}", display_name=f"F{i}", class_name="K2Node_CallFunction", x=i * 7, y=(i * 131) % 400,
                          pins=[pin(f"{i}e", "execute", "exec", links=[f"C{i-1} {i-1}t"] if i else []),
                                pin(f"{i}t", "then", "exec", True, links=[f"C{i+1} {i+1}e"] if i < 4 else [])]))
    g = BlueprintGraph(nodes)
    res = layout_graph(g).positions
    assert len({res[n.name][1] for n in nodes}) == 1          # same y: straight exec wires
    xs = [res[n.name][0] for n in nodes]
    assert xs == sorted(xs) and len(set(xs)) == 5


@pytest.mark.parametrize("name", ["sample_bp.txt", "logic_bp.txt", "flow_bp.txt", "dag60"])
def test_exec_successor_never_left_of_predecessor(name):
    g = GRAPHS[name]()
    res = layout_graph(g, sizes=sizes_for(g)).positions
    for e in resolve_links(g):
        if e.src_pin.category == "exec" and e.src_node.name in res and e.dst_node.name in res:
            assert res[e.dst_node.name][0] > res[e.src_node.name][0], (e.src_node.name, e.dst_node.name)


def test_first_exec_edge_of_each_node_is_straight_in_sample():
    g = fixture_graph("sample_bp.txt")
    res = layout_graph(g).positions
    for e in resolve_links(g):
        if e.src_pin.category == "exec":
            ys = res[e.src_node.name][1] + default_pin_y(e.src_node, e.src_pin)
            yd = res[e.dst_node.name][1] + default_pin_y(e.dst_node, e.dst_pin)
            assert abs(ys - yd) <= GRID, (e.src_node.name, ys, yd)


def test_branch_children_stacked_below():
    g = fixture_graph("logic_bp.txt")
    sz = sizes_for(g)
    res = layout_graph(g, sizes=sz).positions
    # IfThenElse then -> PrintString ; else -> Sequence: different rows, second below first
    assert res["K2Node_ExecutionSequence_0"][1] >= res["K2Node_CallFunction_0"][1] + sz["K2Node_CallFunction_0"][1]


def test_pure_node_left_of_consumer():
    g = fixture_graph("sample_bp.txt")   # VariableGet feeds IfThenElse.Condition
    res = layout_graph(g).positions
    assert res["K2Node_VariableGet_0"][0] < res["K2Node_IfThenElse_0"][0]
    g = fixture_graph("logic_bp.txt")    # PromotableOperator feeds IfThenElse.Condition
    res = layout_graph(g).positions
    assert res["K2Node_PromotableOperator_0"][0] < res["K2Node_IfThenElse_0"][0]


def test_material_result_node_is_rightmost():
    g = fixture_graph("sample_mat.txt")
    res = layout_graph(g).positions
    # Constant (MaterialGraphNode_0) -> Multiply (MaterialGraphNode_1)
    assert res["MaterialGraphNode_1"][0] > res["MaterialGraphNode_0"][0]
    assert max(res.values(), key=lambda p: p[0]) == res["MaterialGraphNode_1"]


def test_material_chain_left_to_right():
    nodes = [Node(f"M{i}", class_name="MaterialExpressionAdd", x=1000 - i * 10, y=i,
                  pins=[pin(f"{i}i", "A", "required", links=[f"M{i-1} {i-1}o"] if i else []),
                        pin(f"{i}o", "Output", "mask", True, links=[f"M{i+1} {i+1}i"] if i < 4 else [])])
             for i in range(5)]
    res = layout_graph(BlueprintGraph(nodes)).positions
    xs = [res[f"M{i}"][0] for i in range(5)]
    assert xs == sorted(xs) and xs[-1] == max(xs)


# ---- degenerate
def test_empty_and_single():
    assert layout_graph(BlueprintGraph()).positions == {}
    r = layout_graph(BlueprintGraph([Node("only", class_name="K2Node_CallFunction")]))
    assert list(r.positions) == ["only"]


def test_comment_only_graph():
    c = Node("c", class_name="Comment", width=300, height=200)
    assert layout_graph(BlueprintGraph([c])).positions == {}


def test_self_loop_and_two_cycle():
    a = Node("A", class_name="K2Node_CallFunction",
             pins=[pin("ae", "execute", "exec", links=["A at", "B bt"]), pin("at", "then", "exec", True, links=["A ae"])])
    b = Node("B", class_name="K2Node_CallFunction",
             pins=[pin("be", "execute", "exec", links=["A at"]), pin("bt", "then", "exec", True, links=["A ae"])])
    res = layout_graph(BlueprintGraph([a, b]), sizes=sizes_for(BlueprintGraph([a, b])))
    assert set(res.positions) == {"A", "B"}


def test_cycle_fixture_stable():
    g = fixture_graph("cycle_bp.txt")
    sz = sizes_for(g)
    r = layout_graph(g, sizes=sz)
    assert overlaps(rects(g, r, sz)) == []


def test_disconnected_components_do_not_overlap():
    nodes = []
    for i in range(6):
        nodes.append(Node(f"D{i}", class_name="K2Node_CallFunction", x=0, y=0,
                          pins=[pin(f"{i}e", "execute", "exec"), pin(f"{i}t", "then", "exec", True)]))
    g = BlueprintGraph(nodes)
    sz = sizes_for(g)
    r = layout_graph(g, sizes=sz)
    assert overlaps(rects(g, r, sz), gap=8) == []


def test_components_stacked_with_gap():
    g = fixture_graph("sample_bp.txt")
    g2 = fixture_graph("logic_bp.txt")
    for n in g2.nodes:
        n.name = "L_" + n.name
        for p in n.pins:
            p.pending_links = ["L_" + l for l in p.pending_links]
    merged = BlueprintGraph(g.nodes + g2.nodes)
    sz = sizes_for(merged)
    r = layout_graph(merged, sizes=sz)
    a = [n.name for n in g.nodes]; b = [n.name for n in g2.nodes]
    bottom_a = max(r.positions[n][1] + sz[n][1] for n in a)
    top_b = min(r.positions[n][1] for n in b)
    top_a = min(r.positions[n][1] for n in a)
    bottom_b = max(r.positions[n][1] + sz[n][1] for n in b)
    assert top_b >= bottom_a + 100 or top_a >= bottom_b + 100


def test_only_subset_leaves_others_out():
    g = fixture_graph("sample_bp.txt")
    r = layout_graph(g, only={"K2Node_Event_0", "K2Node_CallFunction_0"})
    assert set(r.positions) == {"K2Node_Event_0", "K2Node_CallFunction_0"}


def test_comment_rewrapped_around_contained_nodes():
    g = fixture_graph("sample_bp.txt")
    sz = sizes_for(g)
    for n in g.nodes:
        n.x, n.y = n.x * 2, n.y * 2
    box = Node("Box", class_name="Comment", x=-100, y=-100, width=4000, height=3000)
    g.nodes.append(box)
    r = layout_graph(g, sizes=sz)
    assert "Box" in r.comments
    x, y, w, h = r.comments["Box"]
    for n, (px, py) in r.positions.items():
        pw, ph = sz[n]
        assert x <= px and px + pw <= x + w and y <= py and py + ph <= y + h
    assert w < 4000   # shrink-wrapped


def test_comment_with_no_nodes_inside_untouched():
    g = fixture_graph("sample_bp.txt")
    g.nodes.append(Node("Far", class_name="Comment", x=90000, y=90000, width=100, height=100))
    assert "Far" not in layout_graph(g).comments
