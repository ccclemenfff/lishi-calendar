"""Animate the March lithograph with a separately articulated curve for each strand."""

from pathlib import Path

import cv2
import numpy as np
from PIL import Image

SOURCES = Path(__file__).with_name("painting_sources")
CENTER = np.array([516.0, 168.0])
ANGLE = np.deg2rad(40)
BASIS = np.array([[np.cos(ANGLE), np.sin(ANGLE)], [-np.sin(ANGLE), np.cos(ANGLE)]])
# Measured in a 900 x 540 window on the plate; x,y extend beyond that crop.
# Each stroke has its own points, half-width, fold spacing, water drag and pigment.
STRANDS = [
    (
        [
            (417, 111),
            (402, 144),
            (378, 152),
            (364, 145),
            (367, 134),
            (379, 136),
            (380, 150),
            (362, 171),
            (330, 176),
            (314, 166),
        ],
        1.6,
        1.2,
        0.48,
        (170, 159, 159),
    ),
    (
        [
            (430, 132),
            (405, 173),
            (371, 189),
            (341, 183),
            (325, 196),
            (335, 215),
            (358, 210),
            (356, 195),
            (343, 195),
            (333, 224),
            (309, 244),
            (269, 245),
            (238, 231),
        ],
        2.2,
        1.8,
        0.64,
        (178, 148, 146),
    ),
    (
        [
            (456, 145),
            (456, 178),
            (433, 205),
            (402, 212),
            (382, 223),
            (381, 247),
            (364, 272),
            (347, 270),
            (343, 256),
            (356, 251),
        ],
        1.4,
        2.1,
        0.82,
        (180, 186, 181),
    ),
    (
        [
            (485, 177),
            (472, 212),
            (446, 223),
            (436, 243),
            (447, 258),
            (462, 252),
            (461, 239),
            (446, 235),
            (427, 255),
            (421, 280),
            (398, 301),
            (362, 301),
            (338, 314),
        ],
        2.6,
        1.4,
        0.67,
        (177, 151, 150),
    ),
    (
        [
            (517, 198),
            (510, 227),
            (489, 249),
            (492, 272),
            (518, 280),
            (531, 264),
            (525, 251),
            (513, 252),
            (501, 269),
            (494, 300),
            (466, 322),
            (441, 324),
        ],
        1.4,
        1.8,
        0.52,
        (179, 180, 186),
    ),
    (
        [
            (549, 219),
            (559, 249),
            (544, 277),
            (520, 295),
            (508, 325),
            (520, 343),
            (541, 331),
            (538, 315),
            (522, 316),
            (506, 344),
            (487, 366),
            (453, 374),
        ],
        1.8,
        2.6,
        0.75,
        (197, 170, 150),
    ),
    (
        [
            (588, 241),
            (596, 265),
            (618, 284),
            (620, 305),
            (609, 315),
            (596, 309),
            (596, 297),
            (603, 293),
            (611, 304),
            (603, 328),
            (577, 343),
            (559, 342),
        ],
        1.55,
        1.35,
        0.81,
        (177, 162, 153),
    ),
    (
        [
            (416, 109),
            (388, 141),
            (365, 143),
            (340, 154),
            (318, 181),
            (286, 191),
            (249, 178),
            (219, 180),
            (203, 198),
            (181, 203),
        ],
        2.4,
        1.15,
        0.56,
        (180, 159, 149),
    ),
    (
        [
            (440, 133),
            (424, 168),
            (389, 184),
            (365, 209),
            (347, 237),
            (315, 249),
            (277, 244),
            (236, 222),
            (204, 224),
            (179, 248),
            (143, 256),
            (112, 247),
        ],
        7.3,
        2.35,
        0.84,
        (176, 187, 190),
    ),
    (
        [
            (453, 149),
            (446, 184),
            (426, 214),
            (399, 231),
            (371, 246),
            (361, 266),
            (340, 274),
            (317, 265),
            (315, 248),
            (330, 245),
            (338, 258),
            (330, 276),
            (304, 289),
            (273, 290),
            (247, 307),
        ],
        2.0,
        1.45,
        0.91,
        (196, 154, 148),
    ),
    (
        [
            (472, 166),
            (473, 202),
            (453, 233),
            (429, 253),
            (415, 280),
            (390, 302),
            (354, 306),
            (314, 294),
            (292, 303),
            (282, 327),
            (252, 342),
            (208, 335),
            (171, 347),
            (158, 368),
        ],
        10.4,
        1.65,
        0.98,
        (198, 163, 147),
    ),
    (
        [
            (493, 184),
            (486, 220),
            (489, 247),
            (470, 265),
            (439, 281),
            (424, 309),
            (397, 332),
            (359, 342),
            (331, 359),
            (328, 379),
            (344, 388),
            (361, 379),
            (364, 366),
        ],
        2.75,
        2.65,
        0.78,
        (173, 185, 188),
    ),
    (
        [
            (521, 200),
            (526, 241),
            (509, 269),
            (502, 305),
            (478, 334),
            (442, 349),
            (416, 369),
            (400, 409),
            (368, 429),
            (323, 420),
            (291, 422),
            (263, 448),
            (222, 459),
            (178, 442),
            (142, 449),
        ],
        8.1,
        2.85,
        0.94,
        (183, 200, 194),
    ),
    (
        [
            (552, 222),
            (561, 253),
            (554, 279),
            (531, 302),
            (520, 337),
            (497, 361),
            (468, 372),
            (459, 393),
            (472, 410),
            (495, 406),
            (503, 392),
        ],
        1.55,
        0.95,
        0.57,
        (157, 157, 172),
    ),
    (
        [
            (577, 237),
            (583, 268),
            (567, 307),
            (566, 344),
            (553, 369),
            (521, 394),
            (501, 419),
            (494, 449),
            (466, 470),
            (428, 475),
            (404, 495),
            (406, 516),
            (429, 523),
            (452, 507),
        ],
        5.7,
        1.85,
        0.88,
        (189, 147, 143),
    ),
    (
        [
            (605, 249),
            (610, 281),
            (602, 313),
            (582, 343),
            (576, 377),
            (555, 401),
            (520, 414),
            (495, 440),
            (480, 471),
            (455, 492),
            (419, 503),
            (383, 529),
            (369, 567),
        ],
        1.6,
        2.4,
        0.87,
        (178, 176, 166),
    ),
]


