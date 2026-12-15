"""Optional fitted left hand calibration for a kitchen pickup and release."""

import math

import bpy
import numpy as np
from mathutils import Quaternion, Vector

import kit
from acting import _ease
from timeline import SpecError


def _numbers(values, count):
    return (isinstance(values, list) and len(values) == count
            and all(type(x) in (float, int) and math.isfinite(x) for x in values))


def validate(profile):
    """Reject partial calibrations before changing the action."""
    fields = {"curl", "path", "frames", "align_pickup", "fold", "ring_tip", "free_hand", "initial_curl"}
    if not isinstance(profile, dict) or set(profile) - fields:
        raise SpecError("mug.grip expects a calibration object with known fields")
    curl = profile.get("curl")
    if (not isinstance(curl, dict) or not curl or set(curl) - {"thumb", "index", "middle", "ring", "little"}
            or not all(_numbers(pair, 2) for pair in curl.values())):
        raise SpecError("mug.grip.curl needs two angles per named finger")
    if "initial_curl" in profile:
        initial = profile["initial_curl"]
        if (not isinstance(initial, dict) or not initial or set(initial) - set(curl)
                or not all(_numbers(pair, 2) for pair in initial.values())):
            raise SpecError("mug.grip.initial_curl needs two angles per calibrated finger")
    frames = profile.get("frames")
    required = {"span", "close", "open", "delay", "retreat"}
    if (not isinstance(frames, dict) or set(frames) - {"release_span"} != required
            or any(type(x) != int or x < 1 for x in frames.values())
            or frames["span"] <= 4 or frames.get("release_span", frames["span"]) <= 4):
        raise SpecError("mug.grip.frames needs positive span, close, open, delay and retreat. Both spans must exceed four.")
    if not _numbers(profile.get("path"), 3):
        raise SpecError("mug.grip.path needs three offsets in metres")
    if not isinstance(profile.get("align_pickup", False), bool):
        raise SpecError("mug.grip.align_pickup must be a boolean")
    if "free_hand" in profile:
        free = profile["free_hand"]
        if (not isinstance(free, list) or len(free) < 2
                or not all(_numbers(key, 4) and type(key[0]) is int for key in free)
                or any(a[0] >= b[0] for a, b in zip(free, free[1:]))
                or any(free[0][1:] + free[-1][1:])):
            raise SpecError("mug.grip.free_hand needs increasing frame and XYZ keys starting and ending at zero offset")
    if "fold" in profile:
        fold = profile["fold"]
        if ("little" not in curl or not isinstance(fold, dict)
                or set(fold) != {"curl", "axis", "swing", "twist", "low", "lift"}
                or not _numbers(fold["curl"], 2) or not _numbers(fold["axis"], 3)
                or not any(fold["axis"])
                or not _numbers([fold[k] for k in ("swing", "twist", "low", "lift")], 4)
                or fold["lift"] <= 0):
            raise SpecError("mug.grip.fold needs a little finger, curl, nonzero axis, swing, twist, low and positive lift")
    if "ring_tip" in profile:
        knots = profile["ring_tip"]
        if ("ring" not in curl or not isinstance(knots, list) or len(knots) < 2
                or not all(_numbers(pair, 2) for pair in knots)
                or any(a[0] >= b[0] for a, b in zip(knots, knots[1:]))):
            raise SpecError("mug.grip.ring_tip needs a ring finger and pairs in increasing tilt order")


def _turn(q, degrees):
    return q @ Quaternion(q.axis, math.radians(degrees))


def _closed(profile, base, tilt, height):
    pose = {}
    for finger, (root, tip) in profile["curl"].items():
        if finger == "ring" and "ring_tip" in profile:
            turns, corrections = zip(*profile["ring_tip"])
            tip += float(np.interp(tilt, turns, corrections))
        a, b = base[finger]
        first, second = _turn(a, root), _turn(b, tip)
        if finger == "little" and "fold" in profile:
            fold = profile["fold"]
            bend, end = fold["curl"]
            tucked = _turn(a, bend) @ Quaternion(fold["axis"], math.radians(fold["swing"]))
            tucked @= Quaternion((0, 1, 0), math.radians(fold["twist"]))
            share = _ease((height - fold["low"]) / fold["lift"])
            first = tucked.slerp(first, share)
            second = _turn(b, end).slerp(second, share)
        pose[finger] = first, second
    return pose


