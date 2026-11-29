"use strict";

const itemIconPaths = {
  history:"M3 11a9 9 0 1 1 2.4 7 M3 4v7h7 M12 7v5l3.5 2",
  details:"M3 4.5h18v15H3z M14 4.5v15 M16.5 9h2 M16.5 12h2",
  plan:"M3 6h18v15H3z M7 3v6 M17 3v6 M3 11h18 M7 15h3",
  deadline:"M5 21V4 M5 5c5-4 9 4 14 0v9c-5 4-9-4-14 0",
  eventTime:"M3 6h18v15H3z M7 3v6 M17 3v6 M3 11h18 M7 15h2 M13 15h2",
  tags:"M3 4h9l9 9-8 8-10-10z M7.5 8h.1",
  notes:"M4 3h16v14l-5 4H4z M8 8h8 M8 12h6",
  location:"M19 10c0 5-7 12-7 12S5 15 5 10a7 7 0 1 1 14 0z M14.5 10a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0",
  link:"m10 14 4-4 M9 16l-2 2a3.5 3.5 0 0 1-5-5l4-4a3.5 3.5 0 0 1 5 0 M15 8l2-2a3.5 3.5 0 1 1 5 5l-4 4a3.5 3.5 0 0 1-5 0",
  kind:"M4 5h16v14H4z M8 12l3 3 5-6", source:"M3 5h7l2 2 2-2h7v14h-7l-2 2-2-2H3z M12 7v14",
  delete:"M3 6h18 M9 6V3h6v3 M6 6l1 15h10l1-15 M10 9v8 M14 9v8",
  check:"m4 12 5 5L20 6", close:"m6 6 12 12 M18 6 6 18", add:"M12 4v16 M4 12h16",
  edit:"m4 16 12-12 4 4L8 20l-5 1z M14 6l4 4",
  back:"m14 5-7 7 7 7", next:"m10 5 7 7-7 7", return:"M10 5 3 12l7 7 M4 12h15v-6",
  export:"M12 3v12 m-5-5 5 5 5-5 M4 16v5h16v-5", send:"m3 3 19 9-19 9 4-9z M7 12h15",
  more:"M4 12h.2 M11.9 12h.2 M19.8 12h.2", time:"M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0 M12 6v6l4 2",
  today:"M8 2v3 M16 2v3 M3 5h18v16H3z M3 10h18 M10 14h4v3h-4z",
  week:"M3 5h18v15H3z M3 10h18 M8 10v10 M15 10v10", month:"M3 5h18v15H3z M3 10h18 M3 15h18 M9 10v10 M15 10v10",
  chat:"M3 4h18v13H9l-6 4z M12 7v7 M8.5 10.5h7",
  clear:"m3 14 9-10 8 7-8 10H9z M7 10l9 8 M12 21h9"
};
function itemIcon(key) {
  const ns = "http://www.w3.org/2000/svg", svg = document.createElementNS(ns,"svg");
  svg.setAttribute("viewBox","0 0 24 24");
  svg.setAttribute("aria-hidden","true");
  svg.setAttribute("class","ui-icon");
  const path = document.createElementNS(ns,"path");
  path.setAttribute("d",itemIconPaths[key]);
  svg.append(path);
  return svg;
}

