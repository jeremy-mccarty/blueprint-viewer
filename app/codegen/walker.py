"""Rule-based Blueprint -> pseudocode. Builds a small IR; dialects.py renders it.

IR expr: ("lit", text) | ("var", name) | ("call", name, [expr], target|None, is_ptr) | ("op", op, a, b)
         | ("vec", struct_name, [component text]) | ("un", op, a) | ("mem", base_expr, member, is_ptr) | ("ref", node_name, expr)   # ref = hoisted value
IR stmt: ("call", name, [expr], result|None, (category, subtype), target|None, is_ptr)
         | ("assign", lhs name|expr, expr) | ("decl", var, (category, subtype), expr) | ("local", var, (cat, sub))
         | ("latent", duration_expr) | ("cast", var, Type, obj_expr, [ok stmts], [failed stmts])
         | ("if", cond, [stmt], [stmt]) | ("seq", [[stmt], ...]) | ("comment", text)
         | ("for", var, iterable, [stmt]) | ("fori", var, first, last, [stmt]) | ("while", cond, [stmt])
         | ("switch", expr, [(label, [stmt])])
Pure values used more than once (or with extra output pins) become ("ref", ...) and are declared once,
in the lowest block that contains all their uses (place_hoists).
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
OP_NAMES = {"Add": "+", "Subtract": "-", "Multiply": "*", "Divide": "/", "Greater": ">", "GreaterEqual": ">=",
            "Less": "<", "LessEqual": "<=", "Equal": "==", "EqualEqual": "==", "NotEqual": "!=",
            "BooleanAND": "&&", "BooleanOR": "||"}
NO_ENTRY = "// no entry node"
ACTOR_OWNERS = ("Actor", "Pawn", "Character", "Controller", "PlayerController", "GameMode", "GameModeBase",
                "HUD", "PlayerState", "GameState")


def sanitize(raw: str) -> str:
    """Valid C++ identifier: non [A-Za-z0-9_] -> '_', never starts with a digit."""
    s = re.sub(r"\W", "_", raw or "") or "_"
    return "_" + s if s[0].isdigit() else s


def unescape(v: str) -> str:
    """Pin defaults keep the file's escapes (\\" and \\\\); decode them once."""
    return re.sub(r"\\(.)", r"\1", v)


