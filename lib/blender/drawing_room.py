"""A drawing room at Christmas with a projector screen, where the room's own things show the talk (runs inside
Blender).

DrawingRoom: a third room with a board, and the first whose board is a screen. Panelled walls, a fireplace in a
chimney breast, a window on the night in the alcove to its left and bookshelves in the one to its right, a bay
window with the tree standing in it, a sofa, a sideboard, a tall clock. A projection screen on a tripod stands
out from the bookshelves and a projector on a stool throws a beam at it. What the room says of its screen is the
"drawing_room" entry of boards.py, and it answers as the fireside does (it is built on it), so the board camera,
the seated opening, the lights and the closer shots work as they do there.

Four things in the room can carry what a talk would otherwise put on the screen. Each is a key of the spec's
"set", and each takes "at": seconds into the clip that it starts (left out: there from the first frame;
false: not there yet):

    "cards":  {"items": [{"image" or "video": file, "title": "Cloud GPUs"}], "at": [1.0, 4.2, ...], "hold": 3}
              up to five cards on the mantel; each opens on its own second and its picture plays inside
    "faces":  {"people": [{"image": file, "label": "name"}], "last": "you?", "at": 2.0, "step": 0.18}
              a bauble on the tree for each face, lit a row at a time, and one more of gold with no face
    "chart":  {"data": [["Jan", 80], ...], "accent": ["Mar"], "at": 1.0, "step": 0.12}
              a stack of presents for each value, in a row on the rug, growing in turn; an accent's are gold
              and carry their number on a tag
    "frost":  {"lines": ["Show and tell", "github.com/..."], "font": file, "at": 1.0, "size": 0.085}
              words in the frost on the alcove window, a line at a time

Events: "card_open", "bauble_row", "present_drop", "frost_line", with the fireside's own.

The room is laid out from the screen (its plane is y = 0, the room in front of it at -y) in metres for a
presenter of 1.75 m, under one empty that is scaled by the presenter's height.
"""
from __future__ import annotations

import math
import random

import bmesh
import bpy

import boards
import fireside_look as look
from fireside import STRINGS, Fireside
from hall import boxes, cone, hang_board
from kit import R, box, color, cyl, empty, key, mat, media, mesh_obj, n, quad, sphere, text

D = bpy.data
DECLARED = boards.DECLARED["drawing_room"]

XL, XR = -5.5, 5.4
YB, YF = 1.1, -6.6          # the back wall, and the front one
HIGH = 3.15
BREAST = {"x": -1.75, "w": 2.2, "deep": 0.42}                 # the chimney breast on the back wall
FIRE = {"open": (1.0, 0.85), "mantel": 1.32}
WIN = {"x": -4.15, "w": 1.3, "z0": 0.9, "z1": 2.5}            # the window in the left alcove
BAY = {"x0": 3.2, "x1": 5.1, "deep": 0.85, "w": 1.45, "z0": 0.75, "z1": 2.55}
TREE = (4.15, YB + 0.05)
CARD = (0.30, 0.21)          # a card on the mantel, width and height
CHART = {"x0": -3.75, "y": -2.75, "pitch": 0.34, "box": 0.24, "high": 1.05}
PROJECTOR = (0.0, -3.3)      # on a stool this far along the screen from its middle, and out from it
FACE_R = 0.088               # a bauble with a face in it


def _blend(m, shadow=False):
    """A material whose alpha is drawn smooth, not as a pattern of dots (which would boil from frame to frame)."""
    if hasattr(m, "surface_render_method"):
        m.surface_render_method = "BLENDED"
    else:
        m.blend_method = "BLEND"
    if not shadow and hasattr(m, "use_transparent_shadow"):
        m.use_transparent_shadow = True
    return m


def _frame_of(seconds) -> int:
    return 1 + n(float(seconds) * 24)


