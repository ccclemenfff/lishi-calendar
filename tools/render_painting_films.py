"""Render the calendar's full-painting silent takes from its registered exhibition images.

Run from the repository root with Python, Pillow, NumPy, OpenCV and ffmpeg:
    python tools/render_painting_films.py 1 2 3 8 9 10 12
FFMPEG can point to a local binary. Coordinates are percentages of the original work.
"""

import argparse
import json
import math
import os
import subprocess
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "web/months/paintings"
OUT = ROOT / "web/months/films"
FPS = 24


def ease(a, b, value):
    v = np.clip((value - a) / (b - a), 0, 1)
    return v * v * (3 - 2 * v)


def blend(base, layer, alpha):
    return np.uint8(
        np.clip(
            base + (layer.astype(np.float32) - base) * np.asarray(alpha)[..., None],
            0,
            255,
        )
    )


class Painting:
    def __init__(self, scene, margin):
        reg = scene["surround"]
        im = Image.open(ART / reg["file"]).convert("RGB")
        im.thumbnail((2560, 1920), Image.Resampling.LANCZOS)
        w, h = im.size
        self.still = im.resize((w // 2 * 2, h // 2 * 2), Image.Resampling.LANCZOS)
        w, h = self.still.size
        self.scale = np.array([w / reg["width"], h / reg["height"]])
        origin = -np.array([reg["left"], reg["top"]]) * self.scale
        lo = np.maximum(
            0,
            np.floor((origin + np.array(margin[:2]) * self.scale) / 2).astype(int) * 2,
        )
        hi = np.minimum(
            [w, h],
            np.ceil((origin + np.array(margin[2:]) * self.scale) / 2).astype(int) * 2,
        )
        self.origin = origin - lo
        self.offset = lo
        self.img = np.array(self.still.crop((*lo, *hi)))
        self.h, self.w = self.img.shape[:2]
        yy, xx = np.indices((self.h, self.w), np.float32)
        self.x = (xx - self.origin[0]) / self.scale[0]
        self.y = (yy - self.origin[1]) / self.scale[1]
        self.rng = np.random.default_rng(698)

    def pts(self, values):
        return np.int32(np.round(np.array(values) * self.scale + self.origin))

    def line(self, img, pts, color, width):
        cv2.polylines(
            img,
            [self.pts(pts)],
            False,
            color,
            max(1, round(width * self.scale[0])),
            cv2.LINE_AA,
        )

    def poly(self, img, pts, color):
        cv2.fillPoly(img, [self.pts(pts)], color, cv2.LINE_AA)

    def mask(self, pts):
        out = np.zeros((self.h, self.w), np.uint8)
        self.poly(out, pts, 255)
        return out

    def sample(self, x, y):
        xx = np.broadcast_to(x, self.x.shape) * self.scale[0] + self.origin[0]
        yy = np.broadcast_to(y, self.y.shape) * self.scale[1] + self.origin[1]
        return cv2.remap(
            self.img,
            xx.astype("f4"),
            yy.astype("f4"),
            cv2.INTER_LINEAR,
            borderMode=cv2.BORDER_REFLECT_101,
        )


def winter(p):
    # Three distances of unprinted paper against successively cooler woodblock inks.
    # The roof stays registered even when the near snow is moving fastest.
    depths = []
    for count, speed, size in [(2500, 13, 0.080), (1120, 32, 0.16), (370, 55, 0.28)]:
        seeds = p.rng.random((count, 5))
        depths.append((seeds, speed, size))
    horizon = np.exp(-(((p.y - 43) / 21) ** 2))
    background = 1 - ease(58, 85, p.y)
    paper = np.array([224, 217, 193], np.float32)

    # Powder scours across the path in low, ragged streamers.
    windrows = p.rng.random((1250, 5))

    def frame(t):
        if t <= 0:
            return p.img
        breath = ease(0, 0.40, t) * (0.55 + 0.45 * (1 - ease(0.62, 0.98, t)))
        wash = (0.19 * background + 0.09 * horizon) * breath
        img = blend(
            p.img, np.broadcast_to(np.float32([109, 135, 148]), p.img.shape), wash
        )
        # Distant ridges lose contrast in the squall; nearer roofs keep their ink outlines.
        img = blend(
            img, np.broadcast_to(paper, p.img.shape), (0.18 * horizon + 0.03) * breath
        )
        for layer, (seeds, speed, size) in enumerate(depths):
            s, phase, weight, drift, brightness = seeds.T
            travel = t * (0.46 + 0.31 * t)
            x = (
                s * 154
                - travel * speed * (1.6 + 0.55 * weight)
                + 1.7 * np.sin(phase * 32 + travel * 5)
            ) % 154 - 19
            y = (
                phase * 181
                + travel * speed * (0.44 + 0.49 * drift)
                + 1.1 * np.sin(s * 28 + t * 5)
            ) % 181 - 13
            # Vary density along the gust. Continuous wrapping occurs beyond the visible plate.
            opacity = (
                ease(0.014 + layer * 0.063, 0.33 + layer * 0.067, t)
                * (0.54 + 0.46 * (1 - ease(0.63, 0.98, t)))
                * (0.65 + 0.35 * np.sin(0.09 * x + 0.08 * y - 7 * t))
            )
            pigment = img.copy()
            points = p.pts(np.column_stack([x, y]))
            radius = np.maximum(
                1, np.rint(p.scale[0] * size * (0.5 + 0.78 * weight))
            ).astype(int)
            for j, ((px, py), rad) in enumerate(zip(points, radius)):
                if not (0 <= px < p.w and 0 <= py < p.h):
                    continue
                tone = int(brightness[j] * 18)
                shade = (229 + tone, 225 + tone, 207 + tone)
                # The nearest flakes have short wind tails rather than vertical rain streaks.
                cv2.ellipse(
                    pigment,
                    (px, py),
                    (max(1, int(rad * (1 + layer * 0.35))), rad),
                    -23,
                    0,
                    360,
                    shade,
                    -1,
                    cv2.LINE_AA,
                )
            alpha = opacity.mean() * (0.62 + 0.11 * layer)
            img = cv2.addWeighted(img, 1 - alpha, pigment, alpha, 0)
        dust = img.copy()
        for n, along, height, phase, seed in windrows:
            bank = int(n * 4)
            front = (along + t * (0.43 + 0.055 * bank)) % 1
            x = 103 - 118 * front
            y = (
                86.8
                + bank * 3.1
                - 4.3 * np.sin(front * 4.6 + bank * 0.71)
                - 2.7 * height**2
            )
            y += 0.67 * np.sin(front * 21 + phase * 6)
            pt = p.pts((x, y))
            rad = max(1, round(p.scale[0] * (0.041 + 0.085 * seed)))
            cv2.ellipse(
                dust,
                tuple(pt),
                (rad * 2, rad),
                -16,
                0,
                360,
                (239, 230, 206),
                -1,
                cv2.LINE_AA,
            )
        return cv2.addWeighted(img, 1 - 0.65 * breath, dust, 0.65 * breath, 0)

    return frame


def aerostat(p):
    # Trace the inked envelope separately from the cords holding the gallery.
    # The positions are landmarks in a detail spanning 50..97% x and 0..46% y.
    def detail(points):
        return np.asarray(points) * [47 / 425, 46 / 570] + [50, 0]

    envelope = detail(
        [
            (198, 56),
            (203, 47),
            (198, 44),
            (198, 39),
            (205, 34),
            (207, 27),
            (214, 22),
            (218, 28),
            (218, 34),
            (225, 36),
            (228, 44),
            (224, 49),
            (219, 50),
            (221, 55),
            (241, 57),
            (265, 64),
            (289, 73),
            (313, 86),
            (334, 103),
            (353, 127),
            (371, 157),
            (384, 188),
            (394, 218),
            (399, 245),
            (400, 268),
            (397, 291),
            (390, 322),
            (379, 351),
            (370, 365),
            (363, 381),
            (349, 407),
            (324, 438),
            (304, 458),
            (285, 487),
            (273, 509),
            (273, 529),
            (264, 535),
            (232, 537),
            (213, 542),
            (198, 538),
            (159, 537),
            (153, 531),
            (152, 518),
            (148, 518),
            (148, 510),
            (157, 508),
            (153, 496),
            (143, 472),
            (125, 447),
            (104, 425),
            (87, 402),
            (72, 377),
            (61, 363),
            (52, 341),
            (43, 314),
            (36, 284),
            (31, 253),
            (31, 223),
            (35, 193),
            (45, 161),
            (58, 136),
            (74, 115),
            (92, 99),
            (112, 84),
            (139, 69),
            (167, 60),
        ]
    )
    mask = p.mask(envelope)
    for start, end in [
        ((65, 365), (152, 514)),
        ((360, 371), (272, 514)),
        ((79, 377), (163, 513)),
    ]:
        p.line(mask, detail([start, end]), 255, 0.14)
    matte = cv2.GaussianBlur(mask, (0, 0), 0.55)
    pad = max(3, round(p.scale[0] * 1.15))
    hole = (
        cv2.dilate(
            mask,
            cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * pad + 1, 2 * pad + 1)),
        )
        > 0
    )
    # Horizontal hatch marks continue through the vacated sky at their original height.
    filled = p.img.copy()
    grain = p.sample(43 + 8 * np.sin((p.x - 55) * 0.095), p.y).astype("f4")
    grain -= cv2.GaussianBlur(grain, (0, 0), 2.4 * p.scale[0])
    for row in np.flatnonzero(hole.any(axis=1)):
        span = np.flatnonzero(hole[row])
        lo, hi = span[0], span[-1]
        left = np.median(p.img[row, max(0, lo - 12) : lo], axis=0)
        right = np.median(p.img[row, hi + 1 : hi + 13], axis=0)
        u = np.linspace(0, 1, hi - lo + 1)[:, None]
        patch = left * (1 - u) + right * u + grain[row, lo : hi + 1] * 0.78
        filled[row, lo : hi + 1] = np.uint8(np.clip(patch, 0, 255))
    back = blend(
        p.img, filled, cv2.GaussianBlur(np.uint8(hole) * 255, (0, 0), 0.7) / 255
    )
    cx, cy = 73.8, 19.5

    def frame(t):
        travel = 0.76 * ease(0.025, 1.06, t) + 0.24 * t * t
        scale = 1 - 0.17 * travel
        x = (p.x - cx + 19.5 * travel) / scale
        y = (p.y - cy + 13.8 * travel) / scale
        # The net, gallery and passengers hang together. A minute rigid lean
        # under wind load keeps every line between the envelope and basket taut.
        angle = math.radians(0.87) * math.sin(math.pi * travel)
        ratio = p.scale[0] / p.scale[1]
        mx = (
            (cx + math.cos(angle) * x + math.sin(angle) * y / ratio) * p.scale[0]
            + p.origin[0]
        ).astype("f4")
        my = (
            (cy - math.sin(angle) * x * ratio + math.cos(angle) * y) * p.scale[1]
            + p.origin[1]
        ).astype("f4")
        movable = cv2.remap(p.img, mx, my, cv2.INTER_LINEAR)
        alpha = cv2.remap(matte, mx, my, cv2.INTER_LINEAR) / 255
        shot = blend(back, movable, alpha)
        return cv2.addWeighted(p.img, 1 - ease(0, 0.10, t), shot, ease(0, 0.10, t), 0)

    return frame


