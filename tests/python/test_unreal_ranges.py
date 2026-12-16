from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch
import argparse

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import unreal_controller as controller
from stage import clip_ticks, dialogue_window, plan_ranges


class Ranges(unittest.TestCase):
    def test_fit_dialogue_window(self):
        for first, stop, expected in [
            (0, 150, (0, (0, 150))),
            (3, 21, (0, (3, 21))),
            (512, 650, (506, (6, 144))),
            (512, 661, (511, (1, 150))),
            (2746, 2880, (2730, (16, 150))),
            (2879, 2880, (2730, (149, 150))),
        ]:
            with self.subTest(first=first, stop=stop):
                actual = dialogue_window(first, stop, 2880, lead=6)
                self.assertEqual(actual, expected)
                offset, (a, b) = actual
                self.assertEqual((offset + a, offset + b), (first, stop))
                self.assertEqual(clip_ticks(offset, 96, 24000, 1), 800 * offset)

    def test_reject_incomplete_window(self):
        for args in [
            (0, 1, 149), (0, 151, 500), (10, 10, 300), (20, 19, 300),
            (-1, 2, 300), (1, 151, 150), (False, 1, 150),
            (0, 1, 150.0), (0, 1, 150, -1), (0, 1, 150, True),
        ]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                dialogue_window(*args)

    def test_returning_setup_and_handles(self):
        cuts = [(0, "wide"), (92, "detail"), (100, "wide"), (150, "next")]
        offsets = {"wide": 0, "detail": 0, "next": 150}
        self.assertEqual(
            plan_ranges(cuts, offsets, 300, before=6, after=2),
            {"wide": (0, 150), "detail": (86, 102), "next": (0, 150)},
        )

    def test_bad_edit_ranges(self):
        for cuts in (
            [],
            [(1, "a")],
            [(False, "a")],
            [(0, "missing")],
            [(0, "a"), (0, "b")],
            [(0, "b")],
            [(0, "a"), (150, "b")],
        ):
            with self.assertRaises(ValueError):
                plan_ranges(cuts, {"a": 0, "b": 1}, 150)
        for offset, stop, handle in (
            (False, 1, 0),
            (0, 151, 0),
            (0, 1, -1),
            (0, 1.5, 0),
        ):
            with self.assertRaises(ValueError):
                plan_ranges([(0, "a")], {"a": offset}, stop, before=handle)

    def test_fractional_play_length_at_last_window(self):
        first, bounds = dialogue_window(2886, 2887, 2887)
        self.assertEqual(bounds, (149, 150))
        seconds = struct.unpack("f", struct.pack("f", 2887 / 30))[0]
        self.assertLess(seconds * 30 + 1e-4, 2887)
        self.assertEqual(clip_ticks(first, seconds, 24000, 1), first * 800)
        for shorter in (seconds - 1e-6, seconds - 1 / 30):
            with self.assertRaises(ValueError):
                clip_ticks(first, shorter, 24000, 1)

    def test_exact_ticks(self):
        for frame in (0, 1, 149, 150, 300, 750):
            self.assertEqual(clip_ticks(frame, 30, 24000, 1), frame * 800)
        self.assertEqual(clip_ticks(300, 30, 240000, 10), 240000)
        for frame in (-1, True, 1.5, 751):
            with self.assertRaises(ValueError):
                clip_ticks(frame, 30, 24000, 1)
        with self.assertRaises(ValueError):
            clip_ticks(1, 30, 25, 1)

    def test_bad_rate(self):
        for seconds, num, den in ((float("nan"), 24, 1), (10, 24000, 0), (10, 30.5, 1)):
            with self.assertRaises(ValueError):
                clip_ticks(0, seconds, num, den)

    def test_request(self):
        args = argparse.Namespace(
            project=Path("."), op="sequence", clip_start=0, reading=None, degrees=None
        )
        with patch.object(controller, "request", return_value={}) as old:
            with self.assertRaises(RuntimeError):
                controller.command(args)
            old.assert_called_once()
        with patch.object(
            controller, "request", return_value={"clip_start": 0}
        ) as call:
            controller.command(args)
            call.assert_called_once_with(
                Path(".").resolve(), "sequence", degrees=0, clip_start=0
            )
            call.reset_mock()
            for first, reading, degrees in [
                (-1, None, 0),
                (0, "pause", 0),
                (0, None, 46),
            ]:
                args.clip_start, args.reading, args.degrees = first, reading, degrees
                with self.assertRaises(ValueError):
                    controller.command(args)
            call.assert_not_called()
