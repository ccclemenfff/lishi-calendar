"use strict";

function createMonthGallery({ scene, panel, art, openPane, showWorkspace, reducedMotion }) {
  const frame = art.parentElement;
  const objects = frame.querySelector(".scene-objects");
  const buttons = [...objects.querySelectorAll("[data-open]")];
  const originals = buttons.map((button) => button.cloneNode(true));
  const novemberBox = objects.getAttribute("viewBox");
  const root = document.documentElement;
  const svgNS = "http://www.w3.org/2000/svg";
  const labels = { calendar: "月历", assistant: "通知助手", agenda: "事项" };
  const surfaceCanvas = document.createElement("canvas");
  const marksCanvas = document.createElement("canvas");
  for (const canvas of [surfaceCanvas, marksCanvas]) {
    canvas.hidden = true;
    canvas.className = "painting-performance";
    canvas.setAttribute("aria-hidden", "true");
  }
  const marks = createPaintingMarks(marksCanvas);
  let surface, loaded, month, active, base, view, observer;
  let stroke = null,
    grip = null,
    pointer = null;
  let playback = 0,
    holdFrame = 0,
    suppressClick = false;
  const duration = {
    1: 2150,
    2: 1780,
    3: 2000,
    4: 1460,
    5: 2190,
    6: 1700,
    7: 1750,
    8: 1680,
    9: 1640,
    10: 2130,
    12: 1890,
  };

  function releaseGrip() {
    cancelAnimationFrame(holdFrame);
    if (!grip) return;
    const id = grip.id;
    grip = null;
    if (objects.hasPointerCapture(id)) objects.releasePointerCapture(id);
  }
  function reset() {
    cancelAnimationFrame(playback);
    releaseGrip();
    stroke = pointer = null;
    surfaceCanvas.hidden = marksCanvas.hidden = true;
    delete scene.dataset.stroke;
  }
  function node(tag, attrs) {
    const el = document.createElementNS(svgNS, tag);
    for (const [key, value] of Object.entries(attrs)) el.setAttribute(key, value);
    return el;
  }
  // Context loss may happen while a dialog is open. The original image and the
  // Canvas 2D action stay available even when the GPU cannot allocate a texture.
  surfaceCanvas.addEventListener("webglcontextlost", (event) => {
    event.preventDefault();
    surface = null;
    loaded = null;
    surfaceCanvas.hidden = true;
    if (stroke) render();
  });
  surfaceCanvas.addEventListener("webglcontextrestored", () => {
    surface = undefined;
    if (stroke) render();
  });

  function render() {
    if (!stroke || !view) return;
    const width = frame.clientWidth,
      height = frame.clientHeight;
    if (!width || !height) return;
    const density = Math.min(devicePixelRatio || 1, 1.5, Math.sqrt(2300000 / (width * height)));
    const w = Math.max(1, Math.round(width * density)),
      h = Math.max(1, Math.round(height * density));
    for (const canvas of [surfaceCanvas, marksCanvas]) {
      if (canvas.width !== w) canvas.width = w;
      if (canvas.height !== h) canvas.height = h;
    }
    if (art.complete && art.naturalWidth) {
      try {
        if (surface === undefined) surface = createPigmentSurface(surfaceCanvas);
        if (surface && loaded !== base) {
          surface.load(month, art, active);
          loaded = base;
        }
        if (surface) surface.draw(view, stroke.index, stroke.at, stroke.t, stroke.tilt);
      } catch (error) {
        console.warn("Painting surface unavailable", error);
        surface?.clear();
        surface = null;
      }
    }
    const hasSurface = !!surface && loaded === base;
    surfaceCanvas.hidden = !hasSurface;
    marks.draw(month, stroke.t, view, hasSurface);
    marksCanvas.hidden = false;
  }
  // Cover the whole viewport with one undistorted painting. On the cropped axis,
  // choose the framing that keeps the greatest usable area of all three objects.
  function camera(width, height) {
    const ratio = active.size[0] / active.size[1],
      viewport = width / height;
    if (active.surround && viewport >= ratio) {
      const { left, width: available, safeTop, safeBottom } = active.surround;
      // Keep both the lit flame and the book on the table in the shot.
      // When the frame widens, bring more of the surrounding room into view.
      const h = Math.min(available * ratio / viewport, Math.max(safeBottom - safeTop, 100 * ratio / viewport));
      const w = h * viewport / ratio;
      const x = Math.max(left, Math.min(left + available - w, -(w - 100) / 3));
      const y = Math.max(0, Math.min(safeTop, (100 - h) / 2));
      return { x, y, w, h };
    }
    const w = 100 * Math.min(1, viewport / ratio),
      h = 100 * Math.min(1, ratio / viewport);
    const axis = w < 99.999 ? 0 : 1,
      span = axis === 0 ? w : h,
      free = 100 - span;
    const preferred = Math.min(free, Math.max(0, active.focus[axis] - span / 2));
    let origin = preferred,
      best = -Infinity;
    for (let j = 0; j <= 120; j++) {
      const s = (free * j) / 120;
      const coverage = active.objects.map((o) => {
        const samples = o.samples;
        let visible = 0;
        for (const p of samples) if (p[axis] >= s && p[axis] <= s + span) visible++;
        return visible / samples.length;
      });
      const portrait = axis === 0 && w < 80;
      // In portrait, reserve a tappable part of each secondary object, then give
      // the action room to finish (e.g. the drawing on the hinged board).
      const score = portrait ?
        8 * Math.min(1, Math.min(...coverage) / .12) + 2 * coverage[0] +
        .25 * (coverage[1] + coverage[2]) - Math.abs(s - preferred) * .009 :
        8 * Math.min(...coverage) +
        coverage[0] * 0.45 +
        coverage[1] * 0.16 +
        coverage[2] * 0.16 -
        Math.abs(s - preferred) * 0.009;
      if (score > best) {
        best = score;
        origin = s;
      }
    }
    return { x: axis === 0 ? origin : 0, y: axis === 1 ? origin : 0, w, h };
  }

  function layout() {
    if (!active || !frame.clientWidth || !frame.clientHeight) return;
    view = camera(frame.clientWidth, frame.clientHeight);
    const width = frame.clientWidth, height = frame.clientHeight;
    objects.setAttribute("viewBox", `0 0 ${width} ${height}`);
    objects.setAttribute("preserveAspectRatio", "none");
    const sx = width / view.w, sy = height / view.h;
    const artToScreen = `matrix(${sx} 0 0 ${sy} ${-view.x * sx} ${-view.y * sy})`;
    for (const path of objects.querySelectorAll("path")) path.setAttribute("transform", artToScreen);
    art.style.left = (((active.surround?.left ?? 0) - view.x) / view.w) * 100 + "%";
    art.style.top = (-view.y / view.h) * 100 + "%";
    art.style.width = ((active.surround?.width ?? 100) / view.w) * 100 + "%";
    art.style.height = 10000 / view.h + "%";
    if (stroke) render();
  }
  function drawObjects() {
    buttons.forEach((button, i) => {
      const o = active.objects[i],
        role = button.dataset.open;
      const d = "M" + o.poly.map((p) => p.join(",")).join(" ") + "Z";
      button.setAttribute("aria-label", o.name + " · 打开" + labels[role]);
      // Blur in viewport pixels, outside the transform that registers the path to the painting.
      const light = node("g", { class: "object-light paint-halo", "aria-hidden": "true" });
      light.append(node("path", { d: paintingRims[active.effect][i], "vector-effect": "non-scaling-stroke" }));
      button.replaceChildren(node("path", { d, class: "paint-hit" }), light);
    });
  }
  function show(next) {
    if (month === next) return;
    reset();
    month = next;
    active = monthPaintings[month];
    if (!active) {
      if (!scene.dataset.painting) return;
      observer?.disconnect();
      surfaceCanvas.remove();
      marksCanvas.remove();
      surface?.clear();
      loaded = null;
      delete scene.dataset.painting;
      delete scene.dataset.loading;
      delete root.dataset.painting;
      for (const prop of ["width", "height", "left", "top"]) art.style.removeProperty(prop);
      for (const key of ["paper", "ink", "accent", "light"]) root.style.removeProperty("--month-" + key);
      objects.setAttribute("viewBox", novemberBox);
      objects.removeAttribute("preserveAspectRatio");
      buttons.forEach((b, i) => {
        b.setAttribute("aria-label", originals[i].getAttribute("aria-label"));
        b.replaceChildren(...[...originals[i].childNodes].map((n) => n.cloneNode(true)));
      });
      return;
    }
    const id = String(month).padStart(2, "0");
    base = "/assets/months/paintings/" + (active.surround?.file ?? id + ".webp");
    scene.dataset.painting = root.dataset.painting = String(month);
    for (const key of ["paper", "ink", "accent", "light"])
      root.style.setProperty("--month-" + key, active[key]);
    scene.dataset.loading = "";
    const locked = base;
    scene.style.setProperty("--scene-image", 'url("' + base + '")');
    art.alt = active.title + "。" + active.alt;
    art.src = base;
    frame.append(surfaceCanvas, marksCanvas);
    drawObjects();
    layout();
    const ready = () => {
      if (base !== locked || !active) return;
      delete scene.dataset.loading;
      if (stroke) render();
    };
    art.decode().then(ready, ready);
    if (!observer) observer = new ResizeObserver(layout);
    observer.observe(frame);
  }
  function pointInPainting(event) {
    const rect = frame.getBoundingClientRect();
    return [
      view.x + ((event.clientX - rect.left) / rect.width) * view.w,
      view.y + ((event.clientY - rect.top) / rect.height) * view.h,
    ];
  }
  function begin(index) {
    const at = pointer?.index === index ? pointer.at : active.objects[index].at;
    stroke = { index, at, t: 0, tilt: 0 };
    marks.start(active, index, at);
    scene.dataset.stroke = "";
    render();
  }
  function activate(role, keyboard) {
    if (!active || panel.open) return;
    if (keyboard || reducedMotion.matches) {
      reset();
      openPane(role);
      return;
    }
    const index = buttons.findIndex((button) => button.dataset.open === role);
    if (!stroke || stroke.index !== index) begin(index);
    const shot = stroke;
    const from = shot.t;
    const length = duration[month] * (index === 0 ? 1 : 0.72);
    panel.dataset.stage = "lifting";
    panel.querySelector(".workspace-content").inert = true;
    openPane(role, false);
    panel.focus({ preventScroll: true });
    const start = performance.now();
    function advance(now) {
      if (shot !== stroke || !panel.open || panel.dataset.stage === "closing") return;
      shot.t = Math.min(1, from + (now - start) / length);
      render();
      if (shot.t >= 0.92 && panel.dataset.stage === "lifting") showWorkspace();
      if (shot.t < 1) playback = requestAnimationFrame(advance);
    }
    playback = requestAnimationFrame(advance);
  }
  function preview(progress, tilt = 0) {
    if (!grip || panel.open || reducedMotion.matches) return;
    if (!stroke) {
      if (progress < 0.035) return;
      begin(0);
      objects.setPointerCapture(grip.id);
    }
    stroke.t = Math.max(0, Math.min(0.94, progress));
    stroke.tilt = Math.max(-1, Math.min(1, tilt));
    render();
  }
  buttons.forEach((button, index) =>
    button.addEventListener("pointerdown", (event) => {
      if (!active || panel.open || !event.isPrimary || event.button !== 0 || reducedMotion.matches) return;
      pointer = { index, at: pointInPainting(event) };
      if (index !== 0) return;
      grip = { id: event.pointerId, x: event.clientX, y: event.clientY, at: pointer.at };
      if (month === 3 || month === 7) {
        const start = performance.now();
        function hold(now) {
          if (!grip) return;
          preview((now - start - 140) / duration[month]);
          holdFrame = requestAnimationFrame(hold);
        }
        holdFrame = requestAnimationFrame(hold);
      }
    }),
  );
  window.addEventListener("pointermove", (event) => {
    if (!grip || grip.id !== event.pointerId || month === 3 || month === 7) return;
    const dx = event.clientX - grip.x,
      dy = event.clientY - grip.y;
    if (!stroke && Math.hypot(dx, dy) < 7) return;
    const travel = Math.min(frame.clientWidth * 0.34, 210);
    let distance;
    switch (month) {
      case 1:
        distance = Math.hypot(dx, dy);
        break; // Scatter the woodcut ink.
      case 2:
      case 5:
      case 9:
        distance = dx;
        break; // Draw the sightline, dew, or ink.
      case 4:
        distance = Math.hypot(dx, dy);
        break; // Brush the tail in an arc.
      case 6:
        distance = Math.abs(dx);
        break; // Tilt the light from either side.
      case 8:
        distance = -dy + Math.abs(dx) * 0.35;
        break; // Lift a gust along the rigging.
      case 10:
        distance = (dx + dy) / Math.SQRT2;
        break; // Tension the diagonal seam.
      case 12:
        distance = (dx - dy) / Math.SQRT2;
        break; // Trace the rising scroll.
      default:
        return;
    }
    preview(distance / travel, (month === 6 ? dx : dy) / travel);
  });
  window.addEventListener("pointerup", (event) => {
    if (!grip || event.pointerId !== grip.id) return;
    const engaged = !!stroke;
    releaseGrip();
    if (engaged) {
      suppressClick = true;
      activate("calendar", false);
    }
  });
  function cancelGesture() {
    if (!grip) return;
    suppressClick = true;
    reset();
  }
  window.addEventListener("pointercancel", (event) => {
    if (event.pointerId === grip?.id) cancelGesture();
  });
  objects.addEventListener("contextmenu", (event) => {
    if (grip) event.preventDefault();
  });
  objects.addEventListener("lostpointercapture", (event) => {
    if (event.target === objects && event.pointerId === grip?.id) cancelGesture();
  });
  window.addEventListener("blur", cancelGesture);
  window.addEventListener("keydown", (event) => {
    if (event.key === "Escape") cancelGesture();
  });
  reducedMotion.addEventListener("change", () => {
    if (reducedMotion.matches) cancelGesture();
  });
  document.addEventListener(
    "pointerdown",
    () => {
      suppressClick = false;
    },
    true,
  );
  document.addEventListener(
    "click",
    (event) => {
      if (!suppressClick || event.detail === 0) return;
      suppressClick = false;
      event.preventDefault();
      event.stopImmediatePropagation();
    },
    true,
  );
  return { show, reset, activate };
}
