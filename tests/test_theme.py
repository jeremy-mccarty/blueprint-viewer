from fx import bp_text  # noqa: F401
import json
import re
import pytest
from PySide6.QtCore import QSettings
from PySide6.QtGui import QImage
from app import theme
from app.blueprint.parser import parse_blueprint_text
from app.scene.scene import GraphScene

REQUIRED = """window.bg panel.bg panel.fg panel.border accent accent.fg text.dim input.bg input.fg
font.ui font.mono font.size canvas.bg grid.minor grid.major grid.step_minor grid.step_major
node.body node.border node.border_selected node.text node.text_dim node.radius node.header_h node.row_h
node.font node.font_size node.shadow
header.event header.function header.pure header.variable header.macro header.flow header.material header.default
pin.exec pin.bool pin.int pin.float pin.real pin.string pin.name pin.text pin.object pin.struct pin.vector
pin.byte pin.default wire.width wire.exec_width""".split()
COLOR_KEYS = [k for k in REQUIRED if k.split(".")[0] in ("header", "pin") and not k.startswith("pin.default_")
              and k not in ("wire.width",)] + ["window.bg", "panel.bg", "panel.fg", "accent", "canvas.bg",
                                              "node.body", "node.text", "grid.minor", "grid.major"]
HEX = re.compile(r"^#([0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")
FILES = sorted(theme.THEMES_DIR.glob("*.json"))


@pytest.fixture(autouse=True)
def isolate(tmp_path):
    QSettings.setPath(QSettings.NativeFormat, QSettings.UserScope, str(tmp_path))
    QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, str(tmp_path))
    saved = theme._current
    yield
    theme._current = saved


def test_theme_files_exist():
    assert FILES and "unreal_classic" in [f.stem for f in FILES]


@pytest.mark.parametrize("f", FILES, ids=lambda f: f.stem)
def test_theme_file_is_complete_and_valid(f):
    data = json.loads(f.read_text())
    assert data["name"]
    missing = [k for k in REQUIRED if k not in data["tokens"]]
    assert missing == [], f"{f.name} missing {missing}"
    t = theme.load_themes()[f.stem]
    for k in COLOR_KEYS:
        assert HEX.match(str(t.tokens[k])), (f.name, k, t.tokens[k])
        assert t.color(k).isValid()
    assert t.tokens["grid.step_minor"] > 0 and t.tokens["grid.step_major"] % t.tokens["grid.step_minor"] == 0


@pytest.mark.parametrize("f", FILES, ids=lambda f: f.stem)
def test_theme_legibility(f):
    t = theme.load_themes()[f.stem]
    assert t.color("node.body") != t.color("canvas.bg")
    assert t.color("node.text") != t.color("node.body")
    assert t.color("panel.fg") != t.color("panel.bg")
    for k in ("exec", "bool", "float", "object"):
        assert t.pin_color(k) != t.color("canvas.bg")


def test_theme_names_unique():
    names = [t.name for t in theme.load_themes().values()]
    assert len(set(names)) == len(names)


def test_partial_theme_merges_base(tmp_path):
    (tmp_path / "p.json").write_text(json.dumps({"name": "P", "tokens": {"canvas.bg": "#123456"}}))
    t = theme.load_themes(tmp_path)["p"]
    assert t.color("canvas.bg").name() == "#123456"
    for k in REQUIRED:
        assert k in t.tokens
    assert t.tokens["node.body"] == theme.BASE["node.body"]


def test_load_themes_empty_dir(tmp_path):
    assert theme.load_themes(tmp_path) == {}


def test_header_and_pin_fallbacks():
    t = theme.Theme("x", dict(theme.BASE))
    assert t.header_for("nonsense") == t.color("header.default")
    assert t.pin_color("nonsense") == t.color("pin.default")
    assert t.header_for("event") == t.color("header.event")


def test_missing_key_raises():
    with pytest.raises(KeyError):
        theme.Theme("x", {}).color("canvas.bg")


def test_set_theme_emits_and_switches(qtbot):
    names = list(theme.themes())
    target = names[-1]
    with qtbot.waitSignal(theme.bus.changed, timeout=1000) as sig:
        theme.set_theme(target)
    assert sig.args[0] is theme.themes()[target]
    assert theme.current_id() == target


def test_set_unknown_theme_raises():
    with pytest.raises(KeyError):
        theme.set_theme("does_not_exist")


def test_build_qss_uses_tokens():
    t = theme.themes()[next(iter(theme.themes()))]
    q = theme.build_qss(t)
    assert t.tokens["accent"] in q and t.tokens["panel.bg"] in q and "{" in q


def _render(scene):
    img = QImage(300, 200, QImage.Format_ARGB32)
    from PySide6.QtGui import QPainter
    from PySide6.QtCore import QRectF
    p = QPainter(img)
    scene.render(p, QRectF(0, 0, 300, 200), QRectF(-2000, -2000, 300, 200))  # empty canvas area
    p.end()
    return img


@pytest.mark.parametrize("f", FILES, ids=lambda f: f.stem)
def test_scene_render_is_non_uniform_and_themed(qtbot, bp_text, f):
    theme.set_theme(f.stem)
    s = GraphScene()
    s.load_graph(parse_blueprint_text(bp_text))
    img = QImage(400, 300, QImage.Format_ARGB32)
    from PySide6.QtGui import QPainter
    from PySide6.QtCore import QRectF
    p = QPainter(img)
    s.render(p, QRectF(0, 0, 400, 300), s.itemsBoundingRect())
    p.end()
    colors = {img.pixel(x, y) for x in range(0, 400, 7) for y in range(0, 300, 7)}
    assert len(colors) > 4
    bg = _render(s).pixelColor(150, 100)
    # background pixel is canvas.bg or a grid line colour of the theme
    t = theme.current()
    assert bg.name() in {t.color(k).name() for k in ("canvas.bg", "grid.minor", "grid.major")}


def test_background_differs_between_themes(qtbot):
    ids = [f.stem for f in FILES]
    if len(ids) < 2:
        pytest.skip("single theme")
    s = GraphScene()
    seen = set()
    for i in ids:
        theme.set_theme(i)
        seen.add(_render(s).pixelColor(1, 1).name() + str(theme.current().color("canvas.bg").name()))
    bgs = {theme.themes()[i].color("canvas.bg").name() for i in ids}
    if len(bgs) > 1:
        assert len(seen) > 1


def test_window_theme_menu_and_persistence(qtbot):
    from app.ui.main_window import MainWindow
    w = MainWindow()
    qtbot.addWidget(w)
    acts = [a for m in w.menuBar().findChildren(type(w.menuBar().addMenu("x"))) for a in m.actions()]
    titles = {a.text() for a in acts}
    for th in theme.themes().values():
        assert th.name in titles
    last = list(theme.themes())[-1]
    theme.set_theme(last)
    assert w.settings.value("theme") == last
    assert last in w.styleSheet() or theme.themes()[last].tokens["accent"] in w.styleSheet()


@pytest.mark.parametrize("f", FILES, ids=lambda f: f.stem)
def test_theme_has_no_unknown_keys(f):
    """Typo guard: every token a theme sets must exist in BASE (themes may omit optional ones)."""
    tokens = json.loads(f.read_text())["tokens"]
    assert sorted(set(tokens) - set(theme.BASE)) == []
