"""Author a new stage or restore a private take on one bounded Runpod worker. No inbound ports."""

import argparse
import base64
import copy
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import math
import re
import signal
import sys
import tempfile
import time
import uuid

import blender_pod as provider
from blender_session import ROOT, lock, read, write
from unreal_benchmark import SLIM_DIGEST
from unreal_smoke import bundle
from unreal_controller import EXAMPLE, validate, digest
from unreal_experiment import variants
from blender_render import contact_sheet
from stage import ARC_FRAMES, selected_view, render_range
import unreal_snapshot as snapshot

sys.path.insert(0, str(EXAMPLE))
import check_step

HOME = ROOT / "scratch/unreal-leases"
IMAGE = "docker.io/library/ubuntu@sha256:b7521181b30c566b297c6b60a0a59124213353c05552c67c76285ffef2866486"
DISK = 160
STORAGE = DISK * 0.1 / (28 * 24)
USER = [
    "runuser",
    "-u",
    "ue4",
    "--",
    "env",
    "-i",
    "HOME=/home/ue4",
    "USER=ue4",
    "PATH=/usr/bin:/bin",
    "LANG=C.UTF-8",
]
STUDIO = [
    "python3",
    "/opt/toolkit/tools/unreal_controller.py",
    "--project",
    "/home/ue4/film",
]


def quote(args):
    if not 900 <= args.max_seconds <= 3600:
        raise ValueError("Lease must be 900-3600s")
    plan = provider.inspect_cloud(args, locations=True)
    selected = args.data_center
    available = [
        row["id"]
        for row in plan["locations"]
        if row["availability"] in {"LOW", "MEDIUM", "HIGH"}
        and (not selected or row["id"] in selected)
    ]
    plan["eligible"] = available
    if not available:
        plan["stock"] = "NONE"
    plan.update(
        disk_allowance_usd_h=STORAGE,
        disk_gb=DISK,
        estimate_usd=(plan["gpu_usd_h"] + STORAGE) * args.max_seconds / 3600,
    )
    return plan


def body(args, entry, sha):
    script = (ROOT / "examples/unreal-studio/worker.sh").read_text()
    return dict(
        name=entry["name"],
        cloud="SECURE",
        dataCenterIds=entry["locations"],
        gpu=dict(id=entry["model"], count=1),
        image=IMAGE,
        disk=DISK,
        ports=[],
        startSsh=False,
        startJupyter=False,
        env=dict(
            NVIDIA_DRIVER_CAPABILITIES="graphics,utility,compute,video,display",
            NVIDIA_VISIBLE_DEVICES="all",
        ),
        mounts={"global": [{"volumeId": entry["volume"], "path": "/vault"}]},
        restarts=dict(policy="NEVER", terminateOnExit=True),
        stopAt=entry["deadline"],
        entrypoint=["/usr/bin/timeout", str(args.max_seconds - 90), "/bin/bash", "-c"],
        cmd=[
            script,
            "worker",
            sha,
            args.take or "blank",
            SLIM_DIGEST,
            str(args.idle_timeout),
            str(args.max_seconds),
        ],
    )


def path(entry):
    if not re.fullmatch("[a-zA-Z0-9_-]+", entry["id"]):
        raise ValueError("Invalid Pod ID")
    return "pods/" + entry["id"]


def identity(entry, pod):
    if (
        pod["name"] != entry["name"]
        or pod["id"] != entry["id"]
        or pod["mounts"].get("global")
        != [{"volumeId": entry["volume"], "path": "/vault"}]
    ):
        raise RuntimeError("Pod identity mismatch. Inspect the receipt")


def same_deadline(actual, expected):
    """Require the same instant, with explicit offsets on both timestamps."""
    if not all(isinstance(value, str) for value in (actual, expected)):
        return False
    try:
        a, b = (
            datetime.fromisoformat(value.replace("Z", "+00:00"))
            for value in (actual, expected)
        )
    except ValueError:
        return False
    return a.tzinfo is not None and b.tzinfo is not None and a == b


def check(entry):
    pod = provider.api("GET", path(entry))
    identity(entry, pod)
    if (
        not same_deadline(pod.get("stopAt"), entry["deadline"])
        or pod.get("dataCenterId") not in entry["locations"]
        or not 0 < float(pod["cost"]) <= entry["ceiling"]
        or pod["ports"]
        or pod["restarts"]["policy"] != "NEVER"
        or pod["restarts"]["terminateOnExit"] is not True
    ):
        raise RuntimeError("Worker limits differ from request")
    entry["region"] = pod["dataCenterId"]
    return pod["status"]


def remote(entry, command):
    response = provider.api(
        "POST", path(entry) + "/exec", dict(command=command, timeoutSeconds=10)
    )
    if (
        response["exitCode"] != 0
        or response.get("truncated")
        or response.get("timedOut")
    ):
        raise RuntimeError("Worker command failed. Inspect private worker logs")
    return response["stdout"].strip()


