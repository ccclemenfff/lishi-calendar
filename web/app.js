"use strict";
const $ = id => document.getElementById(id);
const el = (tag, text, cls) => {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (cls) node.className = cls;
  return node;
};
const shanghai = () => new Intl.DateTimeFormat("sv-SE", {timeZone:"Asia/Shanghai", year:"numeric", month:"2-digit", day:"2-digit"}).format(new Date());
const dayKey = d => [d.getFullYear(), String(d.getMonth()+1).padStart(2,"0"), String(d.getDate()).padStart(2,"0")].join("-");
const localDate = day => new Date(day+"T12:00:00");
const dateText = new Intl.DateTimeFormat("zh-CN", {month:"long", day:"numeric"});
const monthText = new Intl.DateTimeFormat("zh-CN", {month:"long"});
const weekdayText = new Intl.DateTimeFormat("zh-CN", {weekday:"long"});
function storedDay(key) {
  const value = localStorage.getItem(key);
  return /^\d{4}-\d{2}-\d{2}$/.test(value) && dayKey(localDate(value)) === value ? value : "";
}
let agendaDay = storedDay("lishi.day") || shanghai();
const browsedDay = storedDay("lishi.browse-day");
let calendarCursor = browsedDay || agendaDay;
let selected = browsedDay ? "" : agendaDay;
const savedView = localStorage.getItem("lishi.view");
let view = ["day", "all", "undated"].includes(savedView) ? savedView : "day";
let calendarMode = localStorage.getItem("lishi.calendar-mode") === "week" ? "week" : "month";
let items = [], busy = false, approving = false, retry = null, modelStatus = "";
let managingChat = false;
const tags = new Map(), pendingCompletion = new Set();
let itemListRequest = 0;
let session = localStorage.getItem("lishi.session") || crypto.randomUUID();
localStorage.setItem("lishi.session", session);
const sessionPath = () => "/api/sessions/"+session;
const timeLabels = {due:"截止",start:"活动开始",end:"活动结束",planned_start:"计划开始",planned_end:"计划结束"};
const monthScenes = {
  11: {
    src: $("scene-art").getAttribute("src"),
    alt: "《立石》，五人合力抬起刻有圆环与点阵的石碑",
    size: [1678, 937],
    liftClip: "/assets/lever-stroke.webm?v=2"
  }
};
const panelTitles = {calendar:"月历", agenda:"事项", assistant:"通知助手"};
const scene = $("scene"), panel = $("workspace-panel");
const workspaceContent = panel.querySelector(".workspace-content");
const calendarObject = scene.querySelector('[data-open="calendar"]');
const paneButtons = [...panel.querySelectorAll("[data-pane]")];
const itemMenu = $("item-actions-menu");
const liftFilm = $("lift-film");
let currentScene;
const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)");
let liftTimeout, closeTimer, liftFrame;
let liftRun = 0;
const monthGallery = createMonthGallery({scene, panel, art: $("scene-art"), openPane, showWorkspace, reducedMotion});

function monthArtSource(month) {
  const painting = monthPaintings[month];
  if (!painting) return monthScenes[11].src;
  return "/assets/months/paintings/" + (painting.surround?.file ?? String(month).padStart(2, "0") + ".webp");
}

function showMonthScene(month) {
  const next = monthPaintings[month] || monthScenes[11];
  if (next === currentScene) return;
  restorePainting();
  currentScene = next;
  monthGallery.show(month);
  if (next.effect) return;
  const art = $("scene-art");
  if (art.getAttribute("src") !== next.src) art.src = next.src;
  art.alt = next.alt;
  scene.style.setProperty("--scene-image", 'url("' + next.src + '")');
  scene.style.setProperty("--scene-ratio", next.size[0] / next.size[1]);
}

function openPane(name, focusHeading = true) {
  if (panel.dataset.stage === "closing") return;
  if (panel.dataset.pane !== name) itemEditing.dismiss(false);
  for (const button of paneButtons) {
    const active = button.dataset.pane === name;
    const section = $(button.dataset.pane);
    section.hidden = false;
    section.inert = !active;
    section.toggleAttribute("data-active", active);
    if (active) button.setAttribute("aria-current", "true");
    else button.removeAttribute("aria-current");
  }
  panel.dataset.pane = name;
  $("panel-title").textContent = panelTitles[name];
  if (!panel.open) {
    panel.showModal();
    panel.getBoundingClientRect();
    if (panel.dataset.stage !== "lifting") showWorkspace();
  }
  if (focusHeading) $("panel-title").focus();
  if (name === "assistant") $("messages").scrollTop = $("messages").scrollHeight;
}

function showWorkspace() {
  clearTimeout(liftTimeout);
  if (!panel.open || panel.dataset.stage === "closing") return;
  panel.dataset.stage = "visible";
  scene.dataset.workspace = "";
  workspaceContent.inert = false;
  $("panel-title").focus({preventScroll:true});
}

function restorePainting() {
  monthGallery.reset();
  ++liftRun;
  clearTimeout(liftTimeout);
  if (liftFrame != null) liftFilm.cancelVideoFrameCallback(liftFrame);
  liftFrame = null;
  liftFilm.onplaying = liftFilm.onended = liftFilm.onerror = liftFilm.ontimeupdate = null;
  liftFilm.pause();
  delete scene.dataset.playing;
}

