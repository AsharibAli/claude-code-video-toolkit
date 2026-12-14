"""Offline studio tests. Never call a cloud provider."""

import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch, Mock

from PIL import Image, ImageChops

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import blender_session as studio
import blender_pod as pod
import blender_experiment as experiment


class StudioTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)

    def test_bad_inputs(self):
        for text in ("0-1000", "2-1", "1.5", "foo", "-1"):
            with self.assertRaises(ValueError):
                studio.frames(text)
        for val in (True, float("nan"), -1, "code"):
            with self.assertRaises(ValueError):
                studio.validate({"lamp.energy": val})
        with self.assertRaises(ValueError):
            studio.session_dir("../private")
        self.assertEqual(list(studio.frames("1-3")), [1, 2, 3])
        self.assertEqual(experiment.summary([9, 1, 2]), dict(count=3, median_s=2, p95_s=9))

    def test_manifest(self):
        scene = self.folder / "test.blend"
        scene.write_bytes(b"scene")
        tex = self.folder / "tex.png"
        with self.assertRaisesRegex(ValueError, "Missing"):
            studio.assets(scene, ["//tex.png"])
        tex.write_bytes(b"texture")
        first = studio.assets(scene, ["//tex.png"], True)
        tex.write_bytes(b"change")
        self.assertNotEqual(first, studio.assets(scene, ["//tex.png"], True))
        (self.folder / ".env").touch()
        for ref in ("//.env", str(tex), "//../" + self.folder.name + "/tex.png"):
            with self.assertRaises(ValueError):
                studio.assets(scene, [ref], True)

    def test_checkpoints_are_isolated_and_immutable(self):
        studio.checkpoint(self.folder, "rev", "v1", {})
        other = self.folder / "other"
        other.mkdir()
        with self.assertRaises(FileNotFoundError):
            studio.checkpoint(other, "rev", "v1")
        for rev, name, edits in (("x", "v1", None), ("rev", "v1", {}), ("rev", "../path", {})):
            with self.assertRaises(ValueError):
                studio.checkpoint(self.folder, rev, name, edits)

    def test_orphan(self):
        studio.write(self.folder / "status.json", {"status": "ready"})
        self.assertEqual(studio.status_of(self.folder)["status"], "orphaned")
        with studio.lock(self.folder / "server.lock"):
            self.assertEqual(studio.status_of(self.folder)["status"], "ready")

    def test_idle_deadline_and_render_cleanup(self):
        class Fake(studio.Worker):
            def start(self):
                self.info = {"dependencies": [], "frames": [1, 10]}
                self.proc = Mock()
                self.proc.poll.return_value = None
                return self.info

            def close(self):
                self.folder.joinpath("closed").touch()

        scene = self.folder / "empty.blend"
        scene.touch()
        args = argparse.Namespace(scene=scene, cloud="local", max_seconds=5, idle_timeout=0.05)
        with patch.object(studio, "Worker", Fake):
            studio.serve(args, self.folder)
        self.assertEqual(studio.status_of(self.folder)["status"], "closed")
        self.assertTrue((self.folder / "closed").exists())

    def test_runpod_sync_reuses_blobs(self):
        scene = self.folder / "test.blend"
        scene.write_bytes(b"scene")
        provider = pod.Pod("pods/p", self.folder, studio.assets(scene, []), time.monotonic() + 30, 1)
        with patch.object(pod, "api", return_value={"exitCode": 0, "stdout": "ssh-ed25519 YWJj"}):
            provider.connect(dict(host="192.0.2.1", port=22))
        uploads = []

        def sync(command, source=None):
            if source:
                uploads.append(source.name)
            return int("sha256sum" in command and not source and len(uploads) < 2)

        with patch.object(provider, "run", sync):
            for _ in range(2):
                cmd = provider.command(scene)
                self.assertIn("StrictHostKeyChecking=yes", cmd)
                self.assertTrue(cmd[-1].endswith("optix"))
        self.assertEqual(len(uploads), 2)

    @unittest.skipUnless(studio.blender_render.installed_blender(), "Blender required")
    def test_real_render_and_restart(self):
        scene = self.folder / "test.blend"
        subprocess.run(
            [
                studio.blender_render.find_blender(),
                "-b",
                "--factory-startup",
                "--python-exit-code",
                "1",
                "--python-expr",
                f"import bpy; bpy.ops.wm.save_as_mainfile(filepath={str(scene)!r})",
            ],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        worker = studio.Worker(studio.Local(), scene, self.folder, time.monotonic() + 80)
        self.addCleanup(worker.close)
        worker.start()
        job = dict(mode="inspect", frame=1, edits={}, seed=5)
        first = worker.render(job)
        with self.assertRaises(ValueError):
            worker.render(dict(job, edits={"Cube.x": 3, "Cube.python": 1}))
        moved = worker.render(dict(job, edits={"Cube.x": 3}))
        restored = worker.render(job)

        def rgb(data):
            return Image.open(data["path"]).convert("RGB")

        self.assertEqual(rgb(first).size, (640, 360))
        self.assertEqual(first["pid"], moved["pid"])
        self.assertIsNotNone(ImageChops.difference(rgb(first), rgb(moved)).getbbox())
        self.assertIsNone(ImageChops.difference(rgb(first), rgb(restored)).getbbox())
        worker.proc.kill()
        worker.proc.wait()
        new = worker.render(dict(job, mode="draft"))
        self.assertNotEqual(first["pid"], new["pid"])
        self.assertEqual(rgb(new).size, (960, 540))
        (self.folder / "cancel").touch()
        with self.assertRaises(InterruptedError):
            worker.render(job)


class LeaseTests(unittest.TestCase):
    def setUp(self):
        self.args = argparse.Namespace(
            op="start",
            gpu="4090",
            authorize_spend=True,
            budget_usd=1,
            project_budget_usd=1,
            max_hourly_usd=1,
            max_seconds=600,
            image="test@sha256:" + "a" * 64,
        )
        self.plan = dict(stock="HIGH", gpu_usd_h=0.8)

    def test_refusals(self):
        for key, val in (
            ("authorize_spend", False),
            ("budget_usd", 0.1),
            ("max_hourly_usd", 0.7),
            ("project_budget_usd", float("nan")),
            ("max_seconds", 99999),
        ):
            with patch.object(self.args, key, val), self.assertRaises(ValueError):
                pod.reserve(self.args, self.plan, 0)
        with self.assertRaises(ValueError):
            pod.reserve(self.args, self.plan, 0.9)
        with self.assertRaises(ValueError):
            pod.reserve(self.args, dict(self.plan, stock="NONE"), 0)
        self.assertGreater(pod.reserve(self.args, self.plan, 0), 1 / 6)

    def test_cleanup_and_reservation(self):
        for failure in ("patch", "rate", "timer", "ssh", "render", "delete", "late-key", None):
            with self.subTest(failure=failure), tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp) / "studio"
                folder.mkdir()
                calls = []

                def fake(method, path, body=None):
                    calls.append(method)
                    if (
                        method == "DELETE"
                        and failure == "delete"
                        or method == "PATCH"
                        and failure == "patch"
                    ):
                        raise RuntimeError("unavailable")
                    if method == "DELETE":
                        return {}
                    if path == "pods" and method == "GET":
                        return {"pods": [], "pagination": {"hasNextPage": False}}
                    if path.startswith("catalog"):
                        return {
                            "id": "NVIDIA GeForce RTX 4090",
                            "price": {"secure": 0.8},
                            "availability": "HIGH",
                        }
                    if method == "POST":
                        fake.created_timer = body["stopAt"]
                        return {"id": "one"}
                    if method == "PATCH":
                        self.assertEqual(body["stopAt"], fake.created_timer)
                        fake.timer = body["stopAt"]
                        return {}
                    return {
                        "cost": 2 if failure == "rate" else 0.8,
                        "gpu": {"id": "NVIDIA GeForce RTX 4090", "count": 1},
                        "stopAt": None if failure == "timer" else fake.timer,
                        "ssh": {"direct": {"host": "192.0.2.1", "port": 2222}},
                    }

                connect_failure = RuntimeError() if failure == "ssh" else None
                if failure == "late-key":
                    connect_failure = [pod.HostNotReady(), None]
                with (
                    patch.object(pod, "api", fake),
                    patch.object(pod.Pod, "connect", side_effect=connect_failure) as connect,
                    patch.object(pod.time, "sleep"),
                ):
                    try:
                        with pod.lease(self.args, folder, {}, time.monotonic() + 600):
                            with self.assertRaises(RuntimeError):
                                with pod.lease(self.args, folder, {}, time.monotonic() + 600):
                                    self.fail()
                            if failure == "render":
                                raise RuntimeError()
                    except RuntimeError:
                        self.assertNotIn(failure, (None, "late-key"))
                    else:
                        self.assertIn(failure, (None, "late-key"))
                self.assertEqual(calls[-1], "DELETE")
                if failure == "late-key":
                    self.assertEqual(connect.call_count, 2)
                entry = json.loads((folder.parent / "pod-receipts.json").read_text())[0]
                self.assertEqual(
                    entry["status"], "cleanup required" if failure == "delete" else "terminated"
                )

    def test_host_key_readiness(self):
        with tempfile.TemporaryDirectory() as tmp:
            worker = pod.Pod("pods/id", Path(tmp), {}, time.monotonic() + 60, 1)
            direct = {"host": "192.0.2.1", "port": 2222}
            with (
                patch.object(pod, "get_runpod_api_key", return_value="secret"),
                patch.object(pod.requests, "request", return_value=Mock(status_code=409)),
            ):
                with self.assertRaises(pod.HostNotReady):
                    worker.connect(direct)
                with self.assertRaisesRegex(RuntimeError, "HTTP 409"):
                    pod.api("POST", "pods")
            with patch.object(pod, "api", return_value={"exitCode": 1, "stdout": ""}):
                with self.assertRaises(pod.HostNotReady):
                    worker.connect(direct)
            with patch.object(pod, "api", return_value={"exitCode": 0, "stdout": "bad key"}):
                with self.assertRaisesRegex(RuntimeError, "Cannot pin"):
                    worker.connect(direct)
            self.assertFalse((Path(tmp) / "known_hosts").exists())

    def test_orphan_on_later_page_and_stale_cursor(self):
        first = {"pods": [{"name": "other"}], "pagination": {"hasNextPage": True, "nextCursor": "a+b"}}
        last = {
            "pods": [{"name": "studio-x", "id": "one", "env": {"SECRET": "private"}}],
            "pagination": {"hasNextPage": False},
        }
        with patch.object(pod, "api", side_effect=[first, last]) as api:
            found = pod.pods()
            api.assert_called_with("GET", "pods?cursor=a%2Bb")
            self.assertEqual(found[0]["id"], "one")
            self.assertNotIn("env", found[0])
        with patch.object(pod, "api", return_value=first), self.assertRaises(RuntimeError):
            pod.pods()

    def test_response_secrets_stay_private(self):
        response = Mock(status_code=401, text="secret")
        with (
            patch.object(pod, "get_runpod_api_key", return_value="secret"),
            patch.object(pod.requests, "request", return_value=response),
        ):
            with self.assertRaises(RuntimeError) as error:
                pod.api("GET", "pods")
            self.assertNotIn("secret", str(error.exception))
