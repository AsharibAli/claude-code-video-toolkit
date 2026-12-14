"""Offline checks for the local thumbnail review sheet."""

import json
from pathlib import Path
import sys
import tempfile
import unittest

from PIL import Image, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import thumbnail_review as thumbs


class ReviewTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.brief = self.root / "brief.json"
        self.output = self.root / "sheet.png"
        self.items = []
        for color in ("red", "blue", "green", "yellow"):
            name = color + ".png"
            Image.new("RGB", (640, 360), color).save(self.root / name)
            self.items.append(dict(image=name, duration="1:23", title="How it works"))
        self.brief.write_text(json.dumps(dict(variants=self.items[:2], neighbours=self.items[2:])))

    def test_positions_badge_and_no_overwrite(self):
        thumbs.review(self.brief, self.output)
        with Image.open(self.output) as sheet:
            for y, width in ((8, 320), (504, 160)):
                self.assertEqual(sheet.getpixel((512, y + 10)), (255, 0, 0))
                self.assertEqual(sheet.getpixel((512, y + width * 9 // 16 + 78)), (0, 0, 255))
                self.assertEqual(sheet.getpixel((512 + width // 2 - 7, y + width * 9 // 16 - 10)), (8, 8, 8))
                self.assertEqual(sheet.getpixel((512 - width - 16, y + 10)), (0, 128, 0))
        with self.assertRaises(FileExistsError):
            thumbs.review(self.brief, self.output)

    def test_invalid_input_creates_no_sheet(self):
        Image.new("RGB", (90, 160)).save(self.root / "red.png")
        with self.assertRaisesRegex(ValueError, "16:9"):
            thumbs.review(self.brief, self.output)
        self.assertFalse(self.output.exists())
        with self.assertRaisesRegex(ValueError, "duration"):
            thumbs.card(self.root, dict(self.items[1], duration="1:60"), 160)

    def test_long_unbroken_text(self):
        font = ImageFont.load_default()
        rows = list(thumbs.lines("W" * 200, font, 160))
        self.assertEqual(len(rows), 2)
        self.assertTrue(rows[-1].endswith("..."))
        self.assertTrue(all(font.getlength(line) <= 160 for line in rows))