def upload(entry, data):
    encoded = base64.b64encode(data).decode()
    for i in range(0, len(encoded), 38000):
        chunks = re.findall(".{1,3800}", encoded[i : i + 38000])
        remote(
            entry,
            [
                "/bin/bash",
                "-c",
                'printf %s "$@" | base64 -d >> /tmp/toolkit.zip',
                "-",
                *chunks,
            ],
        )
    remote(entry, ["touch", "/tmp/bundle.ready"])


def job_result(entry, args):
    job = "/home/ue4/job-" + uuid.uuid4().hex
    script = 'out=$1; shift; nohup bash -c \'out=$1; shift; "$@" > "$out.tmp"; mv "$out.tmp" "$out"\' - "$out" "$@" </dev/null >/dev/null 2>&1 &'
    remote(entry, USER + ["/bin/bash", "-c", script, "-", job, *STUDIO, *args])
    limit = min(time.time() + 900, entry["expires"] - 100)
    while time.time() < limit:
        time.sleep(2)
        raw = remote(
            entry,
            USER + ["/bin/bash", "-c", 'if test -s "$1"; then cat "$1"; fi', "-", job],
        )
        if raw:
            break
    else:
        raise TimeoutError("No worker result before deadline")
    result = json.loads(raw)
    if not result.get("ok"):
        raise RuntimeError(f"Stage {args[0]} failed. Inspect private editor log")
    return result


def media(entry, sequence=None, *, hd_bounds=None):
    """Run a bounded job beyond the provider command timeout, then fetch verified chunks."""
    if sequence is not None and not re.fullmatch("Arc_[0-9a-f]{10}", sequence):
        raise ValueError("Expected a generated Arc name")
    args = ["render", sequence] if sequence else ["capture"]
    if hd_bounds is not None:
        if not sequence:
            raise ValueError("HD requires an Arc")
        first, stop = render_range("hd", hd_bounds)
        args.extend(["--profile", "hd", "--bounds", str(first), str(stop)])
    result = job_result(entry, args)
    if hd_bounds is not None and (
        result["profile"] != "hd"
        or result["fps"] != 30
        or (result["first"], result["stop"], result["frames"])
        != (first, stop, stop - first)
    ):
        raise RuntimeError("Unexpected HD render interval")
    file = result["video" if sequence else "png"]
    suffix = r"/studio\.mp4" if sequence else r"\.png"
    if not re.fullmatch(
        r"/home/ue4/film/Saved/Studio/[a-f0-9]{32}/[a-f0-9]{32}" + suffix, file
    ):
        raise ValueError("Unexpected output path")
    sha = remote(entry, USER + ["sha256sum", file]).split()[0]
    if result.get("sha256", sha) != sha:
        raise ValueError("Media digest mismatch")
    data = download(entry, file, sha)
    dest = HOME / (uuid.uuid4().hex + Path(file).suffix)
    with dest.open("xb") as f:
        f.write(data)
    return dict(file=str(dest), sha256=sha, elapsed_s=result["elapsed_s"])


