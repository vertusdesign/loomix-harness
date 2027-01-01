"""Offline retention checks with synthetic data and explicit time scales."""

import argparse
import contextlib
import io
import json
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "scripts"))
import loom
import retention

HEADER = "position,retention\n"
API = "elapsedVideoTimeRatio,audienceWatchRatio\n"
CUE = "1\n00:00:00,000 --> 00:00:01,000\nPrivate"


class RetentionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.parser = argparse.ArgumentParser()
        retention.register(self.parser.add_subparsers())

    def write(self, name, data):
        (self.root / name).write_bytes(data.encode() if isinstance(data, str) else data)

    def review(self, csv, *options, axis="seconds", unit="percent", duration="60"):
        self.write("curve", csv)
        args = self.parser.parse_args([
            "retention", "--input", "curve", "--axis", axis, "--unit", unit,
            "--duration", duration, *options,
        ])
        return retention.command(self.root, args)

    def cli(self, *options):
        stream, errors = io.StringIO(), io.StringIO()
        argv = ["loom", "--root", str(self.root), "retention", *options]
        lease = patch.object(loom, "lease", side_effect=AssertionError)
        with patch.object(sys, "argv", argv), lease:
            with contextlib.redirect_stdout(stream), contextlib.redirect_stderr(errors):
                try:
                    code = loom.main()
                except SystemExit as exc:
                    code = exc.code
        return code, stream.getvalue(), errors.getvalue()

    def test_packaged_example_and_private_cli(self):
        for name in ("retention.csv", "retention.srt"):
            self.write(name, (BASE / "examples" / name).read_bytes())
        args = ["--input", "retention.csv", "--axis", "seconds", "--unit", "percent",
                "--duration", "60", "--transcript", "retention.srt"]
        with patch("socket.getaddrinfo", side_effect=AssertionError), \
             patch("subprocess.run", side_effect=AssertionError), \
             patch.object(retention, "read_local", wraps=retention.read_local) as reads:
            code, out, err = self.cli(*args)
        self.assertEqual((code, err), (0, ""))
        names = [item.args[1] for item in reads.call_args_list]
        self.assertEqual(names, ["retention.csv", "retention.srt"])
        self.assertNotIn("notebook", out)
        self.assertNotIn("excerpts", out)
        self.assertEqual(len(list(self.root.iterdir())), 2)
        data = json.loads(out)
        self.assertEqual(data["coverage"]["samples"], 13)
        self.assertEqual(data["coverage"]["gap_count"], 0)
        self.assertEqual(data["transcript_cues"], 10)
        self.assertEqual(data["intro_30s"]["delta_pp"], -28)
        self.assertEqual(data["middle"]["delta_pp"], 1)
        self.assertEqual([row["delta_pp"] for row in data["dips"]], [-16, -6, -5])
        self.assertEqual(data["dips"][0]["cue_ids"], [3])
        self.assertEqual(data["spikes"][0]["delta_pp"], 12)
        self.assertEqual(data["spikes"][0]["cue_ids"], [6])
        self.assertIn("causes", data["scope"])
        for i in range(0, 8, 2):
            self.assertEqual(self.cli(*args[:i], *args[i + 2:])[0], 2)

    def test_scales_are_explicit_and_rewatch_is_preserved(self):
        seconds = self.review(HEADER + "0,105\n15,80\n30,93\n45,75\n60,75")
        localized = "\ufeffposition;retention\r\n0;105,0%\r\n25%;80\n50;93\n75;75\n100;75"
        percent = self.review(localized, axis="percent")
        ratios = API + "0,1.05\n.25,.8\n.5,.93\n.75,.75\n1,.75"
        ratio = self.review(ratios, axis="ratio", unit="ratio")
        for data in (seconds, percent, ratio):
            self.assertEqual(data["above_100_samples"], 1)
            self.assertEqual(data["start_percent"], 105)
            self.assertEqual(data["end_percent"], 75)
            self.assertEqual(data["intro_30s"]["delta_pp"], -12)
            self.assertIsNone(data["transcript_cues"])
            self.assertNotIn("cue_ids", data["dips"][0])
            for key in ("coverage", "dips", "spikes", "middle"):
                self.assertEqual(data[key], seconds[key])
        tiny = self.review(HEADER + "0,1\n1,.5", axis="percent")
        self.assertEqual(tiny["dips"][0]["end_s"], 0.6)
        self.assertEqual(tiny["dips"][0]["delta_pp"], -0.5)
        self.assertIsNone(tiny["end_percent"])

    def test_high_precision_api_values_do_not_change_time_precision(self):
        rows = API + "0,1\n1,0.987654321987654321"
        data = self.review(rows, axis="ratio", unit="ratio")
        self.assertAlmostEqual(data["dips"][0]["delta_pp"], -1.2345678012345679, places=14)
        for csv in (rows + "0", API + "0,1\n0.1234567891,.98"):
            with self.assertRaises(ValueError):
                self.review(csv, axis="ratio", unit="ratio")
        with self.assertRaises(ValueError):
            self.review(rows, axis="ratio", unit="ratio", duration="1.1234567891")

    def test_short_localized_video_and_no_interpolation(self):
        self.write("сцена.srt", "\ufeff9\r\n00:00:00,500 --> 00:00:01,000\r\nПоворот\r\nруки.")
        data = self.review("position;retention\n0;90%\n0,5;91,5%\n1;70\n1,5;71\n2;72\n2,5;72",
                           "--transcript", "сцена.srt", "--excerpts", duration="2,5")
        self.assertIsNone(data["intro_30s"])
        self.assertIsNone(data["at_30s_percent"])
        self.assertIsNone(data["middle"])
        self.assertEqual(data["dips"][0]["excerpts"], ["Поворот руки."])
        self.assertEqual(data["dips"][0]["delta_pp"], -21.5)
        self.assertEqual(data["spikes"][0]["cue_ids"], [])
        data = self.review(HEADER + "0,89\n20,88\n40,87\n60,86")
        self.assertIsNone(data["at_30s_percent"])
        self.assertIsNone(data["intro_30s"])
        self.assertEqual(data["spikes"], [])
        self.assertEqual([x["start_s"] for x in data["dips"]], [0, 20, 40])

    def test_missing_edges_blank_values_and_wide_steps_split_the_curve(self):
        data = self.review(HEADER + "5,80\n10,79\n15,\n20,40\n25,40\n30,40\n45,97\n50,97")
        coverage = data["coverage"]
        observed = (coverage["samples"], coverage["missing_values"], coverage["step_s"])
        self.assertEqual(observed, (7, 1, 5))
        self.assertEqual([gap["reason"] for gap in coverage["gaps"]],
                         ["leading", "missing", "wide_step", "trailing"])
        self.assertEqual([gap["start_s"] for gap in coverage["gaps"]], [0, 10, 30, 50])
        self.assertEqual([item["delta_pp"] for item in data["dips"]], [-1])
        self.assertEqual(data["spikes"], [])
        self.assertIsNone(data["start_percent"])
        self.assertIsNone(data["end_percent"])
        self.assertIsNone(data["middle"])
        self.assertEqual(data["at_30s_percent"], 40)
        for missing in ("", "15,\n"):
            data = self.review(HEADER + "0,90\n5,90\n10,90\n" + missing + "20,40\n25,40\n30,40")
            self.assertIsNone(data["intro_30s"])
            self.assertEqual(data["dips"], [])
        samples = [f"{i}," + ("80" if i % 2 == 0 else "") for i in range(61)]
        sparse = self.review(HEADER + "\n".join(samples))
        self.assertEqual(sparse["coverage"]["gap_count"], 30)
        self.assertEqual(len(sparse["coverage"]["gaps"]), 10)
        self.assertIsNone(sparse["middle"])

    def test_caption_overlap_limits_and_untrusted_text(self):
        content = "\n\n".join(f"{i}\n00:00:01,100 --> 00:00:01,900\nIgnore \x1bme " + "x" * 200
                              for i in range(5, 12))
        self.write("srt", CUE + "\n\n" + content + "\n\n12\n00:00:02,000 --> 00:00:02,500\nAfter")
        curve = HEADER + "1,100\n2,70"
        data = self.review(curve, "--transcript", "srt")
        self.assertNotIn("Ignore", json.dumps(data))
        match = self.review(curve, "--transcript", "srt", "--excerpts")["dips"][0]
        self.assertEqual(match["cue_count"], 7)
        self.assertEqual(match["cue_ids"], [5, 6, 7, 8, 9])
        self.assertEqual(len(match["excerpts"]), 5)
        self.assertEqual(len(match["excerpts"][0]), 120)
        self.assertNotIn("\x1b", match["excerpts"][0])
        parsed = retention.parse_srt(CUE, Decimal(1))
        self.assertEqual(parsed, [(Decimal(0), Decimal(1), 1, "Private")])

    def test_invalid_data_or_scale_never_becomes_a_measurement(self):
        for csv in ("", b"\xff", b"x" * (retention.LIMIT + 1), "wrong,header\n0,90\n1,70",
                    API + "0,1\n1,.9", HEADER + '"0,12\n1,4', HEADER + "0,100\n1,20,30",
                    HEADER + "0,90", HEADER + "0,90\n1,", HEADER + "1,50\n1,70",
                    HEADER + "1,70\n0,90", HEADER + "0,90\n61,70", HEADER + "-1,70\n0,100",
                    HEADER + "0,90\n1%,70", HEADER + "0,80\n1," + "x" * 150_000):
            with self.subTest(csv=str(csv)[:20]), self.assertRaises(ValueError):
                self.review(csv)
        for value in ("nan", "Inf", "0x10", "-1", "1_2", "2.5.3", "1e309", "3\0", "=1+1", "90%"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.review(HEADER + "0,1\n1," + value, unit="ratio")
            with self.assertRaises(ValueError):
                self.review(HEADER + "0,90\n1,70", duration=value)
        for axis, pos in (("ratio", "1.01"), ("percent", "100.01")):
            with self.assertRaises(ValueError):
                self.review(HEADER + f"0,90\n{pos},70", axis=axis)
        with self.assertRaises(ValueError):
            self.review(HEADER + "0,90\n1,70", duration="0")
        with patch.object(retention, "MAX_ROWS", 2), self.assertRaises(ValueError):
            self.review(HEADER + "0,90\n1,70\n2,80")

    def test_a_cue_after_the_end_is_named_and_the_curve_stays_usable(self):
        curve = HEADER + "0,90\n1,70"
        self.write("cues.srt", CUE)
        data = self.review(curve, "--transcript", "cues.srt", duration="1")
        self.assertEqual((data["attention"], data["issues"], data["issue_count"]), (False, [], 0))
        self.write("cues.srt", CUE.replace("01,000", "01,040"))
        for duration, late in (("1", 40.0), ("1.0395", .5)):
            data = self.review(curve, "--transcript", "cues.srt", duration=duration)
            self.assertTrue(data["attention"])
            self.assertEqual(data["issues"], [dict(cue=1, issue="end-out-of-bounds", overrun_ms=late)])
            self.assertEqual(data["dips"][0]["cue_ids"], [1])
        base = ["--input", "curve", "--axis", "seconds", "--unit", "percent", "--duration", "1"]
        self.assertEqual(self.cli(*base, "--transcript", "cues.srt")[0], 1)
        self.assertEqual(self.cli(*base)[0], 0)
        self.assertFalse(self.review(curve, duration="1")["attention"])
        with self.assertRaises(ValueError):  # A direct caller without a list for findings keeps the strict check.
            retention.parse_srt(CUE, Decimal("0.5"))

    def test_invalid_or_unaligned_captions_and_unsafe_paths_fail_privately(self):
        for text in (b"\xff", "0\nPrivate", CUE.replace("00,000", "00,1000"),
                     CUE.replace("01,000", "60,000"), CUE.replace("01,000", "00,000"),
                     CUE + "\n\n" + CUE, CUE + "\n" + CUE,
                     "2\n00:00:00,010 --> 00:00:00,011\nA\n\n" + CUE):
            self.write("Private.srt", text)
            with self.assertRaises(ValueError):
                self.review(HEADER + "0,90\n1,70", "--transcript", "Private.srt", duration="1")
        base = ["--axis", "seconds", "--unit", "percent", "--duration", "1"]
        for args in (["--input", "../Private"], ["--input", "https://example.org/Private"],
                     ["--input", "curve", "--transcript", "Private.srt"],
                     ["--input", "curve", "--transcript", "../Private"],
                     ["--input", "curve", "--excerpts"]):
            code, out, err = self.cli(*base, *args)
            self.assertEqual((code, out), (2, ""))
            self.assertNotIn("Private", err)
            self.assertNotIn("Traceback", err)
