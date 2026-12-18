"""Render the walker IR as C++, AngelScript or Verse-style pseudocode."""
import re
from dataclasses import dataclass

from app.codegen.fmt import wrap_line

AS_OVERRIDES = {"BeginPlay", "Tick", "ActorBeginOverlap"}
HEADER = "pseudocode, rule-based, may need edits"
PREC = {"||": 1, "&&": 2, "==": 3, "!=": 3, "<": 4, ">": 4, "<=": 4, ">=": 4, "+": 5, "-": 5, "*": 6, "/": 6}
ACTORISH = ("Actor", "Pawn", "Character", "Controller", "GameMode", "HUD")


class Line(str):
    """A rendered line that remembers which graph nodes produced it."""
    nodes: tuple = ()


def tag(text, srcmap, stmt):
    line = Line(text)
    line.nodes = tuple(srcmap.get(id(stmt), ())) if srcmap else ()
    return line


def short_type(sub):
    sub = (sub or "").strip("'\" ")
    sub = re.split(r"[./:]", sub)[-1] if sub else ""
    sub = sub[:-2] if sub.endswith("_C") else sub
    return re.sub(r"\W", "_", sub)


def cpp_type(t):
    """t = (category, subtype) -> C++ type, `auto` when unknown."""
    cat, sub = t if t else ("", "")
    name = short_type(sub)
    if cat == "bool":
        return "bool"
    if cat in ("int", "int64", "byte"):
        return {"int": "int32", "int64": "int64", "byte": "uint8"}[cat]
    if cat in ("real", "float", "double"):
        return "double" if name == "double" else "float"
    if cat == "string":
        return "FString"
    if cat == "name":
        return "FName"
    if cat == "text":
        return "FText"
    if cat == "struct" and name:
        return name if name[0] == "F" and name[1:2].isupper() else "F" + name
    if cat in ("object", "class") and name:
        prefix = "A" if name.endswith(ACTORISH) else "U"
        if name[0] in "AU" and name[1:2].isupper():
            prefix = ""
        return f"{prefix}{name}*"
    return "auto"


def verse_type(t):
    cat, sub = t if t else ("", "")
    name = short_type(sub)
    simple = {"bool": "logic", "int": "int", "int64": "int", "real": "float", "float": "float",
              "string": "string", "name": "string", "text": "message"}
    if cat in simple:
        return simple[cat]
    if cat == "struct" and name == "Vector":
        return "vector3"
    return name or ""


STYLES = {"allman": "Allman (Unreal)", "attached": "Compact (LLVM)"}
_style = "allman"


def set_brace_style(name):
    """Brace placement for C-like dialects: 'allman' (own line, Unreal) or 'attached' (K&R/LLVM)."""
    global _style
    _style = name if name in STYLES else "allman"


def brace_style():
    return _style


