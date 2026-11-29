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
    # Print bare straw into the eave as its load breaks away. Each fall starts on the roof.
    roof = p.mask(
        [
            (51.3, 79.8),
            (60.6, 64.7),
            (65.7, 64.7),
            (70.3, 71.4),
            (68.1, 72.8),
            (63.2, 79.5),
            (57.1, 80.2),
        ]
    )
    thatch = p.img.copy()
    thatch[:] = (151, 133, 105)
    for _ in range(16000):
        x, y = p.rng.uniform(50, 71), p.rng.uniform(64, 81)
        light = int(p.rng.uniform(-53, 40))
        p.line(
            thatch,
            [(x, y), (x - 0.19, y + 0.38), (x - 0.45, y + 0.77)],
            tuple(max(0, n + light) for n in (145, 125, 98)),
            0.035,
        )
    grain = p.rng.normal(0, 3, p.x.shape)
    thatch = np.uint8(np.clip(thatch.astype(float) + grain[..., None], 0, 255))
    seed = p.rng.random((245, 6))

    def frame(t):
        release = (
            3.75 * np.exp(-(((p.x - 55.3) / 1.85) ** 2))
            + 5.45 * np.exp(-(((p.x - 59.6) / 2.75) ** 2))
            + 1.65 * np.exp(-(((p.x - 63.1) / 1.35) ** 2))
        )
        front = 79.84 - ease(0.12, 0.68, t) * (
            release + 0.22 * np.sin(p.x * 7.2) + 0.12 * np.sin(p.x * 13.3)
        )
        alpha = ease(-0.25, 0.2, p.y - front) * (roof / 255) * ease(0.07, 0.23, t)
        img = blend(p.img, thatch, alpha)
        for x0, delay, speed, drift, width, gray in seed:
            age = (t - 0.12 - 0.45 * delay - 0.10 * x0) / 0.34
            if not 0 < age < 1.35:
                continue
            x = 52.7 + 9.5 * x0
            y0 = 80.1 - 0.065 * (x - 54)
            fall = min(age, 1.0)
            x += fall * (0.6 + 1.2 * drift)
            y = y0 + (6.2 + 2.1 * x0) * fall**2
            rad = (0.055 + 0.27 * width**2) * (1 - 0.63 * fall)
            color = (int(196 + 28 * gray), int(183 + 25 * gray), int(158 + 30 * gray))
            p.poly(
                img,
                [
                    (x - rad, y),
                    (x - 0.34 * rad, y - rad * 0.7),
                    (x + rad, y - rad * 0.4),
                    (x + rad * 0.65, y + rad * 0.88),
                ],
                color,
            )
        return img

    return frame


def board(p):
    # The fixed frame, top hand and the right-hand hinge occlude the swinging leaf.
    corners = np.float32([(50.0, 29.1), (65.75, 27.9), (65.75, 54.6), (50.0, 54.15)])
    src = p.pts(corners).astype("f4")
    mask = p.mask(corners)
    hatch = p.sample(46.1 + ((p.x - 50) * 0.18) % 2.8, 32.3 + ((p.y - 28) * 0.57) % 17)
    back = blend(p.img, hatch, mask / 255)
    # The cord stretches across the empty measuring frame at the level of the lute.
    p.line(back, [(49.9, 41.4), (65.75, 36.6)], (86, 101, 132), 0.105)

    def frame(t):
        theta = 1.36 * ease(0.06, 0.77, t) + 0.065 * math.sin(
            max(0, t - 0.77) * 26
        ) * math.exp(-max(0, t - 0.77) * 10)
        if t < 0.06:
            return p.img
        span = 15.75 * math.cos(theta)
        z = math.sin(theta)
        dst = p.pts(
            [
                (65.75 - span, 29.1 - 4.0 * z),
                (65.75, 27.9),
                (65.75, 54.6),
                (65.75 - span, 54.15 + 3.5 * z),
            ]
        ).astype("f4")
        mat = cv2.getPerspectiveTransform(src, dst)
        out = back.copy()
        shade = dst.copy()
        shade[[0, 3]] += p.scale * [2.0 * z, 1.3 * z]
        shadow = np.zeros_like(mask)
        cv2.fillConvexPoly(shadow, shade.astype("i4"), 255)
        shadow = cv2.GaussianBlur(shadow, (0, 0), max(1.0, z * p.scale[0] * 0.34))
        out = blend(out, np.full_like(out, (49, 57, 83)), shadow / 255 * 0.35 * z)
        texture = cv2.warpPerspective(
            p.img, mat, (p.w, p.h), borderMode=cv2.BORDER_REPLICATE
        )
        texture = np.uint8(texture * (1 - 0.18 * z))
        alpha = cv2.warpPerspective(mask, mat, (p.w, p.h)) / 255
        out = blend(out, texture, alpha)
        cv2.line(
            out,
            tuple(dst[0].astype(int)),
            tuple(dst[3].astype(int)),
            (93, 100, 119),
            max(1, int(z * p.scale[0] * 0.24)),
            cv2.LINE_AA,
        )
        return out

    return frame


