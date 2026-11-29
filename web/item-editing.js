"use strict";

function createItemEditing() {
  const drawer = $("item-drawer"), composer = $("item-composer"), pop = $("setting-popover");
  const labels = {kind:"类型", plan:"计划日期", deadline:"截止日期", eventTime:"活动时间", tags:"标签",
    notes:"备注", location:"地点", link:"链接", source:"原通知", delete:"删除事项"};
  const dates = {plan:["planned_start","planned_end"], deadline:["due"], eventTime:["start","end"]};
  const extras = ["notes","location","link"];
  let current = null, positionFrame = 0, inlineField = null, redrawAfterTitle = false;

  for (const [selector,key,label] of [
    ["#close-panel","return","返回画面"], ["#add","add","新建事项"], [".section-actions a","export","导出日历"],
    ["#close-composer","close","取消新建"], [".composer-heading [type=submit]","check","添加事项"],
    ["#close-drawer","close","关闭事项详情"], ["#new-chat","chat","新对话"], ["#send","send","发送"],
    ["#prev","back","上个月"], ["#next","next","下个月"], ["#selected-day","next","查看当天事项"],
    ['[data-calendar-mode="month"]',"month","月视图"], ['[data-calendar-mode="week"]',"week","周视图"]
  ]) iconOnly(document.querySelector(selector),key,label);

  const latest = item => items.find(value => value.id === item.id);
  function regionOf(node) { return node?.closest(".week-day, #calendar-day-detail, #agenda, #assistant")?.id; }
  function restoreFocus(s) {
    const region = s.region && $(s.region);
    const row = region?.querySelector('.item[data-item-id="' + s.item.id + '"]');
    const anchor = s.anchor?.isConnected ? s.anchor : row;
    (anchor?.getClientRects().length ? anchor : $("panel-title")).focus({preventScroll:true});
  }
  function report(s, message) {
    if (s !== current) return;
    const node = s.field ? $("property-error") : s.mode === "create" ? $("composer-error") : s.mode === "drawer" ? $("drawer-error") : null;
    if (node) node.textContent = message;
    else if (message) notify(message);
  }
  function savedNotice(result) {
    const overlap = result.conflicts?.map(i => i.title) || [];
    notify((result.action === "existing" ? "已有相同事项" : "已保存") + " · " + result.item.title +
      (overlap.length ? " · 时段重叠：" + overlap.join("、") : ""));
  }
  function hideField(s, focus = false) {
    if (!s.field) return;
    const trigger = s.trigger;
    s.field = null;
    s.trigger = null;
    s.inlineEditor?.remove();
    s.inlineEditor = s.readInline = null;
    trigger?.setAttribute("aria-expanded","false");
    pop.hidePopover();
    pop.replaceChildren();
    if (focus && trigger?.isConnected) trigger.focus({preventScroll:true});
  }
  function dismiss(focus = true) {
    if (!current) return;
    const s = current;
    hideField(s);
    current = null;
    if (s.mode === "create") {
      composer.hidden = true;
      $("add").setAttribute("aria-expanded","false");
    } else if (s.mode === "drawer") {
      drawer.inert = true;
      drawer.removeAttribute("data-open");
    } else itemMenu.hidePopover();
    if (focus) restoreFocus(s);
  }
  function session(item, mode, anchor) {
    dismiss(false);
    current = {item, mode, anchor, region:regionOf(anchor), field:null, trigger:null, more:false, saving:false};
    return current;
  }
  function startCreate() {
    if (current?.mode === "create") { $("new-item-title").focus(); return; }
    const s = session({kind:"task",tag_ids:[],planned_start:view === "day" ? agendaDay : ""},"create",$("add"));
    composer.hidden = false;
    $("add").setAttribute("aria-expanded","true");
    $("new-item-title").value = "";
    draw(s); $("new-item-title").focus();
  }
  function open(item, field, anchor, focus = true) {
    const s = session(latest(item) || item,"drawer",anchor);
    selectItem(item.id);
    drawer.inert = false;
    drawer.dataset.open = "";
    draw(s);
    if (field) drawer.querySelector('[data-setting="'+field+'"]')?.click();
    else if (focus) $("drawer-title").focus({preventScroll:true});
  }
  function select(item, row) {
    if (current?.mode === "drawer" && current.item.id !== item.id) open(item,null,row,false);
    else selectItem(item.id);
  }
  function context(item, row, x, y) {
    const rect = row.getBoundingClientRect();
    const s = session(latest(item) || item,"menu",row);
    s.point = {x:x ?? rect.left+12, y:y ?? rect.top+12};
    draw(s);
    itemMenu.showPopover();
    position();
    itemMenu.querySelector("button").focus({preventScroll:true});
  }
  function propertyKeys(s) {
    const timing = s.item.kind === "event" ? ["eventTime"] : ["plan","deadline"];
    if (s.mode === "create") return ["kind",...timing,"tags",...extras.filter(k => s.more || s.item[k])];
    return [...timing,"tags",...extras,"kind",...(s.item.source ? ["source"] : []),"delete"];
  }
  function summary(s, key) {
    if (dates[key]) return dates[key].map(k => s.item[k]?.replace("T"," ")).filter(Boolean).join(" – ");
    if (key === "tags") return itemTags(s.item).map(t => t.name).join("、");
    if (key === "kind") return s.item.kind === "event" ? "活动" : "任务";
    return s.item[key] || "";
  }
  function propertyButton(s,key) {
    const compact = s.mode === "create", value = summary(s,key);
    const b = actionButton("", () => showField(s,key,b), compact ? "setting-chip" : "setting-row");
    b.dataset.setting = key;
    b.setAttribute("aria-expanded", String(s.field === key));
    if (extras.includes(key)) b.setAttribute("aria-controls","inline-property");
    else { b.setAttribute("aria-haspopup","dialog"); b.setAttribute("aria-controls",pop.id); }
    if (value && key !== "source") b.dataset.filled = "";
    b.title = labels[key] + (value && key !== "source" ? " · "+value : "");
    b.setAttribute("aria-label", b.title);
    if (s.mode === "menu") b.onkeydown = e => {
      if (e.key === "ArrowRight") { e.preventDefault(); if (s.field !== key) showField(s,key,b); }
    };
    b.append(itemIcon(key));
    if (compact) {
      if (key === "tags" && value) appendTags(b,s.item);
      else if (value && (dates[key] || key === "kind")) b.append(el("span",value));
    } else {
      b.append(el("span",labels[key],"property-name"));
      if (key === "tags" && value) appendTags(b,s.item);
      else if (key !== "delete" && key !== "source") b.append(el("small", value || "＋"));
    }
    return b;
  }
  function draw(s) {
    if (s !== current) return;
    const keys = propertyKeys(s);
    const controls = keys.map(k => propertyButton(s,k));
    if (s.mode === "create") {
      const more = iconButton("more", s.more ? "收起其他设置" : "更多设置",() => {
        hideField(s);
        s.more = !s.more; draw(s);
        $("composer-options").lastElementChild.focus();
      }, "setting-chip");
      more.setAttribute("aria-expanded",String(s.more));
      $("composer-options").replaceChildren(...controls,more);
    } else {
      const title = actionButton(s.item.title, () => rename(s.item,title),"editable-heading");
      title.title = "点击改名";
      if (s.mode === "drawer") {
        $("drawer-title").replaceChildren(title);
        $("drawer-settings").replaceChildren(...controls);
      } else {
        const header = el("div",undefined,"context-heading");
        header.append(title,iconButton("details","在侧栏打开", () => open(s.item,null,s.anchor)));
        const done = actionButton(s.item.completed ? "恢复为未完成" : "标为完成", () => {
          const anchor = s.anchor.isConnected ? s.anchor : $(s.region)?.querySelector('.item[data-item-id="'+s.item.id+'"]');
          dismiss(false); toggleCompletion(s.item,anchor || $("panel-title"));
        }, "setting-row");
        done.prepend(itemIcon("check"));
        itemMenu.replaceChildren(header,...controls.slice(0,-1),done,controls.at(-1));
      }
    }
    if (s.field) {
      const host = s.mode === "create" ? composer : s.mode === "drawer" ? drawer : itemMenu;
      s.trigger = host.querySelector('[data-setting="'+s.field+'"]');
      if (!s.trigger) hideField(s);
      else if (s.inlineEditor && !s.inlineEditor.isConnected) s.trigger.after(s.inlineEditor);
    }
    schedulePosition();
  }
  function place(node,x,y) {
    const r = node.getBoundingClientRect();
    node.style.left = Math.max(5,Math.min(x,innerWidth-r.width-5))+"px";
    node.style.top = Math.max(5,Math.min(y,innerHeight-r.height-5))+"px";
  }
  function position() {
    const s = current;
    if (!s) return;
    if (s.mode === "menu" && itemMenu.matches(":popover-open")) place(itemMenu,s.point.x,s.point.y);
    if (!s.field || !s.trigger || !pop.matches(":popover-open")) return;
    const a = s.trigger.getBoundingClientRect(), p = pop.getBoundingClientRect(), gap = 6;
    let x = a.left, y = a.bottom+gap;
    const parent = s.mode === "menu" ? itemMenu.getBoundingClientRect() : a;
    if (s.mode !== "create" && parent.right+gap+p.width <= innerWidth-5) { x = parent.right+gap; y = a.top; }
    else if (s.mode !== "create" && parent.left-gap-p.width >= 5) { x = parent.left-gap-p.width; y = a.top; }
    else if (y+p.height > innerHeight-5 && a.top-gap >= p.height) y = a.top-gap-p.height;
    place(pop,x,y);
  }
  function schedulePosition() {
    if (positionFrame) return;
    positionFrame = requestAnimationFrame(() => { positionFrame=0; position(); });
  }
  window.addEventListener("resize",schedulePosition);
  itemMenu.addEventListener("keydown",e => {
    if (!["ArrowUp","ArrowDown"].includes(e.key) || !e.target.matches("button")) return;
    const buttons = [...itemMenu.querySelectorAll("button")];
    const offset = e.key === "ArrowUp" ? -1 : 1;
    e.preventDefault();
    buttons[(buttons.indexOf(e.target)+offset+buttons.length)%buttons.length].focus();
  });
  panel.addEventListener("scroll",schedulePosition,true);
  drawer.addEventListener("transitionend",schedulePosition);
  const observer = new ResizeObserver(schedulePosition);
  observer.observe(pop); observer.observe(itemMenu);

  function textSetting(body,s,key) {
    const input = el(key === "notes" ? "textarea" : "input");
    input.name = key; input.setAttribute("aria-label",labels[key]);
    if (key === "notes") input.rows = 4;
    if (key === "link") { input.type = "url"; input.placeholder = "https://"; }
    input.maxLength = key === "notes" ? 4000 : 500; input.value = s.item[key] || "";
    body.append(input);
    return () => {
      const v = input.value.trim();
      if (key === "link" && v && (!input.checkValidity() || !/^https?:\/\//i.test(v))) throw Error("请填写完整的 http 或 https 网址。");
      return {[key]:v};
    };
  }
  function kindSetting(body,item) {
    const select = el("select"); select.setAttribute("aria-label","事项类型");
    select.add(new Option("任务","task")); select.add(new Option("活动","event")); select.value=item.kind;
    const hint = el("p","","setting-hint"), start = item.planned_start || item.due || (view === "day" ? agendaDay : calendarCursor);
    select.onchange = () => {
      hint.textContent = select.value===item.kind ? "" : select.value==="event"
        ? "活动开始于 "+start.replace("T"," ")+(item.due ? "。转换后会移除任务截止日期。" : "。")
        : "活动时段将作为任务的计划时段。";
    };
    body.append(select,hint);
    return () => select.value === item.kind ? {} : select.value === "task"
      ? {kind:"task",planned_start:item.start,planned_end:item.end || "",start:"",end:""}
      : {kind:"event",start,end:item.planned_end || "",due:"",planned_start:"",planned_end:""};
  }
  function showField(s,key,trigger) {
    if (s !== current || s.saving) return;
    const previous = s.field;
    hideField(s);
    if (previous === key) return;
    s.field = key; s.trigger = trigger;
    trigger.setAttribute("aria-expanded","true");
    const body = el("div",undefined,"property-body"), error = el("p","","setting-error");
    error.id = "property-error"; error.setAttribute("role","alert");
    const inline = extras.includes(key);
    if (inline) {
      const section = el("div",undefined,"inline-property");
      section.id = "inline-property";
      section.setAttribute("role","region"); section.setAttribute("aria-label",labels[key]);
      section.append(body,error);
      (s.mode === "create" ? $("composer-options") : trigger).after(section);
      s.inlineEditor = section;
    } else {
      pop.dataset.field = key; pop.setAttribute("aria-label",labels[key]);
      const head = el("header",undefined,"property-header");
      head.append(itemIcon(key),el("strong",labels[key]),iconButton("close","关闭"+labels[key],() => hideField(s,true)));
      pop.replaceChildren(head,body,error);
    }
    if (key === "tags") tagPicker(body,() => s.item.tag_ids,(ids, finishCreation) => persist(s,{tag_ids:ids},finishCreation),
      () => current === s && s.field === key && body.isConnected, msg => report(s,msg));
    else if (key === "source") body.append(el("p",s.item.source,"source-text"));
    else if (key === "delete") {
      body.append(el("p","删除「"+s.item.title+"」？"), actionButton("确认删除",() => remove(s),"delete-action"));
    } else {
      const read = dates[key] ? datePicker(body,s.item,dates[key]) : key === "kind" ? kindSetting(body,s.item) : textSetting(body,s,key);
      if (inline) s.readInline = read;
      const save = async () => {
        if (s.saving || current !== s) return;
        try {
          if (await persist(s,read()) && current === s && body.isConnected) hideField(s,true);
        } catch (err) { report(s,err.message); }
      };
      const actions=el("div",undefined,"property-actions");
      if (inline) actions.append(iconButton("close","取消"+labels[key],() => hideField(s,true)));
      actions.append(iconButton("check",s.mode === "create" ? "确定"+labels[key] : "保存"+labels[key],save,"dark"));
      body.append(actions);
      body.onkeydown = e => {
        if (e.key === "Enter" && !e.isComposing &&
            (e.target.matches("input:not([type=time])") || (e.target.matches("textarea") && (e.ctrlKey || e.metaKey)))) {
          e.preventDefault(); save();
        }
      };
    }
    if (!inline) pop.showPopover();
    position();
    const first = body.querySelector(".picker-days [tabindex='0'], .tag-pick-row input, textarea, select, input:not([type=time],[type=color],[hidden])");
    (first || pop.querySelector(".property-header button")).focus({preventScroll:!inline});
  }
  async function recover(s,err) {
    await refreshItems().catch(() => {});
    if (s !== current) return;
    const item = latest(s.item);
    if (!item) { dismiss(); notify("该事项已移除。"); return; }
    if (s.item.version !== item.version) {
      const field = s.field; hideField(s); s.item=item; draw(s);
      const host=s.mode === "drawer" ? drawer : itemMenu;
      const next=field && host.querySelector('[data-setting="'+field+'"]');
      if (next) { s.saving = false; showField(s,field,next); }
      report(s,"这条事项刚有更新，请核对后再保存。");
    } else report(s,err.message);
  }
  async function persist(s,patch, finishCreation = false) {
    if ((s !== current && !finishCreation) || s.saving) return false;
    if (s.mode === "create") { Object.assign(s.item,patch); draw(s); return true; }
    if (!Object.keys(patch).some(k => JSON.stringify(patch[k]) !== JSON.stringify(s.item[k]))) return true;
    s.saving = true;
    try {
      const res = await api("/api/items/"+s.item.id,"PATCH",{version:s.item.version,item:patch});
      s.item=res.item; updateLocalItem(res.item); renderCalendar();
      if (current === s) draw(s);
      savedNotice(res); return true;
    } catch (err) {
      if (s === current) await recover(s,err);
      else { notify(err.message); await refreshItems().catch(() => {}); }
      return false;
    }
    finally { s.saving = false; }
  }
  async function remove(s) {
    if (s !== current || s.saving) return;
    s.saving = true;
    try {
      await api("/api/items/"+s.item.id,"DELETE",{version:s.item.version});
      ++itemListRequest; items=items.filter(i => i.id !== s.item.id);
      if (s === current) dismiss();
      renderCalendar(); notify("已删除 · "+s.item.title);
    } catch (err) { await recover(s,err); }
    finally { s.saving=false; }
  }
  function rename(item,trigger) {
    const base = latest(item) || item;
    const region = regionOf(trigger), field = el("input",undefined,"inline-name");
    inlineField = field;
    field.value = base.title; field.maxLength=500; field.setAttribute("aria-label","事项名称");
    field.style.minHeight = Math.ceil(trigger.getBoundingClientRect().height)+"px";
    trigger.hidden = true; trigger.after(field); field.focus(); field.select();
    let finished = false;
    function finish(focus) {
      finished=true; trigger.hidden=false; field.remove();
      if (inlineField === field) inlineField = null;
      if (redrawAfterTitle && !inlineField) {
        redrawAfterTitle = false;
        requestAnimationFrame(renderCalendar);
      }
      if (focus && trigger.isConnected) trigger.focus({preventScroll:true});
    }
    async function save(focus) {
      if (finished) return;
      const title=field.value.trim();
      if (!title) { notify("请填写事项名称。"); if (!focus) finish(false); return; }
      if (title === base.title) { finish(focus); return; }
      finished=true; field.readOnly=true;
      try {
        const res=await api("/api/items/"+base.id,"PATCH",{version:base.version,item:{title}});
        (trigger.querySelector("strong") || trigger).textContent = res.item.title;
        const restore = focus && document.activeElement === field;
        finish(false); updateLocalItem(res.item); renderCalendar();
        if (restore) {
          const host = region && $(region);
          const target = host?.querySelector('.item[data-item-id="'+base.id+'"] .item-name')
            || (current?.mode === "menu" ? itemMenu : drawer).querySelector(".editable-heading");
          target?.focus({preventScroll:true});
        }
      } catch (err) {
        finish(focus); notify(err.message); await refreshItems().catch(() => {});
      }
    }
    field.onblur=() => save(false);
    field.onkeydown=e => {
      if (e.isComposing) return;
      if (e.key === "Escape" || e.key === "Enter") {
        e.preventDefault(); e.stopPropagation();
        if (finished) return;
        if (e.key === "Escape") finish(true); else save(true);
      }
    };
  }
  composer.onsubmit = async e => {
    e.preventDefault();
    const s=current;
    if (!s || s.mode !== "create" || s.saving) return;
    const title=$("new-item-title").value.trim();
    if (!title) { report(s,"请填写事项名称。"); return; }
    if (s.readInline) {
      try { Object.assign(s.item,s.readInline()); } catch (error) { report(s,error.message); return; }
    }
    hideField(s); s.saving=true; composer.inert=true;
    try {
      const res=await api("/api/items","POST",{item:{...s.item,title}});
      updateLocalItem(res.item);
      if (current===s) { dismiss(); revealItem(res.item); } else renderCalendar();
      savedNotice(res);
    } catch (err) { report(s,err.message); }
    finally { s.saving=false; composer.inert=false; }
  };
  $("add").onclick=startCreate;
  $("close-composer").onclick=$("close-drawer").onclick=() => dismiss();
  function escape() {
    if (!current) return false;
    if (current.field) hideField(current,true); else dismiss();
    return true;
  }
  panel.addEventListener("keydown",e => {
    if (e.key === "Escape" && !e.isComposing && !e.defaultPrevented && escape()) { e.preventDefault(); e.stopPropagation(); }
  });
  document.addEventListener("pointerdown",e => {
    const s=current;
    if (!s || pop.contains(e.target) || s.trigger?.contains(e.target) || s.inlineEditor?.contains(e.target)) return;
    if (!s.inlineEditor) hideField(s);
    if (s.mode === "menu" && !itemMenu.contains(e.target)) dismiss(false);
  },true);
  document.addEventListener("click", e => {
    if (current?.mode !== "drawer" || drawer.contains(e.target) || pop.contains(e.target)) return;
    dismiss(false);
    if (e.target === panel) {
      e.preventDefault();
      e.stopPropagation();
      $("panel-title").focus({preventScroll:true});
    }
  }, true);
  function deferRender() {
    if (!inlineField?.isConnected || inlineField.readOnly || document.activeElement !== inlineField) return false;
    redrawAfterTitle = true;
    return true;
  }
  return {open,context,select,rename,dismiss,escape,deferRender,refresh() {
    const s=current;
    if (!s || s.mode === "create" || s.saving) return;
    const item=latest(s.item);
    if (!item) { dismiss(); return; }
    if (item.version !== s.item.version && !s.field) { s.item=item; draw(s); }
  }};
}

