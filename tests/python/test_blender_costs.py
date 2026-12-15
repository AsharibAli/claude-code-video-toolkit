"""Reconcile published Blender session and request measurements offline."""

import importlib.util
from pathlib import Path
import tempfile
import unittest

folder = Path(__file__).resolve().parents[2] / "docs/blender/benchmarks"
spec = importlib.util.spec_from_file_location("blender_costs", folder / "costs.py")
costs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(costs)


class BlenderCostTests(unittest.TestCase):
    def test_complete_sessions_include_the_return_and_cleanup(self):
        results = costs.landscape(folder)
        self.assertAlmostEqual(results["M4 CPU"]["session_s"], 1359.92, places=2)
        self.assertAlmostEqual(results["RTX 4090"]["session_s"], 186.13, places=2)
        self.assertAlmostEqual(results["RTX 5090"]["session_s"], 148.74, places=2)
        batch = results["RTX 5090 batch"]
        self.assertAlmostEqual(batch["session_s"], 1063.69, places=2)
        self.assertAlmostEqual(batch["other_request_s"], 167.16, places=2)
        self.assertAlmostEqual(batch["posted_per_request_usd"] * 168, .410629)

    def test_two_failed_leases_change_the_portrait_comparison(self):
        data = costs.portrait(folder)
        self.assertAlmostEqual(data["success_savings_s"], 30.22, places=2)
        self.assertAlmostEqual(data["extra_s_including_failures"], 455.79, places=2)
        self.assertAlmostEqual(data["posted_per_image_usd"] * 14, .282)
        self.assertAlmostEqual(data["billed_s"], 727.661)

    def test_partial_batch_does_not_count_as_complete(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "sessions.csv").write_bytes((folder / "sessions.csv").read_bytes())
            rows = (folder / "cycles-1080.csv").read_text().splitlines()
            (root / "cycles-1080.csv").write_text("\n".join(rows[:-1]))
            with self.assertRaisesRegex(ValueError, "sequence"):
                costs.landscape(root)
