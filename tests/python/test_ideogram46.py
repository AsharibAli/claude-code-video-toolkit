"""ideogram4.py --model 4.6: its sizes, its tiers and what a render costs.

    uv run python -m unittest tests/python/test_ideogram46.py -v

Nothing here calls Ideogram: the HTTP calls are faked.
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))

import ideogram4 as ig  # noqa: E402


class SizeRulesTest(unittest.TestCase):
    def test_sizes_inside_the_rules_pass(self):
        for size in ("auto", "auto_2k", "auto_4k", "1920x1088", "2560x1440", "1440x2560", "4096x4096", "8192x2048"):
            self.assertIsNone(ig.size_error_46(size, "medium"), size)

    def test_a_side_that_is_not_a_multiple_of_32_is_refused_with_a_size_to_try(self):
        self.assertIn("multiples of 32", ig.size_error_46("1920x1080", "medium"))
        self.assertIn("2560x1440", ig.size_error_46("1280x720", "medium"))

    def test_more_than_4096x4096_pixels_is_refused(self):
        self.assertIn("4096x4096", ig.size_error_46("4128x4096", "low"))

    def test_a_shape_past_six_to_one_and_a_side_past_8192_are_refused(self):
        self.assertIn("6:1", ig.size_error_46("2048x256", "low"))
        self.assertIn("8192", ig.size_error_46("8224x1024", "low"))

    def test_source_and_nonsense_are_refused(self):
        self.assertIn("source images", ig.size_error_46("source", "low"))
        self.assertIn("WIDTHxHEIGHT", ig.size_error_46("big", "low"))

    def test_the_draft_tier_stops_at_2k(self):
        self.assertIsNone(ig.size_error_46("2048x2048", "very_low"))
        self.assertIn("FLASH", ig.size_error_46("auto_4k", "very_low"))
        self.assertIn("FLASH", ig.size_error_46("3840x2176", "very_low"))


class CostTest(unittest.TestCase):
    def test_a_render_over_2048x2048_pixels_is_billed_as_4k(self):
        self.assertEqual(ig.cost_46("medium", "2560x1440"), 0.06)
        self.assertEqual(ig.cost_46("medium", "3840x2176"), 0.12)
        self.assertEqual(ig.cost_46("high", "auto_4k"), 0.20)
        self.assertEqual(ig.cost_46("low", None), 0.03)
        self.assertEqual(ig.cost_46("very_low", "1920x1088"), 0.008)


class RequestTest(unittest.TestCase):
    def post(self, **kwargs):
        class Reply:
            status_code = 200
            content = b"png"

            def json(self):
                return {"data": [{"url": "https://example.invalid/a.png", "seed": 1}]}

            def raise_for_status(self):
                pass

        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(ig.requests, "post", return_value=Reply()) as post, \
                mock.patch.object(ig.requests, "get", return_value=Reply()), \
                mock.patch.object(ig, "record_spend") as spend, \
                mock.patch.object(ig.sys, "platform", "linux"):
            out = ig.generate("key", output_path=str(Path(tmp) / "a.png"), model="4.6", **kwargs)
            self.assertIsNotNone(out)
        return post.call_args, spend.call_args

    def test_a_caption_goes_to_the_4_6_endpoint_as_one_prompt_field(self):
        call, spend = self.post(json_prompt={"high_level_description": "x"}, rendering_speed="FLASH")
        self.assertEqual(call.args[0], ig.API_URL_46)
        fields = call.kwargs["files"]
        self.assertEqual(fields["prompt"][1], '{"high_level_description":"x"}')
        self.assertEqual(fields["quality"][1], "very_low")
        self.assertNotIn("size", fields)
        self.assertEqual(spend.kwargs["cost_usd"], 0.008)
        self.assertEqual(spend.kwargs["model"], "4.6")

    def test_a_4k_size_is_sent_and_costed_as_4k(self):
        call, spend = self.post(text_prompt="a card", rendering_speed="QUALITY", resolution="auto_4k")
        self.assertEqual(call.kwargs["files"]["size"][1], "auto_4k")
        self.assertEqual(call.kwargs["files"]["quality"][1], "high")
        self.assertEqual(spend.kwargs["cost_usd"], 0.20)


if __name__ == "__main__":
    unittest.main()
