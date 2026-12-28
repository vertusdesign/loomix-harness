"""Offline Figma manual track transfer with synthetic Design frame snapshots."""

from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import motion_figma as figma


def track(layer="dial", prop="rotation", start=0, end=90):
    return dict(layer=layer, property=prop, keys=[
        dict(ms=0, value=start, ease="linear"), dict(ms=2000, value=end, ease="smooth"),
    ])


def project(*tracks):
    return dict(schema=1, title="Example", width=960, height=540, fps=30, duration_ms=2000,
                scenes=[dict(id=name, start_ms=ms, title="Private copy", body="Example", visual="watch")
                        for name, ms in (("one", 0), ("two", 1250))], tracks=list(tracks) or [track()])


def plan(data=None):
    return figma.plan(project() if data is None else data, "DemoFile1", "1-2")


def snapshot():
    # Independent fixture in Plugin API units. The layer already rests at 30 degrees.
    rotation = dict(id="tr", baseValue=dict(type="FLOAT", value=30), keyframes=[
        dict(id="a", timelinePosition=0, value=dict(type="FLOAT", value=0), easing=dict(type="LINEAR")),
        dict(id="b", timelinePosition=2, value=dict(type="FLOAT", value=-90), easing=dict(type="LINEAR")),
    ])
    return dict(fileKey="DemoFile1", nodeId="1:2", type="FRAME", parentType="PAGE", width=960, height=540,
                layers=[dict(id="1:3", name="dial", rootNodeId="1:2", timelines=[dict(id="tl", duration=2)],
                             animationStyles=[], manualKeyframeTracks=dict(ROTATION=rotation))])