def tower_bridge(p):
    # The two Detroit Publishing plates are registered on the fixed stone towers.
    # Landmarks below are in the raised-span detail, in native scan pixels.
    def coordinates(points):
        return (np.asarray(points) / 3 + [184 - 22, 153 - 20]) / [7.57, 5.34]

    def screen(points):
        return p.pts(coordinates(points)).astype("f4")

    u = ((p.x * 7.57 + 22) - 184) * 3
    v = ((p.y * 5.34 + 20) - 153) * 3
    scan = np.asarray(Image.open(ART / "03-raised-span.webp").convert("RGB"))

    def opened_at(x, y):
        return cv2.remap(
            scan,
            x.astype("f4"),
            y.astype("f4"),
            cv2.INTER_LINEAR,
            borderMode=cv2.BORDER_REPLICATE,
        )

    raised = opened_at(u, v)
    roadway = [
        (106, 473),
        (199, 474),
        (259, 477),
        (350, 479),
        (422, 481),
        (515, 484),
        (585, 484),
        (660, 487),
        (740, 493),
        (733, 579),
        (673, 562),
        (581, 545),
        (488, 531),
        (355, 515),
        (277, 524),
        (186, 540),
        (108, 552),
    ]
    aperture = (
        cv2.GaussianBlur(
            cv2.dilate(p.mask(coordinates(roadway)), np.ones((7, 7), np.uint8)),
            (0, 0),
            0.8,
        )
        / 255
    )
    # The companion print provides the real buildings behind the road. The near
    # pier hides a small overlap where the two photographs both contain steel.
    behind = opened_at(np.clip(572 - (u - 572) * 0.65, 210, 572), v + 2)
    pier = p.sample(p.x, (153 + (603 + 0.18 * (v - 500)) / 3 - 20) / 5.34)
    behind = blend(behind, pier, ease(586, 610, u))
    ground = blend(raised, behind, ease(557, 601, u))
    back = blend(p.img, ground, aperture)

    # Each side exposes a broad deck plane and a narrower outside truss. Their
    # shared edge follows the same hinge arc; the towers and elevated walkway stay fixed.
    panels = [
        # deck far hinge, far tip, near tip, near hinge
        (
            [(-34, 467), (310, 476), (353, 481), (59, 476)],
            [(-63, 478), (158, 152), (245, 132), (-2, 477)],
            False,
        ),
        (
            [(59, 476), (353, 481), (353, 515), (59, 560)],
            [(-2, 477), (245, 132), (256, 141), (78, 501)],
            True,
        ),
        (
            [(606, 473), (315, 477), (353, 481), (744, 498)],
            [(611, 510), (463, 213), (563, 190), (757, 493)],
            False,
        ),
        (
            [(744, 498), (353, 481), (353, 515), (742, 578)],
            [(757, 493), (563, 190), (575, 188), (726, 555)],
            True,
        ),
    ]
    surfaces = []
    for closed, opened, side in panels:
        a, b = screen(closed), screen(opened)
        mask = np.zeros((p.h, p.w), np.uint8)
        cv2.fillConvexPoly(mask, b.astype("i4"), 255, cv2.LINE_AA)
        # In the raised trusses the real sky shows between the lattice bars.
        density = 1 - ease(150, 201, np.float32(raised[:, :, 0]))
        alpha = mask / 255 * (density if side else 0.12 + 0.88 * density)
        surfaces.append((a, b, side, alpha.astype("f4")))

    fixed = np.maximum(
        (1 - ease(30, 35, u)), (1 - ease(106, 112, u)) * ease(423, 436, v)
    )
    fixed = np.maximum(fixed, ease(731, 736, u) * ease(494, 502, v))

    def frame(t):
        if t <= 0:
            return p.img
        theta = math.radians(60)
        drive = ease(0.025, 0.94, t)
        rise = math.sin(theta * drive) / math.sin(theta)
        retract = (1 - math.cos(theta * drive)) / (1 - math.cos(theta))
        # Once the leaves clear the roadway its entire footprint comes from the
        # opened photograph, including the masonry previously behind the near truss.
        img = blend(back, raised, aperture * ease(0.74, 1, drive))
        for a, b, side, alpha in surfaces:
            dst = a + (b - a) * [retract, rise]
            dst = dst.astype("f4")
            # A bridge deck becomes edge-on during the lift. Two finite triangles
            # keep the reverse projection bounded on both sides of that instant.
            for ix in ([0, 1, 2], [0, 2, 3]):
                clipped = np.zeros((p.h, p.w), np.uint8)
                cv2.fillConvexPoly(clipped, np.int32(dst[ix]), 255, cv2.LINE_AA)
                warp = cv2.getAffineTransform(b[ix], dst[ix])
                ink = cv2.warpAffine(raised, warp, (p.w, p.h))
                visible = cv2.warpAffine(alpha, warp, (p.w, p.h)) * (clipped / 255)
                img = blend(img, ink, visible)
            if side:
                # At low elevation the original horizontal girder is visible first.
                front = cv2.warpPerspective(
                    p.img, cv2.getPerspectiveTransform(a, dst), (p.w, p.h)
                )
                side_mask = np.zeros((p.h, p.w), np.uint8)
                cv2.fillConvexPoly(side_mask, np.int32(dst), 255, cv2.LINE_AA)
                img = blend(img, front, side_mask / 255 * (1 - ease(0.02, 0.49, drive)))
        img = blend(img, p.img, fixed)
        return cv2.addWeighted(p.img, 1 - ease(0, 0.11, t), img, ease(0, 0.11, t), 0)

    return frame


