from pathlib import Path
import sys
import unittest
from unittest.mock import patch
import argparse

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import unreal_controller as controller
from stage import clip_ticks


class Ranges(unittest.TestCase):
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
