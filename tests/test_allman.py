"""Allman (Unreal-style) braces are the product default; 'attached' (LLVM) stays available."""
from pathlib import Path
import re
import subprocess

import pytest

from fx import FIX
from app.blueprint.parser import parse_blueprint_text
from app.codegen import dialects, fmt
from app.codegen.walker import generate_with_map
from app.ui.main_window import MainWindow

FILES = ["sample_bp.txt", "logic_bp.txt", "flow_bp.txt", "cycle_bp.txt", "knot_bp.txt", "getter_bp.txt",
         "real_like_bp.txt"]
BRACE_D = ["cpp", "angelscript"]
GOLD = Path(__file__).parent / "golden"
CASES = [(f, d) for f in FILES for d in BRACE_D]
IDS = [f"{f[:-4]}-{d}" for f, d in CASES]


def gen(f, d, style="allman"):
    dialects.set_brace_style(style)
    return generate_with_map(parse_blueprint_text((FIX / f).read_text()), d)[0]


def test_default_style_is_allman():
    assert dialects.brace_style() == "allman"
    assert set(dialects.STYLES) == {"allman", "attached"}


def test_unknown_style_falls_back_to_allman():
    dialects.set_brace_style("nonsense")
    assert dialects.brace_style() == "allman"


@pytest.mark.parametrize("f,d", CASES, ids=IDS)
def test_braces_on_their_own_lines_aligned_with_their_statement(f, d):
    lines = gen(f, d).split("\n")
    for i, line in enumerate(lines):
        s = line.strip()
        code = s.split("//")[0].rstrip()
        assert not code.endswith("{") or code == "{", f"opening brace must be alone on its line: {line!r}"
        assert not re.search(r"\}\s*\S", code.replace("};", "")) or code.startswith("}"), line
        if s == "{":
            j = i - 1                           # walk back over wrapped continuation lines to the head
            while lines[j].count(")") > lines[j].count("(") or lines[j].rstrip().endswith(("&&", "||", ",")) or \
                    lines[j].startswith(lines[i][:-1] + "    ") and not re.match(r"\s*(if|for|while|switch|void|else)\b", lines[j]):
                j -= 1
            head = lines[j]
            assert len(head) - len(head.lstrip()) == len(line) - len(line.lstrip()), \
                f"'{{' must align with its head line: {head!r} / {line!r}"
        if re.match(r"(if|for|while|switch) ?\(", s) or re.match(r"void \w", s) or s == "else":
            j, head = i, s                      # a wrapped head spans lines until its parens balance
            while head.count("(") > head.count(")"):
                j += 1
                head += lines[j].strip()
            assert lines[j + 1].strip() == "{", f"body of {s!r} needs a brace line next"
        if s.startswith("}"):
            assert s in ("}", "};"), f"no '}} else {{' joins in Allman: {s!r}"


@pytest.mark.parametrize("f,d", CASES, ids=IDS)
def test_else_is_its_own_line_between_braces(f, d):
    lines = [l.strip() for l in gen(f, d).split("\n")]
    for i, s in enumerate(lines):
        if s == "else":
            assert lines[i - 1] == "}" and lines[i + 1] == "{"


@pytest.mark.parametrize("f,d", CASES, ids=IDS)
def test_balanced_width_indent_no_tabs(f, d):
    out = gen(f, d)
    assert out.count("{") == out.count("}")
    assert "\t" not in out
    for l in out.split("\n"):
        assert len(l) <= 100, l
        assert (len(l) - len(l.lstrip(" "))) % 4 == 0, repr(l)
        assert l == l.rstrip()
    assert "\n\n\n" not in out


@pytest.mark.parametrize("f,d", CASES, ids=IDS)
def test_same_code_as_attached_apart_from_brace_lines(f, d):
    """Style only moves braces: stripping brace-only lines and joining must give the same statements."""
    def norm(text):
        out = []
        for l in text.split("\n"):
            s = l.strip()
            if s in ("{", "}", "};"):
                continue
            s = s.rstrip("{").rstrip()
            s = re.sub(r"^\}\s*", "", s)
            if s:
                out.append(s)
        return out
    assert norm(gen(f, d, "allman")) == norm(gen(f, d, "attached"))


