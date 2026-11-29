"use strict";

// Surface detail for the four paintings with continuous pointer gestures.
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
  let view, contours;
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
  }
  function start(data) {
    contours = (data.object.glints || "").split("M").filter(Boolean)
      .map((run) => run.split(" ").map((pair) => pair.split(",").map(Number)));
  }
  function glassLight(t) {
    const x = -44 + 188 * t, y = 67 - 30 * t;
    const wash = c.createRadialGradient(x, y, 0, x, y, 44);
    wash.addColorStop(0, `rgba(253,218,138,${.4 * Math.sin(Math.PI*t)})`);
    wash.addColorStop(1, "rgba(253,218,138,0)");
    c.fillStyle = wash;
    c.fillRect(0, 0, 100, 100);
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
    if (!hasSurface && month === 6) glassLight(t);
    switch (month) {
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
    }
  }
  return { start, draw };
}
