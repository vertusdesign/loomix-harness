"""Independent checks of route coverage and graph rejection for Loom Lite."""

import importlib.util
import unittest
from pathlib import Path


SPEC = importlib.util.spec_from_file_location(
    "loom_models", Path(__file__).resolve().parents[1] / "scripts" / "models.py"
)
models = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(models)


def workflow():
    return {
        "name": "queue",
        "initial": "ready",
        "states": ["ready", "busy", "done", "cancelled"],
        "terminal": ["done", "cancelled"],
        "edges": [
            ["ready", "start", "busy", False],
            ["ready", "stop", "cancelled", True],
            ["busy", "retry", "ready", True],
            ["busy", "tick", "busy", True],
            ["busy", "finish", "done", False],
            ["busy", "stop", "cancelled", True],
        ],
    }


def chain(size):
    states = [str(i) for i in range(size)]
    return dict(name="chain", initial="0", states=states, terminal=states[-1:],
                edges=[[a, "next", b, False] for a, b in zip(states, states[1:])])


class ModelTests(unittest.TestCase):
    def check_coverage(self, model):
        result = models.generate(model)
        self.assertEqual(set(result), {"states", "edges", "pairs", "routes", "expected"})
        # Identify edges by input position, including edges sharing an event name.
        edges = model["edges"]
        pairs = {(i, j) for i, e in enumerate(edges)
                 for j, f in enumerate(edges) if e[2] == f[0]}
        for key, count in (("edges", len(edges)), ("pairs", len(pairs)),
                           ("states", len(model["states"]))):
            self.assertIs(type(result[key]), int)
            self.assertEqual(result[key], count)
        routes = result["routes"]
        self.assertIsInstance(routes, list)
        self.assertIsInstance(result["expected"], list)
        self.assertEqual(len(routes), len(result["expected"]))
        seen, adjacent = set(), set()
        for events, expected in zip(routes, result["expected"]):
            self.assertIsInstance(events, list)
            self.assertTrue(events)
            state = model["initial"]
            trace, observed = [], []
            for event in events:
                (index,) = [i for i, e in enumerate(edges) if e[:2] == [state, event]]
                trace.append(index)
                state = edges[index][2]
                observed.append(state)
            self.assertIn(state, model["terminal"])
            self.assertEqual(expected, observed)
            seen.update(trace)
            adjacent.update(zip(trace, trace[1:]))
        self.assertEqual(seen, set(range(len(edges))))
        self.assertEqual(adjacent, pairs)
        return routes

    def test_coverage_repeat_and_stability(self):
        model = workflow()
        routes = self.check_coverage(model)
        self.assertTrue(any(len(route) >= 128 for route in routes))
        self.assertEqual(model, workflow())
        self.assertEqual(routes, models.generate(workflow())["routes"])

    def test_single_step_and_longest_acyclic_route(self):
        self.assertEqual(self.check_coverage(chain(2)), [["next"]])
        model = chain(64)
        model["edges"] += [["0", "jump" + str(i), str(i), True] for i in range(1, 64)]
        self.assertIn(["next"] * 63, self.check_coverage(model))

    def test_invalid_schema(self):
        valid = workflow()
        invalid = [None, [], {}, dict(valid, extra=1)]
        invalid += [{k: v for k, v in valid.items() if k != key} for key in valid]
        for key in ("name", "initial", "states", "terminal", "edges"):
            invalid.extend(dict(valid, **{key: value}) for value in (None, 0, {}, []))
        for label in ("", "  ", "a\nb", "x" * 97):
            invalid.append(dict(valid, name=label))
            invalid.append(dict(valid, edges=[[label, "start", "busy", True]] + valid["edges"][1:]))
        for edge in ([0], {}, ["ready", [], "busy", True], ["ready", "go", "busy", 1],
                     ["ready", "go", "busy", "false"], ["ready", "go", "missing", False],
                     ["missing", "go", "done", True]):
            invalid.append(dict(valid, edges=valid["edges"] + [edge]))
        for bad in invalid:
            with self.subTest(model=bad), self.assertRaises(ValueError):
                models.generate(bad)

    def test_ambiguity_and_terminal_contract(self):
        valid = workflow()
        for change in (dict(initial="other"), dict(initial="done"),
                       dict(states=valid["states"] + ["busy"]),
                       dict(terminal=["done", "done", "cancelled"]),
                       dict(terminal=["done", "cancelled", "other"]),
                       dict(terminal=["done"]), dict(terminal=["done", "cancelled", "busy"]),
                       dict(edges=valid["edges"] + [valid["edges"][0]]),
                       dict(edges=valid["edges"] + [["ready", "start", "done", True]])):
            with self.subTest(change=change), self.assertRaises(ValueError):
                models.generate(dict(valid, **change))
        with self.assertRaises(ValueError):
            models.generate(chain(1))

    def test_reachability_and_liveness(self):
        for edge in (["lost", "exit", "done", True], ["busy", "enter", "lost", True]):
            model = workflow()
            model["states"].append("lost")
            model["edges"].append(edge)
            if edge[2] == "lost":
                model["edges"].append(["lost", "again", "lost", True])
            with self.subTest(edge=edge), self.assertRaises(ValueError):
                models.generate(model)

    def test_internal_cycle_even_when_escape_exists(self):
        for index in (2, 3):
            model = workflow()
            model["edges"][index][3] = False
            with self.subTest(index=index), self.assertRaises(ValueError):
                models.generate(model)

    def test_size_limits(self):
        too_many_edges = chain(2)
        too_many_edges["edges"] += [["0", str(i), "1", True] for i in range(128)]
        too_many_pairs = chain(2)
        too_many_pairs["edges"] += [["0", str(i), "0", True] for i in range(32)]
        too_many_events = chain(64)
        for i in range(20):
            too_many_events["edges"] += [["30", str(i), "31", True],
                                         ["31", str(i), "32", True]]
        for model in (chain(65), too_many_edges, too_many_pairs, too_many_events):
            with self.subTest(name=model["name"]), self.assertRaises(ValueError):
                models.generate(model)