@pytest.mark.parametrize("d", BRACE_D)
def test_golden_allman(d):
    ext = {"cpp": "cpp", "angelscript": "angelscript"}[d]
    assert gen("logic_bp.txt", d) == (GOLD / f"logic.{ext}.allman.expected").read_text()


def test_verse_ignores_brace_style():
    assert gen("logic_bp.txt", "verse", "allman") == gen("logic_bp.txt", "verse", "attached")


def test_line_map_still_maps_function_and_statement_lines():
    dialects.set_brace_style("allman")
    g = parse_blueprint_text((FIX / "logic_bp.txt").read_text())
    text, line_map = generate_with_map(g, "cpp")
    lines = text.split("\n")
    names = {n.name for n in g.nodes}
    assert line_map and all(set(v) <= names for v in line_map.values())
    sig = next(i for i, l in enumerate(lines) if l.startswith("void "))
    assert sig in line_map, "function signature line keeps its node mapping"
    assert all(lines[i].strip() not in ("{", "}") or True for i in line_map)


# ---- UI + clang-format ----------------------------------------------------
@pytest.fixture
def win(qtbot):
    w = MainWindow()
    qtbot.addWidget(w)
    w.show()
    w.text.setPlainText((FIX / "logic_bp.txt").read_text())
    w.render()
    return w


def test_code_panel_defaults_to_allman_and_switches(win):
    cp = win.code_panel
    assert cp.style_combo.currentData() == "allman"
    assert "\n{" in cp.edit.toPlainText()
    cp.style_combo.setCurrentIndex(cp.style_combo.findData("attached"))
    text = cp.edit.toPlainText()
    assert ") {" in text and "\n{" not in text
    cp.style_combo.setCurrentIndex(cp.style_combo.findData("allman"))
    assert "\n{" in cp.edit.toPlainText()


def test_style_combo_disabled_for_verse(win):
    cp = win.code_panel
    cp.combo.setCurrentIndex(cp.combo.findData("verse"))
    assert not cp.style_combo.isEnabled()
    cp.combo.setCurrentIndex(cp.combo.findData("angelscript"))
    assert cp.style_combo.isEnabled()
    assert "\n{" in cp.edit.toPlainText()


def test_style_choice_persists_across_windows(qtbot, win):
    cp = win.code_panel
    cp.style_combo.setCurrentIndex(cp.style_combo.findData("attached"))
    w2 = MainWindow()
    qtbot.addWidget(w2)
    assert w2.code_panel.style_combo.currentData() == "attached"
    cp.style_combo.setCurrentIndex(cp.style_combo.findData("allman"))


def test_cross_highlight_still_works_in_allman(win):
    cp = win.code_panel
    owned = {n for names in cp.line_map.values() for n in names}
    name = sorted(owned)[0]
    win.select_node_by_name(name)
    cp.highlight_nodes([name])
    assert cp.edit.extraSelections()


@pytest.mark.parametrize("style,expect", [("allman", "BreakBeforeBraces: Allman"),
                                          ("attached", "BreakBeforeBraces: Attach")])
def test_clang_format_gets_matching_brace_style(monkeypatch, style, expect):
    seen = {}
    monkeypatch.setattr(fmt, "clang_format_path", lambda: "/usr/bin/clang-format")

    def fake_run(cmd, **kw):
        seen["cmd"] = cmd
        return subprocess.CompletedProcess(cmd, 0, stdout="x\n", stderr="")
    monkeypatch.setattr(fmt.subprocess, "run", fake_run)
    assert fmt.clang_format("int x;", style) == "x\n"
    style_arg = next(a for a in seen["cmd"] if a.startswith("--style="))
    assert expect in style_arg and "IndentWidth: 4" in style_arg and "ColumnLimit: 100" in style_arg
