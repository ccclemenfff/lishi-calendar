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
const weekdayText = new Intl.DateTimeFormat("zh-CN", {weekday:"long"});
const savedDay = localStorage.getItem("lishi.day");
const savedView = localStorage.getItem("lishi.view");
let selected = /^\d{4}-\d{2}-\d{2}$/.test(savedDay) && Number.isFinite(+localDate(savedDay)) ? savedDay : shanghai();
let view = ["day", "all", "undated"].includes(savedView) ? savedView : "day";
let items = [], editing = null, busy = false, approving = false, retry = null, modelStatus = "";
let itemListRequest = 0;
let session = localStorage.getItem("lishi.session") || crypto.randomUUID();
localStorage.setItem("lishi.session", session);
const sessionPath = () => "/api/sessions/"+session;
const timeLabels = {due:"截止",start:"活动开始",end:"活动结束",planned_start:"计划开始",planned_end:"计划结束"};
const monthScenes = {
  11: {
    src: "/art",
    alt: "《立石》，五人合力抬起刻有圆环与点阵的石碑",
    size: [1678, 937],
    liftClip: "/assets/lever-stroke.webm?v=2"
  }
};
const panelTitles = {calendar:"月历", agenda:"事项", assistant:"通知助手"};
const scene = $("scene"), panel = $("workspace-panel");
const workspaceContent = panel.querySelector(".workspace-content");
const sceneObjects = [...scene.querySelectorAll("[data-open]")];
const paneButtons = [...panel.querySelectorAll("[data-pane]")];
const liftFilm = $("lift-film");
let currentScene;
const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)");
let liftTimeout, closeTimer, liftFrame;
let liftRun = 0;
const monthGallery = createMonthGallery({scene, panel, art: $("scene-art"), openPane, showWorkspace, reducedMotion});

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
  if (e.matches && (panel.dataset.stage === "lifting" || scene.hasAttribute("data-playing"))) {
    restorePainting();
    if (panel.dataset.stage === "lifting") showWorkspace();
  }
});

function closeWorkspace() {
  if (!panel.open || panel.dataset.stage === "closing") return;
  clearTimeout(liftTimeout);
  panel.dataset.stage = "closing";
  workspaceContent.inert = true;
  delete scene.dataset.workspace;
  restorePainting();
  if (reducedMotion.matches) panel.close();
  else closeTimer = setTimeout(() => panel.close(), 280);
}

function activateObject(name, keyboard = false) {
  if (currentScene?.effect) monthGallery.activate(name, keyboard);
  else if (name === "calendar") liftCalendar(keyboard);
  else openPane(name);
}