def smooth(a, b, x):
    u = np.clip((x - a) / (b - a), 0.0, 1.0)
    return u * u * (3 - 2 * u)


def bell_pose(t):
    squeeze = smooth(0.015, 0.31, t) * (1 - smooth(0.34, 0.83, t))
    travel = 75 * (0.76 * smooth(0.07, 0.56, t) + 0.24 * smooth(0.36, 0.95, t))
    roll = 0.04 * np.sin(np.pi * t) ** 2
    rot = np.array([[np.cos(roll), -np.sin(roll)], [np.sin(roll), np.cos(roll)]])
    stretch = BASIS.T @ np.diag([1 - 0.22 * squeeze, 1 + 0.24 * squeeze]) @ BASIS
    return rot @ stretch, -BASIS[1] * travel


def spline(points):
    p = np.asarray(points, dtype=float)
    extended = np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]])
    t = np.linspace(0, 1, 12, endpoint=False)[:, None]
    sections = []
    for a, b, c, d in zip(extended, extended[1:], extended[2:], extended[3:]):
        sections.append(
            b
            + 0.5
            * (
                (c - a) * t
                + (2 * a - 5 * b + 4 * c - d) * t * t
                + (-a + 3 * b - 3 * c + d) * t**3
            )
        )
    pts = np.vstack([*sections, p[-1:]])
    dist = np.r_[0, np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))]
    arc = np.linspace(0, dist[-1], max(36, round(dist[-1] / 2.8)))
    return np.column_stack([np.interp(arc, dist, axis) for axis in pts.T]), arc


