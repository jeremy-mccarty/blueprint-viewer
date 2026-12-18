from fx import bp_text  # noqa: F401
import pytest
from PIL import Image
from PySide6.QtCore import QRectF
from app import theme
from app.blueprint.parser import parse_blueprint_text
from app.codegen import generate
from app.scene.comment_item import CommentItem
from app.scene.node_item import NodeItem
from app.scene.scene import GraphScene
from app.ui.main_window import MainWindow

COMMENT = ('Begin Object Class=/Script/UnrealEd.EdGraphNode_Comment Name="EdGraphNode_Comment_0"\n'
           '   NodePosX=-50\n   NodePosY=-80\n   NodeWidth=900\n   NodeHeight=350\n'
           '   NodeComment="Setup \\"phase\\" (one)"\n'
           'End Object\n')


def test_comment_parsed():
    g = parse_blueprint_text(COMMENT)
    assert len(g.nodes) == 1
    c = g.nodes[0]
    assert c.class_name == "Comment"
    assert (c.x, c.y, c.width, c.height) == (-50, -80, 900, 350)
    assert c.display_name == 'Setup "phase" (one)'


def test_comment_defaults():
    g = parse_blueprint_text('Begin Object Class=/Script/UnrealEd.EdGraphNode_Comment Name="C"\nEnd Object\n')
    c = g.nodes[0]
    assert (c.width, c.height, c.display_name) == (400, 200, "Comment")


def test_comment_mixed_with_nodes(qtbot, bp_text):
    g = parse_blueprint_text(COMMENT + bp_text)
    assert len(g.nodes) == 5
    s = GraphScene()
    s.load_graph(g)
    comments = [i for i in s.items() if isinstance(i, CommentItem)]
    assert len(comments) == 1
    assert len([i for i in s.items() if isinstance(i, NodeItem)]) == 4
    assert comments[0].zValue() < min(i.zValue() for i in s.items() if isinstance(i, NodeItem))
    assert comments[0].boundingRect().width() >= 900 - 1


@pytest.mark.parametrize("d", ["cpp", "angelscript", "verse"])
def test_comment_ignored_by_codegen(bp_text, d):
    with_c = generate(parse_blueprint_text(COMMENT + bp_text), d)
    # comment boxes become section comments; everything else is identical
    kept = [l for l in with_c.splitlines() if "Setup" not in l]
    assert kept == generate(parse_blueprint_text(bp_text), d).splitlines()


def test_comment_only_graph_codegen():
    out = generate(parse_blueprint_text(COMMENT), "cpp")
    assert "TODO unsupported" not in out


def test_comment_renders_in_png(qtbot, tmp_path):
    s = GraphScene()
    s.load_graph(parse_blueprint_text(COMMENT))
    assert s.render_png(tmp_path / "c.png")
    im = Image.open(tmp_path / "c.png").convert("RGB")
    assert len(im.getcolors(1 << 20)) > 1  # box differs from canvas


def test_comment_survives_search_and_window(qtbot, bp_text):
    w = MainWindow()
    qtbot.addWidget(w)
    w.text.setPlainText(COMMENT + bp_text)
    w.render()
    w.search.setText("print")
    w.search.returnPressed.emit()
    assert len(w.node_items()) == 4


@pytest.mark.parametrize("tid", list(theme.themes()))
def test_all_themes_render_with_comment_and_nodes(qtbot, bp_text, tid, tmp_path):
    theme.set_theme(tid)
    s = GraphScene()
    s.load_graph(parse_blueprint_text(COMMENT + bp_text))
    s.setSelectionArea  # exercise selection paint
    for i in s.items():
        if isinstance(i, NodeItem):
            i.setSelected(True)
    assert s.render_png(tmp_path / f"{tid}.png")
    im = Image.open(tmp_path / f"{tid}.png")
    assert im.size[0] > 100
