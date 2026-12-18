"""Layered auto-layout for Blueprint graphs (pure Python, deterministic, no Qt).

layout_graph(graph, sizes, pin_y, only) -> LayoutResult(positions, comments)
  positions: {node.name: (x, y)} in scene units, snapped to an 8px grid
  comments:  {comment.name: (x, y, w, h)} re-wrapped around the nodes they used to contain

Exec chains share one y (pin-aligned, so exec wires are straight); branches fan out into rows below;
pure nodes sit in columns left of their consumer; data-only graphs (materials) flow left to right.
"""
import sys
from dataclasses import dataclass, field

from app.blueprint.links import resolve_links

COL_GAP, ROW_GAP, PURE_GAP, COMP_GAP, GRID = 80, 40, 34, 120, 8  # PURE_GAP > 2 * node margin: bounding rects never overlap
COMMENT_PAD, COMMENT_TITLE = 24, 26


@dataclass
class LayoutResult:
    positions: dict = field(default_factory=dict)
    comments: dict = field(default_factory=dict)


def default_pin_y(node, pin):
    """Pin centre relative to node top, matching the renderer's default metrics."""
    vis = [p for p in node.pins if not p.hidden]
    if "VariableGet" in (node.class_name or "") and sum(p.direction == "EGPD_Output" for p in vis) == 1 \
            and sum(p.direction != "EGPD_Output" for p in vis) <= 1:
        return 14.0  # getter pill: single row centred in a 28px pill
    out = pin.direction == "EGPD_Output"
    same = sorted((p for p in node.pins if not p.hidden and (p.direction == "EGPD_Output") == out),
                  key=lambda p: p.category != "exec")  # exec rows first, like the renderer
    row = same.index(pin) if pin in same else 0
    return 34 + (15 if node.subtitle else 0) + 6 + row * 26 + 13


def _vis(node):
    return [p for p in node.pins if not p.hidden]


def _has_exec(node):
    return any(p.category == "exec" for p in _vis(node))


def _snap(v):
    return round(v / GRID) * GRID