class Strand:
    def __init__(self, spec, index):
        points, self.width, self.folds, self.drag, self.pigment = spec
        self.rest, self.arc = spline(points)
        self.edges = np.diff(self.rest, axis=0)
        self.u = self.arc / self.arc[-1]
        self.phase = (index * 2.39996) % (2 * np.pi)
        self.hand = 1 if index % 3 == 0 else -1
        self.delay = np.clip(self.arc / 760, 0, 0.60) * (0.62 + self.drag * 0.50)
        self.root = self.rest[0]

    def pose(self, t, matrix, shift):
        # Propagate the pull along this strand's arc length. Rebuild it link by
        # link so a curl can open and trail without rubber-stretching its ink.
        root = CENTER + matrix @ (self.root - CENTER) + shift
        phase = t - self.delay
        advance = 0.76 * smooth(0.07, 0.56, phase) + 0.24 * smooth(0.36, 0.95, phase)
        droot = matrix @ (self.root - CENTER) - (self.root - CENTER)
        trial = (
            self.rest
            + droot * (1 - self.u[:, None]) ** 2
            - 75 * advance[:, None] * BASIS[1]
        )
        impulse = smooth(0.07, 0.41, phase) - smooth(0.43, 0.78, phase)
        release = smooth(0.36, 0.72, phase) - smooth(0.65, 1.15, phase)
        bend = self.hand * impulse * (12 + 21 * self.drag) - release * (
            17 + 10 * np.cos(self.phase)
        )
        envelope = np.sin(1.9 * self.u) ** 1.2
        sway = (
            envelope
            * bend
            * (0.42 + 0.58 * np.sin(self.phase + self.u * (1.2 + self.folds)))
        )
        trial += sway[:, None] * BASIS[0]
        tangent = np.diff(trial, axis=0)
        tangent /= np.maximum(np.linalg.norm(tangent, axis=1)[:, None], 1e-6)
        # The already-propelled bell draws larger loose bends toward its wake.
        # At the end the edges retain their own relaxed curvature.
        tension = (
            (0.34 + 0.16 * self.drag) * impulse[1:] * smooth(0.05, 0.52, self.u[1:])
        )
        tangent = tangent * (1 - tension[:, None]) + BASIS[1] * tension[:, None]
        tangent /= np.maximum(np.linalg.norm(tangent, axis=1)[:, None], 1e-6)
        lengths = np.linalg.norm(self.edges, axis=1) * (1 + 0.024 * impulse[1:])
        pts = np.vstack([root, root + np.cumsum(tangent * lengths[:, None], axis=0)])
        turn = (
            self.phase
            + self.u * np.pi * self.folds
            + 0.44 * np.sin(7 * self.u + self.phase)
        )
        twist = np.cos(turn + 0.59 * self.hand * (impulse - release) * envelope)
        return pts, twist

    def paint(self, img, pts, twist, scale):
        # Each ribbon is a translucent engraved strip. Width, changing face and
        # pigment stay attached to its material coordinates throughout the shot.
        tangent = np.gradient(pts, axis=0)
        normal = np.column_stack([-tangent[:, 1], tangent[:, 0]]) / np.maximum(
            np.linalg.norm(tangent, axis=1)[:, None], 1e-6
        )
        width = (
            self.width * scale * (0.17 + 0.83 * np.abs(twist)) * (1 - self.u) ** 0.66
        )
        pad = max(width) + 3
        left, top = np.maximum(0, np.floor(pts.min(0) - pad).astype(int))
        right, bottom = np.minimum(
            img.shape[1::-1], np.ceil(pts.max(0) + pad).astype(int)
        )
        if right <= left or bottom <= top:
            return
        mask = np.zeros((bottom - top, right - left), "uint8")
        local = pts - [left, top]

        # Successive ink bands follow the twist. Draw them into one opacity
        # buffer so fine inner highlights never erase a crossing strand.
        def band(lo, hi, values):
            plus = np.int32(np.rint(16 * (local + normal * (hi * width)[:, None])))
            minus = np.int32(np.rint(16 * (local + normal * (lo * width)[:, None])))
            for i in range(len(local) - 1):
                quad = np.array(
                    [plus[i], plus[i + 1], minus[i + 1], minus[i]], np.int32
                )
                cv2.fillConvexPoly(mask, quad, int(values[i]), cv2.LINE_AA, shift=4)

        veil = (1 - 0.78 * self.u**2) * (0.75 + 0.25 * np.abs(twist))
        band(-1.0, 1.0, veil * 119)
        if self.width > 3:
            band(-0.76, 0.76, veil * 86)
            band(
                0.51 * twist - 0.14,
                0.51 * twist + 0.14,
                veil * (146 + 13 * np.sin(self.arc * 1.1 + 0.3)),
            )
        else:
            band(-0.38, 0.38, veil * 154)
        region = img[top:bottom, left:right]
        region[:] = np.uint8(
            region
            + (np.asarray(self.pigment, dtype="f4") - region)
            * (mask.astype("f4") / 255)[..., None]
        )


