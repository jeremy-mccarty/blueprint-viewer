"""Syntax highlighting + bracket-pair colouring for the code panel."""
import json
from pathlib import Path

import pytest
from PySide6.QtGui import QColor, QTextDocument

from fx import FIX
from app import theme
from app.ui.main_window import MainWindow
from app.ui.syntax import CodeHighlighter, scan_line

KEYS = [k for k in theme.BASE if k.startswith(("syntax.", "code."))]


def kinds(line, dialect="cpp", depth=0):
    spans, d = scan_line(line, dialect, depth)
    return {line[s:s + n]: k for s, n, k in spans}, d


# ---- scanner ---------------------------------------------------------------
def test_comment_runs_to_end_and_hides_code_inside():
    k, _ = kinds('int x; // if (true) "no"')
    assert k["// if (true) \"no\""] == "comment" and "if" not in k and "true" not in k


def test_slashes_inside_strings_are_not_comments():
    k, _ = kinds('Print("a // b");')
    assert k['"a // b"'] == "string" and "comment" not in k.values()


def test_escaped_quote_stays_in_string():
    k, _ = kinds(r'x = "He said \"hi\"";')
    assert k[r'"He said \"hi\""'] == "string"


def test_keywords_control_types_numbers_functions_enums_macros():
    k, _ = kinds("if (IsValid(X)) { return FVector(0, 1.5f, 0x1F); }")
    assert k["if"] == "control" and k["return"] == "control"
    assert k["IsValid"] == "function" and k["FVector"] == "type"
    assert k["1.5f"] == "number" and k["0x1F"] == "number" and k["0"] == "number"
    k, _ = kinds("const int32 Count = ETraceTypeQuery::TraceTypeQuery1;")
    assert k["const"] == "keyword" and k["int32"] == "type" and k["ETraceTypeQuery"] == "type"
    assert k["TraceTypeQuery1"] == "enum"
    k, _ = kinds("UFUNCTION(BlueprintOverride)")
    assert k["UFUNCTION"] == "macro" and k["BlueprintOverride"] == "macro"


def test_template_argument_is_a_type_and_member_call_is_a_function():
    k, _ = kinds("auto* P = Cast<AMyPawn>(Obj); Target->Clear();")
    assert k["AMyPawn"] == "type" and k["Clear"] == "function"
    k, _ = kinds("Mgr::Run();")
    assert k["Run"] == "function"


def test_plain_identifiers_are_not_coloured():
    k, _ = kinds("Current_AP = Score;")
    assert "Current_AP" not in k and "Score" not in k


def test_ue_type_heuristic_does_not_catch_constants_or_functions():
    k, _ = kinds("TraceTypeQuery1 IsValid Tick TArray<int32> EMode::Value")
    assert "TraceTypeQuery1" not in k and "IsValid" not in k and "Tick" not in k
    assert k["TArray"] == "type" and k["EMode"] == "type"


def test_verse_uses_hash_comments_keywords_and_not_slashes():
    k, _ = kinds("set X = 5 # note", "verse")
    assert k["set"] == "keyword" and k["# note"] == "comment" and k["5"] == "number"
    k, _ = kinds("a // b", "verse")
    assert "comment" not in k.values()
    k, _ = kinds("if (A and not B):", "verse")
    assert k["if"] == "control" and k["and"] == "keyword" and k["not"] == "keyword"


# ---- bracket-pair colouring -------------------------------------------------
def bracket_kinds(line, depth=0):
    spans, d = scan_line(line, "cpp", depth)
    return [(line[s], k) for s, n, k in spans if k.startswith("bracket")], d


def test_brackets_cycle_through_three_colours_by_depth():
    b, d = bracket_kinds("a(b[c{d(e)}])")
    assert [k for _, k in b] == ["bracket0", "bracket1", "bracket2", "bracket0",
                                 "bracket0", "bracket2", "bracket1", "bracket0"]
    assert d == 0


def test_matching_pair_shares_a_colour():
    b, _ = bracket_kinds("f(g(h(i())))")
    opens = [k for ch, k in b if ch == "("]
    closes = [k for ch, k in b if ch == ")"]
    assert opens == closes[::-1]


def test_brackets_in_strings_and_comments_are_ignored():
    b, d = bracket_kinds('f("((", /* x */ 1) // )))')
    assert [ch for ch, _ in b] == ["(", ")"] and d == 0


