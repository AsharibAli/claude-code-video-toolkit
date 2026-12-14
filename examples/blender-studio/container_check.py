"""Exercise the Pod transport against a local amd64 Docker image on loopback. No Runpod account needed."""

import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from blender_session import Worker, assets
import blender_pod


def docker(*args):
    return subprocess.check_output(["docker", *args], text=True, timeout=30).strip()


class LocalContainer(blender_pod.Pod):
    """Same SSH transport and worker. Only the device flag differs."""

    def command(self, scene):
        cmd = super().command(scene)
        if not cmd[-1].endswith(" optix"):
            raise RuntimeError("Unexpected device flag")
        cmd[-1] = cmd[-1].removesuffix(" optix") + " cpu"
        return cmd


def check(scene, image, folder):
    key = folder / "identity"
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True)
    public = key.with_suffix(".pub").read_text().strip()
    container = docker(
        "run",
        "--rm",
        "--pull=never",
        "-d",
        "--platform",
        "linux/amd64",
        "-p",
        "127.0.0.1::22",
        "-e",
        "PUBLIC_KEY=" + public,
        image,
    )
    try:
        port = docker("port", container, "22/tcp").split(":")[-1]
        files = assets(scene, ["//mara-fitted.blend"], True)
        deadline = time.monotonic() + 180
        remote = LocalContainer("mock", folder, files, deadline, 0)

        def local_key(method, path, body):
            if (method, path) != ("POST", "mock/exec"):
                raise RuntimeError("Unexpected API call")
            return dict(exitCode=0, stdout=docker("exec", container, *body["command"]))

        for _ in range(20):
            if docker("exec", container, "cat", "/proc/1/comm") == "sshd":
                break
            time.sleep(0.25)
        with patch.object(blender_pod, "api", local_key):
            remote.connect({"host": "127.0.0.1", "port": port})
        remote.ssh[1:1] = ["-i", str(key), "-o", "IdentitiesOnly=yes"]
        worker = Worker(remote, scene, folder, deadline)
        try:
            info = worker.start()
            cold = remote.sync_s
            result = worker.render(dict(frame=495, seed=17, mode="inspect", edits={"mara_neck.turn": -18}))
            with Image.open(result["path"]) as frame:
                frame.verify()
            worker.start()
            print(
                json.dumps(
                    dict(
                        blender=info["blender"],
                        device=info["device"],
                        sync_s=cold,
                        cached_sync_s=remote.sync_s,
                        frame_s=result["latency_s"],
                    )
                )
            )
        except Exception:
            print(
                (folder / "worker.log").read_text()[-1200:]
                if (folder / "worker.log").exists()
                else "Check SSH setup",
                file=sys.stderr,
            )
            raise
        finally:
            worker.close()
    finally:
        docker("stop", "-t", "2", container)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene", type=Path, help="Checked kitchen scene.blend")
    parser.add_argument("--image", default="toolkit-blender-studio:5.3.0-test")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        check(args.scene.resolve(), args.image, Path(tmp))
