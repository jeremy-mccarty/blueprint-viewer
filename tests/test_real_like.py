from fx import FIX  # noqa: F401
import re
import time
import pytest
from PySide6.QtWidgets import QApplication
from app.blueprint.links import resolve_links, unresolved
from app.blueprint.parser import parse_blueprint_text
from app.codegen import generate
from app.codegen.walker import generate_with_map
from app.scene import layout
from app.scene.comment_item import CommentItem
from app.scene.wire_item import WireItem
from app.ui.main_window import MainWindow

DIALECTS = ["cpp", "angelscript", "verse"]
TEXT = (FIX / "real_like_bp.txt").read_text()


@pytest.fixture(scope="module")
def graph():
    return parse_blueprint_text(TEXT)


def code(d):
    return generate(parse_blueprint_text(TEXT), d)


def strip_comments_and_strings(s):
    out = []
    for l in s.split("\n"):
        l = re.sub(r'"(?:[^"\\]|\\.)*"', '""', l)
        l = l.split("//")[0].split("#")[0]
        out.append(l)
    return "\n".join(out)


# ---------------- parse
def test_parse_counts_and_links(graph):
    assert len([n for n in graph.nodes if n.class_name == "Comment"]) == 3
    assert len([n for n in graph.nodes if n.class_name != "Comment"]) == 23
    assert unresolved(graph) == []
    assert len(resolve_links(graph)) >= 25


def test_split_pins_and_hidden_flags(graph):
    n = {x.name: x for x in graph.nodes}["K2Node_CallFunction_0"]
    pins = {p.name: p for p in n.pins}
    assert pins["HitResult"].hidden and not pins["HitResult_Location"].hidden
    assert pins["HitResult_Location"].subtype in ("Vector", "")
    assert "None" not in {p.subtype for x in graph.nodes for p in x.pins}


def test_enum_pin_default_and_subtype(graph):
    n = {x.name: x for x in graph.nodes}["K2Node_EnumEquality_0"]
    b = [p for p in n.pins if p.name == "B"][0]
    assert b.default_value == "NewEnumerator1" and b.category == "byte"
    assert "E_DemoState" in b.subtype


# ---------------- identifiers & operators
IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


@pytest.mark.parametrize("d", DIALECTS)
def test_every_identifier_is_valid(d):
    out = strip_comments_and_strings(code(d))
    toks = set(re.findall(r"[A-Za-z_]\w*(?:-(?!>)\w+)*", out))
    bad = [t for t in toks if not IDENT.match(t)]
    assert bad == [], bad
    assert "Var-A-REF" not in out and "b-IsMoving" not in out
    # hyphenated source names are sanitised, not dropped
    assert re.search(r"Var_A_REF|VarAREF", out)


@pytest.mark.parametrize("d", DIALECTS)
def test_no_raw_operator_node_names(d):
    out = code(d)
    for bad in ("GreaterEqual", "NotEqual", "CommutativeAssociativeBinaryOperator(", "EnumEquality(", "BooleanAND"):
        assert bad not in out, bad


def test_operators_rendered_as_symbols_cpp():
    out = code("cpp")
    assert ">=" in out and "!=" in out and "&&" in out and "==" in out
    assert out.count("&&") == 3                     # BooleanAND with A,B,C,D => three joins
    assert "NewEnumerator1" in out
    assert re.search(r"3\b", out)


def test_verse_operator_spelling():
    out = code("verse")
    assert ">=" in out and "<>" in out and "and" in out


# ---------------- hoisting / locals
@pytest.mark.parametrize("d", DIALECTS)
def test_pure_call_hoisted_once_and_no_duplicate_locals(d):
    out = code(d)
    assert out.count("GetSampleCount(") == 1, out
    decl = re.findall(r"^\s*(?:auto|int32|int|bool|double|float|FVector|[A-Z]\w*\*?)\s+(\w+)\s*=", out, re.M) if d != "verse" \
        else re.findall(r"^\s*(\w+)\s*:=", out, re.M)
    assert len(decl) == len(set(decl)), decl


