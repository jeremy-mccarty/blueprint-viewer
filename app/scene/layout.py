"""Pure-ish node layout: sizes and pin slots."""
from PySide6.QtGui import QFont, QFontMetricsF, QGuiApplication

from app import theme
from app.blueprint.titles import node_title

HEADER_H = 24  # defaults; live values come from theme tokens via metrics()
ROW_H = 18
PAD = 6
MIN_W = 120
PIN_R = 5


def node_kind(node) -> str:
    c = node.class_name or ""
    if c.startswith("MaterialExpression") or c == "MaterialGraphNode":
        return "material"
    if "MakeStruct" in c or "BreakStruct" in c or (node.display_name or "").startswith(("Make", "Break")):
        return "struct"
    if "Event" in c:
        return "event"
    if "Variable" in c:
        return "variable"
    if "Macro" in c:
        return "macro"
    if any(k in c for k in ("IfThenElse", "ExecutionSequence", "Switch")):
        return "flow"
    if "Operator" in c or "MathExpression" in c:
        return "pure"
    if "CallFunction" in c:
        has_exec = any(p.category == "exec" for p in node.pins if not p.hidden)
        return "function" if has_exec else "pure"
    return "default"


def visible_pins(node):
    return [p for p in node.pins if not p.hidden]


def _exec_first(pins):
    return sorted(pins, key=lambda p: p.category != "exec")  # stable: exec rows sit right under the header


def inputs(node):
    return _exec_first([p for p in visible_pins(node) if p.direction != "EGPD_Output"])


def outputs(node):
    return _exec_first([p for p in visible_pins(node) if p.direction == "EGPD_Output"])


def pin_inset() -> int:
    """Distance from the body edge to the pin glyph centre (glyphs sit inside the body, like UE)."""
    return int(theme.current().get("pin.inset"))


def pin_slot(node, pin):
    """-> (side 'left'|'right', row index)."""
    if pin.direction == "EGPD_Output":
        return "right", outputs(node).index(pin)
    return "left", inputs(node).index(pin)


def text_width(text: str, font: QFont | None = None) -> float:
    if QGuiApplication.instance() is None:
        return 7.0 * len(text)
    return QFontMetricsF(font or QFont()).horizontalAdvance(text)


def pin_label(pin) -> str:
    return pin.name if pin.category != "exec" or pin.name not in ("execute", "then") else ""


def metrics():
    t = theme.current()
    return int(t.get("node.header_h")), int(t.get("node.row_h"))


def node_font() -> QFont:
    t = theme.current()
    f = QFont()
    f.setFamilies(theme.families(t.get("node.font")))
    f.setPointSizeF(float(t.get("node.font_size")))
    return f


SUBTITLE_H = 11


ICON_W = 15


def kind_icon(node):
    """Small header glyph id, or None."""
    k = node_kind(node)
    if "DynamicCast" in (node.class_name or ""):
        return "cast"
    return k if k in ("event", "function", "macro", "struct") else None


def is_pill(node) -> bool:
    return "VariableGet" in (node.class_name or "") and len(outputs(node)) == 1 and not inputs(node)


def header_height(node) -> int:
    if is_pill(node):
        return 0
    return metrics()[0] + (SUBTITLE_H if node.subtitle else 0)


def node_size(node, font: QFont | None = None, header_h=None, row_h=None):
    """-> (width, height) in scene units."""
    mh, mr = metrics()
    header_h = header_height(node) if header_h is None else header_h
    row_h = mr if row_h is None else row_h
    font = font or node_font()
    if is_pill(node):
        return text_width(outputs(node)[0].name, font) + 2 * PAD + 2 * PIN_R + 14, row_h + 8
    ins, outs = inputs(node), outputs(node)
    rows = max(len(ins), len(outs))
    lw = max([text_width(pin_label(p), font) + (text_width(p.default_value, font) + 6 if p.default_value and p.category != "exec" else 0)
              for p in ins] + [0])
    rw = max([text_width(pin_label(p), font) for p in outs] + [0])
    bold = QFont(font)
    bold.setBold(True)
    icon_w = 0 if kind_icon(node) is None else ICON_W
    title = icon_w + max(text_width(node_title(node), bold), text_width(node.subtitle, font) * 0.9) + 2 * PAD + 6
    w = max(MIN_W, title, lw + rw + 2 * pin_inset() + 2 * (PIN_R + 6) + 12)
    h = header_h + rows * row_h + 2 * PAD
    return w, h