@dataclass(frozen=True)
class Dialect:  # noqa: D101
    name: str
    comment: str          # comment prefix
    braces: bool
    stmt_end: str         # ";" or ""
    func_fmt: str         # {name} {params}
    ops: dict             # operator rewrites
    assign_fmt: str       # {var} {val}
    result_fmt: str       # {res} {call}
    if_fmt: str           # {cond}
    else_kw: str
    pre_func: callable = None
    type_fn: callable = cpp_type
    latent_fmt: str = "Sleep({a})"
    cast_fmt: str = ""
    cast_pre: str = ""
    arrow: str = "."
    loops: tuple = ()     # (for_fmt, fori_fmt, while_fmt, switch_fmt, case_fmt); {var}{it}{a}{b}{cond}{e}{label}

    # -- exprs
    def expr(self, e, parent=0):
        k = e[0]
        if k in ("lit", "var"):
            return e[1]
        if k == "vec":
            return self.vec_text(e[1], e[2])
        if k == "ref":
            return self.expr(e[2], parent)
        if k == "call":
            return self.call_text(e[1], e[2], e[3] if len(e) > 3 else None, e[4] if len(e) > 4 else False)
        if k == "mem":
            return f"{self.expr(e[1], 9)}{self.arrow if e[3] else '.'}{e[2]}"
        if k == "un":
            inner = self.expr(e[2], 9)
            return self.ops.get(e[1], e[1]) + (f"({inner})" if e[2][0] == "op" else inner)
        p = PREC.get(e[1], 0)
        text = f"{self.expr(e[2], p)} {self.ops.get(e[1], e[1])} {self.expr(e[3], p + 1)}"
        return f"({text})" if p < parent else text

    def vec_text(self, sub, comps):
        name = short_type(sub)
        if not self.braces:  # Verse
            if name == "Vector":
                num = [c if "." in c else c + ".0" for c in comps]
                return "vector3{" + ", ".join(f"{a} := {v}" for a, v in zip("XYZ", num)) + "}"
            return f"{verse_type(('struct', sub)) or 'struct'}({', '.join(comps)})"
        ty = cpp_type(("struct", sub))
        if ty == "FVector" and all(re.fullmatch(r"-?0*\.?0*", c) for c in comps):
            return "FVector::ZeroVector"
        return f"{ty if ty != 'auto' else 'FStruct'}({', '.join(comps)})"

    def call_text(self, name, args, target=None, ptr=False):
        pre = f"{self.expr(target, 9)}{self.arrow if ptr else '.'}" if target else ""
        return f"{pre}{name}({', '.join(self.expr(a) for a in args)})"

    def declare(self, rtype, name, value):
        ty = self.type_fn(rtype)
        return self.result_fmt.format(res=name, call=value, type=(ty + " ") if ty and ty != "auto" else (
            "auto " if self.braces else ""))

    def open_block(self, head, pad):
        """Head line + opening brace per brace style (non-brace dialects keep the head as is)."""
        if not self.braces:
            return [pad + head]
        head = head[:-2] if head.endswith(" {") else head
        return [pad + head, pad + "{"] if _style == "allman" else [pad + head + " {"]

    # -- stmts
    def block(self, stmts, ind, srcmap=None):
        pad = "    " * ind
        out = []
        for s in stmts:
            k = s[0]
            first = len(out)
            if k == "comment":
                out.append(f"{pad}{self.comment} {s[1]}")
            elif k == "call":
                c = self.call_text(s[1], s[2], s[5] if len(s) > 5 else None, s[6] if len(s) > 6 else False)
                if s[3]:
                    c = self.declare(s[4] if len(s) > 4 else None, s[3], c)
                out.append(f"{pad}{c}{self.stmt_end}")
            elif k == "local":
                ty = self.type_fn(s[2])
                out.append(pad + (f"{ty if ty != 'auto' else 'auto'} {s[1]}" + self.stmt_end if self.braces
                                  else f"var {s[1]}: {ty or 'any'}"))
            elif k == "decl":
                out.append(pad + self.declare(s[2], s[1], self.expr(s[3])) + self.stmt_end)
            elif k == "latent":
                out.append(pad + self.latent_fmt.format(c=self.comment, a=self.expr(s[1])) + self.stmt_end
                           if not self.latent_fmt.startswith("{c}") else
                           pad + self.latent_fmt.format(c=self.comment, a=self.expr(s[1])))
            elif k == "assign":
                out.append(pad + self.assign_fmt.format(var=s[1] if isinstance(s[1], str) else self.expr(s[1]), val=self.expr(s[2])) + self.stmt_end)
            elif k == "if":
                out += self.if_block(self.if_fmt.format(cond=self.expr(s[1])), s[2], s[3], pad, ind, srcmap)
            elif k == "cast":
                out += self.cast_block(s, pad, ind, srcmap)
            elif k in ("for", "fori", "while", "switch"):
                out += self.loop_block(s, ind, srcmap)
            elif k == "seq":
                for i, sub in enumerate(s[1]):
                    out.append(tag(f"{pad}{self.comment} Then {i}", srcmap, s))
                    out += self.block(sub, ind, srcmap)
            if k != "seq" and len(out) > first:
                out[first] = tag(out[first], srcmap, s)
        return out

    def if_block(self, head, then, other, pad, ind, srcmap):
        out = self.open_block(head, pad)
        out += self.block(then, ind + 1, srcmap) or [f"{pad}    {self.comment} (empty)"]
        if self.braces:
            if not other:
                out.append(f"{pad}}}")
            elif _style == "allman":
                out += [f"{pad}}}", f"{pad}{self.else_kw}", f"{pad}{{"]
            else:
                out.append(f"{pad}}} {self.else_kw} {{")
        elif other:
            out.append(f"{pad}{self.else_kw}")
        if other:
            out += self.block(other, ind + 1, srcmap)
            if self.braces:
                out.append(f"{pad}}}")
        return out

    def cast_block(self, s, pad, ind, srcmap):
        _, var, target, obj, ok, failed = s
        kw = dict(var=var, T=target, obj=self.expr(obj) if obj else ("nullptr" if self.braces else ""))  # unlinked object pin = null
        pre = [pad + self.cast_pre.format(**kw)] if self.cast_pre else []
        return pre + self.if_block(self.cast_fmt.format(**kw), ok, failed, pad, ind, srcmap)

    def loop_block(self, s, ind, srcmap=None):
        pad, k = "    " * ind, s[0]
        for_f, fori_f, while_f, switch_f, case_f = self.loops
        cl = [f"{pad}}}"] if self.braces else []
        if k == "switch":
            out = self.open_block(switch_f.format(e=self.expr(s[1])), pad)
            for label, body in s[2]:
                out.append(f"{pad}    " + case_f.format(label=label))
                out += self.block(body, ind + 2, srcmap) or [f"{pad}        {self.comment} (empty)"]
                if self.braces:
                    out.append(f"{pad}        break;")
            return out + cl
        if k == "for":
            head, body = for_f.format(var=s[1], it=self.expr(s[2])), s[3]
        elif k == "fori":
            head, body = fori_f.format(var=s[1], a=self.expr(s[2]), b=self.expr(s[3])), s[4]
        else:
            head, body = while_f.format(cond=self.expr(s[1])), s[2]
        return self.open_block(head, pad) + (
            self.block(body, ind + 1, srcmap) or [f"{pad}    {self.comment} (empty)"]) + cl

    def signature(self, name, params):
        ps = ", ".join(self.param_fmt(t, n) for t, n in params)
        sig = self.func_fmt.format(name=name, params=ps)
        return sig if name in AS_OVERRIDES else sig.replace("<override>", "")

    def param_fmt(self, t, n):
        ty = self.type_fn(t)
        return f"{ty} {n}" if self.braces else f"{n}: {ty or 'any'}"

    def render(self, funcs, title="", cls="AMyActor"):
        return self.render_mapped(funcs, title=title, cls=cls)[0]

    def render_mapped(self, funcs, srcmap=None, title="", cls="AMyActor"):
        """-> (text, {line index: [node names]}). funcs: [(name, body) | (name, body, params)]."""
        lines = [f"{self.comment} Blueprint: {title or 'EventGraph'} -- {HEADER}"]
        for f in funcs:
            name, body, params = f[0], f[1], (f[2] if len(f) > 2 else [])
            lines.append("")
            if self.pre_func:
                lines += self.pre_func(name)
            sig = tag(self.signature(name, params).replace("AMyActor", cls),
                      {id(name): (srcmap or {}).get("func:" + name, ())} if srcmap else None, name)
            if self.braces and _style == "allman":
                lines += [sig, "{"]
            elif self.braces:
                joined = Line(sig + " {")
                joined.nodes = sig.nodes
                lines.append(joined)
            else:
                lines.append(sig)
            lines += self.block(body, 1, srcmap) or [f"    {self.comment} (empty)"]
            if self.braces:
                lines.append("}")
        wrapped = []
        for ln in lines:
            for part in wrap_line(ln):
                t = Line(part.rstrip())
                t.nodes = getattr(ln, "nodes", ())
                wrapped.append(t)
        line_map = {i: list(l.nodes) for i, l in enumerate(wrapped) if l.nodes}
        return "\n".join(wrapped) + "\n", line_map