def download(entry, file, sha):
    size = int(remote(entry, USER + ["stat", "-c", "%s", file]))
    if not 0 < size <= 16 * 1024 * 1024:
        raise ValueError("Unexpected media size")
    data = bytearray()
    for i in range((size + 479999) // 480000):
        chunk = remote(
            entry,
            USER
            + [
                "/bin/bash",
                "-c",
                'set -o pipefail; dd if="$1" bs=480000 count=1 skip="$2" status=none | base64 -w0',
                "-",
                file,
                str(i),
            ],
        )
        data.extend(base64.b64decode(chunk, validate=True))
    if len(data) != size or hashlib.sha256(data).hexdigest() != sha:
        raise ValueError("Media digest mismatch")
    return data


def performer_source(path, expected, *, dialogue=False):
    """Only take the named test export, never neighbouring files or the source blend."""
    limit = (8 if dialogue else 2) * 1024 * 1024
    if (
        path.name != "Beacon.fbx"
        or path.is_symlink()
        or not path.is_file()
        or not 0 < path.stat().st_size <= limit
    ):
        raise ValueError(f"Choose the original Beacon.fbx export up to {limit} bytes")
    data = path.read_bytes()
    if (
        len(data) > limit
        or not data.startswith(b"Kaydara FBX Binary  ")
        or hashlib.sha256(data).hexdigest() != expected
    ):
        raise ValueError("Expected the approved binary FBX and matching SHA256")
    return data


def send_performer(entry, data, expected):
    # Provider exec limits individual arguments. Stage a fresh temporary copy as ue4.
    pending = "/home/ue4/" + uuid.uuid4().hex + ".part"
    encoded = base64.b64encode(data).decode()
    for i in range(0, len(encoded), 38000):
        chunks = re.findall(".{1,3800}", encoded[i : i + 38000])
        remote(
            entry,
            USER
            + [
                "bash",
                "-c",
                'set -eo pipefail; f=$1; shift; printf %s "$@" | base64 -d >> "$f"',
                "-",
                pending,
                *chunks,
            ],
        )
    if remote(entry, USER + ["sha256sum", pending]).split()[0] != expected:
        raise ValueError("Worker FBX digest mismatch")
    remote(entry, USER + ["ln", pending, "/home/ue4/film/Beacon.fbx"])


def dialogue_inputs(args):
    """Only the verified FBX and the validated stage values may leave the laptop."""
    if not re.fullmatch("[0-9a-f]{64}", args.sha256):
        raise ValueError("Expected a lowercase FBX SHA256")
    raw = args.stage.read_bytes()
    if hashlib.sha256(raw).hexdigest() != args.stage_sha256:
        raise ValueError("Expected the approved stage SHA256")
    scene = validate(json.loads(raw))
    if scene.get("Camera", {}).get("type") != "camera" or any(
        item["type"] == "product" for item in scene.values()
    ):
        raise ValueError("Choose a primitive stage with Camera")
    selected_view(scene["Camera"], 0, args.degrees)
    render_range("hd", args.bounds)
    if args.clip_start < 0:
        raise ValueError("Choose a nonnegative clip start")
    data = (
        performer_source(args.cast, args.sha256, dialogue=True) if args.cast else None
    )
    return scene, data


def complete_cast(rig):
    """Require the evidence an operator needs to check an imported performance."""
    return (
        isinstance(rig, dict)
        and type(rig.get("seconds")) in (float, int)
        and 0 < rig["seconds"] < math.inf
        and all(
            isinstance(rig.get(k), list)
            and rig[k]
            and all(isinstance(v, str) and v for v in rig[k])
            for k in ("joints", "slots")
        )
    )


def dialogue_shot(entry, args, scene, data):
    name = entry["name"]
    if not re.fullmatch(r"studio-ue-[0-9a-f]{16}", name):
        raise ValueError("Invalid dialogue lease")
    receipt = HOME / (name + ".cast.json")
    identity = dict(lease=name, pod=entry["id"], fbx_sha256=args.sha256)
    if data is not None:
        if receipt.exists() or job_result(entry, ["inspect"])["scene"]:
            raise ValueError("Use an empty stage for the first dialogue shot")
        write(receipt, dict(**identity, state="pending"))
        send_performer(entry, data, args.sha256)
    else:
        saved = read(receipt) if receipt.is_file() else {}
        if (
            not isinstance(saved, dict)
            or any(saved.get(k) != v for k, v in identity.items())
            or saved.get("state") != "saved"
            or not complete_cast(saved.get("rig"))
        ):
            raise ValueError("Missing or incomplete cast receipt. Stop this worker")
        if (
            remote(entry, USER + ["sha256sum", "/home/ue4/film/Beacon.fbx"]).split()[0]
            != args.sha256
        ):
            raise ValueError("Unexpected worker FBX")
    apply_stage(entry, scene)
    rig = None
    if data is not None:
        rig = job_result(entry, ["cast"])
        if not complete_cast(rig):
            raise RuntimeError("Missing cast result. Stop this worker")
        write(receipt, dict(**identity, state="imported", rig=rig))
    job_result(entry, ["save"])
    if data is not None:
        write(receipt, dict(**identity, state="saved", rig=rig))
    motion = job_result(
        entry,
        [
            "sequence",
            "--degrees",
            str(args.degrees),
            "--clip-start",
            str(args.clip_start),
        ],
    )
    if (
        motion["clip_start"] != args.clip_start
        or motion["frames"] != ARC_FRAMES
        or motion["first"] != scene["Camera"]
        or motion["degrees"] != args.degrees
    ):
        raise RuntimeError("Unexpected dialogue sequence")
    arc = motion["sequence"].split(".")[-1]
    movie = media(entry, arc, hd_bounds=args.bounds)
    return dict(
        movie=movie,
        motion=motion,
        bounds=args.bounds,
        rig=rig,
        fbx_sha256=args.sha256,
        stage_sha256=args.stage_sha256,
    )


def perform(entry, data, expected, scene, *, step_source=None):
    """Stage two five-second readings on one skeleton and a locked camera."""
    if job_result(entry, ["inspect"])["scene"]:
        raise ValueError("Use an empty stage for the Beacon trial")
    send_performer(entry, data, expected)
    apply_stage(entry, scene)
    rig = job_result(entry, ["cast"])
    joints = "Anchor Chest Head Eyes Smile Shoulder Elbow Wrist".split()
    if step_source is not None:
        joints.extend("Pad LeftArm FootL LegL FootR LegR".split())
    if (
        rig["joints"] != joints
        or set(rig["slots"]) != {"Marigold", "Graphite", "Lagoon", "Porcelain", "Ice"}
        or abs(rig["seconds"] - 10) > 0.001
        or not 50 <= rig["bounds"][2] <= 54
    ):
        raise RuntimeError("Unexpected Beacon skeleton, materials, duration or height")
    job_result(entry, ["save"])
    evidence = {}
    if step_source is not None:
        samples = job_result(entry, ["sample"])
        folder = HOME / uuid.uuid4().hex
        folder.mkdir()
        write(folder / "imported.json", samples)
        write(folder / "stage.json", dict(scene=scene, fbx_sha256=expected))
        try:
            report = check_step.check(
                step_source, samples["samples"], scene["Sensor"], exact_holds=True
            )
        except (KeyError, TypeError, ValueError, IndexError) as exc:
            raise ValueError(f"{exc}. Inspect step evidence in {folder}") from exc
        write(folder / "contact.json", dict(fbx_sha256=expected, **report))
        evidence = dict(contact=report, evidence=str(folder))
    motions = {
        label: job_result(entry, ["sequence", "--degrees", "0", "--reading", label])
        for label in ("prompt", "pause")
    }
    if step_source is not None and (
        motions["prompt"]["sequence"] == motions["pause"]["sequence"]
        or any(m.get("last") != scene["Camera"] for m in motions.values())
    ):
        raise RuntimeError("Expected distinct step sequences with a locked camera")
    state = job_result(entry, ["inspect"])
    if (
        state["scene"] != scene
        or sum(a["label"] == "Beacon" for a in state["actors"]) != 1
    ):
        raise RuntimeError("Expected a single Beacon in the original stage")
    results = {}
    for label, motion in motions.items():
        arc = motion["sequence"].split("/")[-1].split(".")[0]
        decision = dict(
            **evidence,
            lease=entry["name"],
            reading=label,
            fbx_sha256=expected,
            rig=rig,
            scene=scene,
            degrees=0,
            arc=arc,
            motion=motion,
            actors=state["actors"],
            assets=state["assets"],
        )
        validate_decision(decision)
        journal = HOME / (uuid.uuid4().hex + ".json")
        write(journal, decision)
        results[label] = dict(arc=arc, journal=str(journal))
    return dict(rig=rig, fbx_sha256=expected, **results, **evidence)


def stage_plan(base):
    """Produce independent lighting and camera trials before any provider I/O."""
    validate(base)
    if base.get("Camera", {}).get("type") != "camera" or any(
        base.get(key, {}).get("type") != "light" for key in ("Key", "Fill", "Rim")
    ):
        raise ValueError("Expected Camera and Key, Fill and Rim lights")
    if any(actor["type"] == "product" for actor in base.values()):
        raise ValueError("A blank project has no imported product")
    if len(json.dumps(base)) > 24000:
        raise ValueError("Stage exceeds worker transport limit")
    changes = read(EXAMPLE / "lighting.json") | dict(variants(6))
    scenes = {}
    for label, edits in changes.items():
        scene = copy.deepcopy(base)
        for key, patch in edits.items():
            scene[key].update(patch)
        scenes[label] = validate(scene)
    return scenes


def apply_stage(entry, scene):
    raw = json.dumps(validate(scene), separators=(",", ":"))
    result = job_result(entry, ["apply", "--", *re.findall(".{1,3500}", raw)])
    if result["scene"] != scene:
        raise RuntimeError("Applied stage differs from request")
    return result


def review(entry, scenes):
    folder = HOME / uuid.uuid4().hex
    folder.mkdir()
    images = {}
    started_at = time.time()
    started = time.monotonic()
    try:
        for label, scene in scenes.items():
            before = time.monotonic()
            state = apply_stage(entry, scene)
            images[label] = media(entry)
            images[label]["round_trip_s"] = time.monotonic() - before
            print(
                json.dumps(
                    {"completed": label, "seconds": images[label]["round_trip_s"]}
                ),
                file=sys.stderr,
                flush=True,
            )
    finally:
        apply_stage(entry, scenes["reference"])
    sheet = folder / "sheet.png"
    contact_sheet([(k, Path(v["file"]), []) for k, v in images.items()], sheet, cols=3)
    report = folder / "review.json"
    write(
        report,
        dict(
            lease=entry["name"],
            format="managed-review-v1",
            run=folder.name,
            mode="draft",
            started_at=started_at,
            engine=state["version"],
            baseline=scenes["reference"],
            images=images,
            wall_s=time.monotonic() - started,
            sheet_sha256=digest(sheet),
            changes={
                label: {k: v for k, v in scene.items() if v != scenes["reference"][k]}
                for label, scene in scenes.items()
            },
        ),
    )
    return dict(report=str(report), sheet=str(sheet))


def choice(args):
    report = read(args.report)
    scenes = stage_plan(report["baseline"])
    if digest(args.report.parent / "sheet.png") != report["sheet_sha256"]:
        raise ValueError("Changed review sheet")
    if set(report["images"]) != set(scenes) or set(report["changes"]) != set(scenes):
        raise ValueError("Incomplete review")
    for label, image in report["images"].items():
        if report["baseline"] | report["changes"][label] != scenes[label]:
            raise ValueError("Review settings changed. Repeat review")
        if digest(Path(image["file"])) != image["sha256"]:
            raise ValueError("Changed review image")
    scene = copy.deepcopy(scenes[args.light])
    scene["Camera"] = scenes[args.view]["Camera"]
    selected_view(scene["Camera"], 0, args.degrees)
    if not args.degrees or not args.reason.strip():
        raise ValueError("Supply a reason and a nonzero orbit")
    return dict(
        lease=report["lease"],
        review=digest(args.report),
        light=args.light,
        view=args.view,
        scene=scene,
        degrees=args.degrees,
        reason=args.reason,
    )


def select(entry, decision):
    scene = decision["scene"]
    apply_stage(entry, scene)
    preview = media(entry)
    job_result(entry, ["save"])
    motion = job_result(entry, ["sequence", "--degrees", str(decision["degrees"])])
    arc = motion["sequence"].split("/")[-1].split(".")[0]
    if (
        not re.fullmatch("Arc_[0-9a-f]{10}", arc)
        or motion["first"] != scene["Camera"]
        or motion["frames"] != ARC_FRAMES
        or motion["degrees"] != decision["degrees"]
    ):
        raise RuntimeError("Unexpected first camera or sequence")
    state = job_result(entry, ["inspect"])
    if state["scene"] != scene or motion["sequence"] not in state["assets"]:
        raise RuntimeError("Selection did not persist in the active stage")
    journal = HOME / (uuid.uuid4().hex + ".json")
    write(
        journal,
        dict(
            **decision,
            preview=preview,
            motion=motion,
            arc=arc,
            actors=state["actors"],
            assets=state["assets"],
        ),
    )
    return dict(journal=str(journal), preview=preview, arc=arc)


def validate_decision(decision):
    """Check that the requested Arc and recorded movement describe one selection."""
    scene = validate(decision["scene"])
    arc = decision["arc"]
    if not re.fullmatch("Arc_[0-9a-f]{10}", arc):
        raise ValueError("Invalid sequence")
    motion = decision["motion"]
    if (
        motion["sequence"] != f"/Game/{arc}.{arc}"
        or motion["sequence"] not in decision["assets"]
        or motion["first"] != scene["Camera"]
        or motion["degrees"] != decision["degrees"]
        or motion["frames"] != ARC_FRAMES
    ):
        raise ValueError("Journal does not match the selected sequence")


def verify_state(state, decision):
    def actors(rows):
        return sorted(rows, key=lambda a: a["label"])

    if (
        state["scene"] != decision["scene"]
        or actors(state["actors"]) != actors(decision["actors"])
        or sorted(state["assets"]) != sorted(decision["assets"])
    ):
        raise ValueError("Scene, actors or assets differ from selection")


def backup(entry, take, decision):
    """Retrieve only hash-named objects, validate, then publish the local manifest."""
    if not snapshot.HASH.fullmatch(take):
        raise ValueError("Invalid snapshot ID")
    store = HOME / "store"
    store.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=HOME) as tmp:
        folder = Path(tmp)

        def fetch(sha):
            data = download(entry, "/home/ue4/store/" + sha, sha)
            (folder / sha).write_bytes(data)

        fetch(take)
        files = snapshot.inventory(folder, take)
        if len(files) > 64 or decision["arc"] not in snapshot.sequences(files):
            raise ValueError("Unexpected take inventory")
        for sha in set(files.values()):
            fetch(sha)
        if read(folder / files["stage-state.json"]) != decision["scene"]:
            raise ValueError("Snapshot differs from selection")
        for sha in sorted(set(files.values())) + [take]:
            snapshot.publish(store, folder / sha, sha)
    return str(store)


