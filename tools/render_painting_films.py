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


def specimen(p):
    # Register the museum's contact print underneath its three terminal leaflets.
    print_image = np.asarray(Image.open(ART / "03.webp").convert("RGB"))
    leaf_mask = np.asarray(Image.open(ART / "03-specimen-mask.webp").convert("L"))
    h, w = leaf_mask.shape
    sx = (p.x * w / 100 - 0.5).astype("f4")
    sy = (p.y * h / 100 - 0.5).astype("f4")
    mask = cv2.remap(leaf_mask, sx, sy, cv2.INTER_LINEAR)
    paper = cv2.remap(print_image, sx, sy, cv2.INTER_LINEAR)
    restore = (
        cv2.GaussianBlur(cv2.dilate(mask, np.ones((11, 11), np.uint8)), (0, 0), 1.15)
        / 255
    )
    back = blend(p.img, paper, restore)
    # Premultiplied pigment prevents a blue fringe as the serrated edges leave the paper.
    alpha = mask.astype("f4") / 255
    pigment = np.maximum(
        0, p.img.astype("f4") - back.astype("f4") * (1 - alpha[..., None])
    )
    shadow_color = np.float32([19, 37, 49])

    def frame(t):
        if t <= 0:
            return p.img
        pull = ease(0.16, 0.87, t)
        lift = ease(0, 0.48, t)
        x_shift = -128 * pull
        y_shift = 57 * pull
        # The stalk is picked up first. The tips trail and flex as the specimen tilts.
        squash = 1 - 0.12 * lift
        x = (p.x - x_shift - 8) / squash + 8
        along = np.clip((x - 15) / 85, 0, 1)
        flight = ease(0.015 + 0.23 * along, 0.38 + 0.22 * along, t)
        height = (8 + 10 * (1 - along)) * flight
        arc = 3.1 * np.sin(along * math.pi * 1.9 - 6.2 * t) * flight
        y = 60 + (p.y - 60 - y_shift + height - arc) / (1 - 0.15 * flight)
        mx = (x * p.scale[0] + p.origin[0]).astype("f4")
        my = (y * p.scale[1] + p.origin[1]).astype("f4")
        a = cv2.remap(alpha, mx, my, cv2.INTER_LINEAR)
        color = cv2.remap(pigment, mx, my, cv2.INTER_LINEAR)
        # The raised leaf casts its own displaced shadow, revealing the white print.
        shade = cv2.remap(
            alpha,
            (mx - 3.8 * flight * p.scale[0]).astype("f4"),
            (my - 6.4 * flight * p.scale[1]).astype("f4"),
            cv2.INTER_LINEAR,
        )
        shade = cv2.GaussianBlur(shade, (0, 0), max(0.7, 0.42 * p.scale[0] * lift))
        base = blend(back, shadow_color, shade * 0.43 * lift)
        light = 1 + 0.10 * flight - 0.09 * flight * along
        out = base * (1 - a[..., None]) + color * light[..., None]
        return np.uint8(np.clip(out, 0, 255))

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
    # Preserve the original ink and shadows in the matte's fine rigging.
    mask = cv2.GaussianBlur(mask, (0, 0), 0.55)
    hole = cv2.dilate(np.uint8(mask > 9) * 255, np.ones((5, 5), np.uint8))
    small = cv2.resize(p.img, None, fx=0.32, fy=0.32, interpolation=cv2.INTER_AREA)
    bare = cv2.inpaint(
        small, cv2.resize(hole, (small.shape[1], small.shape[0])), 5, cv2.INPAINT_TELEA
    )
    bare = cv2.resize(bare, (p.w, p.h), interpolation=cv2.INTER_CUBIC)
    # Reconstruct coloured water beneath the keel, using local paint granulation.
    water = p.sample(22.2 + (p.x % 8) * 0.39, 62.5 + (p.y - 62) * 0.76)
    bare = blend(bare, water, ease(61, 68, p.y) * 0.85)
    bare = blend(p.img, bare, hole / 255)
    aspect = p.scale[0] / p.scale[1]
    cx, cy = 58.8, 65.2
    depth = np.clip((p.y - 51) / 51, 0, 1.40)
    sea = (
        ease(55, 69, p.y)
        * ease(16, 27, p.x)
        * (1 - ease(110, 118, p.x))
        * (1 - ease(110, 132, p.y))
    )

    def wave(x, t):
        phase = (x - 98 + 109 * t) / 66 * 2 * np.pi
        return -4.45 * np.cos(phase) - 0.85 * np.cos(2 * phase + 0.38)

    def frame(t):
        if t <= 0:
            return p.img
        env = ease(0, 0.16, t) * (1 - 0.39 * ease(0.74, 1, t))
        bow = wave(78, t - 0.03)
        stern = wave(37, t - 0.055)
        pitch = np.arctan2((bow - stern) * env, 41 * aspect)
        heave = (0.56 * bow + 0.44 * stern) * env
        surge = 0.91 * np.sin(2 * np.pi * t * 1.72) * env
        phase = (p.x - 98 + 109 * t + 10 * depth) / 66 * 2 * np.pi
        dy = (
            env
            * sea
            * (
                3.7 * np.cos(phase)
                + 0.78 * np.cos(phase * 2 + 0.7)
                + 1.35 * np.sin(depth * 15 + phase * 0.54)
            )
        )
        dx = -env * sea * (0.45 + depth) * np.sin(phase)
        mx = ((p.x + dx) * p.scale[0] + p.origin[0]).astype("f4")
        my = ((p.y + dy) * p.scale[1] + p.origin[1]).astype("f4")
        surf = cv2.remap(
            bare, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE
        )
        crest = 0.5 + 0.5 * np.cos(phase + depth * 17 + 0.45 * np.sin(p.x * 0.11))
        surf = blend(
            surf,
            np.broadcast_to(np.float32([198, 225, 214]), surf.shape),
            sea * env * (0.11 + 0.17 * depth) * crest**6,
        )
        surf = blend(
            surf,
            np.broadcast_to(np.float32([65, 118, 135]), surf.shape),
            sea * env * 0.14 * (1 - crest) ** 3,
        )
        x = (p.x - cx - surge) * aspect
        y = p.y - cy - heave
        mx = (
            (cx + (np.cos(pitch) * x + np.sin(pitch) * y) / aspect) * p.scale[0]
            + p.origin[0]
        ).astype("f4")
        my = (
            (cy - np.sin(pitch) * x + np.cos(pitch) * y) * p.scale[1] + p.origin[1]
        ).astype("f4")
        vessel = cv2.remap(
            p.img, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE
        )
        a = cv2.remap(mask, mx, my, cv2.INTER_LINEAR) / 255
        assembled = blend(surf, vessel, a)
        return cv2.addWeighted(
            p.img, 1 - ease(0, 0.12, t), assembled, ease(0, 0.12, t), 0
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
    birds = [
        (19.8, 10),
        (22, 12.3),
        (23.1, 13.3),
        (25.1, 14.7),
        (26.5, 17.1),
        (27.9, 18.5),
        (32, 20.6),
        (34.5, 21.6),
        (37.4, 22.7),
        (39.4, 23.9),
        (40.8, 25.3),
        (42.8, 26.9),
        (44.6, 28.3),
        (46.3, 29.3),
    ]
    gray = cv2.cvtColor(p.img, cv2.COLOR_RGB2GRAY)
    black = cv2.morphologyEx(
        gray, cv2.MORPH_BLACKHAT, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (27, 17))
    )
    mask = np.zeros_like(gray)
    for x, y in birds:
        zone = ((p.x - x) / 1.48) ** 2 + ((p.y - y) / 1.7) ** 2 < 1
        mask[zone & (black > 7)] = 255
    bare = cv2.inpaint(
        p.img, cv2.dilate(mask, np.ones((3, 3), np.uint8)), 3, cv2.INPAINT_TELEA
    )

    def frame(t):
        if t <= 0:
            return p.img
        out = cv2.addWeighted(p.img, 1 - ease(0, 0.09, t), bare, ease(0, 0.09, t), 0)
        silhouettes = out.copy()
        for i, (x0, y0) in enumerate(birds):
            lag = 0.055 * (13 - i) / 13
            u = max(0, t - lag)
            bank = ease(0.20, 0.73, u)
            # Forward speed remains positive through the bank. Climb gently above the ridge.
            x = x0 + (18.7 + (0.28 * i)) * u + 2.8 * bank
            y = (
                y0
                + 2.6 * np.sin(u * np.pi * 1.15)
                - 4.4 * bank
                - 0.45 * u
                + 0.26 * np.sin(u * 21 + i)
            )
            size = (0.85 + 0.29 * np.sin(i * 1.74)) * (
                1 + 0.40 * ease(0, 0.46, u) - 0.25 * bank
            )
            flapping = 1 - ease(0.59, 0.84, u) * 0.94
            phase = 2 * np.pi * (u * (4.08 + 0.10 * np.sin(i)) + i * 0.273)
            lift = np.sin(phase) * flapping
            wrist = np.sin(phase - 0.48) * flapping

            # Long neck and trailing feet carry the forward axis. Far primaries
            # foreshorten in the turn, while the near wing shows its full stroke.
            def silhouette(pts, col, ox=x, oy=y, size=size):
                p.poly(
                    silhouettes,
                    [(ox + dx * size, oy + dy * size) for dx, dy in pts],
                    col,
                )

            far = 0.73 - 0.31 * bank
            silhouette(
                [
                    (-0.29, 0.03),
                    (-0.58, -(0.68 + wrist * 0.66) * far),
                    (-1.00, -(1.16 + lift * 1.43) * far),
                    (-0.63, -(0.75 + lift * 0.96) * far),
                    (-0.13, -(0.31 + wrist * 0.21) * far),
                    (0.26, 0.06),
                ],
                (116, 105, 90),
            )
            silhouette(
                [
                    (-0.89, 0.21),
                    (-0.53, 0.035),
                    (-0.24, -0.10),
                    (0.10, -0.095),
                    (0.41, -0.14),
                    (0.78, -0.26),
                    (1.00, -0.25),
                    (1.13, -0.18),
                    (0.92, -0.15),
                    (0.45, -0.03),
                    (0.10, 0.17),
                    (-0.35, 0.23),
                ],
                (95, 86, 74),
            )
            silhouette(
                [
                    (-0.40, 0.09),
                    (-0.55, 0.32 + wrist * 0.59),
                    (-0.82, 0.59 + lift * 1.24),
                    (-0.91, 0.76 + lift * 1.34),
                    (-0.60, 0.60 + lift * 0.86),
                    (-0.21, 0.45 + wrist * 0.40),
                    (0.17, 0.10),
                ],
                (99, 90, 77),
            )
        return cv2.addWeighted(
            out, 1 - 0.92 * ease(0, 0.09, t), silhouettes, 0.92 * ease(0, 0.09, t), 0
        )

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
    3: (specimen, (-20, 10, 104, 120), 2.58),
    8: (swell, (-19, -40, 116, 134), 2.85),
    9: (iris, (29, 17, 60, 40), 1.92),
    10: (geese, (14, 1, 81, 39), 2.82),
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
