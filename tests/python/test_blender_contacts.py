"""Integration checks with factory Blender geometry. No rendering required."""

import shutil
import subprocess
import unittest
from pathlib import Path


@unittest.skipUnless(shutil.which("blender"), "Blender required")
class ContactTest(unittest.TestCase):
    def test_flared_grip(self):
        fixture = Path(__file__).resolve().parents[1] / "fixtures/blender-contacts/flared_grip.py"
        self.run_blender(fixture.read_text(encoding="utf-8"))

    def test_swivel_moves_wrist_and_fingers_together(self):
        self.run_blender("""
import math
import sys
import unittest
from mathutils import Quaternion, Vector
sys.path.insert(0, "lib/blender")
from contacts import swivel_grip

case = unittest.TestCase()
x, y, z = (Vector(axis) for axis in ((1,0,0), (0,1,0), (0,0,1)))
centre = Vector((3, -2, 4))
base = Quaternion(y, .7)
axis = base @ z
start = centre + base @ (2*x + z)
wrist, pose = swivel_grip(start, base, centre, axis * 3, math.pi / 2)
case.assertLess((wrist - centre - base @ (2*y + z)).length, 1e-5)
# A pad one unit inward stays on the cylinder and turns with the hand.
case.assertLess((wrist - pose @ x - centre - base @ (y + z)).length, 1e-5)
for direction, angle in ((z-z, 1), (z, math.nan)):
    with case.assertRaises(ValueError):
        swivel_grip(start, base, centre, direction, angle)
print("contact checks passed")
""")

    def test_hand_orientation(self):
        self.run_blender("""
import sys
import unittest
from mathutils import Matrix, Vector
sys.path.insert(0, "lib/blender")
from contacts import check_hand

case = unittest.TestCase()
x, y, z = (Vector(axis) for axis in ((1,0,0), (0,1,0), (0,0,1)))
rot = Matrix.Rotation(1.9, 3, "Y")
for side, across in (("left", x), ("right", -x)):
    nail = across - y
    check_hand(side, z, y, across, nail, contact_normal=across)
    check_hand(side, rot @ z, rot @ y, rot @ across, rot @ nail, contact_normal=rot @ across)
    with case.assertRaisesRegex(ValueError, "handedness"):
        check_hand(side, z, y, -across, -across-y)
    with case.assertRaisesRegex(ValueError, "towards index"):
        check_hand(side, z, y, across, -across-y)
    with case.assertRaisesRegex(ValueError, "away from palm"):
        check_hand(side, z, y, across, across+y)
    with case.assertRaisesRegex(ValueError, "away from prop"):
        check_hand(side, z, y, across, nail, contact_normal=-across)
    with case.assertRaisesRegex(ValueError, "Invalid"):
        check_hand(side, z, y, across, x-x)
print("contact checks passed")
""")

    def test_evaluated_surface_and_moving_anchor(self):
        self.run_blender("""
import bpy
import sys
import unittest
from mathutils import Vector
sys.path.insert(0, "lib/blender")
from contacts import Surface, geometry, relative_drift

case = unittest.TestCase()
cube = bpy.data.objects["Cube"]
cube.scale = (2, 1, 1)
cube.location.x = 5
cube.modifiers.new("Smooth", "SUBSURF").levels = 1
dg = bpy.context.evaluated_depsgraph_get()
points, faces = geometry(cube, dg)
case.assertGreater(len(points), 8)
case.assertGreater(len(faces), 6)
cube.modifiers.clear()
dg.update()
surface = Surface(cube, dg)
result = surface.measure([Vector((7.25, 0, 0)), Vector((6.6, 0, 0))])
case.assertAlmostEqual(result["gap"], .25, places=5)
case.assertAlmostEqual(result["depth"], .4, places=5)
with case.assertRaises(ValueError):
    surface.measure([])
cube.scale.y = -1
dg.update()
mirrored = Surface(cube, dg).measure([Vector((6.6, 0, 0))])
case.assertAlmostEqual(mirrored["depth"], .4, places=5)
anchor = cube.matrix_world.inverted() @ Vector((7, 0, 0))
cube.rotation_euler.z = 1.570796327
cube.location.z = 4
dg.update()
case.assertAlmostEqual(relative_drift(cube.matrix_world, Vector((5, 2, 4)), anchor), 0, places=5)
case.assertAlmostEqual(relative_drift(cube.matrix_world, Vector((5, 2, 3)), anchor), 1, places=5)
bpy.ops.curve.primitive_bezier_circle_add()
ring = bpy.context.object
ring.data.bevel_depth = .1
dg.update()
handle = Surface(ring, dg)
case.assertAlmostEqual(handle.measure([Vector((1, 0, .3))])["gap"], .2, places=3)
print("contact checks passed")
""")

    def run_blender(self, script):
        result = subprocess.run(
            [
                "blender",
                "-b",
                "--factory-startup",
                "--disable-autoexec",
                "-t",
                "2",
                "--python-exit-code",
                "1",
                "--python-expr",
                script,
            ],
            check=False,
            cwd=Path(__file__).resolve().parents[2],
            capture_output=True,
            text=True,
            timeout=90,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("contact checks passed", result.stdout)