def request_publication(entry, decision, intent):
    """Persist the choice before asking the foreground worker to finish."""
    arc = decision["arc"]
    if intent.exists():
        if read(intent) != decision:
            raise ValueError("A different publication is pending")
        requested = remote(
            entry,
            USER
            + [
                "bash",
                "-c",
                "if test -f /home/ue4/publish-request; then cat /home/ue4/publish-request; fi",
            ],
        )
        if requested:
            if requested != arc:
                raise RuntimeError("Worker is publishing a different sequence")
            return
    verify_state(job_result(entry, ["inspect"]), decision)
    write(intent, decision)
    remote(
        entry,
        USER
        + [
            "bash",
            "-c",
            'set -Ce; echo "$1" > /home/ue4/publish-request; shift; exec "$@"',
            "-",
            arc,
            *STUDIO,
            "stop",
        ],
    )


def publication_result(entry):
    limit = min(time.time() + 180, entry["expires"] - 100)
    while time.time() < limit:
        time.sleep(2)
        raw = remote(
            entry,
            USER
            + [
                "bash",
                "-c",
                "if test -f /home/ue4/published.json; then cat /home/ue4/published.json; fi",
            ],
        )
        if raw:
            take = json.loads(raw)["snapshot"]
            if not snapshot.HASH.fullmatch(take):
                raise ValueError("Invalid publication receipt")
            return take
    raise TimeoutError("No publication receipt before deadline")