function warmCalendar() {
  if (reducedMotion.matches || !currentScene?.liftClip) return;
  if (liftFilm.getAttribute("src") !== currentScene.liftClip) liftFilm.src = currentScene.liftClip;
}

function liftCalendar(keyboard = false) {
  if (panel.open) return;
  if (keyboard || reducedMotion.matches || !currentScene.liftClip) {
    openPane("calendar");
    return;
  }
  warmCalendar();
  const run = ++liftRun;
  panel.dataset.stage = "lifting";
  workspaceContent.inert = true;
  openPane("calendar", false);
  panel.focus();
  const active = () => run === liftRun && panel.dataset.stage === "lifting";
  const finish = () => {
    if (!active()) return;
    if (!scene.hasAttribute("data-playing")) liftFilm.pause();
    showWorkspace();
  };
  const nearEnd = time => Number.isFinite(liftFilm.duration) && liftFilm.duration - time <= .27;
  const followFrame = (_, frame) => {
    liftFrame = null;
    if (!active()) return;
    if (nearEnd(frame.mediaTime)) finish();
    else liftFrame = liftFilm.requestVideoFrameCallback(followFrame);
  };
  liftFilm.onplaying = () => {
    if (!active()) return;
    scene.dataset.playing = "";
    if (liftFilm.requestVideoFrameCallback) liftFrame = liftFilm.requestVideoFrameCallback(followFrame);
    else liftFilm.ontimeupdate = () => { if (nearEnd(liftFilm.currentTime)) finish(); };
    clearTimeout(liftTimeout);
    liftTimeout = setTimeout(finish, Math.max(2800, (liftFilm.duration || 0) * 1000 + 250));
  };
  liftFilm.onended = finish;
  liftFilm.onerror = finish;
  liftTimeout = setTimeout(finish, 1500);
  liftFilm.currentTime = 0;
  liftFilm.play().catch(finish);
}

reducedMotion.addEventListener("change", e => {
  if (e.matches) monthTransition?.skipTransition();
  if (e.matches && (panel.dataset.stage === "lifting" || scene.hasAttribute("data-playing"))) {
    restorePainting();
    if (panel.dataset.stage === "lifting") showWorkspace();
  }
});

function closeWorkspace() {
  if (!panel.open || panel.dataset.stage === "closing") return;
  itemEditing.dismiss(false);
  clearTimeout(liftTimeout);
  panel.dataset.stage = "closing";
  workspaceContent.inert = true;
  delete scene.dataset.workspace;
  restorePainting();
  if (reducedMotion.matches) panel.close();
  else closeTimer = setTimeout(() => panel.close(), 280);
}

function enterCalendar(keyboard = false) {
  if (currentScene?.effect) monthGallery.activate(keyboard);
  else liftCalendar(keyboard);
}

calendarObject.addEventListener("pointerenter", warmCalendar);
calendarObject.addEventListener("focus", warmCalendar);
window.addEventListener("load", warmCalendar, {once:true});
calendarObject.addEventListener("click", event => {
  event.preventDefault();
  enterCalendar();
});
calendarObject.addEventListener("keydown", event => {
  if (event.key !== " " && event.key !== "Enter") return;
  event.preventDefault();
  if (!event.repeat) enterCalendar(true);
});
for (const button of paneButtons) button.onclick = () => openPane(button.dataset.pane, false);
$("close-panel").onclick = closeWorkspace;
panel.addEventListener("cancel", event => { event.preventDefault(); if (!itemEditing.escape()) closeWorkspace(); });
panel.addEventListener("close", () => {
  if (panel.open) return;
  clearTimeout(liftTimeout);
  clearTimeout(closeTimer);
  delete panel.dataset.stage;
  delete scene.dataset.workspace;
  workspaceContent.inert = false;
  restorePainting();
});
panel.addEventListener("click", event => {
  if (event.target === panel) closeWorkspace();
});

async function api(path, method = "GET", data) {
  const res = await fetch(path, {method, headers:data ? {"Content-Type":"application/json"} : {}, body:data ? JSON.stringify(data) : undefined, cache:"no-store"});
  const result = await res.json().catch(() => ({}));
  if (!res.ok) throw Object.assign(new Error(result.error || "请求失败（"+res.status+"）"), {status:res.status});
  return result;
}
let toastTimer;
function notify(message) {
  const target = $(panel.open ? "panel-notice" : "notice");
  $("panel-notice").hidden = $("notice").hidden = true;
  target.textContent = message;
  target.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => target.hidden = true, 6500);
}
function marks(item, day) {
  const between = (start, end) => {
    if (!start || day < start.slice(0,10)) return false;
    const last = (end || start).slice(0,10);
    return day < last || (day === last && !(end && end.endsWith("T00:00") && end !== start));
  };
  return [between(item.start,item.end) && "event", item.due.slice(0,10)===day && "due",
    between(item.planned_start,item.planned_end) && "plan"].filter(Boolean);
}
let pendingMonth = null;
let monthTransition = null;

function cancelMonthTurn() {
  pendingMonth = null;
  monthTransition?.skipTransition();
}

