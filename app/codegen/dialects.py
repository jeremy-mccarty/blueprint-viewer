"""Render the walker IR as C++, AngelScript or Verse-style pseudocode."""
from dataclasses import dataclass

AS_OVERRIDES = {"BeginPlay", "Tick", "ActorBeginOverlap"}
HEADER = "pseudocode, rule-based, may need edits"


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

    # -- exprs
    def expr(self, e):
        k = e[0]
        if k in ("lit", "var"):
            return e[1]
        if k == "call":
            return f"{e[1]}({', '.join(self.expr(a) for a in e[2])})"
        return f"({self.expr(e[2])} {self.ops.get(e[1], e[1])} {self.expr(e[3])})"

    # -- stmts
    def block(self, stmts, ind):
        pad = "    " * ind
        out = []
        for s in stmts:
            k = s[0]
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
                out += self.block(s[2], ind + 1) or [f"{pad}    {self.comment} (empty)"]
                if self.braces:
                    out.append(f"{pad}}}" + (f" {self.else_kw} {{" if s[3] else ""))
                elif s[3]:
                    out.append(f"{pad}{self.else_kw}")
                if s[3]:
                    out += self.block(s[3], ind + 1)
                    if self.braces:
                        out.append(f"{pad}}}")
            elif k == "seq":
                for i, sub in enumerate(s[1]):
                    out.append(f"{pad}{self.comment} then_{i}")
                    out += self.block(sub, ind)
        return out

    def render(self, funcs):
        lines = [f"{self.comment} {HEADER}"]
        for name, body in funcs:
            lines.append("")
            if self.pre_func:
                lines += self.pre_func(name)
            lines.append(self.func_fmt.format(name=name) + (" {" if self.braces else ""))
            lines += self.block(body, 1) or [f"    {self.comment} (empty)"]
            if self.braces:
                lines.append("}")
        return "\n".join(lines) + "\n"


def _as_pre(name):
    return ["UFUNCTION(BlueprintOverride)"] if name in AS_OVERRIDES else []


CPP = Dialect("cpp", "//", True, ";", "void AMyActor::{name}()", {}, "{var} = {val}",
              "auto {res} = {call}", "if ({cond}) {{", "else")
ANGELSCRIPT = Dialect("angelscript", "//", True, ";", "void {name}()", {}, "{var} = {val}",
                      "auto {res} = {call}", "if ({cond}) {{", "else", _as_pre)
VERSE = Dialect("verse", "#", False, "", "{name}<override>()<suspends>: void =", {"==": "=", "!=": "<>"},
                "set {var} = {val}", "{res} := {call}", "if ({cond}):", "else:")

_ALL = {"cpp": CPP, "angelscript": ANGELSCRIPT, "verse": VERSE}
LABELS = {"cpp": "C++", "angelscript": "AngelScript", "verse": "Verse"}


def get(name):
    return _ALL[name]