class FigmaMotion(unittest.TestCase):
    def test_plan_and_supplied_readback_stay_offline(self):
        data, observed = project(), snapshot()
        data["code"] = "untrusted"
        original = deepcopy(data)
        with patch("socket.getaddrinfo", side_effect=AssertionError), \
             patch("subprocess.run", side_effect=AssertionError):
            expected = plan(data)
            self.assertEqual(expected, figma.plan(data, "DemoFile1", "1:2"))
            result = figma.compare(expected, observed)
        self.assertEqual((data, observed), (original, snapshot()))
        self.assertEqual(expected["export"], dict(tool="export_video", format="MP4",
                                                 args=dict(fileKey="DemoFile1", nodeId="1:2", fps=30)))
        self.assertEqual(expected["scenes"], [dict(id="one", start=0, end=1.25), dict(id="two", start=1.25, end=2)])
        self.assertFalse(expected["attention"] or expected["live_verified"] or result["live_verified"])
        self.assertEqual((result["matched"], result["layers"], result["tracks"]), (True, 1, 1))
        self.assertNotIn("Private copy", json.dumps(expected))
        self.assertNotIn("untrusted", json.dumps(expected))
        self.assertNotIn("DemoFile1", json.dumps(result))
        with self.assertRaises(ValueError):
            figma.compare(expected, expected)

    def test_outgoing_curve_moves_to_destination_in_seconds(self):
        move = track("art", "x", -32, 24)
        move["keys"] = [dict(ms=250, value=-32, ease="out"), dict(ms=1200, value=40, ease="smooth"),
                        dict(ms=1800, value=24, ease="linear")]
        edits = plan(project(move, track("art", "y", 20, -5), track("marker", "scale", 0.5, 1.2),
                             track("marker", "opacity", 0, 1)))["tracks"]
        fields = {item["field"]["name"]: item["track"]["keyframes"] for item in edits}
        self.assertTrue(all(item["field"]["type"] == "PROPERTY" for item in edits))
        self.assertEqual(set(fields), {"TRANSLATION_X", "TRANSLATION_Y", "SCALE_X", "SCALE_Y", "OPACITY"})
        keys = fields["TRANSLATION_X"]
        self.assertEqual([key["timelinePosition"] for key in keys], [0.25, 1.2, 1.8])
        self.assertEqual(keys[0]["easing"], dict(type="LINEAR"))
        for key, x1 in zip(keys[1:], (0, 0.42)):
            self.assertEqual(key["easing"], dict(type="CUSTOM_CUBIC_BEZIER",
                                                easingFunctionCubicBezier=dict(x1=x1, y1=0, x2=0.58, y2=1)))
        self.assertEqual(fields["SCALE_X"], fields["SCALE_Y"])
        self.assertIsNot(fields["SCALE_X"][1], fields["SCALE_Y"][1])
        self.assertEqual([fields[prop][-1]["value"]["value"] for prop in fields], [24, -5, 1.2, 1.2, 1])

    def test_unsupported_track_blocks_export_and_partial_match(self):
        tilt = track("dial", "rotateY", -15, 15)
        expected = plan(project(track(), tilt))
        self.assertTrue(expected["attention"])
        self.assertEqual(expected["unsupported"][0]["property"], "rotateY")
        self.assertIsNone(expected["export"])
        for missing in (expected, plan(project(tilt))):
            with self.assertRaises(ValueError):
                figma.compare(missing, snapshot())

    def test_bad_targets_and_timing(self):
        for file_key, node in [("", "1:2"), ("https://example.com", "1:2"), ("Key", "0:0"),
                               ("Key", "1:2:3"), ("Key", "1:2\n"), ("Key", None), ("Key", "01:02")]:
            with self.subTest(file_key=file_key, node=node), self.assertRaises(ValueError):
                figma.plan(project(), file_key, node)
        for change in (dict(schema=True), dict(duration_ms=1010), dict(fps=61), dict(height=321),
                       dict(scenes=[]), dict(tracks=[]), dict(tracks=[track(), track()])):
            with self.subTest(change=change), self.assertRaises(ValueError):
                plan(dict(project(), **change))
        for index, change in [(0, dict(start_ms=1)), (1, dict(start_ms=0)), (1, dict(start_ms=2000)),
                              (1, dict(start_ms=1)), (1, dict(start_ms=1999)),
                              (1, dict(start_ms=True)), (1, dict(id="one"))]:
            data = project()
            data["scenes"][index].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                plan(data)

    def test_invalid_transforms_keys_and_effects(self):
        for bad in [track("../file"), track(prop="unknown"), track(prop="scale", start=0),
                    track(prop="opacity", end=1.01), track(prop="rotateY", end=86),
                    track(prop="x", start=float("inf")), track(start=float("nan")), track(start=True),
                    dict(track(), keys=[]), dict(track(), keys=[None, {}])]:
            with self.subTest(track=bad), self.assertRaises(ValueError):
                plan(project(bad))
        for change in [dict(ms=0), dict(ms=0.1), dict(ms=2001), dict(ease="spring"), dict(ease=None)]:
            bad = track()
            bad["keys"][1].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                plan(project(bad))

    def test_wrong_frame_descendant_styles_and_timeline_fail_closed(self):
        for change in (dict(fileKey="Other"), dict(nodeId="1:3"), dict(parentType="FRAME"),
                       dict(type="SECTION"), dict(width=962), dict(layers=[])):
            with self.subTest(change=change), self.assertRaises(ValueError):
                figma.compare(plan(), dict(snapshot(), **change))
        for change in (dict(id="1:2"), dict(id=None), dict(rootNodeId="2:1"), dict(name="marker"),
                       dict(timelines=[]), dict(timelines=[dict(id="tl", duration=2.001)]),
                       dict(animationStyles=[dict(id="extra")]), dict(manualKeyframeTracks={})):
            actual = snapshot()
            actual["layers"][0].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                figma.compare(plan(), actual)

    def test_unique_named_descendants_share_one_timeline(self):
        expected = plan(project(track(), track("marker")))
        actual = snapshot()
        actual["parentType"] = "SECTION"
        second = snapshot()["layers"][0]
        second.update(name="marker", id="1:4")
        actual["layers"].insert(0, second)
        self.assertEqual(figma.compare(expected, actual)["layers"], 2)
        for change in (dict(name="dial"), dict(id="1:3"), dict(timelines=[dict(id="other", duration=2)])):
            wrong = deepcopy(actual)
            wrong["layers"][0].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                figma.compare(expected, wrong)

    def test_readback_checks_native_values_ids_types_and_curve(self):
        for change in (dict(id="a"), dict(timelinePosition=1.999), dict(value=dict(type="FLOAT", value=90)),
                       dict(value=dict(type="VECTOR", value=-90)), dict(easing=dict(type="EASE_OUT"))):
            actual = snapshot()
            actual["layers"][0]["manualKeyframeTracks"]["ROTATION"]["keyframes"][1].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                figma.compare(plan(), actual)
        actual = snapshot()
        tracks = actual["layers"][0]["manualKeyframeTracks"]
        keys = tracks["ROTATION"]["keyframes"]
        keys[0]["value"]["value"] = False
        with self.assertRaises(ValueError):
            figma.compare(plan(), actual)
        keys[0]["value"]["value"] = 0
        tracks["TRANSLATION_XY"] = {}
        with self.assertRaises(ValueError):
            figma.compare(plan(), actual)
        del tracks["TRANSLATION_XY"]
        keys.pop()
        with self.assertRaises(ValueError):
            figma.compare(plan(), actual)

    def test_bezier_rounding_and_destination_easing_mismatch(self):
        rotation = track()
        rotation["keys"][0]["ease"] = "smooth"
        expected = plan(project(rotation))
        actual = snapshot()
        keys = actual["layers"][0]["manualKeyframeTracks"]["ROTATION"]["keyframes"]
        curve = dict(x1=0.419999987, y1=0, x2=0.579999983, y2=1)
        keys[1]["easing"] = dict(type="CUSTOM_CUBIC_BEZIER", easingFunctionCubicBezier=curve)
        self.assertTrue(figma.compare(expected, actual)["matched"])
        curve["x1"] = 0
        with self.assertRaises(ValueError):
            figma.compare(expected, actual)