class _Walker:
    def __init__(self, graph):
        self.graph = graph
        self.incoming = {}
        self.outgoing = {}
        self.touched, self.srcmap = [], {}  # srcmap: id(stmt) -> [node names] for code<->graph highlighting
        self.names, self.used = {}, set()
        self.units, self.hoist = {}, {}
        self.comments = sorted((n for n in graph.nodes if n.class_name == "Comment" and n.display_name),
                               key=lambda c: -(c.width * c.height))
        self.said = set()
        for e in resolve_links(graph):
            self.incoming[(e.dst_node.name, e.dst_pin.pin_id)] = e
            self.outgoing.setdefault((e.src_node.name, e.src_pin.pin_id), []).append(e)

    # -- names
    def ident(self, raw, key=None):
        """Unique valid identifier for `key`; readable base, numeric suffix on collisions."""
        key = key or raw
        if key not in self.names:
            base, name, n = sanitize(raw), None, 1
            name = base
            while name in self.used:
                n += 1
                name = f"{base}_{n}"
            self.used.add(name)
            self.names[key] = name
        return self.names[key]

    def temp(self, node, pin):
        return self.ident(f"{node.display_name or node.name}_{pin.name}", f"{node.name}:{pin.pin_id}")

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
    def is_knot(node):
        return "Knot" in (node.class_name or "")

    def source(self, node, pin):
        """(source node, source pin) feeding `pin`, looking through reroute knots; None when unlinked."""
        e = self.incoming.get((node.name, pin.pin_id))
        for _ in range(32):
            if e is None or not self.is_knot(e.src_node):
                break
            k = e.src_node
            kin = next((p for p in k.pins if p.direction != "EGPD_Output"), None)
            e = self.incoming.get((k.name, kin.pin_id)) if kin else None
        return None if e is None or self.is_knot(e.src_node) else (e.src_node, e.src_pin)

    def leaves(self, node, pin, depth=0):
        """Final consumers of an output pin (reroutes expanded)."""
        out = []
        for e in self.outgoing.get((node.name, pin.pin_id), []):
            if self.is_knot(e.dst_node) and depth < 32:
                kout = next((p for p in e.dst_node.pins if p.direction == "EGPD_Output"), None)
                out += self.leaves(e.dst_node, kout, depth + 1) if kout else []
            else:
                out.append(e)
        return out

    def consumers(self, node):
        return sum(len(self.leaves(node, p)) for p in node.pins
                   if p.direction == "EGPD_Output" and p.category != "exec")

    @staticmethod
    def named(pins, *names):
        low = [n.lower() for n in names]
        return next((p for p in pins if p.name.lower() in low), None)

    @staticmethod
    def base(node):
        return re.sub(r"_\d+$", "", node.display_name or "")

    # -- operators
    def operator(self, node):
        """-> (symbol, unary?) when the node is an operator, else None."""
        cls, fn = node.class_name or "", node.func or ""
        if "PromotableOperator" in cls:
            sym = OP_NAMES.get(node.op) or (node.display_name if node.display_name in OPS else None)
            return (sym, False) if sym else None
        if "EnumEquality" in cls:
            return "==", False
        if "EnumInequality" in cls:
            return "!=", False
        if "CommutativeAssociativeBinaryOperator" in cls or ("CallFunction" in cls and "KismetMathLibrary" in node.owner):
            pre = fn.split("_")[0]
            if pre == "Not" and "KismetMathLibrary" in node.owner:
                return "!", True
            if pre in OP_NAMES:
                return OP_NAMES[pre], False
        return None

    def operands(self, node):
        return [p for p in node.pins if p.direction != "EGPD_Output" and p.category != "exec"
                and p.name not in ("self", "ErrorTolerance") and not (p.hidden and not p.pending_links)]

    def op_expr(self, node, sym, unary, depth):
        ins = [self.expr(node, p, depth + 1) for p in self.operands(node)]
        if unary or len(ins) == 1:
            return ("un", sym, ins[0]) if ins else ("lit", "false")
        e = ins[0]
        for nxt in ins[1:]:
            e = ("op", sym, e, nxt)
        return e

    # -- expressions
    def expr(self, node, pin, depth=0):
        s = self.source(node, pin)
        if s is None or depth > MAX_EXPR:
            return self.literal(pin)
        src, spin = s
        self.touched.append(src.name)
        cls = src.class_name or ""
        if "VariableGet" in cls:
            tp = self.named([p for p in src.pins if p.direction != "EGPD_Output"], "self")
            name = self.ident(spin.name)
            if tp is not None and self.source(src, tp):
                return ("mem", self.expr(src, tp, depth + 1), name, tp.category != "struct")
            return ("var", name)
        if "Event" in cls:
            return ("var", self.ident(spin.name))
        op = self.operator(src)
        if op and op[0]:
            return self.op_expr(src, op[0], op[1], depth)
        if self.exec_outs(src):  # value produced by an executed node
            return self.out_expr(src, spin) if self.is_call(src) else ("var", self.temp(src, spin))
        return self.pure(src, spin, depth)

    def is_call(self, node):
        cls = node.class_name or ""
        return any(k in cls for k in CALLISH) and "MacroInstance" not in cls

    def pure(self, src, spin, depth):
        u = self.unit(src)
        if not self.is_call(src) and "CallFunction" not in (src.class_name or ""):
            return ("call", src.display_name or src.name, [self.expr(src, p, depth + 1) for p in self.data_ins(src)],
                    None, False)
        if u["outs"] or u["result"] is None or self.consumers(src) > 1:
            if src.name not in self.hoist:
                self.hoist[src.name] = []  # guards cycles while the unit is built
                self.hoist[src.name] = self.unit_stmts(src, depth + 1)
            return ("ref", src.name, self.out_expr(src, spin))
        return self.call_expr(src, depth)

    def call_expr(self, node, depth):
        target, ptr = self.target(node, depth)
        args = [self.expr(node, p, depth + 1) for p in self.data_ins(node)]
        return ("call", sanitize(node.display_name or node.name), args, target, ptr)

    def target(self, node, depth):
        tp = self.named([p for p in node.pins if p.direction != "EGPD_Output"], "self")
        if tp is not None and self.source(node, tp):
            return self.expr(node, tp, depth + 1), tp.category != "struct"
        return None, False

    @staticmethod
    def literal(pin):
        v, c = unescape(pin.default_value), pin.category
        if c in ("string", "name", "text"):
            return ("lit", '"' + v.replace("\\", "\\\\").replace('"', '\\"') + '"')
        if c == "bool":
            return ("lit", "true" if v.lower() == "true" else "false")
        if c in ("byte", "enum") and pin.subtype and v and not v[0].isdigit():
            name = sanitize(pin.subtype)  # hyphens -> '_' ("E_Command-Mode" -> "E_Command_Mode"); one E prefix only
            e = name if re.match(r"E[A-Z_]", name) else "E" + name
            return ("lit", f"{e}::{sanitize(v)}")
        if c == "struct" and "," in v:  # "0, 0, 0" must stay one expression
            return ("vec", pin.subtype, [x.strip() for x in v.split(",")])
        if c in ("object", "class", "struct"):
            return ("lit", v or "nullptr")
        return ("lit", v or "0")

    # -- call units: result local, out-param locals, the call itself
    def unit(self, node):
        if node.name in self.units:
            return self.units[node.name]
        outs = [p for p in node.pins if p.direction == "EGPD_Output" and p.category != "exec"]
        by_name = {p.name: p for p in outs}

        def parent(p):
            if "_" in p.name:
                par = by_name.get(p.name.split("_", 1)[0])
                if par is not None and par.category == "struct":
                    return par
            return None
        cands = [p for p in outs if parent(p) is None]
        result = by_name.get("ReturnValue") or (cands[0] if len(cands) == 1 else None)
        fn = node.display_name or node.name
        u = {"result": result, "rvar": None, "outs": [], "split": {}, "var": {}}
        if result is not None and self.leaves(node, result):
            u["rvar"] = self.ident(f"{fn}_{result.name}", f"{node.name}:{result.pin_id}")
        for p in outs:
            if p is result or not self.leaves(node, p):
                continue
            par = parent(p)
            if par is not None:
                v = self.ident(par.name, f"{node.name}:{par.pin_id}")
                u["split"][p.pin_id] = (v, p.name[len(par.name) + 1:])
                if par not in [q for q, _ in u["outs"]]:
                    u["outs"].append((par, v))
            else:
                v = self.ident(p.name, f"{node.name}:{p.pin_id}")
                u["var"][p.pin_id] = v
                u["outs"].append((p, v))
        self.units[node.name] = u
        return u

    def out_expr(self, node, pin):
        u = self.unit(node)
        if pin is u["result"]:
            return ("var", u["rvar"] or sanitize(node.display_name))
        if pin.pin_id in u["split"]:
            v, member = u["split"][pin.pin_id]
            return ("mem", ("var", v), self.ident(member), False)
        return ("var", u["var"].get(pin.pin_id) or self.ident(pin.name))

    def unit_stmts(self, node, depth=0):
        u = self.unit(node)
        out = [("local", v, (p.category, p.subtype)) for p, v in u["outs"]]
        name = node.display_name or node.name
        args = [self.expr(node, p, depth + 1) for p in self.data_ins(node)] + [("var", v) for _, v in u["outs"]]
        target, ptr = self.target(node, depth)
        rtype = (u["result"].category, u["result"].subtype) if u["result"] is not None else None
        out.append(("call", sanitize(name), args, u["rvar"], rtype, target, ptr))
        for st in out:
            self.srcmap[id(st)] = [node.name]
        return out

    # -- statements
    def comments_for(self, node):
        """Comment boxes (outermost first) that contain this node and haven't been written yet."""
        out = []
        for c in self.comments:
            if c.name in self.said:
                continue
            if c.x <= node.x <= c.x + c.width and c.y <= node.y <= c.y + c.height:
                self.said.add(c.name)
                if c.display_name not in {t for _, t in out}:
                    out.append((c.name, c.display_name))
        return [("comment", " ".join(t.split())) for _, t in out]

    def chain(self, node, path=(), count=0):
        saved = self.touched  # nested chains must not clobber the caller's list
        out, pending = [], None

        def flush():
            if pending:
                n0, name, mine = pending
                for st in out[n0:]:
                    self.srcmap[id(st)] = [name] + mine

        while node is not None:
            flush()
            pending = (len(out), node.name, self.touched_new())
            if node.name in path or count >= MAX_CHAIN:
                out.append(("comment", f"loop back to {node.display_name or node.name}"))
                break
            path = path + (node.name,)
            count += 1
            cls, outs = node.class_name, self.exec_outs(node)
            cont = None
            if self.is_knot(node):  # reroute: no statement, keep following the chain
                kout = next((p for p in node.pins if p.direction == "EGPD_Output"), None)
                node = self.next_node(node, kout) if kout else None
                continue
            out += self.comments_for(node)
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
            elif "MacroInstance" in cls and self.base(node) == "IsValid":
                obj = self.named(self.data_ins(node), "inputobject")
                ok, bad = self.named(outs, "is valid"), self.named(outs, "is not valid")
                out.append(("if", ("call", "IsValid", [self.expr(node, obj)] if obj else [], None, False),
                            self.chain(self.next_node(node, ok), path, count) if ok else [],
                            self.chain(self.next_node(node, bad), path, count) if bad else []))
            elif "MacroInstance" in cls:  # unknown macro: readable TODO, keep every exec output reachable
                out.append(("comment", self.todo(node)))
                if len(outs) > 1:
                    out.append(("seq", [self.chain(self.next_node(node, p), path, count) for p in outs]))
                    break
                cont = outs[0] if outs else None
                node = self.next_node(node, cont) if cont else None
                continue
            else:
                ins = self.data_ins(node)
                if "VariableSet" in cls and ins:
                    tp = self.named([p for p in node.pins if p.direction != "EGPD_Output"], "self")
                    name = self.ident(ins[0].name)
                    lhs = ("mem", self.expr(node, tp), name, tp.category != "struct") \
                        if tp is not None and self.source(node, tp) else name
                    out.append(("assign", lhs, self.expr(node, ins[0])))
                elif self.is_call(node):
                    name = node.display_name or node.name
                    if name == "Delay":
                        dur = self.named(ins, "duration")
                        out.append(("latent", self.expr(node, dur) if dur else ("lit", "0.2")))
                    else:
                        out += self.unit_stmts(node)
                else:
                    out.append(("comment", self.todo(node)))
                cont = next((p for p in outs if p.name == "then"), outs[0] if outs else None)
                node = self.next_node(node, cont) if cont else None
                continue
            break
        flush()
        self.touched = saved
        return out

    @staticmethod
    def todo(node):
        title = node_title(node)
        kind = split_camel(re.sub(r"^(K2Node|MaterialExpression)_?", "", node.class_name or "")).strip()
        return f"TODO: {title} ({kind})" if kind and kind.lower() != title.lower() else f"TODO: {title}"

    def touched_new(self):
        self.touched = []
        return self.touched

    def cast(self, node, outs, path, count):
        ok = self.named(outs, "then")
        failed = self.named(outs, "castfailed")
        obj = self.named(self.data_ins(node), "object")
        is_as = lambda p: p.name.startswith("As") and len(p.name) > 2 and p.direction != "EGPD_Input"  # noqa: E731
        # target type: visible "As<Class>" pin, else a hidden one, else the output object pin's own subtype
        target = next((p for p in self._vis(node, True, False) if is_as(p)), None) \
            or next((p for p in node.pins if is_as(p)), None)
        typed = next((p for p in self._vis(node, True, False) if p.category in ("object", "interface") and p.subtype),
                     None)
        if target:
            cname = sanitize(target.name[2:].strip())
        elif typed:
            cname = sanitize(typed.subtype)
        else:
            cname = ""
        var = self.temp(node, target or typed) if (target or typed) else "CastResult"
        arg = self.expr(node, obj) if obj else None
        note = []
        if not cname:        # never emit an invalid `Cast<?>`: fall back to UObject and say so
            cname = "UObject"
            note = [("comment", "TODO: Cast target type unknown (assuming UObject)")]
        return note + [("cast", var, cname, arg,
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

    # -- hoisting: declare shared values once, in the lowest block containing every use
    def place_hoists(self, body):
        pending = {k: v for k, v in self.hoist.items() if v}
        while pending:
            uses, blocks = {}, {}
            self._scan(body, (), uses, blocks)
            inner = []
            for stmts in pending.values():
                for st in stmts:
                    for e in _stmt_exprs(st):
                        _refs(e, inner)
            ready = [k for k in pending if k in uses and k not in inner]
            if not ready:
                break
            inserts = []
            for k in ready:
                bid, idx = _lca(uses[k])
                inserts.append((bid, idx, pending.pop(k)))
            for bid, idx, stmts in sorted(reversed(inserts), key=lambda t: -t[1]):
                blocks[bid][idx:idx] = stmts

    def _scan(self, block, path, uses, blocks):
        bid = id(block)
        blocks[bid] = block
        for i, st in enumerate(block):
            here = path + ((bid, i),)
            found = []
            for e in _stmt_exprs(st):
                _refs(e, found)
            for k in found:
                uses.setdefault(k, []).append(here)
            for sub in _sub_blocks(st):
                self._scan(sub, here, uses, blocks)


def _refs(e, acc):
    if not isinstance(e, tuple) or not e:
        return
    k = e[0]
    if k == "ref":
        acc.append(e[1])
        _refs(e[2], acc)
    elif k == "call":
        for a in e[2]:
            _refs(a, acc)
        if len(e) > 3 and e[3]:
            _refs(e[3], acc)
    elif k == "op":
        _refs(e[2], acc)
        _refs(e[3], acc)
    elif k == "un":
        _refs(e[2], acc)
    elif k == "mem":
        _refs(e[1], acc)


def _stmt_exprs(s):
    k = s[0]
    if k == "call":
        return list(s[2]) + ([s[5]] if len(s) > 5 and s[5] else [])
    if k == "decl":
        return [s[3]]
    if k == "latent":
        return [s[1]]
    if k == "assign":
        return [s[2]] + ([s[1]] if isinstance(s[1], tuple) else [])
    if k == "if":
        return [s[1]]
    if k == "cast":
        return [s[3]] if s[3] else []
    if k == "for":
        return [s[2]]
    if k == "fori":
        return [s[2], s[3]]
    if k in ("while", "switch"):
        return [s[1]]
    return []


def _sub_blocks(s):
    k = s[0]
    if k == "if":
        return [s[2], s[3]]
    if k == "cast":
        return [s[4], s[5]]
    if k == "for":
        return [s[3]]
    if k == "fori":
        return [s[4]]
    if k == "while":
        return [s[2]]
    if k == "switch":
        return [b for _, b in s[2]]
    if k == "seq":
        return list(s[1])
    return []


def _lca(paths):
    """(block id, index) to insert before: lowest block that contains every use."""
    first, k = paths[0], 0
    while all(len(p) > k for p in paths) and all(p[k] == first[k] for p in paths):
        k += 1
    nxt = [p[k] for p in paths if len(p) > k]
    if k == 0 or (len(nxt) == len(paths) and len({e[0] for e in nxt}) == 1):
        return nxt[0][0], min(e[1] for e in nxt)
    return first[k - 1]


def class_name(graph):
    """C++ owner class from the export path: A<Asset> for actor-derived Blueprints, else U<Asset>."""
    if not graph.asset:
        return "AMyActor"
    owners = [n.owner for n in graph.nodes if "Event" in (n.class_name or "") and n.owner]
    actorish = not owners or any(o.endswith(ACTOR_OWNERS) for o in owners)
    name = sanitize(graph.asset)
    name = name[:-2] if name.endswith("_C") else name
    return ("A" if actorish else "U") + name


def build(graph):
    """-> (funcs, srcmap). srcmap: id(stmt) -> node names, plus 'func:<name>' -> [event node]."""
    w = _Walker(graph)
    funcs = []
    for n in w.entries(graph):
        outs = w.exec_outs(n)
        first = next((p for p in outs if p.name == "then"), outs[0] if outs else None)
        w.hoist = {}
        body = [c for c in w.comments_for(n)] + (w.chain(w.next_node(n, first)) if first else [])
        w.place_hoists(body)
        name = n.display_name or n.name
        w.srcmap["func:" + sanitize(name)] = [n.name]
        params = [((p.category, p.subtype), w.ident(p.name))
                  for p in w._vis(n, True, False) if p.name != "OutputDelegate"]
        funcs.append((sanitize(name), body, params))
    return funcs, w.srcmap


def build_ir(graph):
    return build(graph)[0]


def generate_with_map(graph, dialect: str = "cpp"):
    """-> (text, line_map) where line_map is {0-based line: [node names]}."""
    funcs, srcmap = build(graph)
    if not funcs:
        return (NO_ENTRY if graph.nodes else "// empty graph: paste Blueprint text and Render"), {}
    text, line_map = dialects.get(dialect).render_mapped(funcs, srcmap, getattr(graph, "name", ""), class_name(graph))
    return text, line_map


def generate(graph, dialect: str = "cpp") -> str:
    return generate_with_map(graph, dialect)[0]