def publish_take(entry, decision):
    arc = decision["arc"]
    if not re.fullmatch("Arc_[0-9a-f]{10}", arc):
        raise ValueError("Invalid sequence")
    receipt = HOME / (entry["name"] + ".json")
    intent = HOME / (entry["name"] + ".pending.json")
    if receipt.exists():
        saved = read(receipt)
        take = saved.pop("snapshot")
        if saved != decision:
            raise ValueError("A different selection has already been published")
    else:
        request_publication(entry, decision, intent)
        take = publication_result(entry)
        write(receipt, dict(**decision, snapshot=take))
    intent.unlink(missing_ok=True)
    store = backup(entry, take, decision)
    return dict(snapshot=take, store=store, receipt=str(receipt), arc=arc)


def boot(entry, data):
    limit = entry["expires"] - 120
    sent = False
    while time.time() < limit:
        if (HOME / entry["name"]).exists():
            raise InterruptedError("Cancelled")
        try:
            if not sent:
                remote(entry, ["true"])
                sent = True
                upload(entry, data)
            state = remote(
                entry,
                [
                    "/bin/bash",
                    "-c",
                    "if test -f /home/ue4/film/session.json; then echo ready; elif test -f /home/ue4/studio.log; then echo restoring; else echo setup; fi",
                ],
            )
        except provider.HostNotReady:
            if sent:
                raise
            state = "starting"
        if state == "ready":
            status = json.loads(remote(entry, USER + STUDIO + ["status"]))
            if status["build"] != 61469031:
                raise RuntimeError("Unexpected editor build")
            timings = {} if entry["take"] else {"project_s": 0.0}
            for line in remote(
                entry, USER + ["tail", "-40", "/home/ue4/studio.log"]
            ).splitlines():
                if not line.startswith("{"):
                    continue
                record = json.loads(line)
                if entry["take"] and record.get("snapshot") == entry["take"]:
                    timings["project_s"] = record["elapsed_s"]
                if record.get("launched") is False:
                    timings["engine_s"] = record["elapsed_s"]
            if len(timings) != 2:
                raise RuntimeError("Missing restore record")
            if (HOME / entry["name"]).exists():
                raise InterruptedError("Cancelled")
            return dict(
                **timings,
                build=status["build"],
                editor_s=status["startup_s"],
                ready_s=time.time() - entry["started"],
            )
        print(
            json.dumps(
                {"phase": state, "elapsed_s": int(time.time() - entry["started"])}
            ),
            file=sys.stderr,
            flush=True,
        )
        time.sleep(10)
    raise TimeoutError("Studio startup exceeded lease allowance")