def swell(p):
    # Separate only the rigged vessel's silhouette. The water and the level distant shore
    # are painted independently, so the horizon never bends around a rolling bow.
    hull = [
        (32.5, 54),
        (34, 52.9),
        (37.1, 53.2),
        (40.5, 54.2),
        (44, 53.3),
        (43.4, 50.9),
        (44.6, 49.6),
        (48.8, 49.1),
        (51.2, 47.1),
        (55.3, 47.4),
        (55.9, 43.5),
        (57.5, 39.9),
        (59.9, 38.5),
        (61.2, 39),
        (61.8, 43.5),
        (62.3, 48.5),
        (64.8, 48.7),
        (68.4, 52.6),
        (74.1, 56.7),
        (78.3, 59.5),
        (77.8, 65.1),
        (78.7, 70),
        (73.2, 70.4),
        (62, 70.1),
        (52.9, 69.9),
        (40, 68.8),
        (36.9, 67.5),
        (34.5, 65.1),
        (34, 60),
        (32.8, 57.7),
    ]
    jib = [
        (61.6, 41.1),
        (65.3, 42.4),
        (70.1, 41.1),
        (77.8, 35.8),
        (82.7, 31.3),
        (87.2, 21.7),
        (90.4, 26.6),
        (90.4, 29.5),
        (92.0, 30),
        (94.7, 34.8),
        (98.8, 31.3),
        (99.9, 31),
        (99.5, 33.1),
        (93.7, 37.1),
        (86.4, 42.1),
        (82.1, 45),
        (80.3, 49),
        (78.1, 61.5),
        (75.4, 60.5),
        (69.7, 56.5),
        (65.3, 51.5),
        (62.1, 49.1),
    ]
    boom = [
        (25.5, 45.9),
        (29.9, 45.4),
        (41.0, 43.0),
        (46, 39.9),
        (55.1, 36.8),
        (60.6, 35.8),
        (61.5, 36.8),
        (59.9, 39.3),
        (50.7, 43.4),
        (44.1, 46.3),
        (43.7, 49.5),
        (41.7, 48.8),
        (40.9, 45.3),
        (33.3, 46.9),
        (26.4, 47.7),
    ]
    pole = [
        (54.6, -26),
        (55.1, -26),
        (58.9, 13),
        (61.8, 38.3),
        (62.5, 51.1),
        (60.7, 51.5),
        (60.5, 40.1),
        (57.6, 16),
    ]
    signal = [
        (46.4, 39.9),
        (48.4, 35.6),
        (49.8, 30.8),
        (50.5, 27.6),
        (52.2, 24.9),
        (51.8, 28.2),
        (50.9, 30.1),
        (50.5, 33.3),
        (49.1, 36.4),
    ]
    mask = np.zeros((p.h, p.w), np.uint8)
    for polygon in (hull, jib, boom, pole, signal):
        p.poly(mask, polygon, 255)
    for a, b, width in [
        ((80, -1), (90.3, 27.1), 0.14),
        ((99.9, 31.2), (78, 62.5), 0.19),
        ((57, -6), (64, 47), 0.12),
        ((59, -1), (68.3, 40.6), 0.11),
        ((25.8, 46.7), (39.1, 54.4), 0.11),
        ((51.8, 25.2), (49.5, 55), 0.12),
    ]:
        p.line(mask, [a, b], 255, width)
    # A continuous displacement carries the entire vessel. Around its outline the
    # painted sky and water stretch into the exposed space and back again.
    distance = cv2.distanceTransform(np.uint8(mask < 96), cv2.DIST_L2, 5) / p.scale[0]
    influence = np.float32(1 - ease(0, 12, distance))
    aspect = p.scale[0] / p.scale[1]
    cx, cy = 58.8, 65.2
    depth = np.clip((p.y - 52) / 51, 0, 1.3)
    sea = (
        ease(54, 70, p.y)
        * ease(15, 28, p.x)
        * (1 - ease(108, 115, p.x))
        * (1 - ease(110, 131, p.y))
    )

    def frame(t):
        if t <= 0 or t >= 1:
            return p.img
        phase = ease(0, 1, t)
        centre = 103 - 94 * phase
        envelope = math.sin(math.pi * t) ** 0.85

        def level(x):
            return -4.45 * envelope * np.exp(-0.5 * ((x - centre) / 14.5) ** 2)

        bow, stern = level(77), level(36)
        angle = np.arctan2(bow - stern, 41 * aspect)
        heave = 0.52 * bow + 0.48 * stern
        surge = 0.65 * envelope * math.cos(math.pi * phase)
        dx = (p.x - cx - surge) * aspect
        dy = p.y - cy - heave
        boat_x = cx + (math.cos(angle) * dx + math.sin(angle) * dy) / aspect - p.x
        boat_y = cy - math.sin(angle) * dx + math.cos(angle) * dy - p.y
        crest = np.exp(-0.5 * ((p.x - centre + 9 * depth) / 15.5) ** 2)
        trough = np.exp(-0.5 * ((p.x - centre - 17 + 9 * depth) / 10.0) ** 2)
        water_x = sea * envelope * (0.85 * crest - 0.48 * trough)
        water_y = sea * envelope * (3.7 * crest - 1.45 * trough)
        # Solve the inverse map in source coordinates, preserving rigid registration
        # right to the inside of the hull, thin ropes and mast.
        weight = influence
        for _ in range(3):
            src_x = p.x + water_x + weight * (boat_x - water_x)
            src_y = p.y + water_y + weight * (boat_y - water_y)
            mx = (src_x * p.scale[0] + p.origin[0]).astype("f4")
            my = (src_y * p.scale[1] + p.origin[1]).astype("f4")
            weight = cv2.remap(
                influence, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE
            )
        img = cv2.remap(
            p.img, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE
        )
        return blend(
            img,
            np.float32([208, 227, 211]),
            0.13 * sea * envelope * crest**2 * (1 - weight),
        )

    return frame


