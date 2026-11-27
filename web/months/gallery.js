"use strict";

function createMonthGallery({ scene, panel, art, openPane, showWorkspace, reducedMotion }) {
  const frame = art.parentElement,
    objects = scene.querySelector(".scene-objects");
  const buttons = [...objects.querySelectorAll("[data-open]")];
  const original = buttons.map((button) => button.cloneNode(true));
  const originalBox = objects.getAttribute("viewBox");
  const narrow = matchMedia("(max-width: 780px) and (orientation: portrait)");
  const root = document.documentElement;
  const canvas = document.createElement("canvas");
  canvas.className = "month-motion";
  canvas.setAttribute("aria-hidden", "true");
  const hint = document.createElement("span");
  hint.className = "month-hint";
  hint.hidden = true;
  hint.setAttribute("aria-hidden", "true");
  const touchHint = document.createElement("span");
  touchHint.className = "month-touch-hint";
  touchHint.setAttribute("aria-hidden", "true");
  const ctx = canvas.getContext("2d");
  const duration = {
    snow: 860,
    storyboard: 720,
    expose: 880,
    plume: 720,
    water: 830,
    glass: 760,
    wind: 820,
    anchor: 760,
    register: 700,
    quilt: 740,
    gild: 780,
  };
  const icons = {
    calendar: "M5 7.5h14v12H5z M5 10.7h14 M8.5 5v4 M15.5 5v4",
    assistant: "M4.5 6.5h15v10H10l-4.3 3v-3H4.5z M8 10h8 M8 13h4.8",
    agenda: "m4 8 1.5 1.5 2.4-3 M10 8h9 M4 15l1.5 1.5 2.4-3 M10 15h9",
  };
  const labels = { calendar: "月历", assistant: "通知助手", agenda: "事项" };
  const svg = (tag, attrs = {}) => {
    const n = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (const [key, value] of Object.entries(attrs)) n.setAttribute(key, value);
    return n;
  };
  let month = 0,
    phone = false,
    active = null,
    source = "",
    ground = null,
    part = null;
  let swallowReleaseClick = false;
  let drag = null,
    progress = 0,
    animation = 0,
    exposing = 0;
  const locations = () => active.objects.map((o) => o[phone ? 2 : 1]);

  function reset() {
    cancelAnimationFrame(animation);
    cancelAnimationFrame(exposing);
    animation = exposing = 0;
    if (drag && objects.hasPointerCapture(drag.id)) objects.releasePointerCapture(drag.id);
    drag = null;
    progress = 0;
    swallowReleaseClick = false;
    canvas.hidden = true;
    hint.hidden = true;
    delete scene.dataset.stroke;
  }
  function sizeMarkers() {
    if (!active) return;
    const bounds = frame.getBoundingClientRect();
    if (!bounds.width || !bounds.height) return;
    const px = bounds.width < 550 ? 22 : 25;
    buttons.forEach((button, i) => {
      const marker = button.querySelector(".month-mark");
      if (!marker) return;
      const [x, y] = locations()[i],
        w = (px * 100) / bounds.width,
        h = (px * 100) / bounds.height;
      Object.entries({ x: x - w / 2, y: y - h / 2, width: w, height: h }).forEach(([key, val]) =>
        marker.setAttribute(key, val),
      );
      const target = button.querySelector(".month-target");
      const [, , rx, ry] = locations()[i];
      target.setAttribute("rx", Math.max(rx, (22 * 100) / bounds.width));
      target.setAttribute("ry", Math.max(ry, (22 * 100) / bounds.height));
    });
  }
  function describe(button) {
    const i = buttons.indexOf(button),
      name = button.dataset.open,
      object = active.objects[i][0];
    return name === "calendar" ? active.gesture + " · 月历" : object + " · " + labels[name];
  }
  function showHint(button) {
    if (!active || drag || panel.open) return;
    const [x, y] = locations()[buttons.indexOf(button)];
    hint.textContent = describe(button);
    hint.hidden = false;
    const w = frame.clientWidth;
    hint.style.left =
      Math.max(hint.offsetWidth / 2 + 3, Math.min(w - hint.offsetWidth / 2 - 3, (x * w) / 100)) + "px";
    hint.style.top =
      (y > 20
        ? (y * frame.clientHeight) / 100 - 18 - hint.offsetHeight
        : (y * frame.clientHeight) / 100 + 18) + "px";
  }
  function drawObjects() {
    objects.setAttribute("viewBox", "0 0 100 100");
    objects.setAttribute("preserveAspectRatio", "none");
    buttons.forEach((button, i) => {
      const name = button.dataset.open,
        [x, y, rx, ry] = locations()[i],
        title = svg("title");
      title.textContent = describe(button);
      button.setAttribute(
        "aria-label",
        name === "calendar" ? active.objects[i][0] + " · " + describe(button) : describe(button),
      );
      const target = svg("ellipse", { class: "month-target", cx: x, cy: y, rx, ry });
      const marker = svg("svg", { class: "month-mark", viewBox: "0 0 24 24", "aria-hidden": "true" });
      marker.append(svg("circle", { cx: 12, cy: 12, r: 10.75 }), svg("path", { d: icons[name] }));
      button.replaceChildren(title, target, marker);
    });
    const [x, y] = locations()[0];
    touchHint.textContent = active.gesture + " · 月历";
    touchHint.style.setProperty("--target-x", x + "%");
    touchHint.style.setProperty("--target-y", y + "%");
    touchHint.toggleAttribute("data-below", y < 20);
    sizeMarkers();
  }
  function show(nextMonth, force = false) {
    if (month === nextMonth && !force) return;
    const entering = Boolean(active && panel.open && panel.dataset.stage === "lifting");
    reset();
    month = nextMonth;
    active = monthPaintings[month];
    ground = null;
    part = null;
    if (!active) {
      if (frame.contains(canvas)) {
        canvas.remove();
        hint.remove();
        touchHint.remove();
        objects.setAttribute("viewBox", originalBox);
        objects.removeAttribute("preserveAspectRatio");
        buttons.forEach((button, i) => {
          button.setAttribute("aria-label", original[i].getAttribute("aria-label"));
          button.replaceChildren(...[...original[i].childNodes].map((n) => n.cloneNode(true)));
        });
        delete root.dataset.painting;
        delete scene.dataset.painting;
        delete scene.dataset.loading;
        for (const key of ["paper", "ink", "accent", "light"]) root.style.removeProperty("--month-" + key);
      }
    } else {
      phone = narrow.matches;
      const stem = String(month).padStart(2, "0") + (phone ? "-p" : "");
      source = "/assets/months/" + stem + ".webp";
      root.dataset.painting = scene.dataset.painting = String(month);
      for (const key of ["paper", "ink", "accent", "light"])
        root.style.setProperty("--month-" + key, active[key]);
      scene.dataset.loading = "";
      scene.style.setProperty("--scene-ratio", phone ? 0.8 : 1.6);
      scene.style.setProperty("--scene-image", 'url("' + source + '")');
      art.alt = active.title + "。" + active.alt;
      art.src = source;
      const readySource = source;
      const ready = () => {
        if (active && source === readySource) delete scene.dataset.loading;
      };
      art.decode().then(ready, ready);
      const parts = paintingParts[month];
      if (parts) {
        part = parts[phone ? 1 : 0];
        ground = new Image();
        ground.src = "/assets/months/" + stem + "-ground.webp";
      }
      canvas.hidden = true;
      frame.append(canvas, hint, touchHint);
      drawObjects();
    }
    if (entering) showWorkspace();
  }
  function draw(t) {
    progress = Math.max(0, Math.min(1, t));
    if (!ctx || !art.complete || !art.naturalWidth) return;
    const scale = Math.min(window.devicePixelRatio || 1, 1.5, 1700 / frame.clientWidth);
    const w = Math.max(1, Math.round(frame.clientWidth * scale)),
      h = Math.max(1, Math.round(frame.clientHeight * scale));
    if (canvas.width !== w || canvas.height !== h) {
      canvas.width = w;
      canvas.height = h;
    }
    canvas.hidden = false;
    ctx.setTransform(w / 100, 0, 0, h / 100, 0, 0);
    ctx.clearRect(0, 0, 100, 100);
    ctx.save();
    paintMonthMotion({
      ctx,
      art,
      ground,
      part,
      effect: active.effect,
      phone,
      point: locations()[0],
      t: progress,
    });
    ctx.restore();
  }
  function finish() {
    if (panel.open) return;
    const start = progress,
      begin = performance.now(),
      span = Math.max(140, (1 - start) * duration[active.effect]);
    panel.dataset.stage = "lifting";
    panel.querySelector(".workspace-content").inert = true;
    openPane("calendar", false);
    panel.focus();
    scene.dataset.stroke = "";
    function tick(now) {
      if (!active || panel.dataset.stage !== "lifting") return;
      const f = Math.min(1, (now - begin) / span);
      draw(start + (1 - start) * f);
      if (f < 1) animation = requestAnimationFrame(tick);
      else {
        animation = 0;
        showWorkspace();
      }
    }
    animation = requestAnimationFrame(tick);
  }
  function activate(name, keyboard) {
    if (!active || panel.open) return;
    hint.hidden = true;
    if (name !== "calendar" || keyboard || reducedMotion.matches) {
      reset();
      openPane(name);
      return;
    }
    finish();
  }
  function releaseDrag() {
    cancelAnimationFrame(exposing);
    exposing = 0;
    const id = drag.id;
    drag = null;
    if (objects.hasPointerCapture(id)) objects.releasePointerCapture(id);
  }
  // Touch browsers may synthesize a click on the newly opened dialog after pointerup.
  // A fresh press on the backdrop still closes it immediately.
  document.addEventListener(
    "pointerdown",
    () => {
      swallowReleaseClick = false;
    },
    true,
  );
  panel.addEventListener(
    "click",
    (event) => {
      if (swallowReleaseClick && event.target === panel && event.detail > 0) {
        swallowReleaseClick = false;
        event.stopImmediatePropagation();
      }
    },
    true,
  );
  objects.addEventListener("pointerdown", (event) => {
    const button = event.target.closest("[data-open]");
    if (
      !active ||
      panel.open ||
      reducedMotion.matches ||
      button?.dataset.open !== "calendar" ||
      !event.isPrimary ||
      event.button !== 0
    )
      return;
    event.preventDefault();
    button.focus({ preventScroll: true });
    hint.hidden = true;
    drag = {
      id: event.pointerId,
      x: event.clientX,
      y: event.clientY,
      distance: 0,
      lastX: event.clientX,
      lastY: event.clientY,
    };
    objects.setPointerCapture(event.pointerId);
    scene.dataset.stroke = "";
    if (active.effect === "expose") {
      const begin = performance.now();
      function hold(now) {
        if (!drag) return;
        draw(Math.min(0.94, (now - begin) / 850));
        if (progress >= 0.94) {
          swallowReleaseClick = true;
          releaseDrag();
          finish();
        } else exposing = requestAnimationFrame(hold);
      }
      exposing = requestAnimationFrame(hold);
    } else draw(0.025);
  });
  objects.addEventListener("pointermove", (event) => {
    if (!drag || drag.id !== event.pointerId || active.effect === "expose") return;
    const dx = event.clientX - drag.x,
      dy = event.clientY - drag.y;
    drag.distance += Math.hypot(event.clientX - drag.lastX, event.clientY - drag.lastY);
    drag.lastX = event.clientX;
    drag.lastY = event.clientY;
    let distance = Math.abs(dx);
    if (active.effect === "anchor") distance = Math.max(0, -dy);
    if (active.effect === "quilt") distance = Math.hypot(dx, dy);
    if (active.effect === "gild") distance = drag.distance;
    draw(Math.min(0.93, 0.025 + distance / Math.min(220, frame.clientWidth * 0.3)));
  });
  objects.addEventListener("pointerup", (event) => {
    if (!drag || event.pointerId !== drag.id) return;
    event.preventDefault();
    swallowReleaseClick = true;
    releaseDrag();
    finish();
  });
  objects.addEventListener("pointercancel", () => {
    if (drag) reset();
  });
  objects.addEventListener("lostpointercapture", (event) => {
    if (drag && event.target === objects && !objects.hasPointerCapture(drag.id)) reset();
  });
  window.addEventListener("blur", () => {
    if (drag) reset();
  });
  window.addEventListener("keydown", (event) => {
    if (drag && event.key === "Escape") reset();
  });
  for (const button of buttons) {
    button.addEventListener("pointerenter", (event) => {
      if (event.pointerType !== "touch") showHint(button);
    });
    button.addEventListener("focus", () => showHint(button));
    for (const type of ["blur", "pointerleave"])
      button.addEventListener(type, () => {
        hint.hidden = true;
      });
  }
  narrow.addEventListener("change", () => {
    if (active) show(month, true);
  });
  reducedMotion.addEventListener("change", (event) => {
    if (event.matches && drag) reset();
  });
  new ResizeObserver(sizeMarkers).observe(frame);
  return { show, reset, activate };
}