def calibrate(rig, targets, cup, table, events, profile):
    """Sample the original action first. Only the free wrist target gets an offset."""
    validate(profile)
    scene = bpy.context.scene
    target = targets[1]
    events = [e for e in events if e["kind"] in ("pick_up", "put_down")]
    times = {e["kind"]: e["frame"] for e in events}
    if (len(events) != 2 or set(times) != {"pick_up", "put_down"} or cup.parent_bone != "hand.L"
            or cup.parent != rig or "ring.a.L" not in rig.pose.bones):
        raise SpecError("mug.grip requires one left pickup and release on a fitted hand")
    pickup, release = times["pick_up"], times["put_down"]
    timing = profile["frames"]
    pickup_span = timing["span"]
    release_span = timing.get("release_span", pickup_span)
    close, opening = timing["close"], timing["open"]
    delay, retreat = timing["delay"], timing["retreat"]
    if (pickup - close < scene.frame_start or release + opening > scene.frame_end or pickup + 1 > scene.frame_end
            or (release < pickup and pickup - release <= max(close + opening, 3 * max(pickup_span, release_span)))
            or (release > pickup and release <= pickup + 1)
            or ("release_span" in timing and release + math.ceil(1.2 * release_span) > scene.frame_end)):
        raise SpecError("mug.grip needs room for the approach and withdrawal")
    if "free_hand" in profile:
        free = profile["free_hand"]
        if free[0][0] < scene.frame_start or free[-1][0] > scene.frame_end:
            raise SpecError("mug.grip.free_hand keys must lie within the scene")
    wrist = rig.pose.bones["hand.L"]
    pour = next(child for child in cup.children if child.name.endswith("_pour"))
    bones = {d: [rig.pose.bones[f"{d}.{part}.L"] for part in "ab"] for d in profile["curl"]}

    def read():
        return {d: tuple(b.rotation_quaternion.copy() for b in pair) for d, pair in bones.items()}

    frame, sub = scene.frame_current, scene.frame_subframe
    if "initial_curl" in profile:
        if release < pickup or pickup - close <= scene.frame_start:
            raise SpecError("mug.grip.initial_curl needs a free first frame before the approach")
        scene.frame_set(scene.frame_start)
        for d, angles in profile["initial_curl"].items():
            for bone, angle in zip(bones[d], angles):
                kit.key(bone, "rotation_quaternion", scene.frame_start, _turn(bone.rotation_quaternion, angle))
    scene.frame_set(pickup + 1)
    base = read()
    rest_z = table.location.z

    def closed():
        return _closed(profile, base, math.degrees(pour.rotation_euler.x), pour.matrix_world.translation.z - rest_z)

    # Store the wrist relative to the upright mug at each end of the hold.
    anchors = {}
    for event, free in ((pickup, pickup - close), (release, release + opening)):
        scene.frame_set(event)
        lock = pour.matrix_world.inverted() @ rig.matrix_world @ wrist.matrix
        grip = closed()
        scene.frame_set(free)
        anchors[event] = lock, grip, read(), abs(free - event)

    poses, offsets = {}, {pickup - .5: Vector(), release + .5: Vector()}
    for f in range(scene.frame_start, scene.frame_end + 1):
        scene.frame_set(f)
        if cup.scale.x > .5:
            poses[f] = closed()
            continue
        event = min(anchors, key=lambda k: abs(k - f))
        span = pickup_span if event == pickup else release_span
        t = abs(event - f)
        lock, grip, opened, duration = anchors[event]
        if t <= duration:
            u = _ease(t / duration)
            poses[f] = {d: tuple(a.slerp(b, u) for a, b in zip(grip[d], opened[d])) for d in bones}

        if t >= math.ceil(1.2 * span):
            if t == math.ceil(1.2 * span):
                offsets[f] = Vector()
            continue

        # Approach from the handle side, lifting the fingertips clear of the desk.
        m = table.matrix_world
        goal = m @ lock
        weight = 1 - _ease((t - 2) / (span - 2))
        loc = (rig.matrix_world @ wrist.head).lerp(goal.translation, weight)
        x, y, z = profile["path"]
        # Returning over a longer arc should not keep pushing the hand
        # along the handle once it has cleared the mug.
        outward = (min(pickup_span, span) + span) / 2
        x *= _ease((t - delay) / (.5 * outward)) * (1 - _ease((t - .6 * outward) / (.6 * outward)))
        y *= _ease(t / retreat) * (1 - _ease((t - 4) / (span - 4)))
        z *= _ease(t / 2) * (1 - _ease((t - 3) / 5))
        loc += m.to_3x3() @ Vector((x, y, z))
        inverse = target.parent.matrix_world.to_3x3().inverted()
        offset = inverse @ (loc - target.matrix_world.translation)
        if event == pickup and weight and profile.get("align_pickup"):
            # Let IK turn the forearm. Translate the grip back to the bar
            # instead of forcing the wrist through a rapid counterturn.
            target.delta_location = offset
            bpy.context.view_layer.update()
            turn = (rig.matrix_world @ wrist.matrix).to_quaternion() @ goal.to_quaternion().inverted()
            radius = m @ Vector((cup["handle"], 0, cup["hold_drop"])) - loc
            offset += inverse @ (weight * (radius - turn @ radius))
            target.delta_location = Vector()
        offsets[f] = offset

    for f, pose in poses.items():
        for d, angles in pose.items():
            for bone, q in zip(bones[d], angles):
                kit.key(bone, "rotation_quaternion", f, q)
                if f in anchors:
                    kit.key(bone, "rotation_quaternion", f + (.5 if f == release else -.5), q)
    for f, offset in sorted(offsets.items()):
        kit.key(target, "delta_location", f, offset)
    # The table mug moves linearly over its half frame. Easing here lets
    # the handle pass through a finger before the next whole frame.
    for curve in kit.fcurves(target):
        if curve.data_path == "delta_location":
            for point in curve.keyframe_points:
                if point.co.x in (pickup - 1, release + .5):
                    point.interpolation = "LINEAR"
            curve.update()
    for f, x, y, z in profile.get("free_hand", []):
        kit.key(targets[-1], "delta_location", f, (x, y, z))
    scene.frame_set(frame, subframe=sub)
