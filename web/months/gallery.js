"use strict";

function createMonthGallery({ scene, panel, art, openPane, showWorkspace, reducedMotion }) {
  const frame = art.parentElement;
  const objects = frame.querySelector(".scene-objects");
  const button = objects.querySelector('[data-open="calendar"]');
  const original = button.cloneNode(true);
  const novemberBox = objects.getAttribute("viewBox");
  const root = document.documentElement;
  const svgNS = "http://www.w3.org/2000/svg";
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
    grip = null;
  let playback = 0,
    holdFrame = 0,
    suppressClick = false;
  const duration = { 4: 1460, 5: 3560, 6: 1700, 7: 1750 };
  const film = document.createElement("video");
  film.className = "painting-film";
  film.setAttribute("aria-hidden", "true");
  film.muted = film.playsInline = true;
  film.preload = "auto";
  let filmTimer = 0, filmRun = 0, videoFrame;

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
    ++filmRun;
    clearTimeout(filmTimer);
    if (videoFrame != null) film.cancelVideoFrameCallback(videoFrame);
    videoFrame = null;
    film.onplaying = film.onended = film.onerror = null;
    film.pause();
    film.hidden = true;
    stroke = null;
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
    if (month !== 7 && art.complete && art.naturalWidth) {
      try {
        if (surface === undefined) surface = createPigmentSurface(surfaceCanvas);
        if (surface && loaded !== base) {
          surface.load(month, art, active);
          loaded = base;
        }
        if (surface) surface.draw(view, stroke.t, stroke.tilt);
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
  function camera(width, height) {
    const { size, focus, safe, surround } = active;
    // Width / height of the viewport in the source painting's coordinate system.
    const aspect = (width / height) / (size[0] / size[1]);
    const [left, top, right, bottom] = safe;
    const cover = Math.min(active.width, 100 * aspect);
    const required = Math.max(cover, right - left, (bottom - top) * aspect);
    const w = Math.min(required, surround.width, surround.height * aspect);
    const h = w / aspect;

    function origin(span, near, far, start, available, preferred) {
      const framed = span < far - near
        ? (near + far - span) / 2
        : Math.max(far - span, Math.min(near, preferred));
      return Math.max(start, Math.min(start + available - span, framed));
    }
    // Put more of the extra width on the right, where the open calendar reads.
    // The roundel and the astronomical dial have a natural central axis.
    const share = active.effect === "glass" || active.effect === "volvelle" ? .5 : 1 / 3;
    const horizontal = w > 100 ? (100 - w) * share : Math.max(0, Math.min(100 - w, focus[0] - w / 2));
    const vertical = Math.max(Math.min(0, 100 - h), Math.min(Math.max(0, 100 - h), focus[1] - h / 2));
    return {
      x: origin(w, left, right, surround.left, surround.width, horizontal),
      y: origin(h, top, bottom, surround.top, surround.height, vertical),
      w, h,
    };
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
    function place(el, rect) {
      el.style.left = (rect.left - view.x) / view.w * 100 + "%";
      el.style.top = (rect.top - view.y) / view.h * 100 + "%";
      el.style.width = rect.width / view.w * 100 + "%";
      el.style.height = rect.height / view.h * 100 + "%";
    }
    place(art, active.surround);
    if (active.film) place(film, active.filmPlate || active.surround);
    if (stroke) render();
  }
  function birdGlow() {
    if (document.getElementById("wing-light")) return;
    const defs = node("defs", {});
    const filter = node("filter", { id: "wing-light", x: "-15%", y: "-15%", width: "130%", height: "130%", "color-interpolation-filters": "sRGB" });
    const merge = node("feMerge", {});
    for (const [radius, gain, color, result] of [[5, 2.8, "#e5a753", "gold"], [2, 2.1, "#fff3c5", "ivory"]]) {
      filter.append(node("feGaussianBlur", { in: "SourceAlpha", stdDeviation: radius, result: "blur" }));
      const transfer = node("feComponentTransfer", { in: "blur", result: "light" });
      transfer.append(node("feFuncA", { type: "linear", slope: gain }));
      filter.append(transfer, node("feFlood", { "flood-color": color }),
        node("feComposite", { in2: "light", operator: "in", result }));
      merge.append(node("feMergeNode", { in: result }));
    }
    // Keep the original wing ink visible in the middle of the soft falloff.
    filter.append(merge, node("feComposite", { in2: "SourceAlpha", operator: "out" }));
    defs.append(filter);
    objects.prepend(defs);
  }
  function drawObject() {
    const o = active.object;
    if (o.birds) birdGlow();
    // Disjoint wing marks share one calendar action and one keyboard stop.
    const d = o.birds
      ? o.birds.map(([x, y, rx, ry]) =>
          `M${x-rx},${y}a${rx},${ry} 0 1 0 ${2*rx},0a${rx},${ry} 0 1 0 ${-2*rx},0Z`
        ).join(" ")
      : "M" + o.poly.map((p) => p.join(",")).join(" ") + "Z";
    button.setAttribute("aria-label", o.name + " · 打开月历");
    const light = node("g", { class: "object-light paint-halo", "aria-hidden": "true" });
    light.append(node("path", { d: o.rim, "vector-effect": "non-scaling-stroke" }));
    const hit = node("path", { d, class: "paint-hit" });
    if (o.birds) hit.style.strokeWidth = "18px";
    button.replaceChildren(hit, light);
  }
  function show(next) {
    if (month === next) return;
    reset();
    month = next;
    if (film.hasAttribute("src")) {
      film.removeAttribute("src");
      film.load();
      film.remove();
    }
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
      button.setAttribute("aria-label", original.getAttribute("aria-label"));
      button.replaceChildren(...[...original.childNodes].map((n) => n.cloneNode(true)));
      return;
    }
    base = "/assets/months/paintings/" + active.surround.file;
    scene.dataset.painting = root.dataset.painting = String(month);
    for (const key of ["paper", "ink", "accent", "light"])
      root.style.setProperty("--month-" + key, active[key]);
    scene.dataset.loading = "";
    const locked = base;
    scene.style.setProperty("--scene-image", 'url("' + base + '")');
    art.alt = active.title + "。" + active.alt;
    art.src = base;
    frame.append(surfaceCanvas, marksCanvas);
    if (active.film) {
      film.src = "/assets/months/films/" + active.film;
      frame.append(film);
    }
    marks.prepare(active);
    drawObject();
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
  function begin() {
    stroke = { t: 0, tilt: 0 };
    scene.dataset.stroke = "";
    render();
  }

  function playFilm() {
    const run = ++filmRun;
    let hasFrame = false;
    const lifting = () => run === filmRun && panel.open && panel.dataset.stage === "lifting";
    const finish = () => {
      if (!lifting()) return;
      clearTimeout(filmTimer);
      if (!hasFrame) {
        film.pause();
        film.hidden = true;
      }
      showWorkspace();
    };
    const painted = () => {
      videoFrame = null;
      if (lifting()) {
        hasFrame = true;
        film.style.opacity = "1";
      }
    };
    film.onplaying = () => {
      if (!lifting()) return;
      film.style.opacity = "0";
      film.hidden = false;
      if (film.requestVideoFrameCallback) videoFrame = film.requestVideoFrameCallback(painted);
      else painted();
      clearTimeout(filmTimer);
      filmTimer = setTimeout(finish, ((film.duration || 3) - film.currentTime) * 1000 + 350);
    };
    film.onerror = film.onended = finish;
    scene.dataset.stroke = "";
    filmTimer = setTimeout(() => {
      if (!lifting()) return;
      // A quick click can arrive while the full painting is still decoding.
      // Let a live media request deliver its first frame before taking the fallback.
      if (!film.error && (film.networkState === film.NETWORK_LOADING || film.readyState >= film.HAVE_METADATA)) {
        filmTimer = setTimeout(finish, 3000);
      } else {
        finish();
      }
    }, 1500);
    film.currentTime = 0;
    film.play().catch(finish);
  }
  function activate(keyboard) {
    if (!active || panel.open) return;
    if (keyboard || reducedMotion.matches) {
      reset();
      openPane("calendar");
      return;
    }
    panel.dataset.stage = "lifting";
    panel.querySelector(".workspace-content").inert = true;
    openPane("calendar", false);
    panel.focus({ preventScroll: true });
    if (active.film) {
      playFilm();
      return;
    }
    if (!stroke) begin();
    const shot = stroke, from = shot.t, length = duration[month];
    const start = performance.now();
    function advance(now) {
      if (shot !== stroke || !panel.open || panel.dataset.stage === "closing") return;
      shot.t = Math.min(1, from + (now - start) / length);
      render();
      if (shot.t >= (month === 5 ? 0.99 : 0.92) && panel.dataset.stage === "lifting") showWorkspace();
      if (shot.t < 1) playback = requestAnimationFrame(advance);
    }
    playback = requestAnimationFrame(advance);
  }
  function preview(progress, tilt = 0) {
    if (!grip || panel.open || reducedMotion.matches) return;
    if (!stroke) {
      if (progress < 0.035) return;
      begin();
      objects.setPointerCapture(grip.id);
    }
    stroke.t = Math.max(0, Math.min(0.94, progress));
    stroke.tilt = Math.max(-1, Math.min(1, tilt));
    render();
  }
  button.addEventListener("pointerdown", (event) => {
    if (!active || panel.open || !event.isPrimary || event.button !== 0 || reducedMotion.matches) return;
    if (month < 4 || month > 7) return;
    grip = { id: event.pointerId, x: event.clientX, y: event.clientY };
    if (month === 7) {
      const start = performance.now();
      function hold(now) {
        if (!grip) return;
        preview((now - start - 140) / duration[month]);
        holdFrame = requestAnimationFrame(hold);
      }
      holdFrame = requestAnimationFrame(hold);
    }
  });
  window.addEventListener("pointermove", (event) => {
    if (!grip || grip.id !== event.pointerId || month === 7) return;
    const dx = event.clientX - grip.x, dy = event.clientY - grip.y;
    if (!stroke && Math.hypot(dx, dy) < 7) return;
    const travel = Math.min(frame.clientWidth * 0.34, 210);
    const distance = month === 4 ? Math.hypot(dx, dy) : month === 6 ? Math.abs(dx) : dx;
    preview(distance / travel, (month === 6 ? dx : dy) / travel);
  });
  window.addEventListener("pointerup", (event) => {
    if (!grip || event.pointerId !== grip.id) return;
    const engaged = !!stroke;
    releaseGrip();
    if (engaged) {
      suppressClick = true;
      activate(false);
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