class _Layout:
    def __init__(self, graph, sizes, pin_y, only):
        self.graph = graph
        self.sizes = sizes or {}
        self.pin_y = pin_y or default_pin_y
        self.nodes = [n for n in graph.nodes if n.class_name != "Comment" and (only is None or n.name in only)]
        names = {n.name for n in self.nodes}
        self.by = {n.name: n for n in self.nodes}
        self.edges = [e for e in resolve_links(graph)
                      if e.src_node.name in names and e.dst_node.name in names and e.src_node is not e.dst_node]

    def size(self, n):
        w, h = self.sizes.get(n.name, (n.width or 120, 60))
        return float(w), float(h)

    # ---------- generic helpers
    def break_cycles(self, names, edges):
        """Return edges minus back edges (iterative DFS from nodes sorted by position)."""
        adj = {n: [] for n in names}
        for e in edges:
            adj[e.src_node.name].append(e)
        state, back = {}, set()
        for start in sorted(names, key=lambda n: (self.by[n].y, self.by[n].x, n)):
            if start in state:
                continue
            state[start] = 1
            stack = [(start, iter(adj[start]))]
            while stack:
                node, it = stack[-1]
                for e in it:
                    d = e.dst_node.name
                    if state.get(d) == 1:
                        back.add(id(e))
                    elif d not in state:
                        state[d] = 1
                        stack.append((d, iter(adj[d])))
                        break
                else:
                    state[node] = 2
                    stack.pop()
        return [e for e in edges if id(e) not in back]

    @staticmethod
    def longest_path(names, edges):
        """col = longest path from a source; edges must be acyclic."""
        indeg = {n: 0 for n in names}
        out = {n: [] for n in names}
        for e in edges:
            indeg[e.dst_node.name] += 1
            out[e.src_node.name].append(e.dst_node.name)
        col, ready = {n: 0 for n in names}, [n for n in names if indeg[n] == 0]
        while ready:
            n = ready.pop()
            for d in out[n]:
                col[d] = max(col[d], col[n] + 1)
                indeg[d] -= 1
                if indeg[d] == 0:
                    ready.append(d)
        return col

    def components(self):
        parent = {n.name: n.name for n in self.nodes}

        def find(a):
            while parent[a] != a:
                parent[a] = parent[parent[a]]
                a = parent[a]
            return a
        for e in self.edges:
            parent[find(e.src_node.name)] = find(e.dst_node.name)
        groups = {}
        for n in self.nodes:
            groups.setdefault(find(n.name), []).append(n)
        return sorted(groups.values(), key=lambda g: min((n.y, n.x, n.name) for n in g))

    # ---------- data-only layered layout (materials, orphans)
    def data_layout(self, comp):
        names = [n.name for n in comp]
        nset = set(names)
        edges = [e for e in self.edges if e.src_node.name in nset and e.dst_node.name in nset]
        dag = self.break_cycles(names, edges)
        depth = self.longest_path(names, dag)
        cons = {n: [] for n in names}
        for e in dag:
            cons[e.src_node.name].append(e.dst_node.name)
        top = max(depth.values(), default=0)
        col = {}
        for n in sorted(names, key=lambda n: -depth[n]):  # pack toward the result node on the right
            col[n] = top if not cons[n] else min(col[c] for c in cons[n]) - 1
        cols = {}
        for n in sorted(names, key=lambda n: (self.by[n].y, self.by[n].x, n)):
            cols.setdefault(col[n], []).append(n)
        order = sorted(cols)
        x, xs = 0.0, {}
        for c in order:
            xs[c] = x
            x += max(self.size(self.by[n])[0] for n in cols[c]) + COL_GAP
        nbr_prev = {n: [] for n in names}
        nbr_next = {n: [] for n in names}
        for e in dag:
            nbr_prev[e.dst_node.name].append(e.src_node.name)
            nbr_next[e.src_node.name].append(e.dst_node.name)
        y = {}

        def stack(c, desired):
            cursor, ns = None, sorted(cols[c], key=lambda n: (desired[n], n))
            cols[c] = ns
            for n in ns:
                h = self.size(self.by[n])[1]
                top = desired[n] - h / 2
                cursor_top = top if cursor is None else max(top, cursor)
                y[n] = cursor_top
                cursor = cursor_top + h + PURE_GAP
        for c in order:  # initial stacking
            stack(c, {n: (cols[c].index(n)) * 1000.0 for n in cols[c]})
        for sweep in range(4):  # barycenter passes: right, left, right, left
            seq, nb = (order[1:], nbr_prev) if sweep % 2 == 0 else (order[-2::-1], nbr_next)
            for c in seq:
                desired = {}
                for n in cols[c]:
                    ns = nb[n]
                    mid = (y[n] + self.size(self.by[n])[1] / 2)
                    desired[n] = sum(y[m] + self.size(self.by[m])[1] / 2 for m in ns) / len(ns) if ns else mid
                stack(c, desired)
        return {n: (xs[col[n]], y[n]) for n in names}

    # ---------- exec-driven layout
    def exec_layout(self, comp):
        names = {n.name for n in comp}
        enodes = [n for n in comp if _has_exec(n)]
        en = {n.name for n in enodes}
        exec_edges = [e for e in self.edges if e.src_pin.category == "exec" and e.src_node.name in en
                      and e.dst_node.name in en and e.src_node.name in names]
        fwd = self.break_cycles(list(en), exec_edges)
        col = self.longest_path(list(en), fwd)
        children = {n: [] for n in en}
        has_parent = set()
        for e in fwd:
            children[e.src_node.name].append(e)
            has_parent.add(e.dst_node.name)
        for lst in children.values():
            lst.sort(key=lambda e: e.src_node.pins.index(e.src_pin))

        # pure ownership: each pure node belongs to its leftmost exec consumer
        data_edges = [e for e in self.edges if e.src_pin.category != "exec" and e.src_node.name in names
                      and e.dst_node.name in names]
        cons = {}
        for e in data_edges:
            cons.setdefault(e.src_node.name, []).append(e)
        memo, visiting = {}, set()

        def root_key(n):
            if n in en:
                return (col[n], n)
            if n in memo:
                return memo[n]
            if n in visiting:
                return None
            visiting.add(n)
            keys = [k for k in (root_key(e.dst_node.name) for e in cons.get(n, ())) if k]
            visiting.discard(n)
            memo[n] = min(keys) if keys else None
            return memo[n]
        owned = {}
        for p in comp:
            if p.name in en or root_key(p.name) is None:
                continue
            best = min((e for e in cons.get(p.name, ()) if root_key(e.dst_node.name)),
                       key=lambda e: (root_key(e.dst_node.name), e.dst_node.pins.index(e.dst_pin)))
            owned.setdefault(best.dst_node.name, []).append(best)
        for lst in owned.values():
            lst.sort(key=lambda e: e.dst_node.pins.index(e.dst_pin))

        extra_memo = {}

        def extra(n):
            if n not in extra_memo:
                extra_memo[n] = 0.0
                extra_memo[n] = max((COL_GAP + self.size(e.src_node)[0] + extra(e.src_node.name)
                                     for e in owned.get(n, ())), default=0.0)
            return extra_memo[n]
        ncols = max(col.values(), default=-1) + 1
        colw, colx = [0.0] * ncols, [0.0] * ncols
        colextra = [0.0] * ncols
        for n in enodes:
            colw[col[n.name]] = max(colw[col[n.name]], self.size(n)[0])
            colextra[col[n.name]] = max(colextra[col[n.name]], extra(n.name))
        for c in range(ncols):
            colx[c] = colextra[c] if c == 0 else colx[c - 1] + colw[c - 1] + COL_GAP + colextra[c]

        pos, placed = {}, set()
        state = {"bottom": 0.0}

        def place_pure(n, nx, ny, floor=None):
            if floor is None:  # keep pure nodes below the exec lane so its wire stays visible
                ex = next((p for p in _vis(n) if p.category == "exec"), None)
                floor = ny + self.pin_y(n, ex) + 16 if ex else ny
            cursor = floor
            for e in owned.get(n.name, ()):
                p = e.src_node
                if p.name in placed:
                    continue
                placed.add(p.name)
                want = ny + self.pin_y(n, e.dst_pin) - self.pin_y(p, e.src_pin)
                py = max(want, cursor)
                w, h = self.size(p)
                pos[p.name] = (nx - COL_GAP - w, py)
                cursor = py + h + PURE_GAP
                state["bottom"] = max(state["bottom"], py + h)
                place_pure(p, nx - COL_GAP - w, py, floor)

        def place(n, y):
            placed.add(n.name)
            x = colx[col[n.name]]
            pos[n.name] = (x, y)
            state["bottom"] = max(state["bottom"], y + self.size(n)[1])
            place_pure(n, x, y)
            first = True
            for e in children[n.name]:
                c = e.dst_node
                if c.name in placed:
                    continue
                if first:
                    first = False
                    place(c, y + self.pin_y(n, e.src_pin) - self.pin_y(c, e.dst_pin))
                else:
                    place(c, state["bottom"] + ROW_GAP)

        old = sys.getrecursionlimit()
        sys.setrecursionlimit(max(old, 20000))
        try:
            sources = sorted((n for n in enodes if n.name not in has_parent), key=lambda n: (n.y, n.x, n.name))
            for n in sources + sorted(enodes, key=lambda n: (n.y, n.x, n.name)):
                if n.name not in placed:
                    place(n, 0.0 if not pos else state["bottom"] + ROW_GAP)
        finally:
            sys.setrecursionlimit(old)
        left = [n for n in comp if n.name not in placed]
        if left:  # pure nodes with no exec consumer: data layout below
            sub = self.data_layout(left)
            dy = state["bottom"] + ROW_GAP
            miny = min(v[1] for v in sub.values())
            for k, (x, y) in sub.items():
                pos[k] = (x, y - miny + dy)
        return pos

    # ---------- driver
    def anchor_off(self, n):
        vis = _vis(n)
        pin = next((p for p in vis if p.category == "exec"), None) or \
            next((p for p in vis if p.direction == "EGPD_Output"), None) or (vis[0] if vis else None)
        return self.pin_y(n, pin) if pin else 0.0

    def run(self):
        out, cursor = {}, 0.0
        for comp in self.components():
            local = self.exec_layout(comp) if any(_has_exec(n) for n in comp) else self.data_layout(comp)
            minx = min(x for x, _ in local.values())
            miny = min(y for _, y in local.values())
            maxb = 0.0
            for name, (x, y) in local.items():
                nx, ny = x - minx, y - miny + cursor
                out[name] = (nx, ny)
                maxb = max(maxb, ny + self.size(self.by[name])[1])
            cursor = maxb + COMP_GAP
        if not out:
            return out
        # Anchor on the snapped pin line of the topmost node and the snapped left edge, so that the
        # output (whose pin lines are all on the grid) maps to the same anchor on the next pass.
        offs = {n.name: self.anchor_off(n) for n in self.nodes}
        ax = _snap(min(n.x for n in self.nodes))
        ay = _snap(min(n.y + offs[n.name] for n in self.nodes))
        base = min(y + offs[name] for name, (_, y) in out.items())
        res = {name: (_snap(x + ax), _snap(y + offs[name] - base + ay) - offs[name]) for name, (x, y) in out.items()}
        return res


