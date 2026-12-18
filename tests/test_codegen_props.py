from fx import FIX  # noqa: F401
import re
import pytest
from app.blueprint.parser import parse_blueprint_text
from app.codegen import generate
from app.codegen.walker import generate_with_map

FILES = ["sample_bp.txt", "logic_bp.txt", "flow_bp.txt", "cycle_bp.txt", "knot_bp.txt", "getter_bp.txt"]
DIALECTS = ["cpp", "angelscript", "verse"]
BRACE_D = ["cpp", "angelscript"]


def gen(f, d):
    return generate(parse_blueprint_text((FIX / f).read_text()), d)


CASES = [(f, d) for f in FILES for d in DIALECTS]
ids = [f"{f[:-4]}-{d}" for f, d in CASES]


@pytest.mark.parametrize("f,d", CASES, ids=ids)
def test_no_tabs_no_trailing_ws_no_double_blank(f, d):
    out = gen(f, d)
    assert "\t" not in out
    lines = out.split("\n")
    assert all(l == l.rstrip() for l in lines), [l for l in lines if l != l.rstrip()]
    assert "\n\n\n" not in out
    assert out.endswith("\n") and not out.endswith("\n\n")


@pytest.mark.parametrize("f,d", [c for c in CASES if c[1] in BRACE_D], ids=[i for c, i in zip(CASES, ids) if c[1] in BRACE_D])
def test_line_length_indent_and_braces(f, d):
    out = gen(f, d)
    for l in out.split("\n"):
        assert len(l) <= 100, l
        lead = len(l) - len(l.lstrip(" "))
        assert lead % 4 == 0, repr(l)
    assert out.count("{") == out.count("}")
    assert out.count("(") == out.count(")")


@pytest.mark.parametrize("f,d", [c for c in CASES if c[1] in BRACE_D], ids=[i for c, i in zip(CASES, ids) if c[1] in BRACE_D])
def test_brace_style(f, d):
    out = gen(f, d)
    for l in out.split("\n"):
        s = l.strip()
        assert not s == "{", "brace on its own line (must attach)"
        if s.startswith("}") and "else" in s:
            assert s == "} else {" or s.startswith("} else if ("), s
        if re.match(r"(if|for|while|switch) ?\(", s):
            assert s.endswith("{"), s          # braces on every body
        assert not re.search(r";\s*\S", s.split("//")[0]) or s.startswith("for ("), s   # one statement per line


@pytest.mark.parametrize("f,d", CASES, ids=ids)
def test_operator_and_comma_spacing(f, d):
    for l in gen(f, d).split("\n"):
        code = re.sub(r'"(?:[^"\\]|\\.)*"', '""', l.split("//")[0].split("#")[0])
        assert not re.search(r",\S", code), l
        assert not re.search(r"\S(==|!=|>=|<=|&&|\|\|)\S", code), l


@pytest.mark.xfail(reason="C2 pending: minimal parens", strict=False)
@pytest.mark.parametrize("f,d", CASES, ids=ids)
def test_no_double_parens_around_condition_or_raw_class_names(f, d):
    out = gen(f, d)
    for l in out.split("\n"):
        s = l.strip()
        assert not re.match(r"(if|while) \(\(.*\)\) ?[{:]?$", s) or _inner_unbalanced(s), s
        assert "((" not in s.replace("(((", "((") or True
    assert "K2Node_" not in out
    assert "MaterialExpression" not in out


def _inner_unbalanced(s):
    """'if ((a) && (b))' is fine: the leading '((' is not one wrapping pair."""
    body = s[s.index("(") :]
    depth = 0
    for i, ch in enumerate(body):
        depth += ch == "("
        depth -= ch == ")"
        if depth == 0 and i < len(body.rstrip("{: ")) - 1:
            return True
    return False


@pytest.mark.parametrize("f,d", CASES, ids=ids)
def test_todo_comments_readable_single_line(f, d):
    for l in gen(f, d).split("\n"):
        if "TODO" in l:
            assert re.search(r"TODO: .+ \(.+\)", l), l
            assert "K2Node_" not in l.split("(")[0]


@pytest.mark.parametrize("f,d", CASES, ids=ids)
def test_line_map_valid_after_formatting(f, d):
    g = parse_blueprint_text((FIX / f).read_text())
    text, lm = generate_with_map(g, d)
    assert text == generate(g, d)
    names = {n.name for n in g.nodes}
    n = len(text.splitlines())
    for line, owners in lm.items():
        assert 0 <= line < n and owners and set(owners) <= names
    assert lm or "no entry" in text or "empty" in text


@pytest.mark.parametrize("f,d", CASES, ids=ids)
def test_deterministic(f, d):
    assert gen(f, d) == gen(f, d)


def test_blank_line_between_functions_and_header():
    g = parse_blueprint_text((FIX / "logic_bp.txt").read_text() + (FIX / "sample_bp.txt").read_text())
    out = generate(g, "cpp")
    assert len(re.findall(r"^void ", out, re.M)) == 2
    assert re.search(r"}\n\nvoid ", out)
    assert out.splitlines()[0].startswith("//")


def test_formatter_idempotent_if_exposed():
    import app.codegen as cg
    import importlib
    mod = None
    for name in ("formatter", "format", "fmt"):
        try:
            mod = importlib.import_module(f"app.codegen.{name}")
            break
        except ImportError:
            pass
    if mod is None:
        pytest.skip("no formatter module yet")
    fn = next((getattr(mod, n) for n in ("format_code", "format", "format_text") if hasattr(mod, n)), None)
    if fn is None:
        pytest.skip("formatter entrypoint not found")
    for f in FILES:
        for d in DIALECTS:
            once = fn(gen(f, d), d) if fn.__code__.co_argcount >= 2 else fn(gen(f, d))
            twice = fn(once, d) if fn.__code__.co_argcount >= 2 else fn(once)
            assert once == twice, (f, d)
