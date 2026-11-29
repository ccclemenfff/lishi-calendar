"use strict";

function setupChatHistory() {
  const popup = $("chat-history"), list = $("history-list");
  const trigger = iconOnly($("history-open"), "history", "历史会话");
  let entries = [], generation = 0;

  function position() {
    if (!popup.matches(":popover-open")) return;
    const rect = trigger.getBoundingClientRect();
    popup.style.left = Math.max(8, Math.min(rect.right - popup.offsetWidth, innerWidth - popup.offsetWidth - 8)) + "px";
    popup.style.top = Math.max(8, Math.min(rect.bottom + 7, innerHeight - popup.offsetHeight - 8)) + "px";
  }
  async function manage(action) {
    if (chatLocked()) return;
    managingChat = true;
    syncChatControls();
    list.inert = true;
    try { await action(); }
    catch (error) { notify(error.message); }
    finally {
      list.inert = false;
      managingChat = false;
      syncChatControls();
    }
  }
  function draw(focusId) {
    list.replaceChildren();
    if (!entries.length) list.append(el("p", "还没有历史会话", "history-empty"));
    for (const entry of entries) {
      const row = el("div", undefined, "history-row");
      const path = "/api/sessions/" + entry.id;
      const open = actionButton(entry.title, () => manage(async () => {
        const messages = await api(path);
        if (entry.id === session) renderHistory(messages);
        else activateChat(entry.id, messages);
        popup.hidePopover();
        $("message").focus();
      }), "history-name");
      if (entry.id === session) open.setAttribute("aria-current", "true");
      open.title = entry.title;
      const cancel = () => draw(entry.id);
      const rename = iconButton("edit", "重命名 · " + entry.title, () => {
        const form = el("form", undefined, "history-edit");
        const field = el("input");
        field.value = entry.title;
        field.maxLength = 80;
        field.required = true;
        field.setAttribute("aria-label", "会话名称");
        const save = iconButton("check", "保存名称");
        save.type = "submit";
        form.append(field, save, iconButton("close", "取消重命名", cancel));
        form.onsubmit = event => {
          event.preventDefault();
          manage(async () => {
            const updated = await api(path, "PATCH", {title:field.value});
            entry.title = updated.title;
            draw(entry.id);
          });
        };
        row.replaceChildren(form);
        field.focus(); field.select();
      });
      const remove = iconButton("delete", "删除 · " + entry.title, () => {
        const prompt = el("span", "删除「" + entry.title + "」？", "history-question");
        const confirm = actionButton("删除", () => manage(async () => {
          await api(path, "DELETE");
          entries = entries.filter(it => it.id !== entry.id);
          if (session === entry.id) activateChat(crypto.randomUUID(), []);
          draw();
        }), "history-delete");
        const keep = actionButton("取消", cancel);
        row.replaceChildren(prompt, keep, confirm);
        keep.focus(); position();
      });
      row.append(open, rename, remove); list.append(row);
      if (entry.id === focusId) requestAnimationFrame(() => open.focus());
    }
    position();
  }
  popup.addEventListener("toggle", async () => {
    const ticket = ++generation;
    if (!popup.matches(":popover-open")) return;
    list.replaceChildren(el("p", "读取中…", "history-empty"));
    position();
    try {
      const rows = await api("/api/sessions");
      if (ticket !== generation) return;
      entries = rows;
      draw();
    } catch (error) {
      if (ticket === generation) list.replaceChildren(el("p", error.message, "history-empty"));
    }
  });
  window.addEventListener("resize", position);
}