class Jellyfish:
    def __init__(self, size, offset, shape, scene):
        reg = scene["surround"]
        self.scale = np.asarray(size) / [9 * reg["width"], 5.4 * reg["height"]]
        self.origin = (
            -np.array([9 * reg["left"], 5.4 * reg["top"]]) * self.scale - offset
        )
        with Image.open(SOURCES / "march-water.webp") as water:
            plate = water.resize(size, Image.Resampling.LANCZOS)
            self.water = np.asarray(
                plate.crop((*offset, *(np.array(offset) + shape)))
            ).copy()
        rgba = np.asarray(
            Image.open(SOURCES / "march-bell.webp").convert("RGBA")
        ).copy()
        rgba[:, :, :3] = np.rint(rgba[:, :, :3] * (rgba[:, :, 3:4].astype("f4") / 255))
        self.bell = rgba
        self.strands = [Strand(spec, i) for i, spec in enumerate(STRANDS)]

    def frame(self, t):
        img = self.water.copy()
        matrix, shift = bell_pose(t)
        for strand in self.strands:
            points, twist = strand.pose(t, matrix, shift)
            strand.paint(img, points * self.scale + self.origin, twist, self.scale[0])
        # One invertible map for the entire dome, including the leading edge.
        # Once relaxed its last pose is the exact original arch, translated.
        h, w = self.bell.shape[:2]
        corners = np.float32([[300, 40], [660, 40], [300, 365], [660, 365]])
        dest = (
            (corners - CENTER) @ matrix.T + CENTER + shift
        ) * self.scale + self.origin
        lo = np.maximum(0, np.floor(dest.min(0) - 1).astype(int))
        hi = np.minimum(img.shape[1::-1], np.ceil(dest.max(0) + 1).astype(int))
        if (hi > lo).all():
            transform = cv2.getAffineTransform(
                np.float32([[0, 0], [w, 0], [0, h]]), np.float32(dest[:3] - lo)
            )
            ink = cv2.warpAffine(
                self.bell, transform, tuple(hi - lo), flags=cv2.INTER_LINEAR
            )
            area = img[lo[1] : hi[1], lo[0] : hi[0]]
            area[:] = np.uint8(
                np.clip(
                    ink[:, :, :3] + area * (1 - ink[:, :, 3:4].astype("f4") / 255),
                    0,
                    255,
                )
            )
        return img


def save_still(scene, folder):
    with Image.open(SOURCES / "march-water.webp") as plate:
        size = plate.size
    art = Jellyfish(size, np.array([0, 0]), size, scene)
    im = Image.fromarray(art.frame(0))
    im.save(folder / scene["surround"]["file"], quality=93, method=5)
    x, y = np.rint(art.origin).astype(int)
    w, h = scene["size"]
    im.crop((x, y, x + w, y + h)).save(folder / "03.webp", quality=93, method=5)
