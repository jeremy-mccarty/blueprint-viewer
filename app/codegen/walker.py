"""Rule-based Blueprint -> pseudocode. Builds a small IR; dialects.py renders it.

IR expr: ("lit", text) | ("var", name) | ("call", name, [expr]) | ("op", op, a, b)
IR stmt: ("call", name, [expr], result|None, (category, subtype)) | ("assign", var, expr)
         | ("decl", var, (category, subtype), expr) | ("latent", duration_expr)
         | ("cast", var, Type, obj_expr, [ok stmts], [failed stmts])
         | ("if", cond, [stmt], [stmt]) | ("seq", [[stmt], ...]) | ("comment", text)
         | ("for", var, iterable, [stmt]) | ("fori", var, first, last, [stmt]) | ("while", cond, [stmt])
         | ("switch", expr, [(label, [stmt])])
"""
import re

from app.blueprint.links import resolve_links
from app.blueprint.titles import node_title, split_camel
from app.codegen import dialects

FOREACH = {"ForEachLoop", "ForEachLoopWithBreak"}
FORLOOP = {"ForLoop", "ForLoopWithBreak"}
CALLISH = ("CallFunction", "SpawnActor", "CallArrayFunction", "CallParentFunction", "CallMacro", "MacroInstance",
           "AddDelegate", "CreateDelegate", "CallDelegate", "AsyncAction", "LatentAbility")
MAX_CHAIN = 64
MAX_EXPR = 16
OPS = {"+", "-", "*", "/", ">", "<", "==", "!=", ">=", "<=", "&&", "||"}
NO_ENTRY = "// no entry node"