function setCalendarView(nextView, day) {
  cancelMonthTurn();
  if (day) {
    agendaDay = calendarCursor = selected = day;
    localStorage.setItem("lishi.day", day);
    localStorage.removeItem("lishi.browse-day");
  }
  view = nextView;
  localStorage.setItem("lishi.view", view);
  renderCalendar();
}
function chooseDay(day) {
  setCalendarView("day", day);
}
async function shiftCalendar(by, mode = calendarMode, animate = false) {
  const d = localDate(pendingMonth?.day ?? calendarCursor);
  cancelMonthTurn();
  if (mode === "week") {
    d.setDate(d.getDate() + by * 7);
  } else {
    d.setMonth(d.getMonth() + by, 1);
  }
  const turn = {day: dayKey(d)};
  pendingMonth = turn;
  function apply() {
    if (pendingMonth !== turn) return;
    pendingMonth = null;
    calendarCursor = turn.day;
    selected = "";
    localStorage.setItem("lishi.browse-day", calendarCursor);
    renderCalendar();
  }
  if (!animate || mode !== "month" || reducedMotion.matches) {
    apply();
    return;
  }

  // Keep the current painting interactive while the next one is loading.
  const wasOpen = panel.open;
  const image = new Image();
  image.src = monthArtSource(d.getMonth() + 1);
  try { await image.decode(); }
  catch { apply(); return; }
  if (pendingMonth !== turn) return;
  if (wasOpen !== panel.open || reducedMotion.matches || (panel.open && panel.dataset.pane !== "calendar")) {
    apply();
    return;
  }
  const surface = wasOpen ? $("month-view") : $("painting-surface");
  const title = wasOpen ? $("month") : $("scene-month");
  function fadeIn(node) {
    if (reducedMotion.matches) return;
    node.animate([{opacity: .45}, {opacity: 1}], {duration: 200, easing: "ease-out"});
  }
  if (!surface.startViewTransition) {
    apply();
    fadeIn(surface);
    fadeIn(title);
    return;
  }
  const transition = surface.startViewTransition(async () => {
    if (pendingMonth !== turn) return;
    apply();
    fadeIn(title);
    // Wait for the actual scene image as well as the preloaded resource.
    await $("scene-art").decode().catch(() => {});
  });
  monthTransition = transition;
  transition.ready.catch(() => {}); // A later click can skip the outgoing transition.
  await transition.finished;
  if (monthTransition === transition) monthTransition = null;
}
function dayItemOrder(item, day) {
  // Date-only deadlines follow the timed entries on the same day.
  const times = {event:item.start, plan:item.planned_start, due:item.due === day ? day + "T24:00" : item.due};
  return marks(item, day).map(type => times[type]).sort()[0];
}
function sortDayItems(entries, day) {
  return entries.sort((a, b) => dayItemOrder(a, day).localeCompare(dayItemOrder(b, day)));
}
function itemTiming(item, day, types) {
  const showTime = value => {
    const date = value.slice(0,10), time = value.slice(11);
    if (date === day) return time || "全天";
    const label = date.slice(0,4) === (day || agendaDay).slice(0,4) ? dateText.format(localDate(date)) : date;
    return time ? label + " " + time : label;
  };
  const span = (start, end) => {
    if (!end || start === end) return showTime(start);
    const finish = end.length === 16 && start.slice(0,10) === end.slice(0,10) ? end.slice(11) : showTime(end);
    return showTime(start) + "–" + finish;
  };
  const times = [];
  if (item.start && types.includes("event")) times.push(span(item.start, item.end));
  if (item.planned_start && types.includes("plan")) times.push("计划 " + span(item.planned_start, item.planned_end));
  return times;
}
function setTagChip(chip, tag) {
  chip.textContent = tag.name;
  chip.style.setProperty("--tag-color", tag.color);
}
function tagChip(tag) {
  const chip = el("span", undefined, "tag-chip");
  chip.dataset.tagId = tag.id;
  setTagChip(chip, tag);
  return chip;
}
function itemTags(item) {
  return (item.tag_ids || []).map(id => tags.get(id)).filter(Boolean);
}
function appendTags(container, item) {
  const values = itemTags(item);
  if (!values.length) return;
  const list = el("span", undefined, "tag-chips");
  list.append(...values.map(tagChip));
  container.append(list);
}
function selectAgendaDay(day) {
  chooseDay(day);
  openPane("agenda");
}
function updateLocalItem(saved) {
  ++itemListRequest;
  if (items.some(item => item.id === saved.id)) items = items.map(item => item.id === saved.id ? saved : item);
  else items.unshift(saved);
}
async function toggleCompletion(item, anchor) {
  if (pendingCompletion.has(item.id)) return;
  const region = anchor.closest(".week-day, #calendar-day-detail, #agenda");
  const restoreFocus = region?.contains(document.activeElement);
  pendingCompletion.add(item.id);
  for (const box of panel.querySelectorAll(`[data-item-id="${item.id}"] .item-check`)) box.disabled = true;
  try {
    const saved = await api("/api/items/" + item.id, "PATCH", {item:{completed:!item.completed}, version:item.version});
    updateLocalItem(saved.item);
    notify(saved.item.completed ? "已完成 · " + item.title : "已恢复 · " + item.title);
  } catch (error) {
    notify(error.message);
    await refreshItems().catch(() => {});
  } finally {
    pendingCompletion.delete(item.id);
    renderCalendar();
    if (restoreFocus) {
      const check = $(region.id)?.querySelector(`[data-item-id="${item.id}"] .item-check`);
      const completed = check?.closest("#completed-items");
      (completed && !completed.open ? $("completed-label") : check)?.focus({preventScroll:true});
    }
  }
}
let selectedItemId = null;
function selectItem(id) {
  selectedItemId = id;
  for (const row of panel.querySelectorAll(".item[data-item-id]")) {
    row.toggleAttribute("data-selected", Number(row.dataset.itemId) === id);
    if (Number(row.dataset.itemId) === id) row.setAttribute("aria-current", "true");
    else row.removeAttribute("aria-current");
  }
}
function completionControl(item) {
  const label = el("label", undefined, "completion-control");
  const check = el("input", undefined, "item-check");
  check.type = "checkbox";
  check.checked = item.completed;
  check.disabled = pendingCompletion.has(item.id);
  check.setAttribute("aria-label", (item.completed ? "恢复为未完成 · " : "完成 · ") + item.title);
  check.onchange = () => toggleCompletion(item, check);
  label.append(check);
  return label;
}
function calendarSummary(item, day, week = false) {
  const row = el("div", undefined, "item calendar-summary" + (week ? " week-summary" : " month-summary"));
  row.dataset.itemId = item.id;
  row.classList.toggle("is-complete", item.completed);
  if (item.id === selectedItemId) row.dataset.selected = "";
  const types = marks(item, day);
  const type = types.includes("due") ? "due" : types[0];
  const start = {due:item.due, event:item.start, plan:item.planned_start}[type];
  const stamp = start.slice(0,10) < day ? "跨日" : start.slice(11) || "全天";
  const detail = [...itemTiming(item, day, types), types.includes("due") && "截止 " + item.due.replace("T", " ")].filter(Boolean).join(" · ");
  const button = actionButton("", () => itemEditing.open(item, null, button), "summary-open");
  button.setAttribute("aria-label", (item.completed ? "已完成 · " : "") + item.title + " · " + detail + "，查看详情");
  button.setAttribute("aria-controls", "item-drawer");
  const title = el("span", item.title, "summary-title");
  const time = el("span", !week && type === "due" ? "截止 " + stamp : stamp, "summary-time");
  row.dataset.mark = type;
  if (week) button.append(time, title);
  else {
    row.append(completionControl(item));
    button.append(title, time);
  }
  row.append(button);
  row.oncontextmenu = event => {
    event.preventDefault(); selectItem(item.id);
    itemEditing.context(item, button, event.clientX, event.clientY);
  };
  button.onkeydown = event => {
    if (event.key === "ContextMenu" || (event.shiftKey && event.key === "F10")) {
      event.preventDefault(); selectItem(item.id); itemEditing.context(item, button);
    } else if (event.key === "F2") {
      event.preventDefault(); itemEditing.open(item, null, button);
      $("drawer-title").querySelector("button")?.click();
    }
  };
  return row;
}
function itemRow(item, day) {
  const row = el("div", undefined, `item ${item.kind} agenda-item`);
  row.dataset.itemId = item.id;
  row.tabIndex = 0;
  row.setAttribute("role","group");
  row.setAttribute("aria-label",item.title);
  if (item.id === selectedItemId) { row.dataset.selected = ""; row.setAttribute("aria-current","true"); }
  row.classList.toggle("is-complete", item.completed);
  const content = el("div", undefined, "item-content");
  const title = el("button", undefined, "item-name");
  title.append(el("strong", item.title));
  title.setAttribute("aria-description", "点击改名");
  title.onclick = () => { itemEditing.select(item,row); itemEditing.rename(item, title); };
  content.append(title);
  const timing = itemTiming(item, day, ["event", "plan"]);
  const meta = [item.kind === "event" ? "活动" : "任务", ...timing, item.location].filter(Boolean);
  if (meta.length) {
    content.append(el("small", meta.join(" · ")));
  }
  if (item.due) {
    const due = el("span", undefined, "deadline-mark");
    const flag = el("span", "⚑");
    flag.setAttribute("aria-hidden", "true");
    const time = el("time", item.due.slice(5).replace("-", "/").replace("T", " "));
    time.dateTime = item.due;
    due.append(flag, "截止 ", time);
    content.append(due);
  }
  appendTags(content, item);
  const actions = el("div", undefined, "item-tools");
  const edit = iconButton("details","事项详情 · " + item.title, () => {
    itemEditing.open(item, null, edit);
  }, "item-edit");
  edit.setAttribute("aria-controls", "item-drawer");
  actions.append(edit);
  row.append(completionControl(item), content, actions);
  row.onclick = event => {
    if (event.target.closest("button,label,input")) return;
    itemEditing.select(item,row);
    row.focus({preventScroll:true});
  };
  row.oncontextmenu = event => {
    if (event.target.closest(".inline-name")) return;
    event.preventDefault();
    selectItem(item.id);
    itemEditing.context(item, row, event.clientX, event.clientY);
  };
  row.onkeydown = event => {
    if (event.target.closest(".inline-name")) return;
    if (event.key === "ContextMenu" || (event.shiftKey && event.key === "F10")) {
      event.preventDefault();
      selectItem(item.id);
      itemEditing.context(item, row);
    } else if (event.target === row && ["Enter"," ","F2"].includes(event.key)) {
      event.preventDefault();
      itemEditing.select(item,row);
      if (event.key === "F2") itemEditing.rename(item,title);
    }
  };
  return row;
}
function itemsOnDay(day) {
  return sortDayItems(items.filter(item => marks(item, day).length), day);
}
function renderCalendarDay() {
  const detail = $("calendar-day-detail");
  $("day-agenda").hidden = !selected;
  if (!selected) { detail.replaceChildren(); return; }
  const dateLabel = dateText.format(localDate(selected));
  $("selected-day-label").textContent = dateLabel;
  $("selected-day").setAttribute("aria-label", "查看" + dateLabel + "事项");
  const scheduled = itemsOnDay(selected);
  if (!scheduled.length) {
    detail.replaceChildren(el("p", "暂无安排", "calendar-day-empty"));
    return;
  }
  const list = el("ul", undefined, "calendar-day-list");
  for (const item of scheduled) {
    const row = el("li");
    row.append(calendarSummary(item, selected));
    list.append(row);
  }
  detail.replaceChildren(list);
}
function renderCalendar() {
  if (itemEditing.deferRender()) return;
  const d = localDate(calendarCursor);
  showMonthScene(d.getMonth()+1);
  const sceneMonth = $("scene-month");
  const visibleMonth = calendarCursor.slice(0,7);
  if (sceneMonth.dateTime !== visibleMonth) {
    sceneMonth.dateTime = visibleMonth;
    $("scene-year").textContent = d.getFullYear() + " 年";
    $("scene-month-name").textContent = monthText.format(d);
  }
  const week = calendarMode === "week";
  $("month-view").hidden = week;
  $("week-view").hidden = !week;
  $("calendar").dataset.mode = calendarMode;
  document.querySelectorAll("[data-calendar-mode]").forEach(button => {
    button.setAttribute("aria-pressed", button.dataset.calendarMode === calendarMode);
  });
  iconOnly($("today"), "today", (week ? "本周" : "本月") + "，回到今天");
  iconOnly($("prev"), "back", week ? "上一周" : "上个月");
  iconOnly($("next"), "next", week ? "下一周" : "下个月");
  if (week) renderWeek(d);
  else renderMonth(d);
  renderList();
  itemEditing.refresh();
}
function renderWeek(date) {
  const first = new Date(date), last = new Date(date);
  first.setDate(date.getDate() - (date.getDay() + 6) % 7);
  last.setTime(first.getTime());
  last.setDate(first.getDate() + 6);
  const firstYear = first.getFullYear(), lastYear = last.getFullYear();
  $("calendar-year").textContent = (firstYear === lastYear ? firstYear : firstYear + "–" + lastYear) + " 年";
  const end = first.getMonth() === last.getMonth() ? last.getDate() + "日" : dateText.format(last);
  $("month").textContent = dateText.format(first) + "–" + end;
  const days = document.createDocumentFragment(), today = shanghai();
  for (const d = new Date(first); d <= last; d.setDate(d.getDate() + 1)) {
    const day = dayKey(d);
    const column = el("section", undefined, "week-day");
    column.id = "week-day-" + day;
    const heading = el("h3");
    const button = el("button", undefined, "week-day-heading");
    button.append(el("span", weekdayText.format(d)), el("time", d.getMonth() + 1 + "/" + d.getDate()));
    button.lastElementChild.dateTime = day;
    button.setAttribute("aria-label", "查看" + dateText.format(d) + "事项");
    if (day === today) button.setAttribute("aria-current", "date");
    button.onclick = () => selectAgendaDay(day);
    heading.append(button);
    column.append(heading);
    const scheduled = itemsOnDay(day);
    if (scheduled.length) column.append(...scheduled.map(item => calendarSummary(item, day, true)));
    else column.append(el("p", "暂无安排", "week-empty"));
    days.append(column);
  }
  $("week-days").replaceChildren(days);
}
function renderMonth(d) {
  $("calendar-year").textContent = d.getFullYear() + " 年";
  $("month").textContent = monthText.format(d);
  const first = new Date(d.getFullYear(),d.getMonth(),1,12);
  const today = shanghai();
  const offset = (first.getDay()+6)%7;
  const length = new Date(d.getFullYear(),d.getMonth()+1,0).getDate();
  const cursor = new Date(first);
  cursor.setDate(1-offset);
  const grid = $("days");
  const focusedDate = grid.contains(document.activeElement) && document.activeElement.dataset.date;
  const cells = document.createDocumentFragment();
  for (let n=0;n<Math.ceil((offset+length)/7)*7;n++,cursor.setDate(cursor.getDate()+1)) {
    const key = dayKey(cursor);
    const entries = items.map(item => ({types:marks(item, key), completed:item.completed})).filter(entry => entry.types.length);
    const types = new Set(entries.flatMap(entry => entry.types));
    const finished = entries.filter(entry => entry.completed).length;
    const b = el("button",undefined,"day");
    b.dataset.date = key;
    b.classList.toggle("off",cursor.getMonth()!==d.getMonth());
    b.classList.toggle("selected",key===selected);
    b.classList.toggle("all-complete", finished > 0 && finished === entries.length);
    if (key === today) b.setAttribute("aria-current", "date");
    b.setAttribute("aria-label", key + (entries.length ? "，" + entries.length + " 项安排" : "") + (finished ? "，" + finished + " 项已完成" : ""));
    b.setAttribute("aria-pressed", key === selected);
    b.append(el("span",cursor.getDate(),"day-number"));
    const dots = el("span",undefined,"dots");
    dots.setAttribute("aria-hidden", "true");
    for (const type of types) dots.append(el("i",undefined,type));
    b.append(dots);
    b.onclick = () => {
      chooseDay(key);
      grid.querySelector('[aria-pressed="true"]').focus({preventScroll:true});
    };
    cells.append(b);
  }
  grid.replaceChildren(cells);
  if (focusedDate) grid.querySelector(`[data-date="${focusedDate}"]`)?.focus({preventScroll:true});
  renderCalendarDay();
}
function renderList() {
  if (itemEditing.deferRender()) return;
  document.querySelectorAll("[data-view]").forEach(b=>b.setAttribute("aria-pressed",b.dataset.view===view));
  const q = $("filter").value.trim().toLowerCase();
  const subset = items.filter(i => (view==="all" || (view==="day" ? marks(i,agendaDay).length :
    !i.due && !i.start && !i.planned_start)) && [i.title,i.location,i.notes,...itemTags(i).map(tag => tag.name)].join(" ").toLowerCase().includes(q));
  if (view === "day") sortDayItems(subset, agendaDay);
  const day = localDate(agendaDay);
  $("agenda-title").textContent = view==="all" ? "全部事项" : view==="undated" ? "无日期事项" : dateText.format(day);
  const count = (q ? "匹配 " : "") + subset.length + " 项";
  $("agenda-context").textContent = view==="day" ? weekdayText.format(day) + " · " + count : count;
  const active = [], completed = [];
  for (const item of subset) {
    (item.completed ? completed : active).push(itemRow(item, view === "day" ? agendaDay : ""));
  }
  $("items").replaceChildren(...active);
  $("completed-list").replaceChildren(...completed);
  $("completed-items").hidden = !completed.length;
  $("completed-label").textContent = "已完成 · " + completed.length + " 项";
  if (!subset.length) {
    const empty = el("p", q ? "没有匹配的事项。" : {
      day:"这一天还没有安排。", all:"还没有添加事项。", undated:"没有待安排日期的事项。"
    }[view], "empty-list");
    $("items").append(empty);
  }
}
async function refreshItems() {
  const request = ++itemListRequest;
  const latest = await api("/api/items");
  if (request !== itemListRequest) return;
  items = latest;
  renderCalendar();
}
function revealItem(item) {
  const day = (item.start || item.planned_start || item.due).slice(0, 10);
  $("filter").value = "";
  setCalendarView(day ? "day" : "undated", day);
}
async function openReferencedItem(id, edit = false, anchor) {
  try {
    await refreshItems();
    const item = items.find(entry => entry.id === id);
    if (!item) return notify("找不到该事项。");
    if (edit) itemEditing.open(item, null, anchor);
    else { revealItem(item); openPane("agenda"); }
  } catch (error) { notify(error.message); }
}
$("prev").onclick = event => shiftCalendar(-1, calendarMode, event.detail > 0);
$("next").onclick = event => shiftCalendar(1, calendarMode, event.detail > 0);
scene.addEventListener("pointermove", event => {
  if (event.pointerType === "touch") return;
  const revealWidth = Math.max(64, scene.clientWidth * .13);
  const edge = event.clientX < revealWidth ? "prev" : event.clientX > scene.clientWidth - revealWidth ? "next" : "";
  if (edge) {
    if (scene.dataset.monthEdge !== edge) scene.dataset.monthEdge = edge;
  } else if (scene.dataset.monthEdge) delete scene.dataset.monthEdge;
});
scene.addEventListener("pointerleave", () => { delete scene.dataset.monthEdge; });
for (const [id, delta, icon, label] of [["scene-prev",-1,"back","上一月画作"],["scene-next",1,"next","下一月画作"]]) {
  const control = iconOnly($(id),icon,label);
  control.onclick = event => shiftCalendar(delta, "month", event.detail > 0);
}
document.addEventListener("keydown", event => {
  if (panel.open || scene.hasAttribute("data-playing") || event.defaultPrevented || event.isComposing ||
      event.altKey || event.ctrlKey || event.metaKey || event.shiftKey ||
      event.target.closest?.("input,textarea,select,[contenteditable=true],dialog[open]")) return;
  if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
  event.preventDefault();
  if (!event.repeat) shiftCalendar(event.key === "ArrowLeft" ? -1 : 1, "month", true);
});
$("today").onclick = () => chooseDay(shanghai());
$("selected-day").onclick = () => selectAgendaDay(selected);
for (const button of document.querySelectorAll("[data-calendar-mode]")) {
  button.onclick = () => {
    cancelMonthTurn();
    calendarMode = button.dataset.calendarMode;
    localStorage.setItem("lishi.calendar-mode", calendarMode);
    renderCalendar();
    $("calendar").scrollTop = 0;
  };
}
document.querySelectorAll("[data-view]").forEach(b=>b.onclick=()=>setCalendarView(b.dataset.view));
$("filter").oninput = renderList;

