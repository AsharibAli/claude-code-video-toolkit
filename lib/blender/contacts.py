"""Measure prop contact on evaluated geometry inside Blender, in scene units."""

from mathutils.bvhtree import BVHTree


def geometry(obj, depsgraph):
    """Snapshot world coordinates and polygons, including modifiers and bevelled curves."""
    evaluated = obj.evaluated_get(depsgraph)
    mesh = evaluated.to_mesh()
    if mesh is None:
        raise ValueError(f"{obj.name} has no mesh")
    try:
        matrix = evaluated.matrix_world
        polygons = [list(face.vertices) for face in mesh.polygons]
        # Mirroring a hand or prop reverses world-space winding.
        if matrix.is_negative:
            for polygon in polygons:
                polygon.reverse()
        return [matrix @ vert.co for vert in mesh.vertices], polygons
    finally:
        evaluated.to_mesh_clear()


class Surface:
    """One evaluated target at one frame. Rebuild after changing the scene."""

    def __init__(self, obj, depsgraph):
        points, polygons = geometry(obj, depsgraph)
        if not polygons:
            raise ValueError(f"{obj.name} has no faces")
        self.tree = BVHTree.FromPolygons(points, polygons)

    def measure(self, points):
        """Return nearest absolute gap and deepest inward sample.

        Depth uses local face normals. Only interpret the sign on consistently
        oriented surfaces near the intended contact patch. A thin crossing
        between sampled vertices can be missed.
        """
        gap = float("inf")
        depth = 0.0
        for point in points:
            hit, normal, _, distance = self.tree.find_nearest(point)
            if hit is None:
                raise ValueError("No nearest surface")
            gap = min(gap, distance)
            depth = max(depth, (hit - point).dot(normal))
        if gap == float("inf"):
            raise ValueError("Provide at least one sample")
        return {"gap": gap, "depth": depth}


def relative_drift(prop_matrix, current, anchor):
    """Distance from an expected prop-local anchor, expressed in world units.

    Pass the current evaluated prop matrix, the current world point and the
    prop-local point recorded at first contact. Use a stable landmark, since
    a nearest vertex can change identity between frames.
    """
    return (current - prop_matrix @ anchor).length
