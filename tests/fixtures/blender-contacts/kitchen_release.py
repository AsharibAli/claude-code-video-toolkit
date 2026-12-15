"""Check the fitted kitchen hand between the two mug swaps in a compiled film."""

import json
import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib/blender"))
from contacts import Surface, fitted_fingers

scene = bpy.context.scene
body = scene.objects["mara_body"]
events = json.loads(Path(bpy.data.filepath).with_name("events.json").read_text())["events"]
start, end = [e["frame"] for e in events if e["kind"] in ("put_down", "pick_up")]
assert end > start + 1
patches = fitted_fingers(body, "left")
palm = body.vertex_groups["hand.L"].index
indices = [v.index for v in body.data.vertices if v.groups and max(v.groups, key=lambda g: g.weight).group == palm]
assert indices and len(patches) == 5

# The laptop hides much of this hand. Check the whole interval in world space.
for frame in range(start + 1, end):
    scene.frame_set(frame)
    graph = bpy.context.evaluated_depsgraph_get()
    mesh = body.evaluated_get(graph)
    points = [mesh.matrix_world @ mesh.data.vertices[i].co for i in indices]
    for patch in patches.values():
        points.extend(patch.points(graph))
    for name in ("cup_table_body", "desk_top", "lap_base", "lid"):
        hit = Surface(scene.objects[name], graph).measure(points)
        assert hit["depth"] < 0.0001, (frame, name, hit)
        if name == "desk_top" and frame == (start + end) // 2:
            assert hit["gap"] < 0.015, ("hand lifted off the desk", frame, hit)