def close(entry, entries):
    with provider.defer_shutdown():
        found = [
            p
            for p in provider.pods()
            if p["name"] == entry["name"] or p["id"] == entry["id"]
        ]
        if found:
            identity(entry, provider.api("GET", path(entry)))
            provider.terminate(path(entry))
        if any(
            p["id"] == entry["id"] or p["name"] == entry["name"]
            for p in provider.pods()
        ):
            raise RuntimeError("Deletion unconfirmed. Retry stop")
        elapsed = time.time() - entry["started"]
        entry.update(
            status="terminated",
            elapsed_s=elapsed,
            estimated_usd=elapsed * (entry["rate"] + STORAGE) / 3600,
        )
        write(HOME / "pod-receipts.json", entries)
        return dict(
            status="terminated", elapsed_s=elapsed, estimated_usd=entry["estimated_usd"]
        )


def recover(entry, entries):
    """A lost create response may have left a live Pod. Never create again here."""
    matches = [p for p in provider.pods() if p["name"] == entry["name"]]
    if len(matches) != 1:
        raise RuntimeError("Need one exact Pod for the pending receipt")
    candidate = dict(entry, id=matches[0]["id"])
    pod = provider.api("GET", path(candidate))
    identity(candidate, pod)
    if not same_deadline(pod.get("stopAt"), entry["deadline"]) or pod["image"] != IMAGE:
        raise RuntimeError("Pending worker profile mismatch")
    entry.update(id=candidate["id"], status="allocated")
    write(HOME / "pod-receipts.json", entries)


def start(args, entries):
    with provider.allocation_lock():
        return allocate(args, entries)


