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
from jellyfish import Jellyfish, save_still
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
        self.scene = scene
        reg = scene["surround"]
        im = Image.open(ART / reg["file"]).convert("RGB")
        if "filmPlate" in scene:
            # Encode the flying ink at full detail; the stationary paper in
            # portrait framing can still extend well above and below this take.
            crop = scene["filmPlate"]
            x = (crop["left"] - reg["left"]) * im.width / reg["width"]
            y = (crop["top"] - reg["top"]) * im.height / reg["height"]
            w = crop["width"] * im.width / reg["width"]
            h = crop["height"] * im.height / reg["height"]
            im = im.crop((x, y, x + w, y + h))
            reg = crop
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


def medusa(p):
    return Jellyfish(p.still.size, p.offset, (p.w, p.h), p.scene).frame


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
    # Hit targets and movable ink use the very same marks on the original paper.
    birds = p.scene["object"]["birds"]
    gray = cv2.cvtColor(p.img, cv2.COLOR_RGB2GRAY)
    black = cv2.morphologyEx(
        gray, cv2.MORPH_BLACKHAT, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (27, 19))
    )
    masks = np.zeros_like(gray)
    # Trees and calligraphy outside these tight ellipses stay on the paper.
    for x, y, rx, ry in birds:
        ellipse = ((p.x - x) / rx) ** 2 + ((p.y - y) / ry) ** 2 < 1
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
    front_x = [72, 74, 77, 79, 82, 85, 88, 91, 94, 96]
    front_y = [65, 61, 60, 60.3, 59.6, 58.8, 60.4, 61.6, 64.2, 68]
    stamps = []
    # Attribute overlapping support pixels to the nearest bird once.
    labels = np.zeros_like(gray)
    best = np.full_like(gray, 4, dtype="f4")
    for i, (x, y, rx, ry) in enumerate(birds):
        d = ((p.x - x) / rx) ** 2 + ((p.y - y) / ry) ** 2
        nearer = d < best
        labels[nearer] = i
        best[nearer] = d[nearer]
    for i, (x, y, rx, ry) in enumerate(birds):
        box = p.pts(
            [
                (x - rx - 0.4, y - ry - 0.65),
                (x + rx + 0.4, y + ry + 0.65),
            ]
        )
        (l, top), (r, b) = box
        patch = removed[top : b + 1, l : r + 1].copy()
        patch *= (
            (labels[top : b + 1, l : r + 1] == i) & (erase[top : b + 1, l : r + 1] > 0)
        )[..., None]
        ox, oy = (np.array([x, y]) * p.scale + p.origin) - [l, top]
        stamps.append((patch, ox, oy))

    # Birds sharing a bank take slightly different approaches. A leader turns
    # first; individuals behind it can coast or add a pair of powered strokes.
    rng = np.random.default_rng(318)
    journeys = []
    for i, (x, y, rx, ry) in enumerate(birds):
        near = i >= 14
        front = near and (i % 3 != 0 or y > 55)
        bank_x, bank_y = (front_x, front_y) if front else (trees_x, trees_y)
        if near:
            end_x = np.clip(x + rng.uniform(7, 22), 76 if front else 65, 91.5)
            rise = rng.uniform(3.5, 10.5)
            cross = rng.uniform(-6.8, 3.4)
        else:
            end_x = 64 + i * 0.96 + rng.uniform(-1.5, 1.5)
            rise = 6.7 if i < 6 else 3.0
            cross = 5.4 if i < 6 else -3.0
        end_y = np.interp(end_x, bank_x, bank_y) + 5.0
        dx, dy = end_x - x, end_y - y
        start = np.array([x, y])
        end = np.array([end_x, end_y])
        first = start + [dx * 0.34 + cross, dy * 0.12 - rise]
        final = end - [dx * 0.31 - cross * 0.60, dy * 0.46 + rng.uniform(1.2, 4.0)]
        delay = rng.uniform(0.006, 0.10) + (0.055 * (1 - i / 13) if not near else 0)
        land = rng.uniform(0.66, 0.94) if near else rng.uniform(0.88, 0.99)
        beat = rng.uniform(2.05, 3.55)
        coast = rng.uniform(0.31, 0.59)
        phase = rng.uniform(0, math.tau)
        farwing = rng.choice([-1, 1]) * rng.uniform(0.19, 0.44)
        # Find the shoulder in the darkest central brush marks; the head and
        # breast then retain their drawn shape as the wings flex on either side.
        patch, ox, oy = stamps[i]
        py, px = np.indices(patch.shape[:2])
        weight = patch.mean(axis=2) ** 2 * np.exp(
            -(((px - ox) / max(1, ox * 0.28)) ** 2)
            - ((py - oy) / max(1, oy * 0.5)) ** 2
        )
        mass = max(weight.sum(), 1.0)
        hinge = np.array(
            [(px * weight).sum() / mass - ox, (py * weight).sum() / mass - oy]
        )
        journeys.append(
            (
                (start, first, final, end),
                (bank_x, bank_y),
                (delay, land),
                (beat, coast, phase, farwing),
                hinge,
            )
        )

    def frame(t):
        if t <= 0:
            return p.img
        out = bare.copy()
        for i, ((x, y, rx, ry), (patch, ox, oy), journey) in enumerate(
            zip(birds, stamps, journeys)
        ):
            curve, (bank_x, bank_y), (delay, land), rhythm, hinge = journey
            begin, first, final, end = curve
            beat, coast, phase, farwing = rhythm
            if t >= land:
                continue
            near = i >= 14
            u = float(np.clip((t - delay) / (land - delay), 0, 1))
            run = 0.42 * u + 0.58 * ease(0, 1, u)
            left = 1 - run
            position = (
                left**3 * begin
                + 3 * left**2 * run * first
                + 3 * left * run**2 * final
                + run**3 * end
            )
            heading = (
                left**2 * (first - begin)
                + 2 * left * run * (final - first)
                + run**2 * (end - final)
            )
            launch = ease(0, 0.12, u)
            bank = math.sin(math.pi * run) * (
                float(first[0] - begin[0]) * 0.035 + 0.48 * math.sin(phase)
            )
            tilt = launch * np.clip(
                0.46 * math.atan2(heading[1] * 0.60, max(3, heading[0])) + bank * 0.17,
                -0.35,
                0.42,
            )
            # Unequal downstroke/recovery; the primaries lag behind the elbow.
            # A bird may hold its wings out through a bank before the next beat.
            glide = ease(coast - 0.13, coast, u) * (
                1 - ease(coast + 0.10, coast + 0.26, u)
            )
            power = launch * (1 - 0.94 * glide) * (1 - 0.62 * ease(0.72, 0.98, u))
            clock = (
                math.tau * (beat * (u + 0.09 * math.sin(2.6 * u)) + 0.09 * u * u)
                + phase
            )
            stroke = math.sin(clock + 0.24 * math.sin(clock))
            wrist = math.sin(clock - 0.73 + 0.21 * math.sin(clock - 0.73))
            x1, y1 = position
            y1 += power * (0.28 if near else 0.13) * math.sin(clock - 0.86)
            scale = 1 + 0.065 * math.sin(math.pi * run) - (0.34 if near else 0.21) * run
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
            arm = sx - hinge[0]
            sign = np.sign(arm)
            far = 1 + sign * farwing
            # Roll exposes one wing face and foreshortens the other. On the
            # recovery stroke the wrist draws the long outer primaries in.
            span = max(2.0, rx * p.scale[0] * 0.94)
            shoulder = 0.12 * span
            projection = np.clip(
                1 - 0.27 * power * max(0.0, -stroke) - 0.18 * sign * bank * launch,
                0.50,
                1.16,
            )
            length = np.maximum(0.0, np.abs(arm) - shoulder) / projection
            sx = hinge[0] + sign * (np.minimum(np.abs(arm), shoulder) + length)
            elbow = np.minimum(length, 0.43 * span)
            fingers = np.maximum(0.0, length - 0.43 * span)
            lift = power * far * (0.67 * elbow * stroke + 0.94 * fingers * wrist)
            tip = length / span
            sy -= lift + bank * launch * sign * span * 0.27 * tip
            ink = cv2.remap(
                patch, (ox + sx).astype("f4"), (oy + sy).astype("f4"), cv2.INTER_LINEAR
            )
            opacity = 1 + 0.18 * launch
            paper_y = (yy - p.origin[1]) / p.scale[1]
            horizon = np.interp((xx - p.origin[0]) / p.scale[0], bank_x, bank_y)
            # Individual wing tips pass below the local tree line before the body.
            canopy = ease(horizon - 0.25, horizon + 2.15, paper_y)
            opacity *= 1 - ease(0.54, 0.86, run) * canopy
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
    3: (medusa, (-18, -18, 87, 138), 2.88),
    8: (swell, (-19, -40, 116, 134), 2.98),
    9: (iris, (29, 17, 60, 40), 1.92),
    10: (geese, (14, 1, 99, 72), 2.98),
    12: (volvelle, (10, 27, 91, 86), 2.46),
}


def render(month, scenes, folder):
    action, bounds, seconds = TAKES[month]
    if month == 3:
        save_still(scenes[str(month)], ART)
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