def test_hoisted_local_used_by_both_consumers_cpp():
    out = code("cpp")
    m = re.search(r"(\w+) = GetSampleCount\(\);", out)
    assert m
    name = m.group(1)
    assert out.count(name) >= 3                     # declaration + comparison + DrawSampleMarker arg


# ---------------- split pins
@pytest.mark.parametrize("d", DIALECTS)
def test_split_pin_consumers_use_member_access(d):
    out = code(d)
    assert "GetSampleTraceResult(" in out
    assert out.count("GetSampleTraceResult(") == 1  # evaluated once, hoisted
    assert re.search(r"\w+\.Location\b", out)
    assert not re.search(r"SetSampleLocation\(GetSampleTraceResult\(\)\)", out)


# ---------------- member calls
def test_member_calls_use_arrow_with_three_targets():
    out = code("cpp")
    targets = re.findall(r"(\w+)->SetSampleState\(", out)
    assert len(targets) == 3 and len(set(targets)) == 3, out
    assert all(IDENT.match(t) for t in targets)
    assert len({t for t in targets if "Actor" in t}) == 3


def test_member_calls_in_other_dialects():
    for d, sep in (("angelscript", "."), ("verse", ".")):
        targets = re.findall(r"(\w+)\.SetSampleState\(", code(d))
        assert len(set(targets)) == 3, (d, code(d))


def test_isvalid_macro_becomes_condition():
    out = code("cpp")
    assert re.search(r"if \(IsValid\(\w+\)\) \{", out), out
    assert not re.search(r"^\s*IsValid\(", out, re.M)


def test_class_name_derived_from_export_path():
    out = code("cpp")
    assert "AMyActor" not in out
    assert re.search(r"\b[AU]?BP_Demo::Tick\(", out) or re.search(r"\bABP_Demo::", out) or re.search(r"\bBP_Demo::", out), out


def test_comments_emitted_before_contained_nodes():
    out = code("cpp")
    assert "// Tick Gate" in out and "// Reset States" in out
    assert out.index("// Reset States") < out.index("SetSampleState")
    assert out.index("// Tick Gate") < out.index("IsValid(")
    # nested comment text appears too, after its parent
    assert "Entry (tick)" in out and out.index("// Tick Gate") < out.index("Entry (tick)")


@pytest.mark.parametrize("d", DIALECTS)
def test_balanced_and_clean(d):
    out = code(d)
    assert "K2Node_" not in out
    assert out.count("{") == out.count("}") and out.count("(") == out.count(")")
    assert "\t" not in out and "\n\n\n" not in out


@pytest.mark.parametrize("d", DIALECTS)
def test_line_map_valid(graph, d):
    text, lm = generate_with_map(graph, d)
    assert text == generate(graph, d)
    names = {n.name for n in graph.nodes}
    for line, owners in lm.items():
        assert 0 <= line < len(text.splitlines()) and set(owners) <= names
    assert len(lm) >= 8


# ---------------- scene/UI
@pytest.fixture
def win(qtbot):
    w = MainWindow(); qtbot.addWidget(w); w.resize(1400, 900); w.show()
    w.text.setPlainText(TEXT); w.render()
    return w


def test_zoom_and_everything_fits_after_render(win):
    assert 0.25 <= win.view.zoom <= 1.0, win.view.zoom
    vis = win.view.mapToScene(win.view.viewport().rect()).boundingRect()
    assert vis.contains(win.scene.itemsBoundingRect())
    # padding: not flush against the viewport edge
    r = win.scene.itemsBoundingRect()
    assert vis.left() < r.left() and vis.top() < r.top() and vis.right() > r.right() and vis.bottom() > r.bottom()