function tagPicker(body, getAssigned, assign, isActive, setError) {
  const list = el("div", undefined, "picker-tags"), form = el("form", undefined, "tag-inline-form");
  const add = actionButton("新标签", () => edit(null), "tag-add");
  add.prepend(itemIcon("add"));
  let editing = null, pending = false;
  const name = el("input"), color = el("input");
  name.maxLength = 32; name.required = true; name.placeholder = "标签名称"; name.setAttribute("aria-label","标签名称");
  color.type = "color"; color.setAttribute("aria-label","标签颜色");
  const save = iconButton("check","保存标签"); save.type = "submit";
  const cancel = iconButton("close","取消编辑标签", () => { closeForm(); add.focus(); });
  form.append(color,name,save,cancel);
  function closeForm() { form.hidden = true; add.hidden = false; setError(""); }
  function edit(tag) {
    if (pending) return;
    editing = tag;
    name.value = tag?.name || "";
    color.value = tag?.color || "#55705b";
    form.hidden = false; add.hidden = true;
    setError(""); name.focus();
  }
  function render() {
    const assigned = getAssigned();
    list.replaceChildren(...Array.from(tags.values(), tag => {
      const row = el("div", undefined, "tag-pick-row");
      const label = el("label"), box = el("input");
      box.type = "checkbox"; box.value = tag.id; box.checked = assigned.includes(tag.id);
      box.onchange = async () => {
        if (pending || !isActive()) return;
        pending = true; list.inert = true;
        try {
          const ids = getAssigned();
          await assign(box.checked ? [...new Set([...ids,tag.id])] : ids.filter(id => id !== tag.id));
        } finally {
          pending = false; list.inert = false;
          if (isActive()) {
            box.checked = getAssigned().includes(tag.id);
            box.focus({preventScroll:true});
          }
        }
      };
      const symbol = itemIcon("tags"); symbol.style.color = tag.color;
      label.append(box,symbol,el("span",tag.name));
      row.append(label, iconButton("edit","编辑标签 · "+tag.name, () => edit(tag)));
      return row;
    }));
  }
  form.onsubmit = async e => {
    e.preventDefault();
    if (pending || !isActive()) return;
    if (!name.value.trim()) { setError("请填写标签名称。"); name.focus(); return; }
    pending = true; form.inert = true; list.inert = true;
    try {
      const created = !editing;
      const saved = await api(created ? "/api/tags" : "/api/tags/"+editing.id, created ? "POST" : "PATCH",
        {name:name.value.trim(),color:color.value});
      tags.set(saved.id,saved);
      for (const chip of document.querySelectorAll(`.tag-chip[data-tag-id="${saved.id}"]`)) setTagChip(chip,saved);
      renderCalendar();
      if (isActive()) closeForm();
      if (created) await assign([...new Set([...getAssigned(),saved.id])],true);
      if (isActive()) {
        list.inert = false;
        render();
        list.querySelector(`input[value="${saved.id}"]`)?.focus({preventScroll:true});
      }
    } catch (error) { if (isActive()) setError(error.message); }
    finally { pending = false; form.inert = list.inert = false; }
  };
  form.onkeydown = e => {
    if (e.key === "Escape" && !e.isComposing) { e.preventDefault(); e.stopPropagation(); closeForm(); add.focus(); }
  };
  body.append(list,add,form); form.hidden = true; render();
}
function iconOnly(node, key, label) {
  node.replaceChildren(itemIcon(key));
  node.setAttribute("aria-label", label);
  if (node.closest("#scene")) node.title = label;
  else node.setAttribute("interestfor", "control-hint");
  return node;
}
function actionButton(label, fn, cls) {
  const b = el("button", label, cls);
  b.type = "button";
  b.onclick = fn;
  return b;
}
function iconButton(key, label, fn, cls = "icon-action") {
  return iconOnly(actionButton("", fn, cls), key, label);
}
function datePicker(body, item, keys) {
  const today = shanghai();
  const parts = keys.map(key => {
    const [date, time = ""] = (item[key] || "").split("T");
    return {date, time};
  });
  const initialDay = view === "day" && panel.dataset.pane === "agenda" ? agendaDay : calendarCursor;
  let active = 0, cursor = localDate(parts[0].date || initialDay);
  const shortcuts = el("div", undefined, "date-shortcuts");
  const endpoints = el("div", undefined, "date-endpoints");
  const monthBar = el("div", undefined, "picker-month"), caption = el("strong");
  const days = el("div", undefined, "picker-days");
  const clock = el("div", undefined, "picker-clock");
  const clockLabel = el("label", "时间"), timeInput = el("input");
  timeInput.type = "time";
  timeInput.oninput = () => { parts[active].time = timeInput.value; };
  clockLabel.append(timeInput);
  clock.append(itemIcon("time"), clockLabel);
  const weekdays = el("div", undefined, "picker-week");
  weekdays.setAttribute("aria-hidden","true");
  for (const day of "一二三四五六日") weekdays.append(el("span", day));
  monthBar.append(caption, iconButton("back","上个月",() => moveMonth(-1)), iconButton("next","下个月",() => moveMonth(1)));
  function moveMonth(delta) {
    const last = new Date(cursor.getFullYear(), cursor.getMonth()+delta+1, 0);
    cursor = new Date(last.getFullYear(), last.getMonth(), Math.min(cursor.getDate(), last.getDate()),12);
    render();
  }
  function pick(date) {
    const old = parts[0].date;
    if (!active && parts[1]?.date && old) {
      const shift = Math.round((date - localDate(old)) / 86400000);
      const end = localDate(parts[1].date);
      end.setDate(end.getDate()+shift);
      parts[1].date = dayKey(end);
    }
    cursor = date;
    parts[active].date = dayKey(date);
    render();
  }
  for (const [idx, label] of ["今天","明天","下周一","下月初"].entries()) {
    shortcuts.append(actionButton(label, () => {
      const d = localDate(today);
      if (idx === 3) { d.setDate(1); d.setMonth(d.getMonth()+1); }
      else if (idx) d.setDate(d.getDate() + (idx === 1 ? 1 : 7-(d.getDay()+6)%7));
      pick(d);
    }));
  }
  function render() {
    endpoints.replaceChildren();
    if (keys.length === 2) {
      for (const [i, p] of parts.entries()) {
        const label = (i ? "结束" : "开始") + (p.date ? " " + p.date.slice(5).replace("-","/") : "");
        const b = actionButton(label, () => {
          active = i;
          cursor = localDate(p.date || parts[0].date || initialDay);
          render();
          endpoints.children[i].focus();
        });
        b.setAttribute("aria-pressed", String(active === i));
        endpoints.append(b);
      }
    }
    caption.textContent = cursor.getFullYear() + "年" + (cursor.getMonth()+1) + "月";
    const d = new Date(cursor.getFullYear(),cursor.getMonth(),1,12);
    const count = new Date(d.getFullYear(),d.getMonth()+1,0).getDate();
    const offset = (d.getDay()+6)%7;
    const fragment = document.createDocumentFragment();
    d.setDate(1-offset);
    for (let n = 0; n < Math.ceil((offset+count)/7)*7; n++, d.setDate(d.getDate()+1)) {
      const value = dayKey(d);
      const b = actionButton(String(d.getDate()), () => {
        pick(localDate(value));
        days.querySelector('[tabindex="0"]').focus({preventScroll:true});
      });
      b.dataset.day = value;
      b.setAttribute("aria-label", value);
      b.setAttribute("aria-pressed", String(value === parts[active].date));
      if (value === today) b.setAttribute("aria-current","date");
      if (d.getMonth() !== cursor.getMonth()) b.classList.add("outside");
      b.tabIndex = value === dayKey(cursor) ? 0 : -1;
      fragment.append(b);
    }
    days.replaceChildren(fragment);
    timeInput.value = parts[active].time;
    timeInput.setAttribute("aria-label", (keys.length === 1 ? "截止" : active ? "结束" : "开始") + "时间");
    clear.hidden = !parts[active].date || (keys[0] === "start" && active === 0);
  }
  days.onkeydown = e => {
    const delta = {ArrowLeft:-1,ArrowRight:1,ArrowUp:-7,ArrowDown:7,Home:-(cursor.getDay()+6)%7,End:6-(cursor.getDay()+6)%7}[e.key];
    if (delta === undefined && !["PageUp","PageDown"].includes(e.key)) return;
    e.preventDefault();
    if (delta === undefined) moveMonth(e.key === "PageUp" ? -1 : 1);
    else { cursor.setDate(cursor.getDate()+delta); render(); }
    days.querySelector('[tabindex="0"]').focus({preventScroll:true});
  };
  const clear = iconButton("clear","清除所选日期",() => {
    for (const part of parts.slice(active)) { part.date = ""; part.time = ""; }
    render();
  });
  clock.append(clear);
  body.append(shortcuts, endpoints, monthBar, weekdays, days, clock);
  render();
  return () => {
    if (!timeInput.checkValidity() || parts.some(p => p.time && !p.date)) throw Error("请先选日期，再填写时间。");
    const values = parts.map(p => p.date + (p.time ? "T"+p.time : ""));
    const [start, end] = values;
    if (keys[0] === "start" && !start) throw Error("请选择活动开始日期。");
    if (end && (!start || end.length !== start.length || end < start || (end.length > 10 && end === start)))
      throw Error("请核对起止日期。若填写时间，请同时填写开始和结束时间，且结束晚于开始。");
    return Object.fromEntries(keys.map((key, i) => [key,values[i]]));
  };
}