def layout_graph(graph, sizes=None, pin_y=None, only=None) -> LayoutResult:
    only = set(only) if only is not None else None
    lay = _Layout(graph, sizes, pin_y, only)
    positions = lay.run()
    result = LayoutResult(positions=positions)
    if not positions:
        return result
    # comment boxes: wrap the nodes they used to contain
    all_nodes = [n for n in graph.nodes if n.class_name != "Comment"]
    for c in (n for n in graph.nodes if n.class_name == "Comment"):
        inside = []
        for n in all_nodes:
            w, h = lay.size(n)
            cx, cy = n.x + w / 2, n.y + h / 2
            if c.x <= cx <= c.x + c.width and c.y <= cy <= c.y + c.height:
                inside.append(n)
        if not inside or any(n.name not in positions for n in inside):
            continue
        rects = [(positions[n.name][0], positions[n.name][1], *lay.size(n)) for n in inside]
        x0 = min(r[0] for r in rects) - COMMENT_PAD
        y0 = min(r[1] for r in rects) - COMMENT_PAD - COMMENT_TITLE
        x1 = max(r[0] + r[2] for r in rects) + COMMENT_PAD
        y1 = max(r[1] + r[3] for r in rects) + COMMENT_PAD
        result.comments[c.name] = (x0, y0, x1 - x0, y1 - y0)
    return result
