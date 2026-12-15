"""Adjacent frame diagnostics for evaluated Blender pose bones."""

import math


def joint_motion(context, rig, names, start, end):
    """Measure bend and parent-relative angular speed on an inclusive frame range.

    Bend compares the two bone axes (zero when straight). Speed includes twist,
    uses the shorter rotation and belongs to the interval ending at this frame.
    Supply child bone names. Use rigid bones without shear or changing scale.
    """
    names = (names,) if isinstance(names, str) else tuple(dict.fromkeys(names))
    if not names or start >= end:
        raise ValueError("Provide child bones and at least two consecutive frames")
    scene = context.scene
    fps = scene.render.fps / scene.render.fps_base
    original = scene.frame_current, scene.frame_subframe
    previous = {}
    rows = []
    try:
        for frame in range(start, end + 1):
            scene.frame_set(frame)
            bones = rig.evaluated_get(context.evaluated_depsgraph_get()).pose.bones
            for name in names:
                child = bones.get(name)
                if child is None or child.parent is None:
                    raise ValueError(f"Expected a child pose bone named {name!r}")
                parent = child.parent
                bend = math.degrees(parent.vector.angle(child.vector))
                rotation = parent.matrix.to_quaternion().inverted() @ child.matrix.to_quaternion()
                speed = None
                if frame > start:
                    delta = previous[name].rotation_difference(rotation)
                    # q and -q represent the same pose, including at a wrap through 180.
                    angle = 2 * math.atan2(math.hypot(delta.x, delta.y, delta.z), abs(delta.w))
                    speed = math.degrees(angle) * fps
                previous[name] = rotation
                rows.append(dict(bone=name, frame=frame, bend_deg=bend, speed_deg_s=speed))
    finally:
        scene.frame_set(original[0], subframe=original[1])
    return rows
