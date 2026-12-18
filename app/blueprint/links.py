"""Resolve raw LinkedTo strings into normalized Edge objects."""
from dataclasses import dataclass

from app.blueprint.graph import BlueprintGraph, Node, Pin


@dataclass(frozen=True)
class Edge:
    src_node: Node  # output side
    src_pin: Pin
    dst_node: Node  # input side
    dst_pin: Pin


def build_index(graph: BlueprintGraph) -> dict:
    """(node.name, pin_id) -> (Node, Pin)."""
    return {(n.name, p.pin_id): (n, p) for n in graph.nodes for p in n.pins}


def _lookup(graph, index, link):
    link = link.strip()
    if " " not in link:
        return None
    node_name, pin_id = link.rsplit(" ", 1)
    hit = index.get((node_name, pin_id))
    if hit:
        return hit
    # fallback: match by display_name, then bare pin_id
    for n in graph.nodes:
        if n.display_name == node_name:
            for p in n.pins:
                if p.pin_id == pin_id:
                    return n, p
    for n in graph.nodes:
        for p in n.pins:
            if p.pin_id == pin_id and node_name in (n.name, n.display_name):
                return n, p
    return None


def resolve_links(graph: BlueprintGraph) -> list[Edge]:
    """Each wire once, oriented output -> input; unresolved links skipped."""
    index = build_index(graph)
    edges, seen = [], set()
    for node in graph.nodes:
        for pin in node.pins:
            for link in pin.pending_links:
                hit = _lookup(graph, index, link)
                if hit is None:
                    continue
                other_node, other_pin = hit
                if pin.direction == "EGPD_Output" and other_pin.direction != "EGPD_Output":
                    s, d = (node, pin), (other_node, other_pin)
                elif pin.direction != "EGPD_Output" and other_pin.direction == "EGPD_Output":
                    s, d = (other_node, other_pin), (node, pin)
                else:
                    continue  # same direction: invalid
                key = (s[0].name, s[1].pin_id, d[0].name, d[1].pin_id)
                if key in seen:
                    continue
                seen.add(key)
                edges.append(Edge(s[0], s[1], d[0], d[1]))
    return edges


def incoming(graph: BlueprintGraph, node: Node, pin: Pin) -> Edge | None:
    for e in resolve_links(graph):
        if e.dst_node is node and e.dst_pin is pin:
            return e
    return None


def outgoing(graph: BlueprintGraph, node: Node, pin: Pin) -> list[Edge]:
    return [e for e in resolve_links(graph) if e.src_node is node and e.src_pin is pin]


def unresolved(graph: BlueprintGraph) -> list:
    """[(node, pin, link_string)] for links that point at nothing."""
    index = build_index(graph)
    return [(n, p, link) for n in graph.nodes for p in n.pins for link in p.pending_links
            if _lookup(graph, index, link) is None]
