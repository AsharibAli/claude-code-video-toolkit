"""Materialise only the pinned Linux editor layers on a disposable host.

Requires GNU tar, a non-root user and a fresh destination on executable disk.
Never launch the editor as part of unpacking.
"""

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from stage_image import PIN, report, transfer

# One-based blob numbers including the config at position 1.
# Image history identifies 17 through 24 as the eight editor COPY layers.
EDITOR_LAYERS = range(17, 25)
EDITOR = Path("Engine/Binaries/Linux/UnrealEditor")


def unpack(source, work, descriptor):
    sha = descriptor["digest"].removeprefix("sha256:")
    blob = source / sha
    if blob.is_symlink() or not blob.is_file():
        raise ValueError("Missing or linked layer")
    local = work / "verified.tar.gz"
    with blob.open("rb") as stream:
        transfer(stream, local, descriptor["size"], sha)
    # Only use a locally verified layer from the exact pinned manifest.
    subprocess.run(
        [
            "/usr/bin/tar",
            "--extract",
            "--gzip",
            "--no-same-owner",
            "--no-overwrite-dir",
            "--file",
            str(local),
            "--directory",
            str(work / "engine"),
            "--strip-components=3",
            "home/ue4/UnrealEngine",
        ],
        check=True,
        stdout=subprocess.DEVNULL,
    )
    local.unlink()


def restore(source, dest):
    if dest.exists() or dest.is_symlink():
        raise ValueError("Choose a fresh local engine path")
    index = source / "manifest.json"
    if index.is_symlink() or index.stat().st_size > 1024 * 1024:
        raise ValueError("Invalid cache manifest")
    raw = index.read_bytes()
    if hashlib.sha256(raw).hexdigest() != PIN:
        raise ValueError("Unexpected manifest digest")
    layers = json.loads(raw)["layers"]
    start = time.monotonic()
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        work = Path(tmp)
        root = work / "engine"
        root.mkdir()
        for number in EDITOR_LAYERS:
            layer = layers[number - 2]
            report(unpacking=number, compressed_bytes=layer["size"])
            unpack(source, work, layer)
            report(unpacked=number, elapsed_s=round(time.monotonic() - start, 2))
        version = json.loads((root / "Engine/Build/Build.version").read_bytes())
        if [version[k + "Version"] for k in ("Major", "Minor", "Patch")] != [5, 9, 0]:
            raise ValueError("Unexpected editor version")
        if not (root / EDITOR).is_file() or not os.access(root / EDITOR, os.X_OK):
            raise ValueError("Editor missing or not executable")
        root.rename(dest)
    return {
        "editor": str(dest / EDITOR),
        "build": version["Changelist"],
        "elapsed_s": time.monotonic() - start,
        "launched": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if sys.platform != "linux" or os.geteuid() == 0:
        report(error="Requires an unprivileged Linux user")
        return 1
    try:
        report(**restore(args.cache, args.out))
    except (ValueError, KeyError, OSError, subprocess.CalledProcessError) as exc:
        report(error=type(exc).__name__)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