def stack_heights(data, high: float = CHART["high"], unit: float = CHART["box"] * 0.8) -> list[list[float]]:
    """The boxes of each stack of a chart of presents, as heights from the floor up: whole boxes of `unit`,
    and a last one cut to what is left, so a stack's height is its value's share of `high` (the tallest).
    Never under a third of a box, so the smallest value is still a present."""
    top = max(v for _, v in data) or 1
    out = []
    for _, v in data:
        h = max(unit / 3, high * v / top)
        whole, rest = int(h // unit), h % unit
        parts = [unit] * whole
        if rest > unit / 3 or not parts:
            parts.append(max(rest, unit / 3))
        else:
            parts[-1] += rest
        out.append(parts)
    return out


def face_rows(count: int) -> list[int]:
    """How many baubles hang in each row of the tree, top row first: fewer where the tree is narrow, and no
    more rows than the faces need."""
    rows, shape = [], [3, 4, 4, 5]
    left = count
    while left > 0:
        room = shape[len(rows)] if len(rows) < len(shape) else shape[-1] + 1 + len(rows) - len(shape)
        rows.append(min(room, left))
        left -= rows[-1]
    return rows


class DrawingRoom(Fireside):
    SET_KEYS = ("dress", "kindle", "fire", "cards", "faces", "chart", "frost")
    FILE_KEYS = {"cards": "items", "faces": "people"}   # (lists of things with an "image" or a "video" in them)

    def __init__(self, palette: dict | None = None, walls: bool = True, door: dict | None = None,
                 board: dict | None = None, image=None, strength: float = 1.0, table: dict | None = None,
                 scale: float = 1.0, hall: dict | None = None, lights: str = "on", chair: dict | None = None,
                 stage: boards.Stage | None = None, dress: str | None = "christmas",
                 kindle: float | None = None, fire: dict | None = None, cards: dict | None = None,
                 faces: dict | None = None, chart: dict | None = None, frost: dict | None = None):
        if door:
            raise ValueError("a drawing_room has no door to come in by: start seated, or standing in the room")
        self.cards_cfg, self.faces_cfg, self.chart_cfg, self.frost_cfg = cards, faces, chart, frost
        stage = stage or boards.stage("drawing_room", {"board": board}, scale, None)
        super().__init__(look.palette(palette, "drawing_room"), walls, None, board, image, strength,
                         table if table is not None else False, scale, hall, lights, chair, stage, dress, kindle, fire)

    # ------------------------------------------------------------ the room
    def _panels_x(self, x0, x1, y, z0, z1, m, wide=0.62, gap=0.1):
        """Raised panels on a wall that faces the room (-y), from x0 to x1."""
        count = max(1, int((x1 - x0 - gap) // (wide + gap)))
        w = (x1 - x0 - gap * (count + 1)) / count
        return [((w, 0.02, z1 - z0), (x0 + gap + w / 2 + i * (w + gap), y - 0.008, (z0 + z1) / 2)) for i in range(count)], m

    def _panels_y(self, y0, y1, x, z0, z1, wide=0.62, gap=0.1):
        count = max(1, int((y1 - y0 - gap) // (wide + gap)))
        w = (y1 - y0 - gap * (count + 1)) / count
        return [((0.02, w, z1 - z0), (x, y0 + gap + w / 2 + i * (w + gap), (z0 + z1) / 2)) for i in range(count)]

    def _shell(self, M):
        r, p = self.root, self.p
        cx, cy = (XL + XR) / 2, (YB + YF) / 2
        box("floor", (XR - XL + 0.4, YB - YF + 2.4, 0.02), M["floor"], r, (cx, cy + 0.9, -0.01))
        box("ceiling", (XR - XL + 0.4, YB - YF + 2.4, 0.06), M["ceiling"], r, (cx, cy + 0.9, HIGH + 0.03))
        w0, w1 = WIN["x"] - WIN["w"] / 2, WIN["x"] + WIN["w"] / 2
        yb = YB + 0.05
        b0, b1, bd = BAY["x0"], BAY["x1"], BAY["deep"]
        g0, g1 = (b0 + b1) / 2 - BAY["w"] / 2, (b0 + b1) / 2 + BAY["w"] / 2
        boxes("wall_back", [((w0 - XL + 0.1, 0.1, HIGH), ((XL - 0.1 + w0) / 2, yb, HIGH / 2)),
                            ((b0 - w1, 0.1, HIGH), ((w1 + b0) / 2, yb, HIGH / 2)),
                            ((XR + 0.1 - b1, 0.1, HIGH), ((b1 + XR + 0.1) / 2, yb, HIGH / 2)),
                            ((WIN["w"], 0.1, WIN["z0"]), (WIN["x"], yb, WIN["z0"] / 2)),
                            ((WIN["w"], 0.1, HIGH - WIN["z1"]), (WIN["x"], yb, (HIGH + WIN["z1"]) / 2)),
                            # the bay: two cheeks, and a back wall round its window
                            ((0.1, bd, HIGH), (b0 - 0.05, YB + bd / 2 + 0.1, HIGH / 2)),
                            ((0.1, bd, HIGH), (b1 + 0.05, YB + bd / 2 + 0.1, HIGH / 2)),
                            ((g0 - b0, 0.1, HIGH), ((b0 + g0) / 2, YB + bd + 0.05, HIGH / 2)),
                            ((b1 - g1, 0.1, HIGH), ((g1 + b1) / 2, YB + bd + 0.05, HIGH / 2)),
                            ((BAY["w"], 0.1, BAY["z0"]), ((g0 + g1) / 2, YB + bd + 0.05, BAY["z0"] / 2)),
                            ((BAY["w"], 0.1, HIGH - BAY["z1"]), ((g0 + g1) / 2, YB + bd + 0.05, (HIGH + BAY["z1"]) / 2))],
              M["wall"]).parent = r
        box("wall_left", (0.1, YB - YF, HIGH), M["wall2"], r, (XL - 0.05, cy, HIGH / 2))
        box("wall_right", (0.1, YB - YF, HIGH), M["wall2"], r, (XR + 0.05, cy, HIGH / 2))
        box("wall_front", (XR - XL + 0.2, 0.1, HIGH), M["wall2"], r, (cx, YF - 0.05, HIGH / 2))
        # panelling: a dado of raised panels and tall ones over it, a rail between, a cornice under the ceiling
        panel = mat("panel", look.mix(p["wall"], "#FFFFFF", 0.07), 0.8)
        trim = mat("panel_rail", look.mix(p["wall"], "#000000", 0.18), 0.6)
        fl, fr = BREAST["x"] - BREAST["w"] / 2, BREAST["x"] + BREAST["w"] / 2
        parts = []
        for z0, z1 in ((0.2, 0.92), (1.12, 2.62)):
            parts += self._panels_y(YF, YB, XL + 0.004, z0, z1) + self._panels_y(YF, YB, XR - 0.004, z0, z1)
            parts += self._panels_x(XL, XR, YF + 0.012, z0, z1, None)[0]
            if z0 < 1:  # (under the window)
                parts += self._panels_x(XL, fl, YB, z0, min(z1, WIN["z0"] - 0.08), None)[0]
        boxes("panels", parts, panel, 0.008).parent = r
        rails = []
        for z, h, d in ((0.08, 0.16, 0.02), (1.02, 0.06, 0.03), (2.74, 0.05, 0.025), (HIGH - 0.07, 0.14, 0.07)):
            rails += [((d, YB - YF, h), (XL + d / 2, cy, z)), ((d, YB - YF, h), (XR - d / 2, cy, z)),
                      ((XR - XL, d, h), (cx, YF + d / 2, z))]
            if z < 1.1:
                rails.append(((fl - XL, d, h), ((XL + fl) / 2, YB - d / 2, z)))
            if z > 2.7:
                rails += [((fl - XL, d, h), ((XL + fl) / 2, YB - d / 2, z)), ((b0 - fr, d, h), ((fr + b0) / 2, YB - d / 2, z)),
                          ((XR - b1, d, h), ((b1 + XR) / 2, YB - d / 2, z))]
        boxes("rails", rails, trim, 0.006).parent = r
        # beams across the ceiling, front to back
        boxes("beams", [((0.16, YB - YF, 0.14), (x, cy, HIGH - 0.07)) for x in (-3.9, -1.75, 0.4, 2.55, 4.6)], M["wood"], 0.01).parent = r
        # a rug with a border and a medallion
        box("rug", (5.4, 3.3, 0.012), M["rug2"], r, (-1.0, -2.55, 0.006), bevel=0.004)
        box("rug_field", (5.0, 2.9, 0.006), M["rug"], r, (-1.0, -2.55, 0.0145))
        box("rug_inner", (4.3, 2.2, 0.004), M["rug2"], r, (-1.0, -2.55, 0.018))
        box("rug_centre", (4.15, 2.05, 0.004), M["rug"], r, (-1.0, -2.55, 0.021))

    def _hearth(self, M):
        r, fx, bw, deep = self.root, BREAST["x"], BREAST["w"], BREAST["deep"]
        ow, oh = FIRE["open"]
        y0, y1 = YB - deep, YB + 0.02
        ym = (y0 + y1) / 2
        pier = (bw - ow) / 2
        boxes("chimney_breast", [((pier, y1 - y0, HIGH), (fx - ow / 2 - pier / 2, ym, HIGH / 2)),
                                 ((pier, y1 - y0, HIGH), (fx + ow / 2 + pier / 2, ym, HIGH / 2)),
                                 ((ow, y1 - y0, HIGH - oh), (fx, ym, (HIGH + oh) / 2))], M["wall"]).parent = r
        boxes("firebox", [((ow + 0.04, 0.03, oh + 0.04), (fx, YB - 0.03, oh / 2)),
                          ((0.03, deep - 0.05, oh + 0.02), (fx - ow / 2 + 0.014, ym - 0.02, oh / 2)),
                          ((0.03, deep - 0.05, oh + 0.02), (fx + ow / 2 - 0.014, ym - 0.02, oh / 2)),
                          ((ow - 0.03, deep - 0.05, 0.03), (fx, ym - 0.02, oh + 0.004))], M["brick"]).parent = r
        box("hearth", (ow + 1.0, deep + 0.55, 0.05), M["stone"], r, (fx, YB - (deep + 0.55) / 2 - 0.02, 0.025), bevel=0.008)
        sw, sd = 0.24, 0.06
        for s in (-1, 1):
            box("surround", (sw, sd, oh + 0.02), M["stone"], r, (fx + s * (ow / 2 + sw / 2 - 0.012), y0 - sd / 2 + 0.01, (oh + 0.02) / 2 + 0.05),
                bevel=0.01)
            box("corbel", (0.14, 0.18, 0.16), M["stone"], r, (fx + s * (ow / 2 + sw / 2), y0 - 0.08, FIRE["mantel"] - 0.115), bevel=0.025)
        box("lintel", (ow + 2 * sw, sd, 0.32), M["stone"], r, (fx, y0 - sd / 2 + 0.01, oh + 0.05 + 0.02 + 0.16), bevel=0.01)
        self.mantel_w = bw - 0.12
        self.mantel = box("mantel", (self.mantel_w, 0.32, 0.07), M["paint"], r, (fx, y0 - 0.14, FIRE["mantel"]), bevel=0.012)
        self.mantel_at = (fx, y0 - 0.14, FIRE["mantel"] + 0.035)
        self.fire_at = (fx, ym - 0.03, 0.05)
        # a mirror in a gilt frame over the mantel: a dull one, that shows a warm room and no camera
        box("over_mantel", (1.2, 0.04, 0.9), M["brass"], r, (fx, y0 - 0.02, 2.2), bevel=0.02)
        box("over_mantel_glass", (1.04, 0.01, 0.74), mat("mirror", look.mix(self.p["wall"], "#C9B79A", 0.35), 0.25, 0.6), r,
            (fx, y0 - 0.043, 2.2))
        shade = mat("sconce_shade", (0.93, 0.85, 0.7), 0.7, emit=2.2 * self.glow, emit_color=color(self.p["lamp"]))
        for s in (-1, 1):
            x = fx + s * (bw / 2 - 0.22)
            cyl("sconce_arm", 0.012, 0.12, M["brass"], r, (x, y0 - 0.06, 1.95), (R(90), 0, 0))
            cyl("sconce_cup", 0.05, 0.02, M["brass"], r, (x, y0 - 0.12, 1.95), seg=20)
            cyl("sconce_shade", 0.08, 0.16, shade, r, (x, y0 - 0.12, 2.05), seg=28, smooth=True)
            self.lamps.add(0, self._lamp("sconce", "POINT", (x, y0 - 0.3, 2.1), 22, self.p["lamp"], 0.1, shadow=False))
        self.lamps.add(0, shade)

    def _sash(self, name, x, w, z0, z1, y, M, curtains=True, bars=True):
        r = self.root
        t, d = 0.07, 0.07
        parts = [((w + 2 * t, d, t), (x, y, z1 + t / 2 - 0.01)), ((w + 2 * t, d, t), (x, y, z0 - t / 2 + 0.01)),
                 ((t, d, z1 - z0), (x - w / 2 - t / 2 + 0.01, y, (z0 + z1) / 2)),
                 ((t, d, z1 - z0), (x + w / 2 + t / 2 - 0.01, y, (z0 + z1) / 2))]
        if bars:
            parts.append(((w, 0.04, 0.045), (x, y + 0.01, (z0 + z1) / 2)))
            parts += [((0.03, 0.03, z1 - z0), (x + dx, y + 0.01, (z0 + z1) / 2)) for dx in ((0,) if w < 1.4 else (-w / 6, w / 6))]
        boxes(name + "_frame", parts, M["paint"], 0.004).parent = r
        box(name + "_sill", (w + 0.3, 0.22, 0.04), M["paint"], r, (x, y - 0.1, z0 - 0.02), bevel=0.01)
        if curtains:
            for s in (-1, 1):
                folds = [((0.085, 0.07 + 0.02 * (i % 2), z1 + 0.1), (x + s * (w / 2 + 0.1 + 0.075 * i), y - 0.13 - 0.012 * (i % 2), (z1 + 0.1) / 2 + 0.03))
                         for i in range(5)]
                boxes(name + "_curtain", folds, M["curtain"], 0.03).parent = r
            cyl(name + "_pole", 0.018, w + 1.25, M["brass"], r, (x, y - 0.13, z1 + 0.2), (0, R(90), 0))

    def _window(self, M):
        """Two windows on the night: a sash in the alcove left of the fire (the one that frosts), and a wider one
        at the back of the bay, behind the tree."""
        # (one pane when words are to be drawn in its frost: a glazing bar went through the middle of every line)
        self._sash("window", WIN["x"], WIN["w"], WIN["z0"], WIN["z1"], YB + 0.02, M, bars=not (self.frost_cfg or {}).get("lines"))
        self.window_at = (WIN["x"], YB + 0.13, (WIN["z0"] + WIN["z1"]) / 2)
        bx = (BAY["x0"] + BAY["x1"]) / 2
        self._sash("bay", bx, BAY["w"], BAY["z0"], BAY["z1"], YB + BAY["deep"] + 0.02, M, curtains=False)
        self.bay_at = (bx, YB + BAY["deep"] + 0.13, (BAY["z0"] + BAY["z1"]) / 2)
        for s, x in ((-1, BAY["x0"] - 0.14), (1, BAY["x1"] + 0.14)):  # (the bay's curtains hang on the room's wall, either side)
            folds = [((0.085, 0.07 + 0.02 * (i % 2), 2.75), (x - s * 0.075 * i * 0, YB - 0.06 - 0.012 * (i % 2), 1.4)) for i in range(1)]
            folds = [((0.085, 0.08 + 0.02 * (i % 2), 2.75), (x + s * 0.08 * i, YB - 0.07 - 0.012 * (i % 2), 1.4)) for i in range(4)]
            boxes("bay_curtain", folds, M["curtain"], 0.03).parent = self.root
        cyl("bay_pole", 0.02, BAY["x1"] - BAY["x0"] + 1.0, M["brass"], self.root, (bx, YB - 0.07, 2.82), (0, R(90), 0))

    def _books(self, name, x0, x1, y, shelves, depth=0.2, seed=4):
        """Rows of books on shelves at the given heights, their spines to the room."""
        rng, books = random.Random(seed), self.p["book"]
        rows = {i: [] for i in range(len(books))}
        for z, room in shelves:
            x = x0 + 0.03
            while x < x1 - 0.08:
                wd, ht = rng.uniform(0.03, 0.065), rng.uniform(0.55, 0.92) * room
                if rng.random() < 0.08:
                    x += 0.1
                    continue
                rows[rng.randrange(len(books))].append(((wd, depth, ht), (x + wd / 2, y, z + ht / 2)))
                x += wd + 0.004
        for i, parts in rows.items():
            if parts:
                boxes(name, parts, mat(f"{name}{i}", books[i], 0.75), 0.003).parent = self.root

    def _furniture(self, M):
        """Bookshelves in the alcove right of the fire, a sofa and a tall clock on the left wall, a sideboard with
        a lamp on the right one, a standard lamp, pictures."""
        r, p = self.root, self.p
        # the bookshelves, floor to over head height, behind where the screen stands
        x0, x1 = BREAST["x"] + BREAST["w"] / 2 + 0.04, BAY["x0"] - 0.16
        bd, bh, yc = 0.34, 2.45, YB - 0.17
        levels = [0.12, 0.62, 1.06, 1.5, 1.94]
        parts = [((0.04, bd, bh), (x0 + 0.02, yc, bh / 2)), ((0.04, bd, bh), (x1 - 0.02, yc, bh / 2)),
                 ((0.04, bd, bh), ((x0 + x1) / 2, yc, bh / 2)), ((x1 - x0, bd + 0.04, 0.06), ((x0 + x1) / 2, yc, bh + 0.03)),
                 ((x1 - x0, bd, 0.12), ((x0 + x1) / 2, yc, 0.06))]
        parts += [((x1 - x0, bd, 0.03), ((x0 + x1) / 2, yc, z - 0.015)) for z in levels[1:]]
        boxes("bookcase", parts, M["wood"], 0.004).parent = r
        mid = (x0 + x1) / 2
        rooms = [(z, (levels[i + 1] if i + 1 < len(levels) else bh) - z - 0.04) for i, z in enumerate(levels)]
        self._books("books_l", x0 + 0.04, mid - 0.02, yc - 0.04, rooms, seed=4)
        self._books("books_r", mid + 0.02, x1 - 0.04, yc - 0.04, rooms, seed=11)
        # a sofa against the left wall, facing the room
        so = empty("sofa", r, (XL + 0.62, -3.7, 0), (0, 0, R(-90)))
        box("sofa_base", (2.0, 0.9, 0.3), M["chair"], so, (0, 0, 0.27), bevel=0.06)
        box("sofa_back", (2.0, 0.24, 0.6), M["chair"], so, (0, 0.36, 0.7), (R(-8), 0, 0), bevel=0.09)
        for s in (-1, 1):
            box("sofa_arm", (0.22, 0.9, 0.42), M["chair"], so, (s * 0.98, 0, 0.52), bevel=0.09)
            box("sofa_seat", (0.86, 0.66, 0.16), M["chair"], so, (s * 0.44, -0.08, 0.47), bevel=0.06)
            box("sofa_cushion", (0.4, 0.13, 0.38), M["cushion"], so, (s * 0.62, 0.2, 0.74), (R(-16), 0, R(8 * s)), bevel=0.055)
            for y in (-0.36, 0.36):
                cyl("sofa_foot", 0.03, 0.12, M["wood"], so, (s * 0.9, y, 0.06), seg=12)
        # a tall clock on the left wall, nearer the fire
        cx, cy = XL + 0.2, -0.9
        box("clock_case", (0.3, 0.42, 1.25), M["wood"], r, (cx, cy, 0.7), bevel=0.012)
        box("clock_hood", (0.34, 0.5, 0.52), M["wood"], r, (cx, cy, 1.6), bevel=0.02)
        box("clock_foot", (0.36, 0.5, 0.1), M["wood"], r, (cx, cy, 0.05), bevel=0.01)
        cyl("clock_face", 0.17, 0.012, M["paint"], r, (cx + 0.175, cy, 1.62), (0, R(90), 0), seg=32)
        cyl("clock_boss", 0.02, 0.02, M["brass"], r, (cx + 0.185, cy, 1.62), (0, R(90), 0), seg=12)
        for a, ln in ((35, 0.12), (-80, 0.085)):
            box("clock_hand", (0.004, 0.012, ln), M["metal"], r, (cx + 0.19, cy - math.sin(R(a)) * ln / 2, 1.62 + math.cos(R(a)) * ln / 2),
                (R(a), 0, 0))
        cyl("clock_bob", 0.06, 0.012, M["brass"], r, (cx + 0.155, cy, 0.62), (0, R(90), 0), seg=20)
        # a sideboard on the right wall with a table lamp, candles and a bowl
        sx, sy = XR - 0.27, -3.4
        box("sideboard", (0.46, 1.8, 0.82), M["wood"], r, (sx, sy, 0.47), bevel=0.012)
        for dy in (-0.45, 0.45):
            box("sideboard_door", (0.012, 0.78, 0.6), mat("sideboard_door", look.mix(p["wood"], "#FFFFFF", 0.06), 0.5), r,
                (sx - 0.233, sy + dy, 0.47), bevel=0.006)
            sphere("sideboard_knob", 0.016, M["brass"], r, (sx - 0.25, sy + dy * 0.12, 0.5), seg=10)
        for dy in (-0.8, 0.8):
            for dx in (-0.17, 0.17):
                cyl("sideboard_foot", 0.025, 0.06, M["wood"], r, (sx + dx, sy + dy, 0.03), seg=10)
        shade = mat("table_lamp_shade", (0.93, 0.85, 0.7), 0.7, emit=1.8 * self.glow, emit_color=color(p["lamp"]))
        cone("table_lamp_base", 0.07, 0.03, 0.26, M["brass"], r, (sx, sy - 0.55, 1.01))
        cone("table_lamp_shade", 0.17, 0.1, 0.22, shade, r, (sx, sy - 0.55, 1.26))
        self.lamps.add(0, shade)
        self.lamps.add(0, self._lamp("table_lamp", "POINT", (sx - 0.1, sy - 0.55, 1.3), 45, p["lamp"], 0.14, shadow=False))
        # a standard lamp by the sofa
        lx, ly = XL + 0.45, -2.25
        cyl("lamp_foot", 0.15, 0.025, M["brass"], r, (lx, ly, 0.0125), seg=32)
        cyl("lamp_pole", 0.013, 1.5, M["brass"], r, (lx, ly, 0.775))
        shade2 = mat("lamp_shade", (0.93, 0.85, 0.7), 0.7, emit=1.8 * self.glow, emit_color=color(p["lamp"]))
        cyl("lamp_shade", 0.21, 0.28, shade2, r, (lx, ly, 1.64), seg=40, smooth=True)
        self.lamps.add(0, shade2)
        self.lamps.add(0, self._lamp("lamp", "POINT", (lx, ly, 1.55), 70, p["lamp"], 0.18, shadow=False))
        # pictures in gilt frames on the side walls
        books = p["book"]
        paper = mat("picture_mount", (0.9, 0.87, 0.8), 0.8)
        for i, (wall_x, s, y, w, h) in enumerate(((XL, 1, -3.3, 0.7, 0.9), (XL, 1, -4.3, 0.55, 0.55), (XR, -1, -1.4, 0.8, 1.0),
                                                 (XR, -1, -3.0, 0.5, 0.65), (XR, -1, -3.8, 0.5, 0.65), (XR, -1, -5.2, 0.9, 0.7))):
            z = 1.95 if h > 0.6 else 1.85
            box("picture", (0.035, w, h), M["brass"], r, (wall_x + s * 0.018, y, z), bevel=0.008)
            box("picture_mount", (0.006, w - 0.07, h - 0.07), paper, r, (wall_x + s * 0.037, y, z))
            box("picture_art", (0.004, w - 0.2, h - 0.22), mat(f"picture_art{i}", books[i % len(books)], 0.8), r, (wall_x + s * 0.042, y, z))

    def _board(self, image, strength):
        """The screen: the picture on a panel in the screen's plane with a black border round it (hall.hang_board
        with no tray)."""
        blank = mat("screen", self.p["board"], 0.9, emit=0.25 * self.glow, emit_color=color(self.p["board"]))
        hang_board(self, self.stage.board, media("board_picture", image, strength) if image else blank, self.m["trim"],
                   tray=False)

    def _stand(self, M):
        """What the screen hangs on: a case along its top and a bar along its foot, a mast behind it from a tripod
        on the floor. And the projector: on a stool out in the room, below the board camera's view, with a lit
        lens and a faint beam to the screen's four corners."""
        b, k = self.stage.board, self.scale
        y0 = b.wall.at[1]
        mid = (b.s0 + b.s1) / 2
        dark = mat("screen_case", "#15171B", 0.5)
        parts = [((b.width + 0.2 * k, 0.07 * k, 0.07 * k), (mid, y0 + 0.02 * k, b.z1 + 0.1 * k)),
                 ((b.width + 0.16 * k, 0.03 * k, 0.03 * k), (mid, y0 + 0.02 * k, b.z0 - 0.085 * k)),
                 ((0.035 * k, 0.035 * k, b.z1 + 0.16 * k - 0.5 * k), (mid, y0 + 0.09 * k, (b.z1 + 0.16 * k + 0.5 * k) / 2))]
        self.stand = boxes("board_stand", parts, dark, 0.004 * k)
        for a in (90, 210, 330):
            dx, dy = math.cos(R(a)) * 0.55 * k, math.sin(R(a)) * 0.38 * k
            ln = math.sqrt(dx * dx + dy * dy + (0.55 * k) ** 2)
            leg = cyl("board_stand", 0.014 * k, ln, dark, None, (mid + dx / 2, y0 + 0.09 * k + dy / 2 + 0.1 * k, 0.275 * k))
            leg.rotation_euler = (0, math.atan2(math.hypot(dx, dy), 0.55 * k), math.atan2(dy, dx))
        self.behind = box("board_behind", (b.width, 0.2 * k, b.z1), dark, loc=(mid, y0 + 0.14 * k, b.z1 / 2))
        self.behind.hide_render = True
        if not self.walls:
            return
        r = self.root
        px, py = mid / k + PROJECTOR[0], y0 / k + PROJECTOR[1]
        cyl("stool_seat", 0.19, 0.035, M["wood"], r, (px, py, 0.72), seg=28)
        for a in (45, 135, 225, 315):
            leg = cyl("stool_leg", 0.016, 0.74, M["wood"], r, (px + math.cos(R(a)) * 0.15, py + math.sin(R(a)) * 0.15, 0.36), seg=10)
            leg.rotation_euler = (R(7) * math.sin(R(a)), -R(7) * math.cos(R(a)), 0)
        body = mat("projector", "#D8D2C4", 0.45)
        box("projector", (0.3, 0.34, 0.12), body, r, (px, py, 0.80), bevel=0.02)
        cyl("projector_lens", 0.045, 0.07, dark, r, (px, py + 0.19, 0.81), (R(90), 0, 0), seg=20)
        lens = mat("projector_light", (0, 0, 0), 0.3, emit=9 * self.glow, emit_color=(0.85, 0.9, 1.0))
        cyl("projector_glass", 0.034, 0.012, lens, r, (px, py + 0.228, 0.81), (R(90), 0, 0), seg=20)
        # the beam: four faint sheets from the lens to the screen's edges, a little brighter than the room
        beam = _blend(mat("projector_beam", (0, 0, 0), 1.0, emit=0.55 * self.glow, emit_color=(0.8, 0.86, 1.0)))
        beam.node_tree.nodes["Principled BSDF"].inputs["Alpha"].default_value = 0.035
        bm = bmesh.new()
        tip = bm.verts.new((px, py + 0.235, 0.81))
        corners = [bm.verts.new((s / k, y0 / k - 0.02, z / k)) for s, z in ((b.s0, b.z0), (b.s1, b.z0), (b.s1, b.z1), (b.s0, b.z1))]
        for i in range(4):
            bm.faces.new((tip, corners[i], corners[(i + 1) % 4]))
        ob = mesh_obj("projector_beam", bm, beam, r, smooth=False)
        ob.visible_shadow = False
        ob["see_through"] = True   # (the cameras' checks look through it: it is light, not a thing in the way)
        self.projector_at = (px, py, 0.81)

    def _chair(self):
        """The fireside's armchair and its switch on a table at the sitter's right hand, the switch 3 cm nearer
        the chair: where the fireside has it, Orla's fingertip stopped 1 cm short in this room's proof."""
        super()._chair()
        if getattr(self, "side_switch", None) is not None:
            self.switch.location.x += 0.03

    # ------------------------------------------------------------ the dressing
    def _fire(self):
        import festive
        v = self.fire_cfg.get("video")
        ow, oh = FIRE["open"]
        f = festive.fire(self.root, self.fire_at, width=ow * 0.66, palette=look.festive(self.p), video=v,
                         video_size=(ow * 0.96, min(oh * 0.98, ow * 0.96)) if v else None,
                         brightness=float(self.fire_cfg.get("brightness", 1.0)))
        self.fire = f
        self._own(f)
        fx, fy, _ = self.fire_at
        self.not_read.append({"name": "the fire and what it lights beside it",
                              **self._box_world((fx - 0.9, fy - 0.9, -0.1), (fx + 0.9, YB + 0.2, FIRE["mantel"] + 0.2))})

    def _snow(self, name, at, w, h, seed):
        import festive
        s = festive.snow(self.root, (0, 0, 0), size=(w + 0.1, h + 0.1), depth=0.7, palette=look.festive(self.p), seed=seed)
        lo, hi = s.region
        x, y, z = at
        s.root.location = (x - (lo[0] + hi[0]) / 2, y - lo[1], z - (lo[2] + hi[2]) / 2)
        self._own(s)
        self._region(f"the snow past the {name}", s, 0.12)
        white = mat("lying_snow_" + name, self.p["snow"], 0.9, emit=0.12 * self.glow, emit_color=color(self.p["snow"]))
        box("lying_snow", (w, 0.1, 0.07), white, self.root, (x, y - 0.01, z - h / 2 + 0.03), bevel=0.03)
        return s

    def _plain(self, M):
        self._christmas()   # (the room is a Christmas one; "plain" is the fireside's)

    def _christmas(self):
        """The tree in the bay with fairy lights and a star, presents under it, a garland under the mantel shelf
        and stockings over the jambs, a wreath on the left wall, candles in the alcove window, snow past both
        windows. Then what the talk asked for: cards, faces, a chart, frost."""
        import festive
        r, fp = self.root, look.festive(self.p)
        self._fire()
        t = self.tree = festive.tree(r, (TREE[0], TREE[1], 0), height=2.75, palette=fp, strings=STRINGS)
        self.tree_shape = festive.tree_shape(2.75)
        self._own(t)
        names = sorted((kname for kname in t.emitters if kname.startswith("string")), key=lambda s: int(s[6:]))
        for i, kname in enumerate(names):
            for thing in t.emitters[kname]:
                self.lamps.add(1 + i, thing)
        for thing in t.emitters.get("star", []):
            self.lamps.add(1 + STRINGS, thing)
        self._region("the tree and its fairy lights", t, 0.15)
        festive.presents(r, (TREE[0] - 0.75, TREE[1] - 0.75, 0), count=5, palette=fp, spread=0.4)
        fx, y0 = BREAST["x"], YB - BREAST["deep"]
        ow = FIRE["open"][0]
        for side in (-1, 1):
            festive.stockings(r, (fx + side * (ow / 2 + 0.2), y0 - 0.31, FIRE["mantel"] - 0.05), width=0.3, count=2, palette=fp)
        mw = self.mantel_w
        g = festive.garland(r, (fx - mw / 2, y0 - 0.31, FIRE["mantel"] - 0.02), (fx + mw / 2, y0 - 0.31, FIRE["mantel"] - 0.02),
                            sag=0.16, palette=fp, lights=True, swags=3)
        self._own(g)
        for thing in g.emitters.get("garland", []):
            self.lamps.add(1, thing)
        festive.wreath(r, (XL + 0.06, -1.9, 2.0), radius=0.3, palette=fp).root.rotation_euler = (0, 0, R(-90))
        self._snow("window", self.window_at, WIN["w"], WIN["z1"] - WIN["z0"], 9)
        self._snow("bay window", self.bay_at, BAY["w"], BAY["z1"] - BAY["z0"], 21)
        self._candles()
        if self.cards_cfg:
            self._cards(self.cards_cfg)
        if self.faces_cfg:
            self._faces(self.faces_cfg)
        if self.chart_cfg:
            self._chart(self.chart_cfg)
        if self.frost_cfg:
            self._frost(self.frost_cfg)

    def _candles(self):
        """Three candles on the alcove window's sill and two on the sideboard: a still flame each (a flame that
        moved would be one more thing for the flicker check to leave out)."""
        r, M = self.root, self.m
        flame = mat("candle_flame", (0, 0, 0), 0.5, emit=14 * self.glow, emit_color=(1.0, 0.72, 0.3))
        wax = mat("candle_wax", "#F1E8D2", 0.6)
        spots = [(WIN["x"] + dx, YB - 0.1, WIN["z0"], h) for dx, h in ((-0.4, 0.2), (0.0, 0.27), (0.4, 0.16))]
        spots += [(XR - 0.27, -3.4 + dy, 0.88, h) for dy, h in ((0.2, 0.24), (0.42, 0.17))]
        for x, y, z, h in spots:
            cyl("candle_dish", 0.05, 0.012, M["brass"], r, (x, y, z + 0.006), seg=16)
            cyl("candle", 0.022, h, wax, r, (x, y, z + 0.012 + h / 2), seg=14)
            sphere("candle_flame", 0.014, flame, r, (x, y, z + 0.012 + h + 0.03), scale=(1, 1, 2.1), seg=10)
        self.lamps.add(0, self._lamp("candles", "POINT", (WIN["x"], YB - 0.25, WIN["z0"] + 0.4), 9, (1.0, 0.72, 0.4), 0.2, shadow=False))

    # ------------------------------------------------------------ what the talk puts in the room
    def _event(self, f, kind, **more):
        self.events.append({"frame": int(f), "kind": kind, **more})

    def _cards(self, cfg):
        """Christmas cards standing along the mantel, each a folded card with a cover that swings open on its own
        second, its picture or clip playing on the page inside."""
        items = list(cfg.get("items") or [])[:5]
        if not items:
            return
        r, fp = self.root, self.p
        w, h = CARD
        fx, my, mz = self.mantel_at
        pitch = min(0.42, (self.mantel_w - w - 0.1) / max(1, len(items) - 1)) if len(items) > 1 else 0
        at = cfg.get("at")
        hold = cfg.get("hold")
        papers, cream = fp["paper"], mat("card_paper", "#F3EDE0", 0.75)
        ink = mat("card_ink", "#2A2622", 0.8)
        self.cards = []
        for i, item in enumerate(items):
            x = fx + (i - (len(items) - 1) / 2) * pitch
            base = empty("card", r, (x, my - 0.02, mz), (R(-7), 0, 0))   # (leaning back a little, as a card stands)
            src = item.get("video") or item.get("image")
            start = None if at in (None, False) else _frame_of(at[i] if isinstance(at, (list, tuple)) else at)
            page_m = media(f"card_picture{i}", src, 0.95 * self.glow, frame_start=start or 1) if src else cream
            box("card_back", (w, 0.002, h), cream, base, (0, 0.002, h / 2))
            ph = w * 0.92 * 9 / 16
            quad("card_page", -w * 0.46, w * 0.46, h / 2 - ph / 2, h / 2 + ph / 2, page_m, empty("card_page_at", base, (0, 0.0, 0), (0, 0, R(180))))
            # (the fold is along the top: a cover that swung sideways lay over the card beside it)
            hinge = empty("card_hinge", base, (0, 0.0, h))
            cover = mat(f"card_cover{i}", papers[i % len(papers)], 0.7)
            # (open, it lies 3 mm clear of the back; a hair narrower and lower than the back, so that no face of one
            # is in a face of the other on the frame it swings past upright)
            box("card_cover", (w - 0.004, 0.004, h - 0.003), cover, hinge, (0, -0.008, -h / 2 - 0.0035))
            box("card_cover_band", (w * 0.7, 0.002, h * 0.34), cream, hinge, (0, -0.0112, -h / 2))
            if item.get("title"):
                text("card_title", str(item["title"]), min(0.03, w * 0.62 / max(4, len(str(item["title"]))) * 1.7), ink, hinge,
                     (0, -0.0125, -h / 2), (R(90), 0, 0))
            shut, wide = (R(14), 0, 0), (R(-176), 0, 0)
            if at is False:
                hinge.rotation_euler = shut
            elif start is None:
                hinge.rotation_euler = wide
            else:
                key(hinge, "rotation_euler", max(1, start - n(9)), shut)
                key(hinge, "rotation_euler", start, wide)
                self._event(start - n(9), "card_open", card=i, of=len(items))
                if hold:
                    f1 = start + n(float(hold) * 24)
                    key(hinge, "rotation_euler", f1, wide)
                    key(hinge, "rotation_euler", f1 + n(9), shut)
            self.cards.append(base)
        self.card_points = [tuple(c.location) for c in self.cards]

    def _disc(self, name, radius, m, parent, loc):
        """A round picture facing -y (the room), its image upright and unmirrored."""
        bm = bmesh.new()
        made = bmesh.ops.create_circle(bm, cap_ends=True, cap_tris=True, segments=40, radius=radius)
        bmesh.ops.rotate(bm, verts=made["verts"], cent=(0, 0, 0), matrix=__import__("mathutils").Matrix.Rotation(R(90), 3, "X"))
        bm.normal_update()
        uv = bm.loops.layers.uv.new("UVMap")
        for f in bm.faces:
            if f.normal.y > 0:
                f.normal_flip()
            for loop in f.loops:
                co = loop.vert.co
                loop[uv].uv = (0.5 + co.x / (2 * radius), 0.5 + co.z / (2 * radius))
        return mesh_obj(name, bm, m, parent, loc, smooth=False)

    def _faces(self, cfg):
        """A bauble for each face, in rows on the side of the tree the room sees, a name on a tag under each;
        then one more in gold with a question mark. Each row lights `step` seconds after the one above."""
        people = list(cfg.get("people") or [])
        last = cfg.get("last")
        total = len(people) + (1 if last else 0)
        if not total:
            return
        r, S = self.root, self.tree_shape
        rows = face_rows(total)
        at = cfg.get("at")
        step = float(cfg.get("step", 0.5))
        z_top, z_low = S["top"] - 0.62, S["z0"] + 0.42
        gold = mat("face_gold", self.p["star"], 0.3, 0.7)
        # (the tags glow a little: in the bay, away from the lamps, a plain cream tag was too dark to read a name on)
        tag_m, ink = mat("face_tag", "#F3EDE0", 0.8, emit=0.5 * self.glow, emit_color=color("#F3EDE0")), mat("face_ink", "#2A2622", 0.8)
        self.face_rows, self.face_points, i = [], [], 0
        for ri, count in enumerate(rows):
            z = z_top + (z_low - z_top) * ri / max(1, len(rows) - 1)
            # (as far out as the tree reaches anywhere near this height: a tier's hem below hid the lower rows)
            reach = festive_r = max(__import__("festive").surface_r(S, z + dz) for dz in (-0.3, -0.2, -0.1, 0.0, 0.1))
            span = min(reach * 1.85, (count - 1) * 0.27)   # (a row is as wide as its baubles need, or the tree there)
            row = []
            for ci in range(count):
                dx = (ci - (count - 1) / 2) * (span / max(1, count - 1)) if count > 1 else 0.0
                dy = -math.sqrt(max(0.0, festive_r ** 2 - dx ** 2)) - 0.08
                at_p = (TREE[0] + dx, TREE[1] + dy, z)
                who = people[i] if i < len(people) else None
                root = empty("face", r, at_p)
                ring = cyl("face_ring", FACE_R + 0.012, 0.016, gold, root, (0, 0.012, 0), (R(90), 0, 0), seg=40, smooth=True)
                cyl("face_cap", 0.018, 0.03, gold, root, (0, 0.012, FACE_R + 0.02), seg=12)
                if who and who.get("image"):
                    m = media(f"face_picture{i}", who["image"], 0.9 * self.glow)
                else:
                    m = mat(f"face_blank{i}", self.p["star"], 0.4, emit=1.2 * self.glow, emit_color=color(self.p["star"]))
                    text("face_q", "?", 0.12, ink, root, (0, -0.004, 0), (R(90), 0, 0))
                self._disc("face_picture", FACE_R, m, root, (0, 0.0, 0))
                label = (who or {}).get("label") or (str(last) if who is None else "")
                if label:
                    size = min(0.03, 0.26 / max(6, len(label)) * 1.6)
                    box("face_tag", (min(0.3, len(label) * size * 0.62 + 0.04), 0.004, size * 1.7), tag_m, root, (0, -0.002, -FACE_R - 0.05))
                    text("face_label", label, size, ink, root, (0, -0.0045, -FACE_R - 0.05), (R(90), 0, 0))
                row.append((root, m))
                self.face_points.append(at_p)
                i += 1
                ring.visible_shadow = False
            self.face_rows.append(row)
        for ri, row in enumerate(self.face_rows):
            if at is None:
                continue
            f = None if at is False else _frame_of(float(at) + ri * step)
            for root, m in row:
                if f is None:
                    root.scale = (0, 0, 0)
                    continue
                key(root, "scale", f - 1, (0, 0, 0))
                key(root, "scale", f + n(3), (1.12, 1.12, 1.12))
                key(root, "scale", f + n(6), (1, 1, 1))
            if f is not None:
                self._event(f, "bauble_row", row=ri, of=len(self.face_rows))

    def _present(self, name, size, at, paper, ribbon, parent):
        w, d, h = size
        root = empty(name, parent, at)
        box(name + "_box", (w, d, h), paper, root, (0, 0, h / 2), bevel=0.01)
        box(name + "_ribbon", (w * 0.16, d + 0.004, h + 0.004), ribbon, root, (0, 0, h / 2))
        box(name + "_ribbon", (w + 0.004, d * 0.16, h + 0.004), ribbon, root, (0, 0, h / 2))
        return root

    def _chart(self, cfg):
        """A row of stacks of presents on the rug, one for each value, as tall as the value's share of the
        tallest. Each stack is built from the floor up, a box at a time, the stacks `step` seconds apart; an
        accent's boxes are gold and its number stands on a tag on top; each has its name on a card at its foot."""
        data = [(str(a), float(b)) for a, b in (cfg.get("data") or [])]
        if not data:
            return
        r, p = self.root, self.p
        accent = set(cfg.get("accent") or [])
        at, step = cfg.get("at"), float(cfg.get("step", 0.12))
        papers = [mat(f"chart_paper{i}", c, 0.55) for i, c in enumerate(c for c in p["paper"] if c != p["ribbon"])]
        gold, ribbon = mat("chart_gold", p["star"], 0.35, 0.6), mat("chart_ribbon", p["ribbon"], 0.5)
        red = mat("chart_ribbon_accent", p["stocking"], 0.5)
        tag_m, ink = mat("chart_tag", "#F3EDE0", 0.8), mat("chart_ink", "#2A2622", 0.8)
        rng = random.Random(8)
        b = CHART["box"]
        self.chart_points = []
        f = None if at in (None, False) else _frame_of(at)
        for i, ((name, value), parts) in enumerate(zip(data, stack_heights(data))):
            x, y, z = CHART["x0"] + i * CHART["pitch"], CHART["y"], 0.02
            hot = name in accent
            roots = []
            for j, h in enumerate(parts):
                w = b * (1 - 0.07 * j) * rng.uniform(0.94, 1.0)
                root = self._present(f"chart{i}_{j}", (w, w, h), (x + rng.uniform(-0.012, 0.012), y + rng.uniform(-0.012, 0.012), z),
                                     gold if hot else papers[(i + j) % len(papers)], red if hot else ribbon, r)
                root.rotation_euler = (0, 0, R(rng.uniform(-9, 9)))
                roots.append(root)
                z += h
            if hot:
                tag = empty(f"chart{i}_tag", r, (x, y - 0.02, z + 0.02), (R(-12), 0, 0))
                box("chart_number_tag", (0.26, 0.006, 0.12), tag_m, tag, (0, 0, 0.06))
                text("chart_number", f"{value:g}", 0.085, ink, tag, (0, -0.004, 0.06), (R(90), 0, 0))
                roots.append(tag)
            foot = empty(f"chart{i}_name", r, (x, y - b / 2 - 0.09, 0.02), (R(-52), 0, 0))
            box("chart_name_tag", (0.2, 0.004, 0.09), tag_m, foot, (0, 0, 0.045))
            text("chart_name", name, 0.06, mat("chart_ink_hot", p["stocking"], 0.8) if hot else ink, foot, (0, -0.003, 0.045), (R(90), 0, 0))
            self.chart_points.append((x, y, z))
            if at is False:
                for root in roots + [foot]:
                    root.scale = (0, 0, 0)
            elif f is not None:
                f0 = f + n(i * step * 24)
                for root in [foot] + roots:
                    key(root, "scale", f0 - 1, (0, 0, 0))
                    key(root, "scale", f0 + n(3), (1.1, 1.1, 1.1))
                    key(root, "scale", f0 + n(5), (1, 1, 1))
                    f0 += n(2)
                self._event(f + n(i * step * 24), "present_drop", stack=i, of=len(data), accent=hot)

    def _frost(self, cfg):
        """Frost on the alcove window's panes with words drawn in it: a pale haze over the glass, and each line
        of words the clear dark of the night where a finger went. A line appears `step` seconds after the last."""
        lines = [str(s) for s in (cfg.get("lines") or [])]
        r = self.root
        x, y, z = WIN["x"], YB + 0.05, (WIN["z0"] + WIN["z1"]) / 2
        w, h = WIN["w"], WIN["z1"] - WIN["z0"]
        haze = _blend(mat("frost", (0.86, 0.92, 1.0), 0.9, emit=0.5 * self.glow, emit_color=(0.8, 0.88, 1.0)))
        nt = haze.node_tree
        noise, ramp = nt.nodes.new("ShaderNodeTexNoise"), nt.nodes.new("ShaderNodeMapRange")
        noise.inputs["Scale"].default_value, noise.inputs["Detail"].default_value = 3.2, 6.0
        ramp.inputs["From Min"].default_value, ramp.inputs["From Max"].default_value = 0.35, 0.75
        ramp.inputs["To Min"].default_value, ramp.inputs["To Max"].default_value = 0.45, 0.88
        nt.links.new(noise.outputs[0], ramp.inputs["Value"])
        nt.links.new(ramp.outputs[0], nt.nodes["Principled BSDF"].inputs["Alpha"])
        at_e = empty("frost_at", r, (x, y, 0), (0, 0, R(180)))
        pane = quad("frost_pane", -w / 2, w / 2, WIN["z0"], WIN["z1"], haze, at_e)
        pane.visible_shadow = False
        if not lines:
            return
        clear = mat("frost_words", (0, 0, 0), 0.9, emit=1.6 * self.glow, emit_color=color(look.mix(self.p["night"], "#000000", 0.25)))
        font = None
        if cfg.get("font"):
            font = D.fonts.load(str(cfg["font"]), check_existing=True)
        size = float(cfg.get("size", 0.11))
        at, step = cfg.get("at"), float(cfg.get("step", 0.8))
        top = z + (len(lines) - 1) * size * 0.8
        self.frost_point = (x, y, z)
        for i, body in enumerate(lines):
            sz = min(size, (w - 0.16) / max(1, len(body)) * 1.95)
            ob = text("frost_line", body, sz, clear, r, (x, y - 0.012, top - i * size * 1.6), (R(90), 0, 0), extrude=0.0)
            if font is not None:
                ob.data.font = font
            ob.data.offset = sz * 0.035      # (a finger's width, not a pen's)
            if at is False:
                ob.scale = (0, 0, 0)
            elif at is not None:
                f = _frame_of(float(at) + i * step)
                key(ob, "scale", f - 1, (0, 0, 0))
                key(ob, "scale", f, (1, 1, 1))
                self._event(f, "frost_line", line=i, of=len(lines))

    # ------------------------------------------------------------ light
    def _lights(self):
        """The fireside's lights at this room's places: the presenter's own three (the lamps' bank), the fire's
        steady glow and the night from the window, and a ceiling fill kept low, so the lamps, the fire and the
        tree are what light the room."""
        k, p = self.scale, self.p
        stand = self.stage.board.floor(350, 1.0)
        aim = (stand[0] / k, stand[1] / k, 1.3)
        key_l = self._lamp("key", "AREA", (aim[0] - 2.2, aim[1] - 2.9, 2.7), 200, (1, 0.88, 0.76), 2.4, aim)
        fill = self._lamp("fill", "AREA", (aim[0] + 2.1, aim[1] - 2.4, 1.9), 55, (1, 0.9, 0.82), 3.0, aim)
        top = self._lamp("top", "AREA", (aim[0] + 0.9, aim[1] + 0.75, 2.9), 80, (1, 0.93, 0.85), 1.6, aim)
        self.own_lights = [key_l, fill, top]
        ceiling = D.objects.get("ceiling")
        if ceiling is not None:
            skip = D.collections.new("own_lights_skip")
            skip.objects.link(ceiling)
            for o in self.own_lights:
                o.light_linking.receiver_collection = skip
            self.sky_skip = skip
            for c in skip.collection_objects:
                c.light_linking.link_state = "EXCLUDE"
        fx, fy, _ = getattr(self, "fire_at", (BREAST["x"], YB - 0.2, 0.05))
        self.glow_l = self._lamp("fire_glow", "POINT", (fx, fy - 0.6, 0.42), 70, p["fire"], 0.16)
        self.night_l = self._lamp("night_glow", "AREA", (WIN["x"], YB - 0.25, (WIN["z0"] + WIN["z1"]) / 2), 110, p["moon"], 1.1,
                                  (WIN["x"] + 2.2, -3.0, 0.0))
        if getattr(self, "sky_skip", None) is not None:
            self.night_l.light_linking.receiver_collection = self.sky_skip
        if self.walls:
            self.ceiling_l = self._lamp("room_fill", "AREA", (-0.4, -2.7, HIGH - 0.25), 210, p["lamp"], 5.0, (-0.4, -2.7, 0))
            self.room_lights = list(self.room_lights) + [self.ceiling_l]
            self.lamps.add(0, self.ceiling_l)
        if self.dark:
            for o in self.own_lights:
                self.lamps.add(0, o)
            while len(self.lamps.banks) < STRINGS + 2:
                self.lamps.banks.append([])
            self.lamps.off(1)
            ee = bpy.context.scene.eevee
            if self.walls and hasattr(ee, "shadow_pool_size") and int(ee.shadow_pool_size) < 1024:
                ee.shadow_pool_size = "1024"
            if self.kindle:
                self._kindle(self.kindle)
