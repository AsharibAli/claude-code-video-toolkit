# Does a hand really hold the handle?

**Observed in Blender 5.3.0 on macOS, Cycles CPU.** A close shot of a hand
taking a ceramic cup needed both a readable silhouette and a steady hold.
A centre line through each finger gave a quick first pose. It missed the
rounded ends of the handle and the change in finger thickness after subdivision.
The smallest finger cleared the handle by 0.0147 scene units even though the
centre line estimate was 0.0075. Adjusting the approach to clear the cup then
put that finger about 0.042 units inside the handle *before* the grasp.
A still at full grip missed the problem.

**Recommended.** Check the approach, closure, lift and hold separately.
Move the open fingers behind the handle before curling them. Once closed,
express the wrist pose in the cup's coordinate system and keep it there
through the lift. Inspect the shot from the render camera too. A thumb can
disappear behind a palm even when the joints are right.

Run this inside Blender with the toolkit root on the Python path. Supply the
object names and the first closed frame for the shot. Use a deforming mesh
with stable vertex order for the finger and a rigid prop.

```python
import bpy
from lib.blender.contacts import Surface, geometry, relative_drift

def inspect_grip(finger, handle, body, start, closed, end):
    scene = bpy.context.scene
    for frame in range(start, end + 1):
        scene.frame_set(frame)
        graph = bpy.context.evaluated_depsgraph_get()
        points, _ = geometry(finger, graph)
        grip = Surface(handle, graph).measure(points)
        cup = Surface(body, graph).measure(points)
        matrix = handle.evaluated_get(graph).matrix_world
        if frame == closed:
            anchors = [matrix.inverted() @ point for point in points]
        drift = None
        if frame >= closed:
            drift = max(relative_drift(matrix, point, anchor)
                        for point, anchor in zip(points, anchors, strict=True))
        print(frame, grip, cup, drift)
```

**Verified.** Run `uv run python -m unittest discover -s tests/python -p test_blender_contacts.py`
with Blender on PATH. The test measures a scaled and mirrored cube, an evaluated subdivision
modifier, a bevelled curve and a landmark on a moving prop. It skips without Blender.

The minimum sampled gap can be close to zero even with a deep crossing.
Check depth separately. It estimates inward distance using the nearest face
normal. Open ends, reversed normals and sparse sampling can mislead it.
Drift includes intentional deformation. All three distances use world scene
units. Set tolerances from the size of the contact patch and inspect any
outliers visually. These are diagnostics for a specific shot and supplement
the character checks for grip and tilt.
