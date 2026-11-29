"use strict";

// The refracted bead and the Canvas fallback use the same lip and impact point.
function lotusDew(t) {
  const clamp = v => Math.max(0, Math.min(1, v));
  const smooth = v => v * v * (3 - 2 * v);
  const roll = smooth(clamp((t - .025) / .36));
  const hang = smooth(clamp((t - .385) / .095));
  const fall = clamp((t - .48) / .155);
  // Follow the vein toward the scallop on the near rim, at the same point on every screen.
  const x = 41 + 42.8 * roll + .45 * hang + 2.05 * fall;
  const veinY = 50.8 - 3.85 * Math.sin(Math.PI * roll) + 1.55 * roll;
  const y = veinY + .62 * hang + (63 - veinY - .62) * fall * fall;
  return { x, y, impact: 86.3, age: clamp((t - .635) / .365) };
}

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
  let contours;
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
  function lotus(t, hasSurface) {
    const { x, y, impact, age } = lotusDew(t);
    if (!hasSurface && t < .646) {
      c.globalAlpha = ramp(0,.09,t)*(1-ramp(.615,.646,t));
      dot(x,y,.76,"#648c78");
      dot(x-.19,y-.23,.20,"#dce8cd");
      c.globalAlpha = 1;
    }
    wakes(impact, 63, age, "#c9dfc3");
  }
  // The flame and warm glaze carry the worn page's ridges and ochre pigment.
  // Both render paths use the same brushwork, anchored in the visible charred wick.
  let flame, glaze, candlePlate;
  function candle(t) {
    const lit = ramp(.04, .36, t);
    if (!lit) return;
    c.save();
    const breath = Math.sin(t * 9) * .65 + Math.sin(t * 17) * .35;
    if (glaze.complete && glaze.naturalWidth) {
      c.globalAlpha = lit * (.96 + .04 * breath);
      c.drawImage(glaze, candlePlate.left, candlePlate.top, candlePlate.width, candlePlate.height);
    }
    if (flame.complete && flame.naturalWidth) {
      c.globalAlpha = lit;
      c.translate(80.9, 10.24);
      c.transform(1, 0, .041 * breath, 1, 0, 0);
      const height = 4.95 * (.24 + .76 * lit) * (1 + .035 * breath);
      const width = 1.85 * (.5 + .5 * lit);
      c.drawImage(flame, -width * .5, -height * .90, width, height);
    }
    c.restore();
  }
  function prepare(data) {
    if (data.effect === "candlelight" && !flame) {
      candlePlate = data.surround;
      flame = new Image();
      glaze = new Image();
      flame.src = "/assets/months/paintings/07-flame.webp";
      glaze.src = "/assets/months/paintings/07-glaze.webp";
    }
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
        candle(t);
        break;
    }
  }
  return { prepare, draw };
}
