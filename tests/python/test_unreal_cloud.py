"""No credential, provider, or editor required."""

import argparse
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import unreal_cloud as cloud


class Lifecycle(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.enterContext(patch.object(cloud, "HOME", self.root))
        self.args = argparse.Namespace(
            op="start",
            volume="vol",
            take="a" * 64,
            authorize_spend=True,
            budget_usd=0.5,
            project_budget_usd=1,
            max_hourly_usd=0.89,
            max_seconds=1800,
            idle_timeout=300,
        )
        self.plan = dict(model="GPU", gpu_usd_h=0.89, stock="LOW", eligible=["EU-CZ-1"])
        self.enterContext(patch.object(cloud, "quote", return_value=self.plan))
        self.pods = self.enterContext(
            patch.object(cloud.provider, "pods", return_value=[])
        )
        self.api = self.enterContext(
            patch.object(cloud.provider, "api", side_effect=self.request)
        )
        self.terminate = self.enterContext(patch.object(cloud.provider, "terminate"))
        self.boot = self.enterContext(patch.object(cloud, "boot", return_value={}))
        self.entries = []
        self.pod = None

    def request(self, method, path, body=None):
        if path == "global-volumes/vol":
            return {"id": "vol"}
        if method == "POST":
            self.assertEqual(
                cloud.read(self.root / "pod-receipts.json")[0]["status"], "pending"
            )
            self.pod = dict(
                body, id="pod", cost=0.89, status="RUNNING", dataCenterId="EU-CZ-1"
            )
            self.pods.return_value = [self.pod]
            return {"id": "pod"}
        return self.pod

    def test_deadline_and_cleanup(self):
        cloud.start(self.args, self.entries)
        self.assertEqual(self.pod["ports"], [])
        self.assertEqual(self.pod["disk"], 160)
        self.assertTrue(self.pod["restarts"]["terminateOnExit"])
        self.assertNotIn("RUNPOD_API_KEY", str(self.pod))
        self.assertAlmostEqual(self.entries[0]["reserved_usd"], 0.456905, places=5)
        self.terminate.side_effect = lambda path: setattr(self.pods, "return_value", [])
        cloud.close(self.entries[0], self.entries)
        self.terminate.assert_called_once_with("pods/pod")
        self.assertEqual(self.entries[0]["status"], "terminated")

    def test_deadlines_compare_instants_and_require_offsets(self):
        deadline = "2026-12-15T14:00:00.000Z"
        for stamp in ("2026-12-15T14:00:00+00:00", "2026-12-15T15:00:00+01:00"):
            self.assertTrue(cloud.same_deadline(stamp, deadline))
        for stamp in (None, "bad", "2026-12-15T14:00:00", "2026-12-15T14:00:01Z"):
            self.assertFalse(cloud.same_deadline(stamp, deadline))

    def test_both_engines_refuse_a_simultaneous_allocation(self):
        self.args.image = cloud.IMAGE
        with patch("blender_session.ROOT", self.root), cloud.provider.allocation_lock():
            with self.assertRaisesRegex(RuntimeError, "Already busy"):
                cloud.start(self.args, self.entries)
            with self.assertRaisesRegex(RuntimeError, "Already busy"):
                with cloud.provider.lease(self.args, self.root / "blender", {}, 1000):
                    self.fail("Concurrent lease")
        self.api.assert_not_called()
        self.pods.assert_not_called()

    def test_cancel_marker_removed_on_failure(self):
        def cancel(entry, data):
            (self.root / entry["name"]).touch()
            raise InterruptedError("Cancelled")

        self.boot.side_effect = cancel
        self.terminate.side_effect = lambda path: setattr(self.pods, "return_value", [])
        with self.assertRaises(InterruptedError):
            cloud.start(self.args, self.entries)
        self.assertFalse((self.root / self.entries[0]["name"]).exists())
        self.assertEqual(self.entries[0]["status"], "terminated")

    def test_worker_commands_match_bundle(self):
        import zipfile

        target = self.root / "worker.zip"
        cloud.bundle(target, worker=True)
        with zipfile.ZipFile(target) as archive:
            controller = cloud.STUDIO[1].removeprefix("/opt/toolkit/")
            self.assertIn(controller, archive.namelist())
            self.assertNotIn("tools/unreal.py", archive.namelist())
        script = (cloud.ROOT / "examples/unreal-studio/worker.sh").read_text()
        self.assertIn('"$t/' + Path(controller).name + '"', script)

    def test_cleanup_after_failure(self):
        self.boot.side_effect = TimeoutError()
        self.terminate.side_effect = lambda path: setattr(self.pods, "return_value", [])
        with self.assertRaises(TimeoutError):
            cloud.start(self.args, self.entries)
        self.terminate.assert_called_once()
        self.assertEqual(self.entries[0]["status"], "terminated")

    def test_no_deletion_on_identity_mismatch(self):
        cloud.start(self.args, self.entries)
        self.pod["name"] = "other"
        with self.assertRaises(RuntimeError):
            cloud.close(self.entries[0], self.entries)
        self.terminate.assert_not_called()

    def test_no_duplicate_after_lost_create(self):
        self.api.side_effect = [{"id": "vol"}, TimeoutError()]
        with self.assertRaises(TimeoutError):
            cloud.start(self.args, self.entries)
        with self.assertRaises(RuntimeError):
            cloud.start(self.args, self.entries)
        self.assertEqual(self.api.call_count, 2)

    def test_budget_and_stock(self):
        for key, value in (
            ("budget_usd", 0.45),
            ("authorize_spend", False),
            ("max_hourly_usd", 0.88),
            ("project_budget_usd", float("nan")),
        ):
            with patch.object(self.args, key, value), self.assertRaises(ValueError):
                cloud.start(self.args, [])
        self.plan["stock"] = "NONE"
        with self.assertRaises(ValueError):
            cloud.start(self.args, [])
        self.assertIsNone(self.pod)

    def test_bad_deadline_aborts_before_upload(self):
        def changed(method, path, body=None):
            data = self.request(method, path, body)
            if path == "pods/pod":
                data["stopAt"] = None
            return data

        self.api.side_effect = changed
        self.terminate.side_effect = lambda path: setattr(self.pods, "return_value", [])
        with self.assertRaises(RuntimeError):
            cloud.start(self.args, self.entries)
        self.boot.assert_not_called()
        self.terminate.assert_called_once()

    def test_bad_media_never_published(self):
        import json
        import time

        output = "/home/ue4/film/Saved/Studio/" + "a" * 32 + "/" + "b" * 32 + ".png"
        with (
            patch.object(
                cloud,
                "remote",
                side_effect=[
                    "",
                    json.dumps(dict(ok=True, png=output)),
                    "0" * 64,
                    "3",
                    "YWJj",
                ],
            ),
            patch.object(cloud.time, "sleep"),
        ):
            with self.assertRaisesRegex(ValueError, "digest"):
                cloud.media(dict(expires=time.time() + 1800))
        self.assertFalse(list(self.root.glob("*.png")))
        with self.assertRaises(ValueError):
            cloud.media({}, "../Movie")

    def test_incomplete_delete_remains_reserved(self):
        cloud.start(self.args, self.entries)
        with self.assertRaisesRegex(RuntimeError, "unconfirmed"):
            cloud.close(self.entries[0], self.entries)
        self.assertEqual(
            cloud.read(self.root / "pod-receipts.json")[0]["status"], "ready"
        )

    def test_lost_reply_can_match_only_exact_profile(self):
        cloud.start(self.args, self.entries)
        entry = self.entries[0]
        entry.pop("id")
        entry["status"] = "pending"
        self.pod["image"] = "other"
        with self.assertRaises(RuntimeError):
            cloud.recover(entry, self.entries)
        self.assertNotIn("id", entry)
        self.pod["image"] = cloud.IMAGE
        cloud.recover(entry, self.entries)
        self.assertEqual(entry["id"], "pod")

    def test_placement_mismatch_aborts(self):
        def changed(method, path, body=None):
            data = self.request(method, path, body)
            if path == "pods/pod":
                data["dataCenterId"] = "other"
            return data

        self.api.side_effect = changed
        self.terminate.side_effect = lambda path: setattr(self.pods, "return_value", [])
        with self.assertRaises(RuntimeError):
            cloud.start(self.args, self.entries)
        self.boot.assert_not_called()
        self.terminate.assert_called_once()


class Quote(unittest.TestCase):
    def test_location_filter(self):
        args = argparse.Namespace(max_seconds=1800, data_center=["EUR-IS-1"])
        plan = dict(
            stock="LOW",
            gpu_usd_h=0.89,
            locations=[dict(id="EU-CZ-1", availability="LOW")],
        )
        with patch.object(cloud.provider, "inspect_cloud", return_value=plan):
            result = cloud.quote(args)
        self.assertEqual(result["stock"], "NONE")
        self.assertEqual(result["eligible"], [])