def iris(p):
    # Page-local coordinates keep the new lithographic inks behind the woman's fingers.
    page = np.float32([(37.2, 26.35), (50.2, 23.50), (54.9, 31.61), (42.6, 34.85)])
    hom = cv2.getPerspectiveTransform(
        np.float32([(0, 0), (1, 0), (1, 1), (0, 1)]), page
    )

    def points(uv):
        return cv2.perspectiveTransform(np.float32(uv).reshape(1, -1, 2), hom)[0]

    def curve(a, b, c, d, n=56):
        u = np.linspace(0, 1, n)[:, None]
        return (
            (1 - u) ** 3 * np.array(a)
            + 3 * (1 - u) ** 2 * u * np.array(b)
            + 3 * (1 - u) * u * u * np.array(c)
            + u**3 * np.array(d)
        )

    key = (56, 67, 57)
    leaf = (85, 112, 87)
    gold = (179, 136, 65)
    red = (166, 69, 47)
    stems = [
        curve((0.48, 1), (0.68, 0.67), (0.26, 0.42), (0.46, 0.27)),
        curve((0.52, 0.93), (0.29, 0.80), (0.10, 0.68), (0.16, 0.44)),
        curve((0.52, 0.85), (0.76, 0.73), (0.87, 0.59), (0.80, 0.43)),
    ]
    texture = p.img.copy()
    # The original paper grain comes through each colour. The old vignette recedes into the paper.
    # Lift the old sage ink selectively. Preserve fibres, mottling and the unprinted margin.
    paper = p.sample(35.3 + (p.x % 2) * 0.18, 25.2 + (p.y % 2) * 0.23)
    panel = (
        p.mask(
            points([(-0.055, -0.045), (1.045, -0.045), (1.045, 1.04), (-0.055, 1.04)])
        )
        / 255
    )
    occlude = (p.img[:, :, 0].astype(float) - p.img[:, :, 1] < 95) & (
        p.img[:, :, 1] > 96
    )
    panel *= occlude

    def frame(t):
        density = 1 - ease(161, 208, texture[:, :, 0].astype(float))
        img = blend(texture, paper, panel * density * 0.94 * ease(0, 0.24, t))
        ink = img.copy()
        for i, path in enumerate(stems):
            n = int((len(path) - 1) * ease(0.10 + i * 0.06, 0.47 + i * 0.07, t)) + 1
            if n > 1:
                p.line(ink, points(path[:n]), key, 0.145)
        for i, (ax, ay, bx, by) in enumerate(
            [
                (0.51, 0.86, 0.12, 0.66),
                (0.51, 0.75, 0.90, 0.60),
                (0.47, 0.64, 0.19, 0.45),
                (0.42, 0.50, 0.68, 0.35),
                (0.22, 0.73, 0.07, 0.52),
                (0.77, 0.62, 0.92, 0.37),
            ]
        ):
            g = ease(0.22 + 0.038 * i, 0.51 + 0.038 * i, t)
            if not g:
                continue
            start = np.array([ax, ay])
            v = np.array([bx - ax, by - ay]) * g
            u = np.linspace(0, 1, 24)[:, None]
            normal = np.array([-v[1], v[0]]) * 0.22
            ridge = start + u * v
            blade = np.concatenate(
                [
                    ridge + np.sin(u * np.pi) * normal,
                    (ridge - 0.58 * np.sin(u * np.pi) * normal)[::-1],
                ]
            )
            p.poly(ink, points(blade), leaf)
            p.line(ink, points(blade), key, 0.058)
            p.line(ink, points(ridge), gold, 0.045)
        for j, (cx, cy, s) in enumerate(
            [(0.46, 0.27, 1), (0.16, 0.44, 0.53), (0.80, 0.43, 0.63)]
        ):
            growth = ease(0.38 + j * 0.09, 0.78 + j * 0.075, t)
            if growth < 0.001:
                continue
            for k in range(6):
                a = -np.pi / 2 + k * np.pi / 3
                radius = (0.14 if k % 2 == 0 else 0.20) * s
                u = np.linspace(0, 1, 23)[:, None]
                reach = radius * (0.24 + 0.76 * growth)
                axis = np.array([np.cos(a) * growth, np.sin(a)])
                side = np.array([-axis[1], axis[0]])
                ctr = np.array([cx, cy]) + u * axis * reach
                spread = (np.sin(np.pi * u) ** 0.65) * radius * 0.40 * growth * side
                petal = np.concatenate([ctr + spread, (ctr - spread)[::-1]])
                p.poly(ink, points(petal), red if k % 2 else (194, 103, 65))
                p.line(ink, points(petal), key, 0.065)
                p.line(ink, points(ctr[:15]), gold, 0.054)
        return blend(img, ink, panel * 0.93)

    return frame


