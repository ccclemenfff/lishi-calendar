"use strict";

// These marks are made at interaction time: deposited ink, light, wakes and thread.
// Coordinates follow the entire original plate, including on a portrait screen.
function createPaintingMarks(canvas) {
  const c = canvas.getContext("2d");
  const tau = Math.PI * 2;
  const clamp = (value) => Math.max(0, Math.min(value, 1));
  const ramp = (start, end, t) => {
    const u = clamp((t - start) / (end - start));
    return u * u * (3 - 2 * u);
  };
  const mix = (a, b, t) => a + (b - a) * t;
  const rand = (n) => {
    const v = Math.sin(n * 78.233 + 9.6) * 43758.5453;
    return v - Math.floor(v);
  };
  let scene, role, view, points, contours, poem;
  function dot(x, y, r, color, ratio = 1) {
    if (r <= 0) return;
    c.fillStyle = color;
    c.beginPath();
    c.ellipse(x, y, r / ratio, r, 0, 0, tau);
    c.fill();
  }
  function stroke(pts, color, width) {
    if (pts.length < 2) return;
    c.beginPath();
    c.moveTo(...pts[0]);
    for (let i = 1; i < pts.length; i++) c.lineTo(...pts[i]);
    c.strokeStyle = color;
    c.lineWidth = width;
    c.stroke();
  }
  function along(path, t) {
    const n = (path.length - 1) * clamp(t),
      i = Math.min(path.length - 2, Math.floor(n));
    return [mix(path[i][0], path[i + 1][0], n - i), mix(path[i][1], path[i + 1][1], n - i)];
  }
  function trace(path, t, color, width) {
    const n = Math.floor(clamp(t) * (path.length - 1));
    stroke([...path.slice(0, n + 1), along(path, t)], color, width);
  }
  function wakes(x, y, t, palette, size = 1) {
    for (let i = 0; i < 4; i++) {
      const age = (t - i * 0.11) / 0.66;
      if (age <= 0 || age >= 1) continue;
      c.globalAlpha = Math.sin(age * Math.PI) * 0.72;
      const radius = (0.4 + age * 10.5) * size;
      for (const [a, b] of [
        [0.17, 2.62],
        [3.26, 5.84],
      ]) {
        c.beginPath();
        c.ellipse(x, y, radius, radius * 0.25, 0, a, b);
        c.lineWidth = 0.035 + 0.085 * (1 - age);
        c.strokeStyle = palette;
        c.stroke();
      }
    }
    c.globalAlpha = 1;
  }
  function glisten(t, color, strength = 1) {
    for (const [i, path] of contours.entries()) {
      const head = t * 1.36 - i * 0.055,
        tail = head - 0.32;
      const pts = [];
      for (let j = 0; j <= 20; j++) {
        const u = tail + ((head - tail) * j) / 20;
        if (u >= 0 && u <= 1) pts.push(along(path, u));
      }
      c.globalAlpha = strength * Math.sin(Math.PI * t);
      stroke(pts, color, 0.14);
    }
    c.globalAlpha = 1;
  }

  let glyphInk;
  function verseGrains(bounds) {
    if (!glyphInk) {
      const tile = document.createElement("canvas");
      tile.width = 500;
      tile.height = 112;
      const pen = tile.getContext("2d", { willReadFrequently: true });
      pen.font = '90px KaiTi, "Kaiti SC", STKaiti, serif';
      pen.textBaseline = "middle";
      pen.fillText("風雪夜歸人", 5, 57, 490);
      const pixels = pen.getImageData(0, 0, 500, 112).data;
      glyphInk = [];
      for (let y = 0; y < 112; y += 2)
        for (let x = 0; x < 500; x += 2)
          if (pixels[(y * 500 + x) * 4 + 3] > 80) glyphInk.push([x / 500, y / 112]);
    }
    const width = Math.min(43, bounds.w * 0.86);
    const left = Math.max(bounds.x + 1.2, Math.min(41, bounds.x + bounds.w - width - 1.2));
    const height = (((width * scene.size[0]) / scene.size[1]) * 112) / 500;
    const top = Math.max(78, Math.min(89.2, bounds.y + bounds.h - height - 1.5));
    return glyphInk.map(([x, y], i) => {
      const brush = contours[i % contours.length];
      const start = along(brush, rand(i + 1));
      return [start[0], start[1], left + x * width, top + y * height, rand(i + 13)];
    });
  }
  function snow(t) {
    if (role === 1) {
      wakes(52, 56.7, t, "#ced5ce", 1.7);
      return;
    }
    if (role === 2) {
      for (let i = 0; i < 17; i++) {
        const u = i / 17,
          a = ramp(u * 0.72, u * 0.72 + 0.17, t);
        c.globalAlpha = a * 0.72;
        const x = 39 + 38 * u + (i % 2) * 1.1,
          y = 86 + 11 * u + (i % 2) * 0.7;
        c.save();
        c.translate(x, y);
        c.rotate(-0.46 + (i % 2) * 0.39);
        dot(0, 0, 0.33, "#645950", 1.45);
        c.restore();
      }
      c.globalAlpha = 1;
      return;
    }
    if (!poem) poem = verseGrains(view);
    const clouds = [new Path2D(), new Path2D(), new Path2D(), new Path2D()];
    for (const [sx, sy, tx, ty, seed] of poem) {
      const p = ramp(seed * 0.2, 0.75 + seed * 0.2, t),
        drift = Math.sin(p * Math.PI);
      const x = mix(sx, tx, p) + drift * (5 + seed * 3) * Math.sin(seed * 8 + p * 2);
      const y = mix(sy, ty, p) - drift * (4 + 9 * seed);
      clouds[Math.min(3, Math.floor(p * 3 + seed))].rect(x, y, 0.15, 0.22);
    }
    c.fillStyle = "#39352e";
    clouds.forEach((cloud, i) => {
      c.globalAlpha = (.32 + .18 * i) * ramp(0, .16, t);
      c.fill(cloud);
    });
    c.globalAlpha = 1;
    for (let i = 0; i < 104; i++) {
      const x = rand(i + 351) * 112 - 6 + t * (2 + rand(i) * 4);
      const y = (rand(i + 641) * 106 + t * (5 + rand(i) * 12)) % 105;
      c.globalAlpha = 0.62 * Math.sin(t * Math.PI);
      dot(x, y, 0.038 + rand(i + 710) * 0.115, "#f8f3df");
    }
    c.globalAlpha = 1;
  }
  const lute = [
    [52.1, 47],
    [52.5, 45.3],
    [53.7, 44.2],
    [55.3, 43.8],
    [57.1, 44.1],
    [59.1, 45.2],
    [62.6, 45.45],
    [63.2, 45.0],
    [63.7, 45.4],
    [63.4, 46.1],
    [59.4, 46.1],
    [58, 47.7],
    [56.6, 48.6],
    [54.3, 48.9],
    [52.8, 48.4],
    [52.1, 47],
  ];
  function perspective(t) {
    const outline = ramp(0.18, 0.89, t),
      tip = along(lute, outline);
    const instrument = along(
      [
        [14, 55],
        [19, 52],
        [29, 55],
        [41.7, 55],
      ],
      outline,
    );
    const pin = [44.1, 55.2],
      wire = role === 1 ? [44.3 + 0.22 * Math.sin(t * 29) * Math.sin(t * Math.PI), 71.1] : instrument;
    c.globalAlpha = Math.sin(Math.PI * t) * 0.8;
    stroke([wire, pin, tip], "#364e68", 0.13);
    stroke(
      [
        [pin[0], pin[1] + 0.16],
        [tip[0], tip[1] + 0.16],
      ],
      "#d8deb4",
      0.09,
    );
    c.globalAlpha = 1;
    trace(lute, outline, "#30456b", 0.18);
    for (let i = 0; i < 4; i++)
      trace(
        [
          [54, 46.1 + i * 0.14],
          [62.5, 45.5 + i * 0.09],
        ],
        ramp(0.55 + i * 0.035, 0.96, t),
        "#546688",
        0.067,
      );
    if (role === 2) {
      c.globalAlpha = Math.sin(t * Math.PI) * 0.8;
      for (let i = 0; i < 4; i++) {
        const path = [];
        for (let j = 0; j <= 32; j++) {
          const u = j / 32;
          path.push([
            19 + 23 * u,
            54.45 + u * 0.59 + i * 0.16 + Math.sin(u * Math.PI) * Math.sin(u * 8 - t * 47) * 0.45,
          ]);
        }
        stroke(path, "#d7cb9e", 0.07);
      }
      c.globalAlpha = 1;
    }
  }
  function cyanotype(t) {
    if (role === 2) wakes(30, 78.6, t, "#c1d8d4", 1.65);
    else glisten(t, "#d4eddf", 0.42);
  }
  function peacock(t) {
    const centers = [
      [85.5, 75],
      [85.1, 71.3],
      [87.3, 69.4],
      [90.3, 68.6],
      [93.3, 69.5],
      [94.8, 71.4],
      [94.2, 74.4],
      [91.7, 77.7],
      [88.2, 79.2],
    ];
    for (const [i, [x, y]] of centers.entries()) {
      const p = ramp(i * 0.056, i * 0.056 + 0.44, t),
        gleam = Math.sin(p * Math.PI);
      if (gleam < 0.01) continue;
      c.globalAlpha = gleam * 0.88;
      c.beginPath();
      c.ellipse(x, y, 0.45 + gleam * 0.24, 0.46 + 0.18 * gleam, -0.36, 0.2, 4.98);
      c.lineWidth = 0.13;
      c.strokeStyle = "#eed486";
      c.stroke();
    }
    c.globalAlpha = 1;
    if (role !== 0) glisten(t, role === 1 ? "#f8d08b" : "#db9e47", 0.76);
  }
  const midrib = [
    [32, 54],
    [38, 52.8],
    [45, 50.4],
    [53, 48.8],
    [62, 47.7],
    [71, 47.8],
    [79, 47.5],
    [88, 46.6],
  ];
  function lotus(t, hasSurface) {
    if (role === 0) {
      const lip = Math.max(54, Math.min(87, view.x + view.w * .91));
      const travel = ramp(0.025, 0.39, t) * (lip - 32) / 56;
      const at = along(midrib, travel);
      c.globalAlpha = 0.43 * Math.sin(t * Math.PI);
      const recent = [];
      for (let i = 0; i <= 12; i++) recent.push(along(midrib, Math.max(0, travel - 0.15 + (i * 0.15) / 12)));
      stroke(recent, "#b8d5a2", 0.19);
      c.globalAlpha = 1;
      if (!hasSurface && t < 0.47) {
        const drop = ramp(0.39, 0.47, t);
        at[0] += 4 * drop;
        const y = mix(at[1], 63, drop * drop);
        dot(at[0], y, 0.81, "#578b78");
        dot(at[0] - 0.23, y - 0.31, 0.27, "#ecf0cf");
      }
      wakes(lip + 4, 63, clamp((t - 0.47) / 0.50), "#c9dfc3");
      c.globalAlpha = ramp(0.7, 0.97, t) * 0.84;
      c.fillStyle = "#24544a";
      c.font = "2.7px KaiTi, STKaiti, serif";
      c.fillText("五月", 63, 51);
      c.globalAlpha = 1;
    } else {
      wakes(...points, t, "#d5e7cb", role === 1 ? 1.3 : 0.9);
      if (role === 2) wakes(18, 74, clamp((t - 0.24) / 0.85), "#c3d4ae", 0.75);
    }
  }
  function candle(t, hasSurface) {
    if (!hasSurface) {
      const lit = ramp(0.1, 0.39, t);
      c.save();
      c.globalAlpha = lit;
      const glow = c.createRadialGradient(80.9, 11, 0, 80.9, 11, 32);
      glow.addColorStop(0, "#ffb44b9c");
      glow.addColorStop(1, "#ffb44b00");
      c.fillStyle = glow;
      c.fillRect(0, 0, 100, 100);
      c.beginPath();
      c.moveTo(80.9, 11.3);
      c.bezierCurveTo(79.6, 10.8, 80.7, 9, 80.9 + Math.sin(t * 28) * 0.25, 7.8);
      c.bezierCurveTo(80.8, 9.7, 82.1, 10.6, 80.9, 11.3);
      c.fillStyle = "#ffe2a0";
      c.fill();
      c.restore();
    }
    if (role !== 0) glisten(t, "#e4b46b", 0.76);
  }
  function harbor(t) {
    const p = role === 2 ? [points[0], 68.6] : [76.6, 68.6];
    wakes(...p, clamp((t - 0.1) / 0.9), "#e1e3d2", 1.7);
    if (role === 1) glisten(t, "#e9be9b", 0.55);
  }
  const seam = [
    [48, 47],
    [54, 50],
    [61, 54],
    [65, 54.5],
    [71, 55],
    [70.2, 60],
    [68.6, 66.2],
    [67.8, 69],
    [63.2, 70],
    [61, 68.7],
  ];
  function embroidery(t) {
    const path = role === 0 ? seam : contours[0];
    const count = role === 0 ? 9 : 6;
    const position = ramp(0.03, 0.88, t) * count,
      index = Math.floor(position),
      phase = position - index;
    for (let j = 0; j < Math.min(count, index + 1); j++) {
      const a = along(path, j / count),
        b = along(path, (j + 0.68 * (j === index ? phase : 1)) / count);
      stroke(
        [
          [a[0], a[1] + 0.14],
          [b[0], b[1] + 0.14],
        ],
        "#59402e",
        0.21,
      );
      stroke([a, b], "#d8a04c", 0.21);
      stroke([a, b], "#f4df9b", 0.078);
    }
    if (index >= count) return;
    const a = along(path, index / count),
      eye = along(path, Math.min(1, (index + 0.4 + phase * 0.75) / count));
    const loop = Math.sin(Math.PI * phase) * (2.2 + Math.sin(Math.PI * t) * 2.6);
    eye[1] -= loop;
    c.beginPath();
    c.moveTo(...a);
    c.bezierCurveTo(a[0] - loop * 1.6, a[1] - loop * 1.5, eye[0] - 1, eye[1] - 0.5, ...eye);
    c.strokeStyle = "#e3b55e";
    c.lineWidth = 0.22;
    c.stroke();
    const needleTip = [eye[0] + 2.10, eye[1] + 1.35];
    stroke([eye, needleTip], "#4a4135", 0.24);
    stroke([eye, needleTip], "#f6ebd6", 0.12);
  }
  const ribbon = [
    [45.0, 45.4],
    [47.8, 43],
    [50.3, 40.7],
    [47.4, 36.7],
    [50.6, 34.6],
    [54.6, 32.1],
    [54.2, 28.1],
    [55.6, 25.8],
    [61, 22.8],
  ];
  function manuscript(t) {
    const path = role === 0 ? ribbon : contours[0];
    const q = ramp(0.06, 0.9, t),
      tip = along(path, q);
    if (role === 0) {
      const inscription = "AVE MARIA";
      c.fillStyle = "#684a30";
      c.textAlign = "center";
      c.textBaseline = "middle";
      for (let i = 0; i < inscription.length; i++) {
        const f = (i + 0.45) / inscription.length;
        if (f > q) break;
        const p = along(path, f),
          next = along(path, Math.min(1, f + 0.025));
        c.save();
        c.translate(...p);
        c.rotate(Math.atan2(next[1] - p[1], next[0] - p[0]));
        c.globalAlpha = ramp(f - 0.02, f + 0.045, q) * 0.89;
        c.font = "italic bold 1.55px Georgia, serif";
        c.fillText(inscription[i], 0, 0);
        c.restore();
      }
      c.textAlign = "start";
      c.textBaseline = "alphabetic";
    }
    c.globalAlpha = Math.sin(q * Math.PI);
    dot(...tip, 0.4, "#ffe99a");
    dot(...tip, 0.15, "#fff6cb");
    c.globalAlpha = 1;
    glisten(t, "#ecc77a", 0.8);
  }
  function start(data, index, at) {
    scene = data;
    role = index;
    points = at;
    poem = null;
    contours = data.objects[index].glints
      .split("M")
      .filter(Boolean)
      .map((run) => run.split(" ").map((pair) => pair.split(",").map(Number)))
      .filter((p) => p.length > 1);
  }
  function daylightFallback(month, t) {
    // The same full-area exposure is available on devices without a GPU context.
    // It operates on transparent illumination; the DOM painting remains the source.
    const strength = Math.sin(Math.PI * t);
    if (month === 3 || month === 6 || month === 9 || month === 12) {
      const blue = month === 3,
        ink = month === 9;
      const x = blue ? points[0] : -44 + 188 * t;
      const y = blue ? points[1] : 67 - 30 * t;
      const wash = c.createRadialGradient(x, y, 0, x, y, blue ? Math.max(1, t * 133) : 44);
      const color = blue ? "28,77,108" : ink ? "229,192,143" : "253,218,138";
      wash.addColorStop(0, "rgba(" + color + "," + (blue ? 0.33 : 0.4) * strength + ")");
      wash.addColorStop(0.64, "rgba(" + color + "," + 0.17 * strength + ")");
      wash.addColorStop(1, "rgba(" + color + ",0)");
      c.fillStyle = wash;
      c.fillRect(0, 0, 100, 100);
    }
  }
  function draw(month, t, bounds, hasSurface) {
    c.setTransform(1, 0, 0, 1, 0, 0);
    c.clearRect(0, 0, canvas.width, canvas.height);
    view = bounds;
    const sx = canvas.width / bounds.w,
      sy = canvas.height / bounds.h;
    c.setTransform(sx, 0, 0, sy, -bounds.x * sx, -bounds.y * sy);
    c.lineCap = c.lineJoin = "round";
    c.globalAlpha = 1;
    if (!t) return;
    if (!hasSurface) daylightFallback(month, t);
    switch (month) {
      case 1:
        snow(t);
        break;
      case 2:
        perspective(t);
        break;
      case 3:
        cyanotype(t);
        break;
      case 4:
        peacock(t);
        break;
      case 5:
        lotus(t, hasSurface);
        break;
      case 6:
        glisten(t, "#ffe8a4", 1);
        break;
      case 7:
        candle(t, hasSurface);
        break;
      case 8:
        harbor(t);
        break;
      case 9:
        glisten(t, "#734e31", 0.9);
        break;
      case 10:
        embroidery(t);
        break;
      case 12:
        manuscript(t);
        break;
    }
  }
  return { start, draw };
}
