from fx import FIX, bp_text  # noqa: F401
import pytest
from PySide6.QtWidgets import QTabBar, QWidget
from app.codegen import fmt, generate
from app.ui import code_panel as cp_mod
from app.ui.main_window import MainWindow


@pytest.fixture
def win(qtbot, bp_text):
    w = MainWindow(); qtbot.addWidget(w); w.resize(1200, 800); w.show()
    w.text.setPlainText(bp_text); w.render()
    return w


def test_details_tab_exists_dock_title_hidden(win):
    bars = win.findChildren(QTabBar)
    texts = [b.tabText(i) for b in bars for i in range(b.count())]
    assert "Details" in texts and "Code" in texts
    for d in (win.details, win.code_panel):
        tb = d.titleBarWidget()
        assert tb is not None and isinstance(tb, QWidget)
        assert tb.sizeHint().height() <= 1 or not tb.isVisible() or tb.findChildren(QWidget) == []


def test_dock_titles_not_painted_twice(win):
    # a custom (empty) title-bar widget replaces the native title text
    assert type(win.details.titleBarWidget()) is QWidget
    assert win.details.titleBarWidget().findChildren(QWidget) == []


def test_clang_checkbox_exists_off_by_default(win):
    c = win.code_panel.clang
    assert not c.isChecked()
    assert c.text().lower().startswith("clang")


def test_clang_missing_hides_option_and_falls_back(qtbot, bp_text, monkeypatch):
    monkeypatch.setattr(fmt.shutil, "which", lambda name: None)
    w = MainWindow(); qtbot.addWidget(w); w.show()
    w.text.setPlainText(bp_text); w.render()
    assert w.code_panel.clang.isHidden()
    before = w.code_panel.edit.toPlainText()
    w.code_panel.clang.setChecked(True)           # even if forced on: silent fallback
    assert w.code_panel.edit.toPlainText() == before
    assert before == generate(w.graph, "cpp")
    assert fmt.clang_format("int x;") is None


def test_clang_checkbox_visible_when_available(qtbot, monkeypatch):
    monkeypatch.setattr(fmt.shutil, "which", lambda name: "/usr/bin/clang-format")
    w = MainWindow(); qtbot.addWidget(w); w.show()
    assert not w.code_panel.clang.isHidden()
    assert not w.code_panel.clang.isChecked()


def test_clang_output_used_and_linemap_cleared_when_lines_change(win, monkeypatch):
    cp = win.code_panel
    cp.combo.setCurrentIndex(cp.combo.findData("cpp"))
    base = cp.edit.toPlainText()
    monkeypatch.setattr(cp_mod.fmt, "clang_format", lambda text: text.upper())
    cp.clang.setChecked(True)
    assert cp.edit.toPlainText() == base.upper()
    assert cp.line_map                           # same line count -> keep map
    monkeypatch.setattr(cp_mod.fmt, "clang_format", lambda text: text + "\n// extra\n")
    cp.refresh()
    assert cp.line_map == {}


def test_clang_failure_keeps_builtin(win, monkeypatch):
    cp = win.code_panel
    base = cp.edit.toPlainText()
    monkeypatch.setattr(cp_mod.fmt, "clang_format", lambda text: None)
    cp.clang.setChecked(True)
    assert cp.edit.toPlainText() == base


def test_clang_only_applies_to_cpp(win, monkeypatch):
    cp = win.code_panel
    monkeypatch.setattr(cp_mod.fmt, "clang_format", lambda text: "SHOULD NOT APPEAR")
    cp.clang.setChecked(True)
    cp.combo.setCurrentIndex(cp.combo.findData("verse"))
    assert "SHOULD NOT" not in cp.edit.toPlainText()


def test_clang_subprocess_failure_returns_none(monkeypatch):
    monkeypatch.setattr(fmt.shutil, "which", lambda n: "/nonexistent/clang-format")
    assert fmt.clang_format("int x;") is None


def test_wrap_long_call_breaks_one_arg_per_line():
    line = "    " + "Foo(" + ", ".join(f'"argument_number_{i}"' for i in range(8)) + ");"
    out = fmt.wrap_line(line)
    assert len(out) > 1 and all(len(l) <= 100 for l in out)
    assert all(l.startswith("        ") for l in out[1:])      # 4-space continuation from the statement indent
    assert out[-1].endswith(");")


def test_wrap_keeps_short_and_unsplittable():
    assert fmt.wrap_line("    Foo(1);") == ["    Foo(1);"]
    long = "    // " + "x" * 120
    assert fmt.wrap_line(long) == [long]


@pytest.mark.xfail(reason="bug: escaped quotes in string defaults are double-escaped in generated code", strict=False)
def test_text_default_quotes_escaped_once():
    from app.blueprint.parser import parse_blueprint_text
    out = generate(parse_blueprint_text((FIX / "sample_bp.txt").read_text()), "cpp")
    assert '"NSLOCTEXT(\\"Ns\\", \\"K\\", \\"Hi (there)\\")"' in out, out


def test_long_literal_call_wrapped_in_generated_code():
    from app.blueprint.graph import BlueprintGraph, Node, Pin
    pins = [Pin("e", "then", "EGPD_Output", category="exec", pending_links=["F f1"])]
    ev = Node("E", display_name="BeginPlay", class_name="K2Node_Event", pins=pins)
    f = Node("F", display_name="DoSomething", class_name="K2Node_CallFunction",
             pins=[Pin("f1", "execute", "EGPD_Input", category="exec", pending_links=["E e"])] +
                  [Pin(f"a{i}", f"Arg{i}", "EGPD_Input", category="string", default_value=f"a fairly long string value {i}")
                   for i in range(6)])
    out = generate(BlueprintGraph([ev, f]), "cpp")
    assert all(len(l) <= 100 for l in out.split("\n"))
    assert out.count("a fairly long string value") == 6
