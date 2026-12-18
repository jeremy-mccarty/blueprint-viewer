"""Render the walker IR as C++, AngelScript or Verse-style pseudocode."""
from dataclasses import dataclass

AS_OVERRIDES = {"BeginPlay", "Tick", "ActorBeginOverlap"}
HEADER = "pseudocode, rule-based, may need edits"


class Line(str):
    """A rendered line that remembers which graph nodes produced it."""
    nodes: tuple = ()


def tag(text, srcmap, stmt):
    line = Line(text)
    line.nodes = tuple(srcmap.get(id(stmt), ())) if srcmap else ()
    return line


@dataclass(frozen=True)
class Dialect:
    name: str
    comment: str          # comment prefix
    braces: bool
    stmt_end: str         # ";" or ""
    func_fmt: str         # {name}
    ops: dict             # operator rewrites
    assign_fmt: str       # {var} {val}
    result_fmt: str       # {res} {call}
    if_fmt: str           # {cond}
    else_kw: str
    pre_func: callable = None
    loops: tuple = ()     # (for_fmt, fori_fmt, while_fmt, switch_fmt, case_fmt); {var}{it}{a}{b}{cond}{e}{label}

    # -- exprs
    def expr(self, e):
        k = e[0]
        if k in ("lit", "var"):
            return e[1]
        if k == "call":
            return f"{e[1]}({', '.join(self.expr(a) for a in e[2])})"
        return f"({self.expr(e[2])} {self.ops.get(e[1], e[1])} {self.expr(e[3])})"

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
                c = f"{s[1]}({', '.join(self.expr(a) for a in s[2])})"
                if s[3]:
                    c = self.result_fmt.format(res=s[3], call=c)
                out.append(f"{pad}{c}{self.stmt_end}")
            elif k == "assign":
                out.append(pad + self.assign_fmt.format(var=s[1], val=self.expr(s[2])) + self.stmt_end)
            elif k == "if":
                out.append(pad + self.if_fmt.format(cond=self.expr(s[1])))
                out += self.block(s[2], ind + 1, srcmap) or [f"{pad}    {self.comment} (empty)"]
                if self.braces:
                    out.append(f"{pad}}}" + (f" {self.else_kw} {{" if s[3] else ""))
                elif s[3]:
                    out.append(f"{pad}{self.else_kw}")
                if s[3]:
                    out += self.block(s[3], ind + 1, srcmap)
                    if self.braces:
                        out.append(f"{pad}}}")
            elif k in ("for", "fori", "while", "switch"):
                out += self.loop_block(s, ind, srcmap)
            elif k == "seq":
                for i, sub in enumerate(s[1]):
                    out.append(tag(f"{pad}{self.comment} then_{i}", srcmap, s))
                    out += self.block(sub, ind, srcmap)
            if k != "seq" and len(out) > first:
                out[first] = tag(out[first], srcmap, s)
        return out

    def loop_block(self, s, ind, srcmap=None):
        pad, k = "    " * ind, s[0]
        for_f, fori_f, while_f, switch_f, case_f = self.loops
        op = " {" if self.braces else ""
        cl = [f"{pad}}}"] if self.braces else []
        if k == "switch":
            out = [pad + switch_f.format(e=self.expr(s[1])) + op]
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
        return [pad + head + op] + (self.block(body, ind + 1, srcmap) or [f"{pad}    {self.comment} (empty)"]) + cl

    def render(self, funcs):
        return self.render_mapped(funcs)[0]

    def render_mapped(self, funcs, srcmap=None):
        """-> (text, {line index: [node names]})."""
        lines = [f"{self.comment} {HEADER}"]
        for name, body in funcs:
            lines.append("")
            if self.pre_func:
                lines += self.pre_func(name)
            lines.append(tag(self.func_fmt.format(name=name) + (" {" if self.braces else ""),
                             {id(name): (srcmap or {}).get("func:" + name, ())} if srcmap else None, name))
            lines += self.block(body, 1, srcmap) or [f"    {self.comment} (empty)"]
            if self.braces:
                lines.append("}")
        line_map = {i: list(l.nodes) for i, l in enumerate(lines) if getattr(l, "nodes", ())}
        return "\n".join(lines) + "\n", line_map


def _as_pre(name):
    return ["UFUNCTION(BlueprintOverride)"] if name in AS_OVERRIDES else []


CPP_LOOPS = ("for (auto& {var} : {it})", "for (int {var} = {a}; {var} <= {b}; ++{var})", "while ({cond})",
             "switch ({e})", "case {label}:")
VERSE_LOOPS = ("for ({var} : {it}):", "for ({var} := {a}..{b}):", "loop:  # while {cond}", "case ({e}):", "{label} =>")

CPP = Dialect("cpp", "//", True, ";", "void AMyActor::{name}()", {}, "{var} = {val}",
              "auto {res} = {call}", "if ({cond}) {{", "else", None, CPP_LOOPS)
ANGELSCRIPT = Dialect("angelscript", "//", True, ";", "void {name}()", {}, "{var} = {val}",
                      "auto {res} = {call}", "if ({cond}) {{", "else", _as_pre, CPP_LOOPS)
VERSE = Dialect("verse", "#", False, "", "{name}<override>()<suspends>: void =", {"==": "=", "!=": "<>"},
                "set {var} = {val}", "{res} := {call}", "if ({cond}):", "else:", None, VERSE_LOOPS)

_ALL = {"cpp": CPP, "angelscript": ANGELSCRIPT, "verse": VERSE}
LABELS = {"cpp": "C++", "angelscript": "AngelScript", "verse": "Verse"}


def get(name):
    return _ALL[name]