def geese(p):
    # Centres and support ellipses measured on a 1050 x 629 facsimile. The small
    # diagonal flock and the larger, scattered birds above both banks are individual marks.
    birds = [
        (208, 63, 12, 6),
        (230, 78, 9, 5),
        (244, 84, 11, 6),
        (263, 93, 11, 7),
        (279, 107, 11, 6),
        (294, 116, 11, 6),
        (336, 130, 10, 7),
        (362, 136, 12, 6),
        (392, 143, 11, 8),
        (413, 151, 11, 6),
        (431, 158, 11, 8),
        (449, 170, 11, 7),
        (469, 178, 11, 8),
        (488, 184, 11, 6),
        (580, 140, 13, 8),
        (610, 183, 12, 7),
        (550, 197, 13, 7),
        (561, 211, 14, 8),
        (593, 220, 14, 10),
        (629, 199, 16, 8),
        (616, 233, 15, 9),
        (710, 249, 17, 10),
        (624, 265, 17, 10),
        (709, 269, 13, 10),
        (667, 277, 12, 10),
        (686, 282, 12, 9),
        (753, 284, 14, 11),
        (661, 299, 11, 10),
        (697, 301, 13, 7),
        (723, 305, 15, 7),
        (779, 297, 12, 9),
        (815, 298, 16, 7),
        (758, 313, 12, 9),
        (807, 370, 14, 8),
    ]
    gray = cv2.cvtColor(p.img, cv2.COLOR_RGB2GRAY)
    black = cv2.morphologyEx(
        gray, cv2.MORPH_BLACKHAT, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (27, 19))
    )
    masks = np.zeros_like(gray)
    # Trees and calligraphy outside these tight ellipses stay on the paper.
    for x, y, rx, ry in birds:
        ellipse = ((p.x * 10.50 - x) / rx) ** 2 + ((p.y * 6.29 - y) / ry) ** 2 < 1
        masks[ellipse & (black > 3)] = 255
    erase = cv2.dilate(masks, np.ones((3, 3), np.uint8))
    bare = cv2.inpaint(p.img, erase, 3, cv2.INPAINT_TELEA)
    removed = np.maximum(0, bare.astype("f4") - p.img)
    trees_x = [51, 55, 58, 61, 65, 68, 72, 75, 78, 80, 83, 86, 89, 91, 94, 100]
    trees_y = [
        64,
        52,
        49.1,
        50.8,
        51.5,
        50,
        49.1,
        48,
        48.3,
        50.1,
        50.4,
        52.1,
        60,
        59.5,
        63,
        71,
    ]
    stamps = []
    # Attribute overlapping support pixels to the nearest bird once.
    labels = np.zeros_like(gray)
    best = np.full_like(gray, 4, dtype="f4")
    for i, (x, y, rx, ry) in enumerate(birds):
        d = ((p.x * 10.50 - x) / rx) ** 2 + ((p.y * 6.29 - y) / ry) ** 2
        nearer = d < best
        labels[nearer] = i
        best[nearer] = d[nearer]
    for i, (x, y, rx, ry) in enumerate(birds):
        box = p.pts(
            [
                (x / 10.5 - (rx + 4) / 10.5, y / 6.29 - (ry + 4) / 6.29),
                (x / 10.5 + (rx + 4) / 10.5, y / 6.29 + (ry + 4) / 6.29),
            ]
        )
        (l, top), (r, b) = box
        patch = removed[top : b + 1, l : r + 1].copy()
        patch *= (
            (labels[top : b + 1, l : r + 1] == i) & (erase[top : b + 1, l : r + 1] > 0)
        )[..., None]
        ox, oy = (np.array([x / 10.5, y / 6.29]) * p.scale + p.origin) - [l, top]
        stamps.append((patch, ox, oy))

    def frame(t):
        if t <= 0:
            return p.img
        out = bare.copy()
        for i, ((x, y, rx, ry), (patch, ox, oy)) in enumerate(zip(birds, stamps)):
            x0, y0 = x / 10.5, y / 6.29
            near = i >= 14
            settle = near and i not in (14, 15, 17, 19, 21)
            u = float(
                np.clip(t * (1 + 0.12 * near) - 0.055 * ((i * 7) % 11) / 10, 0, 1)
            )
            run = 0.30 * u + 0.70 * ease(0, 1, u)
            if settle:
                end_x = min(91.8, x0 + 12.4 + (i % 4) * 1.2)
                end_y = np.interp(end_x, trees_x, trees_y) + 4.8
                if i == 33:
                    end_x, end_y = 88.1, 65.8
                x1 = x0 + (end_x - x0) * run
                # A shallow initial glide, then an approach behind the treetops.
                # Each bird keeps its forward speed and levels its wings on arrival.
                y1 = y0 + (end_y - y0) * ease(0.09, 1, run) - 1.4 * np.sin(run * np.pi)
            else:
                x1 = x0 + (16.5 + (i % 6) * 0.8) * run
                y1 = (
                    y0
                    - 3.4 * ease(0.18, 1, run)
                    + 1.35 * np.sin(1.5 * np.pi * run + i * 0.04)
                )
                y1 -= 1.35 * np.sin(i * 0.04) * (1 - run)
            flap = np.sin(u * math.tau * (3.45 + 0.27 * (i % 4)) + i * 1.7)
            start = ease(0, 0.13, u)
            glide = 1 - 0.77 * ease(0.58, 0.90, u)
            scale = 1 + 0.15 * np.sin(np.pi * run) - (0.27 if settle else 0.05) * run
            tilt = (0.14 if settle else -0.10) * np.sin(np.pi * run)
            stamp_x, stamp_y = np.array([x1, y1]) * p.scale + p.origin
            pad = int(np.ceil(max(patch.shape[:2]) * 0.91)) + 2
            l = max(0, int(stamp_x) - pad)
            top = max(0, int(stamp_y) - pad)
            r = min(p.w, int(stamp_x) + pad + 1)
            b = min(p.h, int(stamp_y) + pad + 1)
            if l >= r or top >= b:
                continue
            yy, xx = np.mgrid[top:b, l:r].astype("f4")
            dx = (xx - stamp_x) / scale
            dy = (yy - stamp_y) / scale
            sx = dx * math.cos(tilt) + dy * math.sin(tilt)
            sy = -dx * math.sin(tilt) + dy * math.cos(tilt)
            wings = ease(0.13, 0.9, np.abs(sx) / max(ox, 1))
            sy -= (
                flap
                * start
                * glide
                * wings
                * (2.4 + (0.85 if near else 0))
                * p.scale[1]
                / 6.29
            )
            ink = cv2.remap(
                patch, (ox + sx).astype("f4"), (oy + sy).astype("f4"), cv2.INTER_LINEAR
            )
            opacity = 1 + 0.25 * start
            if settle:
                paper_y = (yy - p.origin[1]) / p.scale[1]
                horizon = np.interp((xx - p.origin[0]) / p.scale[0], trees_x, trees_y)
                if i == 33:
                    horizon = np.maximum(horizon, 61.4)
                # Original dark twigs occlude ink sooner than the lighter gaps.
                canopy = ease(horizon - 0.35, horizon + 2.35, paper_y)
                opacity = opacity * (1 - start * canopy)
            tile = out[top:b, l:r]
            tile[:] = np.uint8(
                np.clip(tile - ink * np.asarray(opacity)[..., None], 0, 255)
            )
        return out

    return frame


