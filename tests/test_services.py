from fx import bp_text, mat_text  # noqa: F401
import xml.etree.ElementTree as ET
import pytest
from PySide6.QtCore import QSettings
from app.blueprint.parser import parse_blueprint_text
from app.scene.scene import GraphScene
from app.services import recent
from app.services.export import export_svg
from app.ui.main_window import MainWindow


@pytest.fixture
def st(tmp_path):
    return QSettings(str(tmp_path / "s.ini"), QSettings.IniFormat)


@pytest.fixture(autouse=True)
def isolate(tmp_path):
    QSettings.setPath(QSettings.NativeFormat, QSettings.UserScope, str(tmp_path / "u"))
    QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, str(tmp_path / "u"))


def test_recent_add_load_order(st):
    recent.add(st, "one")
    recent.add(st, "two")
    assert [i["text"] for i in recent.load(st)] == ["two", "one"]


def test_recent_dedupes_and_moves_to_front(st):
    recent.add(st, "a"); recent.add(st, "b"); recent.add(st, "a")
    assert [i["text"] for i in recent.load(st)] == ["a", "b"]


def test_recent_dedupe_ignores_surrounding_whitespace(st):
    recent.add(st, "a"); recent.add(st, "  a\n")
    assert len(recent.load(st)) == 1


def test_recent_cap(st):
    for i in range(recent.MAX_RECENT + 5):
        recent.add(st, f"t{i}")
    items = recent.load(st)
    assert len(items) == recent.MAX_RECENT and items[0]["text"] == f"t{recent.MAX_RECENT + 4}"


def test_recent_blank_ignored(st):
    recent.add(st, "   ")
    assert recent.load(st) == []


def test_recent_label_collapses_and_truncates(st):
    recent.add(st, "a\n\n  b " + "x" * 500)
    lab = recent.load(st)[0]["label"]
    assert lab.startswith("a b x") and len(lab) <= 200 and "\n" not in lab


def test_recent_corrupt_value(st):
    st.setValue("recent", "{not json")
    assert recent.load(st) == []
    assert len(recent.add(st, "x")) == 1


def test_recent_persists_across_instances(tmp_path):
    p = str(tmp_path / "p.ini")
    s1 = QSettings(p, QSettings.IniFormat)
    recent.add(s1, "hello"); s1.sync()
    assert recent.load(QSettings(p, QSettings.IniFormat))[0]["text"] == "hello"


def test_svg_export(qtbot, bp_text, tmp_path):
    s = GraphScene()
    s.load_graph(parse_blueprint_text(bp_text))
    p = tmp_path / "o.svg"
    export_svg(s, str(p))
    assert p.stat().st_size > 500
    root = ET.parse(p).getroot()
    assert root.tag.endswith("svg")
    body = p.read_text()
    assert body.count("<path") + body.count("<rect") + body.count("<text") > 10
    assert "PrintString" in body or "<text" in body


def test_svg_empty_scene(qtbot, tmp_path):
    p = tmp_path / "e.svg"
    export_svg(GraphScene(), str(p))
    assert p.exists() and ET.parse(p).getroot().tag.endswith("svg")


def test_window_export_svg_and_recent_menu(qtbot, bp_text, tmp_path):
    w = MainWindow()
    qtbot.addWidget(w)
    assert not w.recent_menu.isEnabled() or len(w.recent_menu.actions()) >= 0
    w.settings.remove("recent"); w.refresh_recent()
    assert not w.recent_menu.isEnabled()
    w.text.setPlainText(bp_text)
    w.render()
    assert w.recent_menu.isEnabled() and len(w.recent_menu.actions()) == 1
    w.export_svg(str(tmp_path / "w.svg"))
    assert (tmp_path / "w.svg").stat().st_size > 0
    w.text.setPlainText("")
    w.render()
    w.recent_menu.actions()[0].trigger()
    assert w.text.toPlainText() == bp_text.strip() and len(w.node_items()) == 4


def test_garbage_render_not_added_to_recent(qtbot):
    w = MainWindow()
    qtbot.addWidget(w)
    w.settings.remove("recent")
    w.text.setPlainText("garbage"); w.render()
    assert recent.load(w.settings) == []
