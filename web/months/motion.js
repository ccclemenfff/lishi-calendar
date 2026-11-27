"use strict";

// All drawing uses the same 100 × 100 coordinate space as the interactive layer.
function paintMonthMotion({ ctx, art, ground, part, effect, phone, point, t }) {
  const [x, y] = point;
  const ease = 1 - (1 - t) ** 3;
  const wave = Math.sin(t * Math.PI);
  const line = (points, color, width) => {
    ctx.beginPath();
    points.forEach(([a, b], i) => (i ? ctx.lineTo(a, b) : ctx.moveTo(a, b)));
    ctx.strokeStyle = color;
    ctx.lineWidth = width;
    ctx.lineCap = "round";
    ctx.lineJoin = "round";
    ctx.stroke();
  };
  const oval = (a, b, rx, ry, angle, color) => {
    ctx.beginPath();
    ctx.ellipse(a, b, rx, ry, angle, 0, 2 * Math.PI);
    ctx.fillStyle = color;
    ctx.fill();
  };
  function moveCutout(angle, dx, dy) {
    if (!ground?.naturalWidth || !art.naturalWidth) return;
    ctx.drawImage(ground, ...part.tile);
    ctx.save();
    const [px, py] = part.pivot;
    ctx.translate(px + dx, py + dy);
    ctx.rotate(angle);
    ctx.translate(-px, -py);
    ctx.beginPath();
    part.p.forEach(([a, b], i) => (i ? ctx.lineTo(a, b) : ctx.moveTo(a, b)));
    ctx.closePath();
    ctx.clip();
    ctx.drawImage(art, 0, 0, 100, 100);
    ctx.restore();
  }
  if (effect === "snow") {
    moveCutout(0, -3.1 * ease + 0.07 * Math.sin(t * 16), Math.sin(t * 12) * 0.2);
    const [px, py] = part.pivot;
    for (let i = 0; i < 8; i++) {
      const age = Math.min(1, t * 12 - i);
      if (age > 0)
        oval(
          px + 1 + i * 1.8,
          py + (i % 2) * 1.2 + i * 0.44,
          0.48,
          0.24,
          -0.24,
          `rgba(81,75,63,${age * 0.52})`,
        );
    }
  } else if (effect === "storyboard") {
    const [a, b, rx, ry] = point;
    ctx.save();
    ctx.setLineDash([1.6, 0.7]);
    ctx.lineDashOffset = -t * 4;
    const stroke = `rgba(38,69,127,${0.88 * wave})`;
    line(
      [
        [a - rx, b + ry],
        [a - rx, b],
        [a - rx * 0.7, b - ry * 0.75],
        [a, b - ry],
        [a + rx * 0.7, b - ry * 0.75],
        [a + rx, b],
        [a + rx, b + ry],
      ],
      stroke,
      0.32,
    );
    ctx.restore();
    const box = phone ? [48, 59, 52, 41] : [70, 49, 30, 51];
    const [bx, by, bw, bh] = box;
    ctx.save();
    ctx.beginPath();
    ctx.rect(bx, by, bw * ease, bh);
    ctx.clip();
    ctx.drawImage(
      art,
      (art.naturalWidth * (a - rx * 1.35)) / 100,
      (art.naturalHeight * (b - ry * 1.15)) / 100,
      (art.naturalWidth * rx * 2.7) / 100,
      (art.naturalHeight * ry * 2.3) / 100,
      bx,
      by,
      bw,
      bh,
    );
    line(
      [
        [bx + bw * ease, by],
        [bx + bw * ease, by + bh],
      ],
      "#dce7fa",
      0.65,
    );
    ctx.restore();
  } else if (effect === "expose") {
    // The moving bath edge first bleaches, then deepens, the photographic emulsion.
    const edge = -14 + t * 136;
    ctx.save();
    ctx.globalCompositeOperation = "source-over";
    ctx.beginPath();
    ctx.rect(0, 0, Math.max(0, edge), 100);
    ctx.clip();
    ctx.filter = "contrast(1.48) saturate(1.65)";
    ctx.drawImage(art, 0, 0, 100, 100);
    ctx.restore();
    const bath = ctx.createLinearGradient(edge - 17, 0, edge + 7, 0);
    bath.addColorStop(0, "#eef6e500");
    bath.addColorStop(0.7, "#e2f1dcaa");
    bath.addColorStop(1, "#eff6de00");
    ctx.fillStyle = bath;
    ctx.fillRect(edge - 17, 0, 24, 100);
  } else if (effect === "plume") {
    moveCutout(-0.09 * wave, 0, -0.38 * wave);
    const [px, py] = part.pivot;
    for (let i = 0; i < 11; i++) {
      const weight = Math.max(0, Math.sin(Math.PI * Math.min(1, Math.max(0, t * 1.65 - i * 0.055))));
      const angle = ((-148 + 9 * i) * Math.PI) / 180;
      const r = (phone ? 13.2 : 24) * (0.9 + 0.1 * Math.sin(i));
      const a = px + Math.cos(angle) * r * (phone ? 0.73 : 0.67),
        b = py + Math.sin(angle) * r;
      oval(a, b, 0.43, 0.65, angle, `rgba(255,224,112,${weight * 0.78})`);
    }
  } else if (effect === "water") {
    // Refract actual water and stems inside each travelling ring.
    for (let i = 0; i < 3; i++) {
      const f = t * 1.3 - i * 0.16;
      if (f <= 0 || f >= 1) continue;
      const r = 1 + f * 32,
        cy = y + 3;
      ctx.save();
      ctx.beginPath();
      ctx.ellipse(x, cy, r, r * 0.37, 0, 0, 2 * Math.PI);
      ctx.ellipse(x, cy, Math.max(0.1, r - 0.65), Math.max(0.1, r * 0.37 - 0.38), 0, 0, 2 * Math.PI, true);
      ctx.clip("evenodd");
      ctx.globalAlpha = (1 - f) * 0.93;
      ctx.drawImage(art, -0.35, -0.75, 100.6, 101);
      ctx.fillStyle = "#d5fbe43d";
      ctx.fillRect(0, 0, 100, 100);
      ctx.restore();
    }
  } else if (effect === "glass") {
    const panes = phone
      ? [
          [67, 28, 91, 26, 92, 34, 67, 37],
          [67, 37, 92, 34, 92, 41, 67, 43],
          [66, 44, 92, 42, 92, 48, 66, 48],
          [32, 34, 49, 32, 49, 44, 32, 44],
          [33, 45, 49, 45, 49, 50, 33, 51],
        ]
      : [
          [64, 10, 90, 7, 91, 17, 64, 19],
          [64, 20, 91, 18, 92, 31, 64, 32],
          [64, 33, 92, 32, 92, 41, 64, 43],
          [33, 20, 49, 19, 49, 30, 33, 32],
          [33, 33, 49, 31, 49, 41, 33, 43],
        ];
    ctx.save();
    ctx.globalCompositeOperation = "screen";
    panes.forEach((p, i) => {
      const amount = Math.max(0, Math.sin(Math.PI * Math.min(1, Math.max(0, t * 1.5 - i * 0.095))));
      ctx.fillStyle = `rgba(255,197,69,${amount * 0.58})`;
      ctx.beginPath();
      ctx.moveTo(p[0], p[1]);
      for (let j = 2; j < p.length; j += 2) ctx.lineTo(p[j], p[j + 1]);
      ctx.closePath();
      ctx.fill();
    });
    const lamp = ctx.createRadialGradient(x, y, 0, x, y, 24);
    lamp.addColorStop(0, `rgba(255,224,137,${wave * 0.46})`);
    lamp.addColorStop(1, "#fff4ac00");
    ctx.fillStyle = lamp;
    ctx.fillRect(0, 0, 100, 100);
    ctx.restore();
  } else if (effect === "wind") {
    // Small parallel bends follow the grain of the paint. Keep the horizon fixed.
    const w = art.naturalWidth,
      h = art.naturalHeight;
    for (let row = 67; row < 100; row += 0.65) {
      const amount = (row - 67) / 33;
      const dx = 1.35 * amount * Math.sin(row * 0.17 - t * 6) * wave;
      ctx.drawImage(art, 0, (h * row) / 100, w, h * 0.0076, dx, row, 100, 0.76);
    }
    for (let i = 0; i < 17; i++) {
      const a = 6 + ((i * 17.31) % 88),
        b = 76 + ((i * 5.7) % 21);
      ctx.beginPath();
      ctx.moveTo(a, b);
      ctx.quadraticCurveTo(a + 2.3, b - 2.4, a + 3.7 + wave * 2, b - 2.1);
      ctx.strokeStyle = `rgba(242,213,129,${0.4 * wave})`;
      ctx.lineWidth = 0.16;
      ctx.stroke();
    }
  } else if (effect === "anchor") {
    moveCutout(-0.14 * ease, 0, -1.5 * ease);
    const [px, py] = part.pivot;
    for (let i = 0; i < 8; i++) {
      const k = Math.max(0, t - 0.1 - i * 0.03);
      if (k)
        oval(px + (i - 3) * k * 1.3, py + 4 + k * k * 12, 0.16, 0.14, 0, `rgba(108,93,76,${(1 - t) * 0.65})`);
    }
  } else if (effect === "register") {
    const delta = wave * 3.7;
    ctx.save();
    ctx.globalAlpha = 0.56 * wave;
    ctx.fillStyle = "#f4d8af";
    ctx.fillRect(0, 0, 100, 100);
    ctx.globalAlpha = 0.78 * wave;
    ctx.drawImage(art, -delta, 0, 100, 100);
    ctx.globalCompositeOperation = "multiply";
    ctx.globalAlpha = 0.82 * wave;
    ctx.drawImage(art, delta, 0.55 * wave, 100, 100);
    ctx.restore();
  } else if (effect === "quilt") {
    // Lift a real patch along its diagonal seam and show the warm fabric lining.
    const sx = phone ? x - 6.5 : x - 5,
      sy = y - 6;
    const patch = new Path2D();
    patch.moveTo(sx, sy + 12);
    patch.lineTo(sx + 10, sy - 2);
    patch.lineTo(sx + 17, sy + 5);
    patch.lineTo(sx + 6, sy + 18);
    patch.closePath();
    ctx.save();
    ctx.clip(patch);
    ctx.fillStyle = "#ad7858";
    ctx.fillRect(sx - 2, sy - 4, 22, 26);
    for (let i = 0; i < 23; i++)
      line(
        [
          [sx - 8 + i, sy + 20],
          [sx + 7 + i, sy - 3],
        ],
        "#f5d39f",
        0.09,
      );
    ctx.translate(sx, sy + 12);
    ctx.transform(1 - 0.62 * ease, -0.18 * ease, 0.12 * ease, 1 - 0.19 * ease, 0, 0);
    ctx.translate(-sx, -sy - 12);
    ctx.clip(patch);
    ctx.drawImage(art, 0, 0, 100, 100);
    ctx.restore();
    ctx.save();
    ctx.setLineDash([0.55, 0.8]);
    ctx.lineDashOffset = -t * 4;
    line(
      [
        [sx, sy + 12],
        [sx + 10 * ease, sy + 12 - 14 * ease],
      ],
      "#f6d18b",
      0.35,
    );
    ctx.restore();
  } else if (effect === "gild") {
    const rx = phone ? 12 : 12.2,
      ry = phone ? 10.4 : 19.4;
    ctx.save();
    ctx.beginPath();
    ctx.ellipse(x, y, rx, ry, 0, 0, 2 * Math.PI);
    ctx.clip();
    const u = x - rx * 2 + 4 * rx * t,
      shine = ctx.createLinearGradient(u - rx, y, u + rx, y - ry * 0.4);
    shine.addColorStop(0, "#fff2a400");
    shine.addColorStop(0.43, "#ffd77838");
    shine.addColorStop(0.57, "#fff4bccc");
    shine.addColorStop(1, "#f7cf7500");
    ctx.fillStyle = shine;
    ctx.fillRect(x - rx, y - ry, 2 * rx, 2 * ry);
    ctx.strokeStyle = `rgba(255,225,133,${0.83 * wave})`;
    ctx.lineWidth = 0.24;
    ctx.beginPath();
    ctx.ellipse(x, y, rx * 0.93, ry * 0.93, 0, -Math.PI / 2, -Math.PI / 2 + t * Math.PI * 2);
    ctx.stroke();
    ctx.restore();
  }
}