def volvelle(p):
    # Only the actual movable disc rotates. Distances use image pixels so the fixed
    # outer zodiac and the engraved cap on the brass pin remain concentric.
    cx, cy = 50.45, 56.98
    aspect = p.scale[0] / p.scale[1]
    x, y = p.x - cx, (p.y - cy) / aspect
    radius = np.hypot(x, y)
    disc = (1 - ease(37.55, 37.78, radius)) * ease(5.61, 5.94, radius)

    def frame(t):
        drive = ease(0.025, 0.87, t)
        settle = ease(0.77, 0.90, t) * (1 - ease(0.90, 1, t))
        angle = math.radians(-154 * drive - 1.45 * settle)
        c, s = math.cos(angle), math.sin(angle)
        turn = p.sample(cx + c * x + s * y, cy + (-s * x + c * y) * aspect)
        return blend(p.img, turn, disc)

    return frame


TAKES = {
    1: (winter, (-9, 0, 109, 152), 2.85),
    2: (aerostat, (27, -20, 100, 47), 2.72),
    3: (tower_bridge, (17, 24, 60, 68), 2.83),
    8: (swell, (-19, -40, 116, 134), 2.98),
    9: (iris, (29, 17, 60, 40), 1.92),
    10: (geese, (14, 1, 99, 72), 2.98),
    12: (volvelle, (10, 27, 91, 86), 2.46),
}


