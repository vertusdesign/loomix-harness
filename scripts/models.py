"""Validate a finite workflow and derive replayable, bounded test cases."""

from collections import deque


_MAX_STATES = 64
_MAX_EDGES = 128
_MAX_PAIRS = 1024
_MAX_EVENTS = 16384
_WALK_LIMIT = 192


def _label(value):
    if (not isinstance(value, str) or not 1 <= len(value) <= 96
            or not value.isprintable() or value != value.strip()):
        raise ValueError("Expected a printable label of 1 to 96 characters")
    return value


def _states(values):
    if not isinstance(values, list) or not 1 <= len(values) <= _MAX_STATES:
        raise ValueError("Expected 1 to 64 states")
    result = {_label(v) for v in values}
    if len(result) != len(values):
        raise ValueError("Repeated state")
    return result


def _graph(model):
    if not isinstance(model, dict) or model.keys() != {
        "name", "initial", "states", "terminal", "edges"
    }:
        raise ValueError("Invalid model fields")
    _label(model["name"])
    states = _states(model["states"])
    terminal = _states(model["terminal"])
    initial = _label(model["initial"])
    if initial not in states - terminal or not terminal <= states:
        raise ValueError("Invalid initial or terminal state")

    edges = model["edges"]
    if not isinstance(edges, list) or not 1 <= len(edges) <= _MAX_EDGES:
        raise ValueError("Expected 1 to 128 transitions")
    outgoing = {s: [] for s in model["states"]}
    incoming = {s: [] for s in model["states"]}
    used = set()
    for edge in edges:
        if not isinstance(edge, list) or len(edge) != 4 or type(edge[3]) is not bool:
            raise ValueError("Expected [source, event, target, external boolean]")
        source, event, target = map(_label, edge[:3])
        if source not in states or target not in states or source in terminal:
            raise ValueError("Unknown state or outgoing transition from terminal")
        if (source, event) in used:
            raise ValueError("Duplicate or ambiguous transition")
        used.add((source, event))
        outgoing[source].append(tuple(edge))
        incoming[target].append(tuple(edge))
    if any(not outgoing[s] for s in states - terminal):
        raise ValueError("Nonterminal state has no outgoing transition")
    return outgoing, incoming


def _check_automatic(outgoing):
    # An escape action does not make an automatic loop safe.
    active, done = set(), set()

    def visit(state):
        if state in active:
            raise ValueError("Cycle without an external event")
        if state not in done:
            active.add(state)
            for _, _, target, external in outgoing[state]:
                if not external:
                    visit(target)
            active.remove(state)
            done.add(state)

    for state in outgoing:
        visit(state)


def _paths(graph, starts, reverse=False):
    """Shortest prefix from the initial state or suffix to any terminal."""
    paths = {s: () for s in starts}
    queue = deque(starts)
    while queue:
        state = queue.popleft()
        for edge in graph[state]:
            other = edge[0] if reverse else edge[2]
            if other not in paths:
                paths[other] = ((edge,) + paths[state] if reverse
                                else paths[state] + (edge,))
                queue.append(other)
    if len(paths) != len(graph):
        raise ValueError("Cannot reach a terminal" if reverse else "Unreachable state")
    return paths


def _long_paths(outgoing, terminal):
    """Longest terminating suffix per state within a fixed event budget."""
    best = {s: () for s in terminal}
    for _ in range(_WALK_LIMIT):
        updated = best.copy()
        for state, edges in outgoing.items():
            for edge in edges:
                tail = best.get(edge[2])
                if tail is not None and len(tail) + 1 > len(updated.get(state, ())):
                    updated[state] = (edge,) + tail
        if best == updated:
            break
        best = updated
    return best


def generate(model) -> dict:
    """Return coverage counts, event routes and post-event state traces.

    Each route starts at initial and ends at a terminal. A pair is ordered
    and can contain the same transition twice. Ties follow input order.
    """
    outgoing, incoming = _graph(model)
    _check_automatic(outgoing)
    prefix = _paths(outgoing, [model["initial"]])
    suffix = _paths(incoming, model["terminal"], reverse=True)
    pairs = sum(len(incoming[s]) * len(outgoing[s]) for s in outgoing)
    if pairs > _MAX_PAIRS:
        raise ValueError("More than 1024 adjacent transition pairs")

    cases = {}
    total = 0

    def add(path):
        nonlocal total
        route = tuple(edge[1] for edge in path)
        if route not in cases:
            total += len(route)
            if total > _MAX_EVENTS:
                raise ValueError("More than 16384 events across routes")
            cases[route] = [edge[2] for edge in path]

    for source, edges in outgoing.items():
        for first in edges:
            path = prefix[source] + (first,)
            add(path + suffix[first[2]])
            for second in outgoing[first[2]]:
                add(path + (second,) + suffix[second[2]])
    for state, tail in _long_paths(outgoing, model["terminal"]).items():
        add(prefix[state] + tail)
    return {
        "states": len(outgoing),
        "edges": len(model["edges"]),
        "pairs": pairs,
        "routes": [list(route) for route in cases],
        "expected": list(cases.values()),
    }