def _as_pre(name):
    return ["UFUNCTION(BlueprintOverride)"] if name in AS_OVERRIDES else []


CPP_LOOPS = ("for (auto& {var} : {it})", "for (int32 {var} = {a}; {var} <= {b}; ++{var})", "while ({cond})",
             "switch ({e})", "case {label}:")
VERSE_LOOPS = ("for ({var} : {it}):", "for ({var} := {a}..{b}):", "loop:  # while {cond}", "case ({e}):", "{label} =>")

CPP = Dialect("cpp", "//", True, ";", "void AMyActor::{name}({params})", {}, "{var} = {val}",
              "{type}{res} = {call}", "if ({cond}) {{", "else", None, cpp_type,
              "{c} latent: Delay({a}) -- continues after the delay (use a timer/latent action in C++)",
              "if (auto* {var} = Cast<{T}>({obj})) {{", "", "->", CPP_LOOPS)
ANGELSCRIPT = Dialect("angelscript", "//", True, ";", "void {name}({params})", {}, "{var} = {val}",
                      "{type}{res} = {call}", "if ({cond}) {{", "else", _as_pre, cpp_type,
                      "Sleep({a})", "if ({var} != nullptr) {{", "auto {var} = Cast<{T}>({obj});", ".", CPP_LOOPS)
VERSE = Dialect("verse", "#", False, "", "{name}<override>({params})<suspends>:void=",
                {"==": "=", "!=": "<>", "&&": "and", "||": "or"},
                "set {var} = {val}", "{res} := {call}", "if ({cond}):", "else:", None, verse_type,
                "Sleep({a})", "if ({var} := Cast<{T}>({obj})):", "", ".", VERSE_LOOPS)

_ALL = {"cpp": CPP, "angelscript": ANGELSCRIPT, "verse": VERSE}
LABELS = {"cpp": "C++", "angelscript": "AngelScript", "verse": "Verse"}


def get(name):
    return _ALL[name]
