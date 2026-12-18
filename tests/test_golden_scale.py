from fx import FIX  # noqa: F401
import time
from pathlib import Path
import pytest
from PySide6.QtWidgets import QApplication
from app.blueprint.parser import parse_blueprint_text
from app.codegen import generate
from app.ui.main_window import MainWindow

GOLD = Path(__file__).parent / "golden"


@pytest.mark.parametrize("d", ["cpp", "angelscript", "verse"])
def test_golden_logic(d):
    out = generate(parse_blueprint_text((FIX / "logic_bp.txt").read_text()), d)
    assert out == (GOLD / f"logic.{d}.expected").read_text()


def synthetic(n):
    parts = []
    for i in range(n):
        links = f"LinkedTo=(K2Node_CallFunction_{i+1} IN{i+1})," if i + 1 < n else ""
        back = f"LinkedTo=(K2Node_CallFunction_{i-1} OUT{i-1})," if i else ""
        parts.append(
            f'Begin Object Class=/Script/BlueprintGraph.K2Node_CallFunction Name="K2Node_CallFunction_{i}"\n'
            f'   FunctionReference=(MemberName="Func{i}")\n   NodePosX={(i % 20) * 300}\n   NodePosY={(i // 20) * 200}\n'
            f'   CustomProperties Pin (PinId=IN{i},PinName="execute",PinType.PinCategory="exec",{back})\n'
            f'   CustomProperties Pin (PinId=OUT{i},PinName="then",Direction="EGPD_Output",PinType.PinCategory="exec",{links})\n'
            f'   CustomProperties Pin (PinId=A{i},PinName="Value",PinType.PinCategory="int",DefaultValue="{i}",)\n'
            'End Object\n')
    return "".join(parts)


def test_scale_300_nodes(qtbot, tmp_path):
    text = synthetic(300)
    w = MainWindow()
    qtbot.addWidget(w)
    w.show()
    w.text.setPlainText(text)
    t = time.perf_counter()
    w.render()
    QApplication.processEvents()
    dt = time.perf_counter() - t
    assert len(w.node_items()) == 300
    assert len(w.graph.nodes) == 300
    assert dt < 3.0, f"parse+render took {dt:.2f}s"
    t = time.perf_counter()
    assert w.export_png(str(tmp_path / "big.png"))
    png = time.perf_counter() - t
    assert (tmp_path / "big.png").stat().st_size > 0
    # PNG at scale=2 of a ~6000x3000 scene is ~72 Mpx; measured ~3.8s. Loose bound.
    assert png < 15.0, f"png export took {png:.2f}s"
