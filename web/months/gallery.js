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
  const film = document.createElement("video");
  const still = document.createElement("img");
  film.className = still.className = "paint-take";
  for (const layer of [film, still]) {
    layer.hidden = true;
    layer.setAttribute("aria-hidden", "true");
  }
  film.muted = true;
  film.playsInline = true;
  film.preload = "none";
  still.alt = "";
  let month = 0,
    active = null,
    base = "",
    view = null,
    take = null,
    sequence = 0;
  let deadline = 0,
    nearEnd = 0,
    finishing = false,
    observer;
  const gestures = {
    2: "right",
    3: "hold",
    4: "fan",
    5: "right",
    6: "hold",
    7: "left",
    8: "up",
    9: "up",
    10: "diagonal",
    12: "down",
  };
  let grip = null,
    holdFrame = 0,
    resumeAt = 0;
  let suppressGestureClick = false;
  function releaseGrip() {
    cancelAnimationFrame(holdFrame);
    holdFrame = 0;
    if (!grip) return;
    const id = grip.id;
    grip = null;
    if (objects.hasPointerCapture(id)) objects.releasePointerCapture(id);
  }
  function node(tag, attrs) {
    const el = document.createElementNS(svgNS, tag);
    for (const [key, value] of Object.entries(attrs)) el.setAttribute(key, value);
    return el;
  }

  function reset() {
    ++sequence;
    releaseGrip();
    resumeAt = 0;
    clearTimeout(deadline);
    clearTimeout(nearEnd);
    film.onloadeddata =
      film.onseeked =
      film.onplaying =
      film.onended =
      film.onerror =
      film.ontimeupdate =
        null;
    film.pause();
    film.hidden = still.hidden = true;
    take = null;
    finishing = false;
    delete scene.dataset.stroke;
  }

  // Cover the whole viewport with one undistorted painting. On the cropped axis,
  // choose the framing that keeps the greatest usable area of all three objects.
  function camera(width, height) {
    const ratio = active.size[0] / active.size[1],
      viewport = width / height;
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
      const score =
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

  function project(layer, box) {
    const [x, y, w, h] = box;
    layer.style.left = ((x - view.x) / view.w) * 100 + "%";
    layer.style.top = ((y - view.y) / view.h) * 100 + "%";
    layer.style.width = (w / view.w) * 100 + "%";
    layer.style.height = (h / view.h) * 100 + "%";
  }
  function layout() {
    if (!active || !frame.clientWidth || !frame.clientHeight) return;
    view = camera(frame.clientWidth, frame.clientHeight);
    objects.setAttribute("viewBox", [view.x, view.y, view.w, view.h].join(" "));
    objects.setAttribute("preserveAspectRatio", "none");
    frame.style.setProperty("--paint-lift", (-3.5 * view.h) / frame.clientHeight + "px");
    project(art, [0, 0, 100, 100]);
    if (take) for (const layer of [film, still]) project(layer, take.box);
  }
  function drawObjects() {
    buttons.forEach((button, i) => {
      const o = active.objects[i],
        role = button.dataset.open,
        id = "paint-cut-" + role;
      const d = "M" + o.poly.map((p) => p.join(",")).join(" ") + "Z";
      const clip = node("clipPath", { id, clipPathUnits: "userSpaceOnUse" });
      clip.append(node("path", { d }));
      const defs = node("defs", {});
      defs.append(clip);
      const lift = node("g", { class: "paint-lift", "aria-hidden": "true" });
      const pixels = node("image", {
        href: base,
        x: 0,
        y: 0,
        width: 100,
        height: 100,
        preserveAspectRatio: "none",
        "clip-path": "url(#" + id + ")",
        class: "paint-relief",
      });
      lift.append(
        pixels,
        node("path", { d, class: "paint-aura" }),
        node("path", { d, class: "paint-edge" }),
      );
      button.setAttribute("aria-label", o.name + " · 打开" + labels[role]);
      button.replaceChildren(defs, lift, node("path", { d, class: "paint-hit" }));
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
      film.remove();
      still.remove();
      film.removeAttribute("src");
      film.load();
      delete scene.dataset.painting;
      delete scene.dataset.loading;
      delete root.dataset.painting;
      for (const prop of ["width", "height", "left", "top"]) art.style.removeProperty(prop);
      for (const key of ["paper", "ink", "accent", "light"]) root.style.removeProperty("--month-" + key);
      frame.style.removeProperty("--paint-lift");
      objects.setAttribute("viewBox", novemberBox);
      objects.removeAttribute("preserveAspectRatio");
      buttons.forEach((b, i) => {
        b.setAttribute("aria-label", originals[i].getAttribute("aria-label"));
        b.replaceChildren(...[...originals[i].childNodes].map((n) => n.cloneNode(true)));
      });
      return;
    }
    const id = String(month).padStart(2, "0");
    base = "/assets/months/paintings/" + id + ".webp";
    scene.dataset.painting = root.dataset.painting = String(month);
    for (const key of ["paper", "ink", "accent", "light"])
      root.style.setProperty("--month-" + key, active[key]);
    scene.dataset.loading = "";
    const locked = base;
    scene.style.setProperty("--scene-image", 'url("' + base + '")');
    art.alt = active.title + "。" + active.alt;
    art.src = base;
    frame.append(film, still);
    drawObjects();
    layout();
    const ready = () => {
      if (base === locked && active) delete scene.dataset.loading;
    };
    art.decode().then(ready, ready);
    if (!observer) observer = new ResizeObserver(layout);
    observer.observe(frame);
  }
  function activate(role, keyboard) {
    if (!active || panel.open) return;
    const from = keyboard ? 0 : resumeAt;
    const keepPreview = from > 0 && !film.hidden;
    reset();
    if (keyboard || reducedMotion.matches) {
      openPane(role);
      return;
    }
    const token = sequence,
      index = buttons.findIndex((b) => b.dataset.open === role);
    take = active.objects[index].take;
    const stem = "/assets/months/paintings/takes/" + String(month).padStart(2, "0") + "/" + role;
    let done = false;
    const valid = () => sequence === token && active && panel.open;
    panel.dataset.stage = "lifting";
    panel.querySelector(".workspace-content").inert = true;
    scene.dataset.stroke = "";
    openPane(role, false);
    panel.focus({ preventScroll: true });
    layout();
    const expose = () => {
      if (!valid() || finishing || panel.dataset.stage !== "lifting") return;
      finishing = true;
      showWorkspace();
    };
    function finish() {
      if (!valid()) return;
      if (done) return;
      done = true;
      clearTimeout(deadline);
      clearTimeout(nearEnd);
      film.pause();
      if (still.complete && still.naturalWidth) {
        still.hidden = false;
        film.hidden = true;
      }
      expose();
    }
    still.src = stem + "-end.webp";
    film.onplaying = () => {
      if (!valid() || done) return;
      film.hidden = false;
      clearTimeout(deadline);
      nearEnd = setTimeout(expose, Math.max(100, (take.duration - film.currentTime - 0.14) * 1000));
      deadline = setTimeout(finish, (take.duration - film.currentTime + 0.55) * 1000);
    };
    film.ontimeupdate = () => {
      if (valid() && film.currentTime > take.duration - 0.14) expose();
    };
    film.onended = film.onerror = finish;
    if (film.getAttribute("src") !== stem + ".webm") film.src = stem + ".webm";
    film.currentTime = from * take.duration;
    if (keepPreview) film.hidden = false;
    // A stalled media request must never block the existing calendar, agenda or assistant.
    deadline = setTimeout(finish, 1800);
    film.play().catch(finish);
  }

  function seekPreview() {
    if (!grip?.started || film.readyState < 2 || film.seeking) return;
    const targetTime = resumeAt * take.duration;
    if (Math.abs(film.currentTime - targetTime) > 0.012) film.currentTime = targetTime;
  }

  function preview(grain) {
    if (!grip || reducedMotion.matches || panel.open) return;
    const fraction = Math.min(0.92, Math.max(0, grain));
    if (!grip.started) {
      if (fraction < 0.035) return;
      grip.started = true;
      take = active.objects[0].take;
      const stem = "/assets/months/paintings/takes/" + String(month).padStart(2, "0") + "/calendar.webm";
      if (film.getAttribute("src") !== stem) film.src = stem;
      film.preload = "auto";
      film.pause();
      layout();
      scene.dataset.stroke = "";
      film.onloadeddata = seekPreview;
      film.onseeked = () => {
        if (!grip?.started) return;
        film.hidden = false;
        seekPreview();
      };
    }
    resumeAt = fraction;
    seekPreview();
  }
  const calendar = buttons.find((b) => b.dataset.open === "calendar");
  calendar.addEventListener("pointerdown", (e) => {
    if (
      !active ||
      panel.open ||
      !gestures[month] ||
      reducedMotion.matches ||
      !e.isPrimary ||
      e.button !== 0
    )
      return;
    grip = { id: e.pointerId, x: e.clientX, y: e.clientY, started: false };
    resumeAt = 0;
    // Capture only after the gesture is recognised; a simple tap follows the original click path.
    if (gestures[month] === "hold") {
      const start = performance.now();
      const hold = (now) => {
        if (!grip) return;
        preview((now - start - 150) / 1500);
        if (grip.started && !objects.hasPointerCapture(grip.id)) objects.setPointerCapture(grip.id);
        holdFrame = requestAnimationFrame(hold);
      };
      holdFrame = requestAnimationFrame(hold);
    }
  });
  window.addEventListener("pointermove", (e) => {
    if (!grip || grip.id !== e.pointerId || gestures[month] === "hold") return;
    const dx = e.clientX - grip.x,
      dy = e.clientY - grip.y;
    const distance = {
      right: dx,
      left: -dx,
      down: dy,
      up: -dy,
      fan: Math.hypot(dx, dy),
      diagonal: (dx + dy) / Math.SQRT2,
    }[gestures[month]];
    if (!grip.started && distance < 7) return;
    if (!objects.hasPointerCapture(grip.id)) objects.setPointerCapture(grip.id);
    preview(distance / Math.min(frame.clientWidth * 0.34, 205));
  });
  window.addEventListener("pointerup", (e) => {
    if (!grip || e.pointerId !== grip.id) return;
    const played = grip.started;
    releaseGrip();
    if (played) {
      suppressGestureClick = true;
      activate("calendar", false);
    }
  });
  function cancelGesture() {
    if (!grip) return;
    suppressGestureClick = true;
    reset();
  }
  window.addEventListener("pointercancel", (event) => {
    if (event.pointerId === grip?.id) cancelGesture();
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

  // A browser can still dispatch click after a captured drag ends or Escape cancels it.
  document.addEventListener(
    "pointerdown",
    () => {
      suppressGestureClick = false;
    },
    true,
  );
  document.addEventListener(
    "click",
    (event) => {
      if (!suppressGestureClick || event.detail === 0) return;
      suppressGestureClick = false;
      event.preventDefault();
      event.stopImmediatePropagation();
    },
    true,
  );
  return { show, reset, activate };
}