class _Walker:
    def __init__(self, graph):
        self.incoming = {}
        self.outgoing = {}
        self.declared, self.hoisted = set(), []
        self.touched, self.srcmap = [], {}  # srcmap: id(stmt) -> [node names] for code<->graph highlighting
        for e in resolve_links(graph):
            self.incoming[(e.dst_node.name, e.dst_pin.pin_id)] = e
            self.outgoing.setdefault((e.src_node.name, e.src_pin.pin_id), []).append(e)

    # -- helpers
    @staticmethod
    def _vis(node, direction_out, exec_):
        return [p for p in node.pins if not p.hidden and (p.direction == "EGPD_Output") == direction_out
                and (p.category == "exec") == exec_]

    def exec_outs(self, node):
        return self._vis(node, True, True)

    def data_ins(self, node):
        return [p for p in self._vis(node, False, False) if p.name != "self"]

    def next_node(self, node, pin):
        edges = self.outgoing.get((node.name, pin.pin_id), [])
        return edges[0].dst_node if edges else None

    @staticmethod
    def temp(node, pin):
        return re.sub(r"\W", "_", f"{node.display_name or node.name}_{pin.name}")

    # -- expressions
    def expr(self, node, pin, depth=0):
        e = self.incoming.get((node.name, pin.pin_id))
        if e is None or depth > MAX_EXPR:
            return self.literal(pin)
        src, spin = e.src_node, e.src_pin
        self.touched.append(src.name)
        cls = src.class_name
        if "Knot" in cls:  # reroute: pass the value through
            kin = next((p for p in src.pins if p.direction != "EGPD_Output"), None)
            return self.expr(src, kin, depth + 1) if kin else self.literal(pin)
        if "VariableGet" in cls:
            return ("var", spin.name)
        ins = self.data_ins(src)
        is_exec = bool(self.exec_outs(src))
        if is_exec:
            return ("var", self.temp(src, spin))
        var = self.temp(src, spin)
        if var in self.declared:
            return ("var", var)
        if (cls == "K2Node_PromotableOperator" or src.display_name in OPS) and len(ins) >= 2:
            val = ("op", src.display_name, self.expr(src, ins[0], depth + 1), self.expr(src, ins[1], depth + 1))
        elif "CallFunction" in cls:
            val = ("call", src.display_name, [self.expr(src, p, depth + 1) for p in ins])
        else:
            val = ("call", src.display_name or src.name, [self.expr(src, p, depth + 1) for p in ins])
        if len(self.outgoing.get((src.name, spin.pin_id), [])) > 1:  # used more than once: compute once
            self.declared.add(var)
            self.hoisted.append(("decl", var, (spin.category, spin.subtype), val))
            return ("var", var)
        return val

    @staticmethod
    def literal(pin):
        v, c = pin.default_value, pin.category
        if c in ("string", "name", "text"):
            return ("lit", '"' + v.replace("\\", "\\\\").replace('"', '\\"') + '"')
        if c == "bool":
            return ("lit", "true" if v.lower() == "true" else "false")
        if c in ("object", "class", "struct"):
            return ("lit", v or "nullptr")
        return ("lit", v or "0")

    # -- statements
    def chain(self, node, path=(), count=0):
        saved, saved_decl, saved_h = self.touched, set(self.declared), self.hoisted  # nested chains must not clobber the caller's state
        out, pending = [], None

        def flush():
            if pending:
                n0, name, mine = pending
                if self.hoisted:  # shared sub-expressions are computed before the statement using them
                    out[n0:n0] = self.hoisted
                    self.hoisted = []
                for st in out[n0:]:
                    self.srcmap[id(st)] = [name] + mine

        while node is not None:
            flush()
            pending = (len(out), node.name, self.touched_new())
            self.hoisted = []
            if node.name in path or count >= MAX_CHAIN:
                out.append(("comment", f"loop back to {node.display_name or node.name}"))
                break
            path = path + (node.name,)
            count += 1
            cls, outs = node.class_name, self.exec_outs(node)
            cont = None
            if "Knot" in cls:  # reroute: no statement, keep following the chain
                kout = next((p for p in node.pins if p.direction == "EGPD_Output"), None)
                node = self.next_node(node, kout) if kout else None
                continue
            if "IfThenElse" in cls:
                cond = next((p for p in self.data_ins(node) if p.name.lower() == "condition"), None)
                bodies = [self.chain(self.next_node(node, p), path, count) for p in outs[:2]]
                while len(bodies) < 2:
                    bodies.append([])
                out.append(("if", self.expr(node, cond) if cond else ("lit", "false"), bodies[0], bodies[1]))
            elif "ExecutionSequence" in cls:
                out.append(("seq", [self.chain(self.next_node(node, p), path, count) for p in outs]))
            elif "DynamicCast" in cls:
                out += self.cast(node, outs, path, count)
            elif "Switch" in cls:
                sel = next((p for p in self.data_ins(node) if p.name.lower() == "selection"), None)
                cases = [(p.name, self.chain(self.next_node(node, p), path, count)) for p in outs]
                out.append(("switch", self.expr(node, sel) if sel else ("lit", "0"), cases))
            elif self.base(node) in FOREACH | FORLOOP | {"WhileLoop"}:
                loop, cont = self.loop(node, outs, path, count)
                out.append(loop)
                node = self.next_node(node, cont) if cont else None
                continue
            else:
                ins = self.data_ins(node)
                if "VariableSet" in cls and ins:
                    out.append(("assign", ins[0].name, self.expr(node, ins[0])))
                elif any(k in cls for k in CALLISH):
                    result, rtype = None, None
                    for p in self._vis(node, True, False):
                        if self.outgoing.get((node.name, p.pin_id)):
                            result, rtype = self.temp(node, p), (p.category, p.subtype)
                            break
                    name = node.display_name or node.name
                    if name == "Delay" and not result:
                        dur = self.named(ins, "duration")
                        out.append(("latent", self.expr(node, dur) if dur else ("lit", "0.2")))
                    else:
                        out.append(("call", name, [self.expr(node, p) for p in ins], result, rtype))
                else:
                    out.append(("comment", self.todo(node)))
                cont = next((p for p in outs if p.name == "then"), outs[0] if outs else None)
                node = self.next_node(node, cont) if cont else None
                continue
            break
        flush()
        self.touched, self.declared, self.hoisted = saved, saved_decl, saved_h
        return out

    @staticmethod
    def todo(node):
        title = node_title(node)
        kind = split_camel(re.sub(r"^(K2Node|MaterialExpression)_?", "", node.class_name or "")).strip()
        return f"TODO: {title} ({kind})" if kind and kind.lower() != title.lower() else f"TODO: {title}"

    def touched_new(self):
        self.touched = []
        return self.touched

    @staticmethod
    def base(node):
        return re.sub(r"_\d+$", "", node.display_name or "")

    @staticmethod
    def named(pins, *names):
        low = [n.lower() for n in names]
        return next((p for p in pins if p.name.lower() in low), None)

    def cast(self, node, outs, path, count):
        ok = self.named(outs, "then")
        failed = self.named(outs, "castfailed")
        obj = self.named(self.data_ins(node), "object")
        target = next((p for p in self._vis(node, True, False) if p.name.startswith("As") and len(p.name) > 2), None)
        cname = target.name[2:].strip() if target else "?"
        var = self.temp(node, target) if target else "CastResult"
        arg = self.expr(node, obj) if obj else None
        self.declared.add(var)
        return [("cast", var, cname, arg,
                 self.chain(self.next_node(node, ok), path, count) if ok else [],
                 self.chain(self.next_node(node, failed), path, count) if failed else [])]

    def loop(self, node, outs, path, count):
        b = self.base(node)
        ins, data_out = self.data_ins(node), self._vis(node, True, False)
        body_pin = self.named(outs, "loopbody")
        done = self.named(outs, "completed")
        body = self.chain(self.next_node(node, body_pin), path, count) if body_pin else []
        if b in FOREACH:
            arr = self.named(ins, "array")
            elem = self.named(data_out, "arrayelement")
            var = self.temp(node, elem) if elem else "Element"
            it = self.expr(node, arr) if arr else ("lit", "Array")
            return ("for", var, it, body), done
        if b in FORLOOP:
            first, last = self.named(ins, "firstindex"), self.named(ins, "lastindex")
            idx = self.named(data_out, "index")
            return ("fori", self.temp(node, idx) if idx else "Index",
                    self.expr(node, first) if first else ("lit", "0"),
                    self.expr(node, last) if last else ("lit", "0"), body), done
        cond = self.named(ins, "condition")
        return ("while", self.expr(node, cond) if cond else ("lit", "false"), body), done

    def entries(self, graph):
        ev = [n for n in graph.nodes if "Event" in n.class_name]
        if not ev:
            ev = [n for n in graph.nodes if self.exec_outs(n)
                  and not any(p.category == "exec" and p.direction != "EGPD_Output" for p in n.pins)]
        return sorted(ev, key=lambda n: (n.y, n.x))