def allocate(args, entries):
    if getattr(args, "blank", False) == (args.take is not None):
        raise ValueError("Supply exactly one of --blank and --take")
    if args.take is not None and not re.fullmatch("[a-f0-9]{64}", args.take):
        raise ValueError("Expected snapshot digest")
    if not re.fullmatch("[a-zA-Z0-9_-]+", args.volume):
        raise ValueError("Expected private volume ID")
    if not 900 <= args.max_seconds <= 3600 or not 60 <= args.idle_timeout <= 900:
        raise ValueError("Lease must be 900-3600s and idle limit 60-900s")
    if (
        any(e["status"] != "terminated" and not provider.rejected(e) for e in entries)
        or provider.pods()
    ):
        raise RuntimeError("Resolve outstanding studio leases first")
    if provider.api("GET", "global-volumes/" + args.volume)["id"] != args.volume:
        raise ValueError("Unknown global volume")
    plan = quote(args)
    spent = sum(max(e["reserved_usd"], e.get("billed_usd", 0)) for e in entries)
    amount = provider.reserve(args, plan, spent, storage=STORAGE)
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / "worker.zip"
        sha = bundle(target, worker=True)["sha256"]
        data = target.read_bytes()
    now = int(time.time())
    expires = now + args.max_seconds
    entry = dict(
        name="studio-ue-" + uuid.uuid4().hex[:16],
        started=now,
        status="pending",
        expires=expires,
        deadline=datetime.fromtimestamp(expires, timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        ),
        volume=args.volume,
        take=args.take,
        rate=plan["gpu_usd_h"],
        model=plan["model"],
        locations=plan["eligible"],
        ceiling=args.max_hourly_usd,
        reserved_usd=amount,
    )
    request = body(args, entry, sha)
    ledger = HOME / "pod-receipts.json"
    try:
        with provider.defer_shutdown():
            entries.append(entry)
            write(ledger, entries)
            print(
                json.dumps({"lease": entry["name"], "reserved_usd": amount}),
                file=sys.stderr,
                flush=True,
            )
            try:
                reply = provider.api("POST", "pods", request)
            except provider.ProviderError as exc:
                if exc.status in (400, 401, 402, 403, 404, 422, 429):
                    entry.update(
                        status="rejected", reserved_usd=0, http_status=exc.status
                    )
                    write(ledger, entries)
                raise
            entry["id"] = reply["id"]
            path(entry)
            entry["status"] = "allocated"
            write(ledger, entries)
        check(entry)
        timings = boot(entry, data)
        check(entry)
        entry.update(status="ready", **timings)
        write(ledger, entries)
        return dict(name=entry["name"], deadline=entry["deadline"], **timings)
    except BaseException:
        if entry.get("id"):
            close(entry, entries)
        raise
    finally:
        (HOME / entry["name"]).unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.set_defaults(gpu="4090")
    sub = parser.add_subparsers(dest="op", required=True)
    p = sub.add_parser("start")
    for action in (p, sub.add_parser("quote")):
        action.add_argument("--max-seconds", type=int, default=1800)
        action.add_argument(
            "--data-center",
            action="append",
            help="Repeat to limit placement to selected Runpod locations",
        )
    p.add_argument("--volume", required=True)
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument("--take")
    source.add_argument("--blank", action="store_true")
    p.add_argument("--idle-timeout", type=int, default=600)
    for field in ("budget-usd", "project-budget-usd", "max-hourly-usd"):
        p.add_argument("--" + field, type=float, required=True)
    p.add_argument("--authorize-spend", action="store_true", required=True)
    action = sub.add_parser(
        "perform", help="Upload only the approved Beacon FBX and stage both readings"
    )
    action.add_argument("file", type=Path)
    action.add_argument("--sha256", required=True)
    action.add_argument(
        "--step",
        action="store_true",
        help="Check the step export against its local source.json",
    )
    action.add_argument("--allow-upload", action="store_true", required=True)
    shot = sub.add_parser(
        "dialogue", help="Render one HD interval from an approved stage and rig"
    )
    shot.add_argument("stage", type=Path)
    shot.add_argument("--stage-sha256", required=True)
    shot.add_argument(
        "--cast", type=Path, help="Upload Beacon.fbx on the first shot only"
    )
    shot.add_argument(
        "--sha256", required=True, help="Expected FBX digest on every shot"
    )
    shot.add_argument("--clip-start", type=int, required=True)
    shot.add_argument("--degrees", type=float, default=0)
    shot.add_argument("--bounds", type=int, nargs=2, default=[0, ARC_FRAMES])
    shot.add_argument("--allow-upload", action="store_true", required=True)
    sub.add_parser("review").add_argument("stage", type=Path)
    choose = sub.add_parser("select")
    choose.add_argument("report", type=Path)
    choose.add_argument(
        "--light", required=True, choices=["reference", "blueHour", "gold"]
    )
    choose.add_argument(
        "--view", required=True, choices=[f"view{i}" for i in range(1, 7)]
    )
    choose.add_argument("--degrees", type=float, required=True)
    choose.add_argument("--reason", required=True)
    sub.add_parser("publish").add_argument("journal", type=Path)
    sub.add_parser("verify").add_argument("receipt", type=Path)
    sub.add_parser("render").add_argument("sequence")
    sub.add_parser("cancel").add_argument("name")
    release = sub.add_parser("resolve")
    release.add_argument("name")
    release.add_argument("--confirm-no-creation", action="store_true", required=True)
    for op in ("status", "stop", "inspect", "capture", "reconcile", "pods"):
        sub.add_parser(op)
    args = parser.parse_args()
    if args.op == "dialogue":
        scene, data = dialogue_inputs(args)
    if args.op == "perform":
        data = performer_source(args.file, args.sha256)
        scene = validate(read(EXAMPLE / ("step.json" if args.step else "beacon.json")))
        step_source = None
        if args.step:
            step_source = read(args.file.with_name("source.json"))["samples"]
            check_step.preflight(step_source, scene["Sensor"])
    if args.op == "review":
        scenes = stage_plan(read(args.stage))
    if args.op == "select":
        decision = choice(args)
    if args.op == "publish":
        decision = read(args.journal)
    if args.op == "verify":
        decision = read(args.receipt)
    if args.op in ("publish", "verify"):
        validate_decision(decision)
    HOME.mkdir(mode=0o700, parents=True, exist_ok=True)
    if args.op == "quote":
        return quote(args)
    if args.op == "reconcile":
        return provider.reconcile(HOME)
    if args.op == "pods":
        return provider.pods()
    if args.op == "resolve":
        return provider.resolve(HOME, args.name)
    ledger = HOME / "pod-receipts.json"
    if args.op == "cancel":
        if not re.fullmatch(r"studio-ue-[0-9a-f]{16}", args.name) or not any(
            e["name"] == args.name and e["status"] in ("pending", "allocated")
            for e in read(ledger)
        ):
            raise ValueError("Expected exact starting lease name")
        (HOME / args.name).touch()
        return dict(cancellation_requested=True)
    with lock(HOME / "pod.lock"):
        entries = read(ledger) if ledger.exists() else []
        if args.op == "start":
            return start(args, entries)
        active = [e for e in entries if e["status"] not in ("terminated", "rejected")]
        if not active:
            return dict(status="offline")
        if len(active) != 1:
            raise RuntimeError(
                "Unresolved allocation. Check receipt and provider before retry"
            )
        entry = active[0]
        if not entry.get("id"):
            if args.op != "stop" or entry["status"] != "pending":
                raise RuntimeError(
                    "Unresolved allocation. Check receipt and provider before retry"
                )
            recover(entry, entries)
        if args.op == "stop":
            return close(entry, entries)
        if args.op == "status" and not any(
            p["id"] == entry["id"] for p in provider.pods()
        ):
            return dict(
                status="absent",
                hint="Run stop to verify deletion and close the receipt",
            )
        if args.op in ("review", "select", "publish", "perform", "dialogue"):
            if entry["take"] is not None:
                raise ValueError("Authoring requires a blank lease")
            if args.op in ("select", "publish") and decision["lease"] != entry["name"]:
                raise ValueError("Selection belongs to another lease")
        if args.op == "verify" and (
            not entry["take"] or entry["take"] != decision["snapshot"]
        ):
            raise ValueError("Restore the selected snapshot first")
        check(entry)
        if args.op == "dialogue":
            return dialogue_shot(entry, args, scene, data)
        if args.op == "perform":
            return perform(entry, data, args.sha256, scene, step_source=step_source)
        if args.op == "review":
            return review(entry, scenes)
        if args.op == "select":
            return select(entry, decision)
        if args.op == "publish":
            return publish_take(entry, decision)
        if args.op == "verify":
            verify_state(job_result(entry, ["inspect"]), decision)
            return dict(verified=entry["take"], arc=decision["arc"])
        if args.op in ("capture", "render"):
            return media(entry, getattr(args, "sequence", None))
        return json.loads(remote(entry, USER + STUDIO + [args.op]))


if __name__ == "__main__":

    def interrupt(*_):
        raise KeyboardInterrupt

    for sig in (signal.SIGTERM, getattr(signal, "SIGHUP", signal.SIGTERM)):
        signal.signal(sig, interrupt)
    try:
        print(json.dumps(main()))
    except (Exception, KeyboardInterrupt) as exc:
        hint = "Check studio receipts and Runpod status before retrying"
        if type(exc) in (
            RuntimeError,
            ValueError,
            provider.ProviderError,
            InterruptedError,
            TimeoutError,
        ):
            hint = str(exc)
        print(json.dumps(dict(error=type(exc).__name__, hint=hint)))
        sys.exit(1)