def test_comment_fill_uses_comment_color_not_blue(win):
    cs = [i for i in win.scene.items() if isinstance(i, CommentItem)]
    assert len(cs) == 3
    for c in cs:
        col = c.fill_color()
        assert abs(col.redF() - 0.15) < 0.02 and abs(col.greenF() - 0.15) < 0.02 and abs(col.blueF() - 0.15) < 0.02
        assert 0.4 <= col.alphaF() <= 0.6


def test_hidden_and_unlinked_delegate_pins_not_rendered(win):
    ev = [i for i in win.node_items() if i.node.name == "K2Node_Event_0"][0]
    names = {p.pin.name for p in ev.pin_items.values()}
    assert "OutputDelegate" not in names and {"then", "DeltaSeconds"} <= names
    for i in win.node_items():
        for p in i.pin_items.values():
            assert not p.pin.hidden
    cf = [i for i in win.node_items() if i.node.name == "K2Node_CallFunction_0"][0]
    assert "HitResult" not in {p.pin.name for p in cf.pin_items.values()}


def test_unlinked_hidden_self_not_in_layout(win):
    g = win.graph
    for n in g.nodes:
        for p in layout.visible_pins(n):
            assert not p.hidden


def test_wires_attach_everywhere(win):
    for x in win.scene.items():
        if isinstance(x, WireItem):
            assert x.path().pointAtPercent(0) == x.src.mapToScene(0, 0)
            assert x.path().pointAtPercent(1) == x.dst.mapToScene(0, 0)


def test_parse_render_format_under_one_second(qtbot):
    w = MainWindow(); qtbot.addWidget(w); w.resize(1400, 900); w.show()
    w.text.setPlainText(TEXT)
    t = time.perf_counter()
    w.render()
    w.format_action.trigger()
    QApplication.processEvents()
    assert time.perf_counter() - t < 1.0


def test_format_no_overlaps_and_comments_wrap(win):
    win.format_action.trigger()
    its = win.node_items()
    for k, a in enumerate(its):
        for b in its[k + 1:]:
            assert not a.sceneBoundingRect().intersects(b.sceneBoundingRect()), (a.node.name, b.node.name)
    cs = [i for i in win.scene.items() if isinstance(i, CommentItem)]
    assert cs
    for c in cs:
        assert c.sceneBoundingRect().width() > 20


def test_export_png_svg(win, tmp_path):
    assert win.export_png(str(tmp_path / "r.png")) and (tmp_path / "r.png").stat().st_size > 0
    win.export_svg(str(tmp_path / "r.svg"))
    assert (tmp_path / "r.svg").stat().st_size > 1000


# ---------------- escaped quotes fixture
QUOTE = (FIX / "quote_bp.txt").read_text()


def test_quote_default_parsed_raw():
    p = parse_blueprint_text(QUOTE).nodes[1].pins[1]
    assert p.default_value in ('He said \\"hi\\"', 'He said "hi"')


@pytest.mark.parametrize("d", DIALECTS)
def test_escaped_quote_emitted_once(d):
    out = generate(parse_blueprint_text(QUOTE), d)
    line = [l for l in out.split("\n") if "PrintString" in l][0]
    assert 'PrintString("He said \\"hi\\"")' in line, line
    assert "\\\\" not in line


@pytest.mark.parametrize("d", DIALECTS)
def test_struct_default_literal_does_not_leak_commas(d):
    """NotEqual's vector default '0, 0, 0' must become one expression, not split the condition."""
    out = code(d)
    assert not re.search(r"^\s*\d+,\s*$", out, re.M), out
    cond = out[out.index("GetSampleCount_ReturnValue >="):]
    cond = cond[: cond.index(")" + (" {" if d != "verse" else ":"))]
    assert not re.search(r",\s*\d+\s*(,|&&|and)", cond.replace("\n", " ")), cond


def test_enum_type_prefix_not_doubled():
    out = code("cpp")
    assert "EE_DemoState" not in out and "E_DemoState" in out