def build(graph):
    """-> (funcs, srcmap). srcmap: id(stmt) -> node names, plus 'func:<name>' -> [event node]."""
    w = _Walker(graph)
    funcs = []
    for n in w.entries(graph):
        outs = w.exec_outs(n)
        first = next((p for p in outs if p.name == "then"), outs[0] if outs else None)
        body = w.chain(w.next_node(n, first)) if first else []
        name = n.display_name or n.name
        w.srcmap["func:" + name] = [n.name]
        params = [((p.category, p.subtype), re.sub(r"\W", "_", p.name))
                  for p in w._vis(n, True, False) if p.name != "OutputDelegate"]
        funcs.append((name, body, params))
    return funcs, w.srcmap


def build_ir(graph):
    return build(graph)[0]


def generate_with_map(graph, dialect: str = "cpp"):
    """-> (text, line_map) where line_map is {0-based line: [node names]}."""
    funcs, srcmap = build(graph)
    if not funcs:
        return (NO_ENTRY if graph.nodes else "// empty graph: paste Blueprint text and Render"), {}
    text, line_map = dialects.get(dialect).render_mapped(funcs, srcmap, getattr(graph, "name", ""))
    return text, line_map


def generate(graph, dialect: str = "cpp") -> str:
    return generate_with_map(graph, dialect)[0]
