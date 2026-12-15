"""Portable, closed scene vocabulary. Coordinates in centimetres, +Z up."""

import math
import re

# The example has one fixed shot profile shared by editor, controller and QC.
ARC_FPS = 30
ARC_FRAMES = 150


def number(value, lo, hi):
    if type(value) not in (int, float) or not lo <= value <= hi:
        raise ValueError(f"Expected a number in [{lo}, {hi}]")
    return value


def name(value):
    if not isinstance(value, str) or not re.fullmatch(
        "[A-Za-z][A-Za-z0-9_]{0,47}", value
    ):
        raise ValueError("Use a short identifier beginning with a letter")
    return value


def validate(scene):
    if not isinstance(scene, dict) or not 1 <= len(scene) <= 64:
        raise ValueError("Expected 1 to 64 actors")
    for label, actor in scene.items():
        name(label)
        if not isinstance(actor, dict):
            raise ValueError("Expected actor object")
        kind = actor.get("type")
        fields = {
            "camera": {"target", "lens"},
            "light": {"intensity", "color"},
            "cube": {"scale"},
            "cylinder": {"scale"},
            "sphere": {"scale"},
            "product": {"scale"},
        }
        if kind not in fields or set(actor) != {"type", "position"} | fields[kind]:
            raise ValueError("Check actor type and required properties")
        for key in fields[kind] | {"position"}:
            value = actor[key]
            if key == "lens":
                number(value, 10, 200)
            elif key == "intensity":
                number(value, 0, 1000000)
            else:
                if not isinstance(value, list) or len(value) != 3:
                    raise ValueError("Expected a three component vector")
                for v in value:
                    number(
                        v,
                        *{"scale": (0.001, 100), "color": (0, 1)}.get(
                            key, (-100000, 100000)
                        ),
                    )
        if kind == "camera" and actor["target"] == actor["position"]:
            raise ValueError("Camera cannot target its own position")
    return scene


def camera(angle, lens=50, height=95, radius=260):
    a = math.radians(angle)
    return dict(
        type="camera",
        position=[-radius * math.cos(a), radius * math.sin(a), height],
        target=[0, 0, 50],
        lens=lens,
    )


def selected_view(start, frame, degrees):
    """Orbit the selected target without changing height, focus distance or lens."""
    number(degrees, -45, 45)
    number(frame, 0, ARC_FRAMES - 1)
    if not frame:
        return start
    t = frame / (ARC_FRAMES - 1)
    angle = math.radians(degrees) * t * t * (3 - 2 * t)
    x, y, z = start["position"]
    cx, cy, _ = start["target"]
    c, s = math.cos(angle), math.sin(angle)
    return dict(
        start,
        position=[
            cx + (x - cx) * c - (y - cy) * s,
            cy + (x - cx) * s + (y - cy) * c,
            z,
        ],
    )
