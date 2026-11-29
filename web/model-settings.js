"use strict";

function setupModelSettings(updateStatus) {
  const dialog = $("model-settings"), form = $("model-settings-form");
  const opener = $("model-settings-open"), provider = $("api-provider"), model = $("api-model");
  const custom = $("api-custom"), key = $("api-key"), workspace = $("api-workspace");
  const reset = $("model-settings-reset"), error = $("model-settings-error");
  const manual = "__manual__";
  let settings, saving = false;

  function showError(message = "") {
    error.textContent = message;
    error.hidden = !message;
  }
  function selectModel() {
    $("api-custom-row").hidden = model.value !== manual;
    custom.required = model.value === manual;
  }
  function selectProvider(preferred = "") {
    const entry = settings.providers.find(item => item.id === provider.value);
    const options = entry.models.map(id => new Option(id, id));
    options.push(new Option("填写模型或接入点 ID…", manual));
    model.replaceChildren(...options);
    if (preferred) model.value = entry.models.includes(preferred) ? preferred : manual;
    custom.value = model.value === manual ? preferred : "";
    const reuse = settings.saved && provider.value === settings.provider;
    key.value = "";
    key.required = !reuse;
    key.placeholder = reuse ? "已配置，留空可沿用此厂商的密钥" : "粘贴所选厂商的 API Key";
    $("api-workspace-row").hidden = provider.value !== "anthropic";
    workspace.value = reuse ? settings.workspace : "";
    selectModel();
  }
  $("api-model-list").onclick = async () => {
    if (key.required && !key.value.trim()) { key.focus(); key.reportValidity(); return; }
    const selected = model.value === manual ? custom.value : model.value;
    form.inert = true;
    saving = true;
    showError();
    try {
      const result = await api("/api/model-settings/models", "POST", {
        provider:provider.value, api_key:key.value.trim(), workspace:workspace.value.trim()
      });
      const ids = result.models;
      model.replaceChildren(...ids.map(id => new Option(id, id)), new Option("填写模型或接入点 ID…", manual));
      if (ids.includes(selected)) model.value = selected;
      selectModel();
    } catch (err) { showError(err.message); }
    finally { saving = false; form.inert = false; model.focus(); }
  };
  provider.onchange = () => { selectProvider(); showError(); };
  model.onchange = selectModel;
  opener.onclick = async () => {
    opener.disabled = true;
    try {
      settings = await api("/api/model-settings");
      provider.replaceChildren(...settings.providers.map(item => new Option(item.name, item.id)));
      if (settings.provider) provider.value = settings.provider;
      selectProvider(settings.provider ? settings.model : "");
      reset.hidden = !settings.saved;
      showError();
      dialog.showModal();
      provider.focus();
    } catch (err) { notify(err.message); }
    finally { opener.disabled = false; }
  };
  $("model-settings-close").onclick = () => dialog.close();
  dialog.addEventListener("cancel", event => { if (saving) event.preventDefault(); });
  dialog.addEventListener("close", () => { key.value = ""; });
  async function submit(clear = false) {
    if (saving) return;
    saving = true;
    form.inert = true;
    showError();
    try {
      if (clear) {
        await api("/api/model-settings", "DELETE");
        updateStatus(await api("/api/status"));
      } else {
        const result = await api("/api/model-settings", "PUT", {
          provider:provider.value, model:model.value === manual ? custom.value.trim() : model.value,
          api_key:key.value.trim(), workspace:workspace.value.trim()
        });
        updateStatus({configured:true, model:result.model});
      }
      dialog.close();
      notify(clear ? "已清除页面配置" : "模型配置已保存");
    } catch (err) { showError(err.message); }
    finally { form.inert = false; saving = false; }
  }
  form.onsubmit = event => { event.preventDefault(); submit(); };
  reset.onclick = () => submit(true);
}