const itemEditing = createItemEditing();

async function refreshTags() {
  const catalogue = await api("/api/tags");
  tags.clear();
  for (const tag of catalogue) tags.set(tag.id, tag);
  renderCalendar();
}
function draftCards(drafts) {
  const group = el("section", undefined, "drafts");
  const direct = drafts.length === 1 && drafts[0].completion_change != null;
  const choices = [];
  for (const draft of drafts) {
    const card = el("div", undefined, "draft-card");
    const item = draft.item;
    const selectable = !draft.result && !draft.superseded;
    const heading = el(selectable && !direct ? "label" : "div", undefined, "draft-heading");
    if (selectable) {
      const choice = direct ? null : el("input");
      if (choice) { choice.type = "checkbox"; heading.append(choice); }
      choices.push({choice, draft});
    }
    heading.append(el("strong", item.title));
    card.append(heading);
    const completionCaption = draft.completion_change == null ? "" : (draft.result ?
      (draft.completion_change ? "已标记完成" : "已恢复待办") : (draft.completion_change ? "待标记完成" : "待恢复为待办"));
    const caption = draft.superseded ? "已由新版草稿替代" : completionCaption || (draft.result ? {created:"已添加", updated:"已修改", existing:"日历中已有"}[draft.result.action] :
      (draft.target_id ? "待确认修改 #" + draft.target_id : (item.kind === "event" ? "活动" : "待办")));
    const times = Object.entries(timeLabels).filter(([key]) => item[key]).map(([key, label]) => label + " " + item[key].replace("T", " "));
    card.append(el("p", [caption, ...times, item.location].filter(Boolean).join(" · "), "draft-caption"));
    appendTags(card, item);
    if (item.notes) card.append(el("p", item.notes, "draft-notes"));
    const links = [[draft.source_url, "查看来源网页"]];
    if (item.link !== draft.source_url) links.push([item.link, "打开事项链接"]);
    for (const [url, label] of links) {
      if (!url) continue;
      const link = el("a", label, "draft-source");
      link.href = url;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      card.append(link);
    }
    if (draft.result) {
      const link = el("button", "在事项中查看", "trace-link");
      link.onclick = () => openReferencedItem(draft.result.item_id);
      card.append(link);
    }
    group.append(card);
  }
  if (!choices.length) return group;
  const includesEdits = choices.some(({draft}) => draft.target_id);
  const label = direct ? (drafts[0].completion_change ? "确认完成" : "确认恢复待办") : (includesEdits ? "确认选中" : "添加选中事项");
  const confirm = el("button", label, "paper-control dark draft-confirm");
  confirm.disabled = !direct;
  const selectedDraftIds = () => choices.filter(({choice}) => !choice || choice.checked).map(({draft}) => draft.id);
  for (const {choice} of choices) {
    if (choice) choice.onchange = () => confirm.disabled = !selectedDraftIds().length;
  }
  confirm.onclick = async () => {
    if (chatLocked()) return notify("请等当前操作完成后再确认。");
    const ids = selectedDraftIds();
    if (!ids.length) return;
    approving = true;
    confirm.disabled = true;
    syncChatControls();
    for (const {choice} of choices) if (choice) choice.disabled = true;
    try {
      const approved = await api(sessionPath() + "/drafts/approve", "POST", {draft_ids:ids});
      const overlaps = approved.flatMap(entry => entry.conflicts.map(other => other.title));
      notify((approved.every(entry => entry.action === "existing") ? "选中的事项均已存在" : "已确认 " + approved.length + " 项") +
        (overlaps.length ? " · 时段重叠：" + [...new Set(overlaps)].join("、") : ""));
      await Promise.all([refreshChat(), refreshItems()]);
    } catch (error) { notify(error.message); }
    finally {
      approving = false;
      syncChatControls();
      confirm.disabled = false;
      for (const {choice} of choices) if (choice) choice.disabled = false;
    }
  };
  group.append(confirm);
  return group;
}

