"""Restore a private take on one bounded Runpod worker. No inbound ports."""

import argparse
import base64
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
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
            args.take,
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


def media(entry, sequence=None):
    """Run a bounded job beyond the provider command timeout, then fetch verified chunks."""
    if sequence is not None and not re.fullmatch("Arc_[0-9a-f]{10}", sequence):
        raise ValueError("Expected a generated Arc name")
    args = ["render", sequence] if sequence else ["capture"]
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
        raise TimeoutError("No media before deadline")
    result = json.loads(raw)
    if not result.get("ok"):
        raise RuntimeError("Stage capture failed")
    file = result["video" if sequence else "png"]
    suffix = r"/studio\.mp4" if sequence else r"\.png"
    if not re.fullmatch(
        r"/home/ue4/film/Saved/Studio/[a-f0-9]{32}/[a-f0-9]{32}" + suffix, file
    ):
        raise ValueError("Unexpected output path")
    sha = remote(entry, USER + ["sha256sum", file]).split()[0]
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
    if (
        len(data) != size
        or hashlib.sha256(data).hexdigest() != sha
        or result.get("sha256", sha) != sha
    ):
        raise ValueError("Media digest mismatch")
    dest = HOME / (uuid.uuid4().hex + Path(file).suffix)
    with dest.open("xb") as f:
        f.write(data)
    return dict(file=str(dest), sha256=sha, elapsed_s=result["elapsed_s"])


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
            timings = {}
            for line in remote(
                entry, USER + ["tail", "-40", "/home/ue4/studio.log"]
            ).splitlines():
                if not line.startswith("{"):
                    continue
                record = json.loads(line)
                if record.get("snapshot") == entry["take"]:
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
    if not re.fullmatch("[a-zA-Z0-9_-]+", args.volume) or not re.fullmatch(
        "[a-f0-9]{64}", args.take
    ):
        raise ValueError("Expected private volume ID and snapshot digest")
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
    p.add_argument("--take", required=True)
    p.add_argument("--idle-timeout", type=int, default=600)
    for field in ("budget-usd", "project-budget-usd", "max-hourly-usd"):
        p.add_argument("--" + field, type=float, required=True)
    p.add_argument("--authorize-spend", action="store_true", required=True)
    sub.add_parser("render").add_argument("sequence")
    sub.add_parser("cancel").add_argument("name")
    release = sub.add_parser("resolve")
    release.add_argument("name")
    release.add_argument("--confirm-no-creation", action="store_true", required=True)
    for op in ("status", "stop", "inspect", "capture", "reconcile", "pods"):
        sub.add_parser(op)
    args = parser.parse_args()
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
        check(entry)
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