def render(month, scenes, folder):
    action, bounds, seconds = TAKES[month]
    p = Painting(scenes[str(month)], bounds)
    animate = action(p)
    still = folder / f"still-{month}.png"
    p.still.save(still)
    frames = round(seconds * FPS)
    name = OUT / f"{month:02}.mp4"
    tmp = folder / f"{month:02}.mp4"
    # Encode the whole exhibition plate. The camera is free to reframe the same take on resize.
    cmd = [
        os.environ.get("FFMPEG", "ffmpeg"),
        "-v",
        "error",
        "-y",
        "-loop",
        "1",
        "-framerate",
        str(FPS),
        "-i",
        str(still),
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{p.w}x{p.h}",
        "-r",
        str(FPS),
        "-i",
        "pipe:0",
        "-filter_complex",
        f"[0:v][1:v]overlay={p.offset[0]}:{p.offset[1]}:shortest=1",
        "-frames:v",
        str(frames),
        "-an",
        "-c:v",
        "libx264",
        "-preset",
        "fast",
        "-crf",
        "17",
        "-threads",
        "3",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(tmp),
    ]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
        try:
            for k in range(frames):
                img = animate(k / (frames - 1))
                proc.stdin.write(img.tobytes())
        finally:
            proc.stdin.close()
        if proc.wait():
            raise RuntimeError(f"Encoding failed for month {month}")
    OUT.mkdir(exist_ok=True)
    import shutil

    shutil.copyfile(tmp, name)
    print(month, name.stat().st_size, flush=True)


if __name__ == "__main__":
    import tempfile

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("months", nargs="+", type=int, choices=TAKES)
    args = parser.parse_args()
    cv2.setNumThreads(2)
    dump = "const fs=require('fs');eval(fs.readFileSync('web/months/scenes.js','utf8')+';process.stdout.write(JSON.stringify(monthPaintings))')"
    scenes = json.loads(
        subprocess.check_output(["node", "-e", dump], cwd=ROOT, encoding="utf8")
    )
    with tempfile.TemporaryDirectory() as d:
        for month in args.months:
            render(month, scenes, Path(d))
