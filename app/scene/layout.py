"""Pure-ish node layout: sizes and pin slots."""
from PySide6.QtGui import QFont, QFontMetricsF, QGuiApplication

from app import theme
from app.blueprint.titles import node_title

HEADER_H = 24  # defaults; live values come from theme tokens via metrics()
ROW_H = 18
PAD = 6
PAD_BOTTOM = 10
MIN_W = 140
PIN_R = 8      # halo radius of a pin glyph
LABEL_GAP = 8  # glyph edge -> label
TITLE_TOP = 8  # header top -> title text top
TITLE_H = 18


def node_kind(node) -> str:
    c = node.class_name or ""
    if "Knot" in c:
        return "knot"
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


SUBTITLE_H = 15


ICON_W = 15


def kind_icon(node):
    """Small header glyph id, or None."""
    k = node_kind(node)
    if "DynamicCast" in (node.class_name or ""):
        return "cast"
    return k if k in ("event", "function", "macro", "struct") else None


KNOT_SIZE = 14


def is_knot(node) -> bool:
    return "Knot" in (node.class_name or "")


PILL_H = 28
PILL_INSET = 15  # glyph centre from the pill's rounded end


def is_pill(node) -> bool:
    """Pure variable getters: compact pill, optional Target input on the left."""
    return "VariableGet" in (node.class_name or "") and len(outputs(node)) == 1 and len(inputs(node)) <= 1


def pill_target(node):
    ins = inputs(node)
    return ins[0] if ins else None


def header_height(node) -> int:
    if is_pill(node) or is_knot(node):
        return 0
    return metrics()[0] + (SUBTITLE_H if node.subtitle else 0)


def title_font() -> QFont:
    f = QFont(node_font())
    f.setPointSizeF(f.pointSizeF() + 2)
    f.setWeight(QFont.DemiBold)
    return f


def subtitle_font() -> QFont:
    f = QFont(node_font())
    f.setItalic(True)
    f.setPointSizeF(max(6.0, f.pointSizeF() - 2))
    return f


def node_size(node, font: QFont | None = None, header_h=None, row_h=None):
    """-> (width, height) in scene units."""
    mh, mr = metrics()
    header_h = header_height(node) if header_h is None else header_h
    row_h = mr if row_h is None else row_h
    font = font or node_font()
    if is_knot(node):
        return float(KNOT_SIZE), float(KNOT_SIZE)
    if is_pill(node):
        f = node_font()
        w = text_width(outputs(node)[0].name, f) + 2 * PILL_INSET + 2 * PIN_R * 0 + 24
        tgt = pill_target(node)
        if tgt is not None:
            w += text_width("Target" if tgt.name.lower() in ("self", "target") else tgt.name, f) + 28
        return max(w, 80.0), float(PILL_H)
    ins, outs = inputs(node), outputs(node)
    rows = max(len(ins), len(outs))
    lw = max([text_width(pin_label(p), font) + (text_width(p.default_value, font) + 6 if p.default_value and p.category != "exec" else 0)
              for p in ins] + [0])
    rw = max([text_width(pin_label(p), font) for p in outs] + [0])
    bold = title_font()
    icon_w = 0 if kind_icon(node) is None else ICON_W
    title = icon_w + max(text_width(node_title(node), bold), text_width(node.subtitle, subtitle_font())) + 2 * PAD + 6
    w = max(MIN_W, title, lw + rw + 2 * pin_inset() + 2 * (PIN_R + LABEL_GAP) + 16)
    h = header_h + PAD + rows * row_h + PAD_BOTTOM
    return w, h