def branches(p):
    # Register trunks at the fence. Upper branches lag the first gust and overshoot on release.
    root = np.clip((54 - p.y) / 44, 0, 1.16)
    tree = ease(5, 21, p.x) * (1 - ease(65, 79, p.x))
    roofline = np.interp(
        p.x, [0, 19, 38, 45, 60, 72, 85, 100], [48, 49, 52, 40, 39, 36, 27, 26]
    )
    weight = root**1.30 * tree * (1 - ease(roofline - 3, roofline + 1, p.y))

    def frame(t):
        lag = 0.12 * np.clip((50 - p.y) / 50, 0, 1)
        u = np.maximum(0, t - lag)
        bend = 5.3 * ease(0.025, 0.29, u) * (1 - ease(0.31, 0.65, u))
        rebound = (
            -2.65
            * np.sin(np.clip((u - 0.48) / 0.52, 0, 1) * 2.6 * np.pi)
            * np.exp(-np.maximum(0, u - 0.48) * 4.7)
            * ease(0.48, 0.58, u)
        )
        dx = (bend + rebound) * weight
        return p.sample(p.x - dx, p.y - dx * 0.15 + np.sin(p.x * 0.11) * dx * 0.16)

    return frame


def sail(p):
    outline = [
        (61.5, 41.2),
        (64.4, 42.3),
        (69.3, 40.9),
        (74, 38.9),
        (79.5, 35),
        (83.2, 30.1),
        (87.3, 21.7),
        (89.6, 25.3),
        (90.3, 26),
        (90.4, 29.7),
        (91.7, 30.1),
        (93.9, 33.5),
        (95.1, 34.5),
        (97.6, 33.7),
        (96, 35.3),
        (91, 38.2),
        (87, 41.5),
        (83.4, 43.5),
        (81.2, 45),
        (79.3, 51.4),
        (78, 60.8),
        (76.7, 61.4),
        (72.2, 58.4),
        (68, 55.1),
        (66.4, 52),
        (64.7, 50.6),
        (62, 49),
        (61.8, 45),
    ]
    mask = p.mask(outline)
    expanded = cv2.dilate(mask, np.ones((5, 5), np.uint8))
    # Continue the cloud wash, horizon and turquoise sea behind the canvas.
    # Sample clean watercolour from the left of the same sheet.
    sky = p.sample(25.8 + (p.x - 60) * 0.45, 23.3 + (p.y - 33) * 0.66)
    sea = p.sample(20.1 + (p.x - 60) * 0.17, 57.3 + (p.y - 52) * 0.54)
    horizon = 51.2 - 0.031 * (p.x - 68) + 0.22 * np.sin(p.x * 0.94)
    repair = blend(sky, sea, ease(horizon - 0.5, horizon + 0.25, p.y))
    # The low pink far shore is visible on the right side of the original sail.
    shore = p.sample(89.4 + (p.x - 74) * 0.17, p.y)
    distant = ease(67, 81, p.x) * ease(47.7, 50.6, p.y) * (1 - ease(56.3, 57.2, p.y))
    repair = blend(repair, shore, distant)
    border = cv2.dilate(expanded, np.ones((9, 9), np.uint8))
    washed = cv2.inpaint(p.img, border, 5, cv2.INPAINT_NS)
    edge = cv2.distanceTransform(expanded, cv2.DIST_L2, 5)
    repair = blend(repair, washed, 0.82 * (1 - ease(0, p.scale[0] * 1.6, edge)))
    back = blend(p.img, repair, expanded / 255)
    # Gather toward the painted hem. Its head and both outboard ties stay on their ropes.
    hem = np.array(outline[:14])
    line = np.interp(p.x, hem[:, 0], hem[:, 1])

    def frame(t):
        haul = ease(0.07, 0.41, t) * 0.39 + ease(0.39, 0.82, t) * 0.61
        if haul == 0:
            return p.img
        scale = 1 - haul * 0.63
        d = (p.y - line) / scale
        pleat = np.sin(d * 0.68 + p.x * 0.33) * haul
        sx = p.x + haul * np.sin(d * 0.19) * 0.6
        sy = line + d + pleat * 0.61
        mx = (sx * p.scale[0] + p.origin[0]).astype("f4")
        my = (sy * p.scale[1] + p.origin[1]).astype("f4")
        fabric = cv2.remap(
            p.img, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE
        )
        a = cv2.remap(mask, mx, my, cv2.INTER_LINEAR) / 255
        fabric = np.uint8(
            np.clip(fabric * (1 + haul * (pleat * 0.13 - 0.046))[..., None], 0, 255)
        )
        out = blend(back, fabric, a)
        return out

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
    masks = []
    for x, y in birds:
        zone = ((p.x - x) / 1.45) ** 2 + ((p.y - y) / 1.65) ** 2 < 1
        masks.append(
            cv2.dilate(np.uint8(zone & (black > 9)) * 255, np.ones((3, 3), np.uint8))
        )
    mask = np.maximum.reduce(masks)
    bare = cv2.inpaint(p.img, mask, 3, cv2.INPAINT_TELEA)
    washed = (89, 83, 74)

    def frame(t):
        img = p.img.copy()
        for i, ((x0, y0), m) in enumerate(zip(birds, masks)):
            u = float(np.clip((t - 0.014 * (13 - i)) / 0.79, 0, 1))
            if u <= 0:
                continue
            cv2.copyTo(bare, m, img)
            a = ease(0, 1, u)
            x1 = 23.7 + (i % 7) * 3.25 + (i // 7) * 1.65 + 1.15 * np.sin(i * 1.83)
            y1 = 62.4 + 1.45 * np.sin(i * 1.23) + (i // 7) * 2.45
            x = x0 + (x1 - x0) * a + (6.1 + 2.4 * np.sin(i * 0.83)) * np.sin(a * np.pi)
            y = (
                y0
                + (y1 - y0) * a
                - (3.0 + 0.85 * np.cos(i * 1.26)) * np.sin(2 * np.pi * a)
            )
            flare = ease(0.67, 0.88, u)
            settle = ease(0.84, 0.99, u)
            size = (1.05 + 0.68 * np.sin(np.pi * a) + 0.27 * a) * (
                0.91 + 0.15 * np.sin(i * 1.9)
            )
            flap = (
                np.sin(2 * np.pi * (2.6 * u + i * 0.091)) * (1 - flare) - 0.82 * flare
            ) * (1 - settle)
            span = size * (1 - 0.69 * settle)

            def shape(pts, col, x=x, y=y):
                p.poly(img, [(x + dx, y + dy) for dx, dy in pts], col)

            # Body/neck lead the stroke; bend at the wrist before fanning the primaries to brake.
            shape(
                [
                    (-0.58 * size, 0.10 * size),
                    (0.36 * size, -0.14 * size),
                    (0.90 * size, -0.30 * size),
                    (1.10 * size, -0.41 * size),
                    (1.04 * size, -0.19 * size),
                    (0.61 * size, -0.08 * size),
                    (0.21 * size, 0.29 * size),
                    (-0.31 * size, 0.26 * size),
                ],
                washed,
            )
            for side in [-1, 1]:
                elbow = span * (0.30 if side < 0 else 0.44)
                tip = span * (1.04 if side < 0 else 0.82)
                shape(
                    [
                        (-0.18 * size, 0),
                        (side * elbow, -0.28 * size + flap * span * 0.69),
                        (side * tip, -0.52 * size + flap * span * 1.36),
                        (side * tip * 0.81, -0.11 * size + flap * span * 1.3),
                        (side * elbow, 0.13 * size + flap * span * 0.66),
                        (0.12 * size, 0.10 * size),
                    ],
                    (96 + side * 5, 88 + side * 5, 79 + side * 5),
                )
            if flare:
                for leg in [-0.14, 0.12]:
                    p.line(
                        img,
                        [
                            (x + leg, y + 0.18 * size),
                            (x + leg - 0.1, y + 0.18 * size + 0.50 * flare),
                            (x + leg + 0.12, y + 0.18 * size + 0.54 * flare),
                        ],
                        washed,
                        0.055,
                    )
        return img

    return frame


def folio(p):
    # Both covers rest on the original lectern. The loose leaf curls about its gutter.
    st = np.array([77.15, 59.65])
    sb = np.array([77.95, 63.56])
    rt = np.array([84.95, 57.63])
    rb = np.array([90.00, 60.76])
    lt = np.array([72.18, 57.98])
    lb = np.array([68.47, 60.68])
    tile = np.float32([(0, 0), (319, 0), (319, 169), (0, 169)])
    rq = [st, rt, rb, sb]
    src = cv2.warpPerspective(
        p.img, cv2.getPerspectiveTransform(p.pts(rq).astype("f4"), tile), (320, 170)
    )
    ink = src.copy()

    def write_page(im, offset):
        for i in range(7):
            y = 32 + i * 16
            for j in range(16):
                x = 47 + j * 14
                if i < 2 and j < 3:
                    continue
                y0 = y + (j % 3) - 1
                line = np.int32(
                    [
                        (x, y0 + 2),
                        (x + 2, y0 - 4),
                        (x + 3, y0 + 1),
                        (x + 6, y0 - 4),
                        (x + 7, y0 + 1),
                        (x + 9, y0),
                    ]
                )
                cv2.polylines(
                    im,
                    [line],
                    False,
                    (107, 78, 58) if i != offset else (154, 70, 51),
                    1,
                    cv2.LINE_AA,
                )
        cv2.rectangle(im, (42, 21), (79, 56), (141, 66, 53), -1)
        cv2.rectangle(im, (44, 23), (77, 54), (196, 153, 76), 1)
        cv2.ellipse(im, (60, 38), (9, 11), 0, -94, 91, (222, 191, 116), 3, cv2.LINE_AA)
        cv2.line(im, (56, 27), (56, 49), (226, 192, 111), 3, cv2.LINE_AA)

    write_page(ink, 3)
    verso = cv2.flip(src, 1)
    write_page(verso, 4)
    paper = p.img.copy()

    def put(im, tex, dst):
        q = p.pts(dst).astype("f4")
        m = cv2.getPerspectiveTransform(tile, q)
        patch = cv2.warpPerspective(tex, m, (p.w, p.h), borderMode=cv2.BORDER_REPLICATE)
        return blend(im, patch, p.mask(dst) / 255)

    under = put(paper, ink, rq)

    def frame(t):
        u = ease(0.065, 0.88, t)
        if not u:
            return paper
        out = under.copy()

        # Each narrow surface element has its own angle and depth as the curl travels to the spine.
        def edge(s):
            theta = np.pi * u + np.sin(np.pi * u) * 0.88 * (s - 0.25)
            cs = np.cos(theta) * s
            lift = np.sin(theta) * s
            top = st + ((rt - st) if cs >= 0 else (st - lt)) * cs
            bottom = sb + ((rb - sb) if cs >= 0 else (sb - lb)) * cs
            top = top + np.array([-0.32, -4.75]) * lift
            bottom = bottom + np.array([0.28, -5.65]) * lift
            return top, bottom, theta

        a, b, ang = edge(1)
        shadow = p.mask(
            [
                st,
                sb,
                b + np.array([0.9, 0.4]) * np.sin(u * np.pi),
                a + np.array([0.7, 0.4]) * np.sin(u * np.pi),
            ]
        )
        shadow = cv2.GaussianBlur(shadow, (0, 0), max(0.5, p.scale[0] * 0.19))
        out = blend(
            out,
            np.full_like(out, (72, 45, 29)),
            shadow / 255 * np.sin(u * np.pi) * 0.39,
        )
        for k in range(28):
            v = k / 28
            w = (k + 1) / 28
            ta, ba, ang = edge(v)
            tb, bb, _ = edge(w)
            tex = src if ang < np.pi / 2 else verso
            strip = tex[:, round(319 * v) : max(round(319 * v) + 1, round(319 * w) + 1)]
            shade = 1 - 0.20 * np.sin(ang) ** 2
            strip = np.uint8(strip * shade)
            q = p.pts([ta, tb, bb, ba]).astype("f4")
            if abs(cv2.contourArea(q)) < 0.4:
                continue
            source = np.float32(
                [(0, 0), (strip.shape[1] - 1, 0), (strip.shape[1] - 1, 169), (0, 169)]
            )
            mat = cv2.getPerspectiveTransform(source, q)
            colored = cv2.warpPerspective(
                strip, mat, (p.w, p.h), borderMode=cv2.BORDER_REPLICATE
            )
            cv2.copyTo(colored, p.mask([ta, tb, bb, ba]), out)
        p.line(out, [a, b], (177, 146, 109), 0.105)
        return out

    return frame


TAKES = {
    1: (winter, (47, 61, 74, 92), 1.98),
    2: (board, (42, 20, 70, 62), 1.85),
    3: (branches, (-5, -2, 86, 58), 2.22),
    8: (sail, (18, 12, 101, 70), 2.10),
    9: (iris, (29, 17, 60, 40), 1.92),
    10: (geese, (14, 5, 57, 71), 2.72),
    12: (folio, (64, 50, 94, 68), 1.93),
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