def test_unbalanced_close_never_goes_negative():
    b, d = bracket_kinds("))) (")
    assert d == 1 and b[-1][1] == "bracket0"


def test_depth_carries_across_lines_in_a_document(qtbot):
    doc = QTextDocument()
    hl = CodeHighlighter(doc, "cpp")
    doc.setPlainText("Call(\n    a,\n    Inner(\n        b),\n    c)\n{\n}")
    hl.rehighlight()                              # a free-standing document highlights lazily; force it
    def color_at(block_no, ch):
        block = doc.findBlockByNumber(block_no)
        pos = block.text().index(ch)
        for r in block.layout().formats():
            if r.start <= pos < r.start + r.length:
                return r.format.foreground().color().name().upper()
    gold, orchid = hl._fmt["bracket0"].foreground().color().name().upper(), hl._fmt["bracket1"].foreground().color().name().upper()
    assert color_at(0, "(") == gold
    assert color_at(2, "(") == orchid          # nested on a later line
    assert color_at(3, ")") == orchid          # inner close matches inner open
    assert color_at(4, ")") == gold            # outer close, two lines later, matches outer open
    assert color_at(5, "{") == gold            # depth fully unwound afterwards (Allman brace line)
    assert color_at(6, "}") == gold


# ---- theme tokens ------------------------------------------------------------
def test_tokens_exist_in_base_and_editor_json_with_vs_dark_defaults():
    data = json.loads((Path(theme.THEMES_DIR) / "editor.json").read_text())["tokens"]
    for k in KEYS:
        assert k in theme.BASE and k in data and QColor(data[k]).isValid(), k
    assert data["syntax.keyword"].upper() == "#569CD6" and data["syntax.type"].upper() == "#4EC9B0"
    assert len({data[f"syntax.bracket.{i}"] for i in range(3)}) == 3


def test_highlighter_uses_theme_tokens(monkeypatch):
    doc = QTextDocument()
    hl = CodeHighlighter(doc)
    cur = theme.current()
    monkeypatch.setattr(theme.Theme, "get", lambda self, key: "#123456" if key == "syntax.keyword" else self.tokens[key])
    hl.recolor()
    assert hl._fmt["keyword"].foreground().color().name().upper() == "#123456"


# ---- code panel integration --------------------------------------------------
@pytest.fixture
def win(qtbot):
    w = MainWindow()
    qtbot.addWidget(w)
    w.show()
    w.text.setPlainText((FIX / "logic_bp.txt").read_text())
    w.render()
    return w


def line_formats(win, text_startswith):
    doc = win.code_panel.edit.document()
    b = doc.begin()
    while b.isValid():
        if b.text().strip().startswith(text_startswith):
            return b.text(), [(b.text()[r.start:r.start + r.length], r.format.foreground().color().name().upper())
                              for r in b.layout().formats()]
        b = b.next()
    raise AssertionError(text_startswith)


def test_code_panel_is_highlighted_and_follows_dialect(win):
    cp = win.code_panel
    assert cp.highlighter.dialect == "cpp"
    _, f = line_formats(win, "// Blueprint")
    assert any(c == "#57A64A" for _, c in f)                       # comment green
    _, f = line_formats(win, "if (")
    assert ("if", "#D8A0DF") in f                                  # control keyword purple
    cp.combo.setCurrentIndex(cp.combo.findData("verse"))
    assert cp.highlighter.dialect == "verse"
    text, f = line_formats(win, "# Blueprint")
    assert any(c == "#57A64A" for _, c in f)                       # '#' is the Verse comment


def test_code_panel_background_and_text_follow_tokens(win):
    css = win.code_panel.edit.styleSheet()
    assert theme.current().get("code.bg") in css and theme.current().get("code.fg") in css


def test_highlight_survives_style_switch_and_cross_highlight(win):
    cp = win.code_panel
    cp.style_combo.setCurrentIndex(cp.style_combo.findData("attached"))
    _, f = line_formats(win, "void ")
    assert ("void", "#569CD6") in f
    name = sorted({n for v in cp.line_map.values() for n in v})[0]
    cp.highlight_nodes([name])
    assert cp.edit.extraSelections()                                # background selections coexist with colours