function bubble(role, content, trace=[], drafts=[]) {
  const box = el("div",undefined,"bubble "+role);
  box.append(el("div",content));
  if (trace.length) {
    const details = el("details",undefined,"trace"), list=el("ol");
    details.append(el("summary","处理记录 · "+trace.length));
    for (const step of trace) {
      const row = el("li", step.name+" · "+step.detail);
      if (step.item_id) {
        const link = el("button", "查看事项", "trace-link");
        link.onclick = () => openReferencedItem(step.item_id, true, link);
        row.append(link);
      }
      list.append(row);
    }
    details.append(list); box.append(details);
    if (trace.some(step => step.item_id)) {
      const button = el("button", "在事项中查看", "trace-link");
      button.onclick = async () => {
        try {
          await refreshItems();
          const ids = new Set(trace.map(step => step.item_id));
          const matching = items.filter(item => ids.has(item.id));
          if (!matching.length) return notify("找不到该事项。");
          if (matching.length === 1) revealItem(matching[0]);
          else {
            $("filter").value = "";
            setCalendarView("all");
          }
          openPane("agenda");
        } catch (error) { notify(error.message); }
      };
      box.append(button);
    }
  }
  if (drafts.length) box.append(draftCards(drafts));
  $("messages").append(el("div",role==="user"?"你":"助手","who "+(role==="user"?"user-label":"")),box);
}
function renderHistory(rows) {
  const log = $("messages"); log.replaceChildren();
  if (!rows.length) {
    const wrap = el("div",undefined,"starter");
    wrap.append(el("p","贴通知或发链接，勾选要加入日历的事项。"));
    const examples = el("div", undefined, "starter-examples");
    for (const [label, sample] of [
      ["试试整理通知", "明天下午 2 点至 3 点，在光华楼参加读书会。"],
      ["看看这周安排", "这周有哪些事项？"]
    ]) {
      const b = el("button", label, "paper-control");
      b.onclick = () => { $("message").value = sample; $("message").focus(); };
      examples.append(b);
    }
    wrap.append(examples);
    log.append(wrap);
  } else rows.forEach(m=>bubble(m.role,m.content,m.trace,m.drafts));
  log.scrollTop=log.scrollHeight;
}
async function refreshChat() {
  const activeSession = session;
  try {
    const rows = await api(sessionPath());
    if (session === activeSession) renderHistory(rows);
  } catch (error) {
    if (error.status !== 410) throw error;
    if (session === activeSession) activateChat(crypto.randomUUID(), []);
  }
}
function chatLocked() { return busy || approving || managingChat; }
function syncChatControls() {
  $("history-open").disabled = $("new-chat").disabled = $("send").disabled = chatLocked();
  $("message").readOnly = busy;
}
function setBusy(value) {
  busy=value; syncChatControls();
  iconOnly($("send"),"send",value?"处理中…":"发送");
}
function activateChat(id, rows) {
  session=id; localStorage.setItem("lishi.session",session);
  retry=null; $("message").value=""; renderHistory(rows);
}
setupChatHistory();
$("new-chat").onclick = () => {
  activateChat(crypto.randomUUID(), []);
  $("message").focus();
};
$("message").onkeydown = e=>{
  if ((e.ctrlKey||e.metaKey)&&e.key==="Enter"&&!busy) {e.preventDefault();$("chat-form").requestSubmit();}
};
$("chat-form").onsubmit = async e=>{
  e.preventDefault(); const message=$("message").value.trim();
  if (!message || chatLocked()) return;
  if (!retry || retry.message!==message) retry={request_id:crypto.randomUUID(),message};
  setBusy(true);
  const starter = $("messages").querySelector(".starter"); if (starter) starter.remove();
  bubble("user",message);
  const thinking = el("div", undefined, "thinking");
  thinking.setAttribute("role", "status");
  thinking.setAttribute("aria-label", "助手正在思考");
  for (let i=0; i<3; i++) thinking.append(el("i"));
  $("messages").append(thinking);
  $("messages").scrollTop=$("messages").scrollHeight;
  try {
    const r=await api(sessionPath()+"/messages","POST",retry);
    thinking.remove(); retry=null; $("message").value=""; bubble("assistant",r.reply,r.trace,r.drafts);
    if (r.drafts.some(draft => draft.replaces_id)) {
      await refreshChat().catch(() => notify("修订已保存，刷新可查看旧草稿的最新状态。"));
    }
    $("model-status").textContent=modelStatus;
    $("messages").scrollTop=$("messages").scrollHeight;
    try {
      await refreshItems();
      const affected = new Set(r.trace.filter(step => step.item_id).map(step => step.item_id));
      if (affected.size === 1) {
        const item = items.find(entry => affected.has(entry.id));
        if (item) revealItem(item);
      } else if (affected.size > 1) {
        $("filter").value = "";
        setCalendarView("all");
      }
    } catch (err) { notify("对话已保存。日历刷新失败，请重新加载页面。"); }
  } catch(err) {
    await refreshChat().catch(()=>{}); notify(err.message);
    $("model-status").textContent=err.message;
  } finally {thinking.remove(); setBusy(false);}
};
function updateModelStatus(status) {
  modelStatus = status.configured ? "已配置 · " + status.model : "助手未连接";
  $("model-status").textContent = modelStatus;
  $("assistant-setup").hidden = status.configured;
}
const controlHint = $("control-hint");
controlHint.addEventListener("beforetoggle", event => {
  if (event.newState === "open") {
    const label = event.source?.getAttribute("aria-label");
    if (!label) { event.preventDefault(); return; }
    event.target.textContent = label.split(" · ", 1)[0];
  }
});
document.addEventListener("click", () => {
  if (controlHint.matches(":popover-open")) controlHint.hidePopover();
}, true);
setupModelSettings(updateModelStatus);
async function start() {
  renderCalendar();
  renderHistory([]);
  try {
    const status = api("/api/status").then(updateModelStatus);
    const catalogue = refreshTags().catch(error => notify(error.message));
    await Promise.all([status,refreshItems(),catalogue.then(refreshChat)]);
  } catch(e) {notify(e.message);}
}
start();