const calendarObject = sceneObjects.find(object => object.dataset.open === "calendar");
calendarObject.addEventListener("pointerenter", warmCalendar);
calendarObject.addEventListener("focus", warmCalendar);
window.addEventListener("load", warmCalendar, {once:true});
for (const object of sceneObjects) {
  object.addEventListener("click", event => {
    event.preventDefault();
    activateObject(object.dataset.open);
  });
  object.addEventListener("keydown", event => {
    if (event.key !== " " && event.key !== "Enter") return;
    event.preventDefault();
    if (!event.repeat) activateObject(object.dataset.open, true);
  });
}
for (const button of paneButtons) button.onclick = () => openPane(button.dataset.pane, false);
$("close-panel").onclick = closeWorkspace;
panel.addEventListener("cancel", event => { event.preventDefault(); closeWorkspace(); });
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
  if (!res.ok) throw new Error(result.error || "请求失败（"+res.status+"）");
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
function setCalendarView(nextView, day = selected) {
  selected = day;
  view = nextView;
  localStorage.setItem("lishi.day", selected);
  localStorage.setItem("lishi.view", view);
  renderCalendar();
}
function chooseDay(day) {
  setCalendarView("day", day);
}
function shiftMonth(by) {
  const d = localDate(selected);
  const max = new Date(d.getFullYear(),d.getMonth()+by+1,0).getDate();
  chooseDay(dayKey(new Date(d.getFullYear(),d.getMonth()+by,Math.min(d.getDate(),max))));
}
function renderCalendar() {
  const d = localDate(selected);
  $("calendar-year").textContent = d.getFullYear() + " 年";
  $("month").textContent = new Intl.DateTimeFormat("zh-CN", {month:"long"}).format(d);
  const count = items.filter(item => marks(item, selected).length).length;
  const dateLabel = dateText.format(d);
  $("selected-day-label").textContent = dateLabel + (count ? " · " + count + " 项" : " · 暂无安排");
  $("selected-day").setAttribute("aria-label", "查看" + dateLabel + "事项");
  showMonthScene(d.getMonth()+1);
  const first = new Date(d.getFullYear(),d.getMonth(),1,12);
  const today = shanghai();
  const offset = (first.getDay()+6)%7;
  const length = new Date(d.getFullYear(),d.getMonth()+1,0).getDate();
  const cursor = new Date(first);
  cursor.setDate(1-offset);
  $("days").replaceChildren();
  for (let n=0;n<Math.ceil((offset+length)/7)*7;n++,cursor.setDate(cursor.getDate()+1)) {
    const key = dayKey(cursor), types = new Set(items.flatMap(i => marks(i,key)));
    const b = el("button",undefined,"day");
    b.classList.toggle("off",cursor.getMonth()!==d.getMonth());
    b.classList.toggle("current",key===today); b.classList.toggle("selected",key===selected);
    b.setAttribute("aria-label",key+(types.size?" 有事项":"")); b.setAttribute("aria-pressed",key===selected);
    b.append(el("span",cursor.getDate(),"day-number"));
    const dots = el("span",undefined,"dots");
    for (const type of types) dots.append(el("i",undefined,type));
    b.append(dots);
    b.onclick = () => { chooseDay(key); openPane("agenda"); };
    $("days").append(b);
  }
  renderList();
}
function renderList() {
  document.querySelectorAll("[data-view]").forEach(b=>b.setAttribute("aria-pressed",b.dataset.view===view));
  const q = $("filter").value.trim().toLowerCase();
  const subset = items.filter(i => (view==="all" || (view==="day" ? marks(i,selected).length :
    !i.due && !i.start && !i.planned_start)) && [i.title,i.location,i.notes].join(" ").toLowerCase().includes(q));
  if (view === "day") {
    const order = item => {
      // Place date-only deadlines after timed entries without displaying a time for them.
      const times = {event:item.start, plan:item.planned_start, due:item.due === selected ? selected + "T24:00" : item.due};
      return marks(item, selected).map(type => times[type]).sort()[0];
    };
    subset.sort((a, b) => order(a).localeCompare(order(b)));
  }
  const day = localDate(selected);
  $("agenda-title").textContent = view==="all" ? "全部事项" : view==="undated" ? "无日期事项" : dateText.format(day);
  const count = (q ? "匹配 " : "") + subset.length + " 项";
  $("agenda-context").textContent = view==="day" ? weekdayText.format(day) + " · " + count : count;
  $("items").replaceChildren();
  if (!subset.length) {
    const empty = el("p", q ? "没有匹配的事项。" : {
      day:"这一天还没有安排。", all:"还没有添加事项。", undated:"没有待安排日期的事项。"
    }[view], "empty-list");
    $("items").append(empty);
  }
  const showTime = value => {
    const date = value.slice(0,10), time = value.slice(11);
    if (date === selected && view === "day") return time || "全天";
    const label = date.slice(0,4) === selected.slice(0,4) ? dateText.format(localDate(date)) : date;
    return time ? label + " " + time : label;
  };
  const span = (start, end) => {
    if (!end || start === end) return showTime(start);
    const finish = end.length === 16 && start.slice(0,10) === end.slice(0,10) ? end.slice(11) : showTime(end);
    return showTime(start) + "–" + finish;
  };
  for (const i of subset) {
    const b = el("button",undefined,"item "+i.kind);
    const isEvent = i.kind === "event";
    const timing = [];
    if (i.start) timing.push(span(i.start, i.end));
    if (i.due) timing.push(i.due === selected && view === "day" ? "当天截止" : "截止 " + showTime(i.due));
    if (i.planned_start) timing.push("计划 " + span(i.planned_start, i.planned_end));
    const type = el("span", isEvent ? "活动" : "任务", "item-type");
    const content = el("span", undefined, "item-content");
    content.append(el("strong", i.title));
    const detail = [...timing, i.location].filter(Boolean).join(" · ");
    if (detail) content.append(el("small", detail));
    const chevron = el("span", "›", "item-open");
    chevron.setAttribute("aria-hidden", "true");
    b.append(type, content, chevron);
    b.onclick = () => openEditor(i); $("items").append(b);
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
  setCalendarView(day ? "day" : "undated", day || selected);
}
async function openReferencedItem(id, edit = false) {
  try {
    await refreshItems();
    const item = items.find(entry => entry.id === id);
    if (!item) return notify("找不到该事项。");
    revealItem(item);
    if (edit) openEditor(item);
    else openPane("agenda");
  } catch (error) { notify(error.message); }
}
$("prev").onclick = () => shiftMonth(-1);
$("next").onclick = () => shiftMonth(1);
$("today").onclick = () => chooseDay(shanghai());
$("selected-day").onclick = () => { chooseDay(selected); openPane("agenda"); };
document.querySelectorAll("[data-view]").forEach(b=>b.onclick=()=>setCalendarView(b.dataset.view));
$("filter").oninput = renderList;

const editor = $("editor"), form = $("item-form"), field = name => form.elements.namedItem(name);
let editorBusy = false;
function setEditorBusy(value) {
  editorBusy = value;
  editor.setAttribute("aria-busy", String(value));
  for (const button of form.querySelectorAll("button")) button.disabled = value;
}
function showDeleteConfirmation(show) {
  $("edit-actions").hidden = show;
  $("delete-confirmation").hidden = !show;
}
for (const [k,label] of Object.entries(timeLabels)) {
  const row = el("div",undefined,"time-row"); row.dataset.field = k;
  for (const [type,text] of [["date",label+"日期"],["time","时间（可选）"]]) {
    const wrap = el("label",text), input = el("input");
    input.type = type; input.name = k+"_"+type;
    input.setAttribute("aria-label",label+(type==="date"?"日期":"时间"));
    wrap.append(input); row.append(wrap);
  }
  $("time-fields").append(row);
}
function updateTimeRows() {
  for (const row of document.querySelectorAll(".time-row")) row.hidden =
    (field("kind").value==="event") !== ["start","end"].includes(row.dataset.field);
}
field("kind").onchange = () => {
  const to = field("kind").value==="event" ? "start" : "due";
  if (!field(to+"_date").value && !editing) field(to+"_date").value = selected;
  updateTimeRows();
};
function openEditor(item=null) {
  editing = item; form.reset(); $("form-error").textContent = "";
  $("edit-title").textContent = item?"编辑事项 #"+item.id:"新建事项";
  for (const k of ["title","location","link","notes","kind"]) field(k).value = item?.[k] || (k==="kind"?"task":"");
  for (const k of Object.keys(timeLabels)) {
    const [day,time] = (item?.[k] || (!item && k==="due"?selected:"")).split("T");
    field(k+"_date").value = day; field(k+"_time").value = time || "";
  }
  $("source").hidden = !item?.source; $("source").open = false;
  $("source").querySelector("p").textContent = item?.source || "";
  $("delete-item").hidden = !item;
  showDeleteConfirmation(false);
  updateTimeRows(); editor.showModal(); field("title").focus();
}
$("add").onclick = () => openEditor();
$("close").onclick = $("cancel").onclick = () => editor.close();
editor.addEventListener("cancel", event => {
  if (editorBusy) event.preventDefault();
});
$("delete-item").onclick = () => {
  $("form-error").textContent = "";
  $("delete-question").textContent = "删除「"+editing.title+"」？";
  showDeleteConfirmation(true);
  $("keep-item").focus();
};
$("keep-item").onclick = () => {
  $("form-error").textContent = "";
  showDeleteConfirmation(false);
  $("delete-item").focus();
};
$("confirm-delete").onclick = async () => {
  if (editorBusy) return;
  const item = editing;
  setEditorBusy(true);
  $("form-error").textContent = "";
  try {
    await api("/api/items/"+item.id, "DELETE", {version:item.version});
    items = items.filter(entry => entry.id !== item.id);
    renderCalendar();
    editor.close();
    notify("已删除 · "+item.title);
    refreshItems().catch(() => {});
  } catch (error) { $("form-error").textContent = error.message; }
  finally { setEditorBusy(false); }
};
form.onsubmit = async event => {
  event.preventDefault();
  if (editorBusy || !$("delete-confirmation").hidden) return;
  const patch = {};
  for (const k of ["title","location","link","notes","kind"]) patch[k]=field(k).value.trim();
  for (const row of document.querySelectorAll(".time-row")) {
    const k = row.dataset.field, day = field(k+"_date").value, t = field(k+"_time").value;
    if (!row.hidden && t && !day) { $("form-error").textContent=timeLabels[k]+"缺少日期"; return; }
    patch[k] = row.hidden || !day ? "" : day+(t?"T"+t:"");
  }
  setEditorBusy(true);
  try {
    const saved = await api(editing?"/api/items/"+editing.id:"/api/items", editing?"PATCH":"POST",{item:patch,version:editing?.version});
    const i = saved.item;
    items = [i, ...items.filter(item => item.id !== i.id)];
    revealItem(i);
    editor.close();
    notify((saved.action==="existing"?"已有相同事项":"已保存")+" · "+i.title+
      (saved.conflicts.length?" · 时段重叠："+saved.conflicts.map(c=>c.title).join("、"):""));
    refreshItems().catch(() => {});
  } catch(e) { $("form-error").textContent=e.message; }
  finally { setEditorBusy(false); }
};
function draftCards(drafts) {
  const group = el("section", undefined, "drafts");
  const choices = [];
  for (const draft of drafts) {
    const card = el("div", undefined, "draft-card");
    const item = draft.item;
    const selectable = !draft.result && !draft.superseded;
    const heading = el(selectable ? "label" : "div", undefined, "draft-heading");
    if (selectable) {
      const choice = el("input");
      choice.type = "checkbox";
      heading.append(choice);
      choices.push({choice, draft});
    }
    heading.append(el("strong", item.title));
    card.append(heading);
    const caption = draft.superseded ? "已由新版草稿替代" : draft.result ? {created:"已添加", updated:"已修改", existing:"日历中已有"}[draft.result.action] :
      (draft.target_id ? "待确认修改 #" + draft.target_id : (item.kind === "event" ? "活动" : "待办"));
    const times = Object.entries(timeLabels).filter(([key]) => item[key]).map(([key, label]) => label + " " + item[key].replace("T", " "));
    card.append(el("p", [caption, ...times, item.location].filter(Boolean).join(" · "), "draft-caption"));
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
  const confirm = el("button", includesEdits ? "确认选中" : "添加选中事项", "dark draft-confirm");
  confirm.disabled = true;
  for (const {choice} of choices) choice.onchange = () => confirm.disabled = !choices.some(entry => entry.choice.checked);
  confirm.onclick = async () => {
    if (busy || approving) return notify("请等当前操作完成后再确认。");
    const ids = choices.filter(({choice}) => choice.checked).map(({draft}) => draft.id);
    if (!ids.length) return;
    approving = true;
    confirm.disabled = true;
    $("send").disabled = $("new-chat").disabled = true;
    for (const {choice} of choices) choice.disabled = true;
    try {
      const approved = await api(sessionPath() + "/drafts/approve", "POST", {draft_ids:ids});
      const overlaps = approved.flatMap(entry => entry.conflicts.map(other => other.title));
      notify((approved.every(entry => entry.action === "existing") ? "选中的事项均已存在" : "已确认 " + approved.length + " 项") +
        (overlaps.length ? " · 时段重叠：" + [...new Set(overlaps)].join("、") : ""));
      await Promise.all([refreshChat(), refreshItems()]);
    } catch (error) { notify(error.message); }
    finally {
      approving = false;
      $("send").disabled = $("new-chat").disabled = false;
      confirm.disabled = false;
      for (const {choice} of choices) choice.disabled = false;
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
        link.onclick = () => openReferencedItem(step.item_id, true);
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
      const b = el("button", label);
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
  const rows = await api(sessionPath());
  if (session === activeSession) renderHistory(rows);
}
function setBusy(value) {
  busy=value; $("send").disabled=value; $("new-chat").disabled=value; $("message").readOnly=value;
  $("send").textContent=value?"处理中…":"发送";
}
$("new-chat").onclick = () => {
  session=crypto.randomUUID(); localStorage.setItem("lishi.session",session);
  retry=null; $("message").value=""; renderHistory([]);
};
$("message").onkeydown = e=>{
  if ((e.ctrlKey||e.metaKey)&&e.key==="Enter"&&!busy) {e.preventDefault();$("chat-form").requestSubmit();}
};
$("chat-form").onsubmit = async e=>{
  e.preventDefault(); const message=$("message").value.trim();
  if (!message || busy || approving) return;
  if (!retry || retry.message!==message) retry={request_id:crypto.randomUUID(),message};
  setBusy(true);
  const starter = $("messages").querySelector(".starter"); if (starter) starter.remove();
  bubble("user",message); $("messages").scrollTop=$("messages").scrollHeight;
  try {
    const r=await api(sessionPath()+"/messages","POST",retry);
    retry=null; $("message").value=""; bubble("assistant",r.reply,r.trace,r.drafts);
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
  } finally {setBusy(false);}
};
async function start() {
  renderCalendar();
  renderHistory([]);
  try {
    const status = api("/api/status").then(status => {
      modelStatus = status.configured ? "已连接 · " + status.model : "助手未连接";
      $("model-status").textContent = modelStatus;
      $("assistant-setup").hidden = status.configured;
    });
    await Promise.all([status,refreshItems(),refreshChat()]);
  } catch(e) {notify(e.message);}
}
start();
