import { h, ic } from "./ui.js";

const catalogs = new Map();
const pending = new Map();

export function modelField(value) {
  return `<div class="field model-picker">
    <label for="role-model">模型 ID</label>
    <div class="model-control"><input id="role-model" name="model" value="${h(value)}" autocomplete="off" placeholder="留空使用 CLI 默认模型">
    <button type="button" class="model-toggle" aria-label="选择模型" aria-expanded="false" aria-controls="model-menu">${ic("chevron-down")}</button></div>
    <div id="model-menu" role="group" aria-label="模型列表" hidden>
      <button type="button" class="model-refresh">${ic("refresh-cw", 14)}<span>刷新模型列表</span></button>
      <div class="model-status" role="status"></div><div class="model-options"></div>
    </div></div>`;
}

export function bindModelPicker(form, agents, api) {
  const { model, harness } = form.elements;
  const picker = model.closest(".model-picker");
  const menu = picker.querySelector("#model-menu");
  const toggle = picker.querySelector(".model-toggle");
  const refresh = menu.querySelector(".model-refresh");
  const status = menu.querySelector(".model-status");
  const options = menu.querySelector(".model-options");

  function show(open) {
    menu.hidden = !open;
    toggle.setAttribute("aria-expanded", String(open));
  }

  function renderOptions() {
    const ids = catalogs.get(harness.value) ?? agents
      .filter(a => a.harness === harness.value && a.model).map(a => a.model);
    options.innerHTML = [...new Set(["", model.value, ...ids])].map(id =>
      `<button type="button" data-model="${h(id)}">${h(id || "CLI 默认模型")}${id === model.value ? ic("check", 14) : ""}</button>`
    ).join("");
    status.textContent = ids.length === 0 && catalogs.has(harness.value)
      ? "当前 Harness 未返回可选模型，可手动输入 ID。" : "";
  }

  async function loadModels() {
    const key = harness.value;
    refresh.disabled = true;
    refresh.querySelector("span").textContent = "正在刷新…";
    status.textContent = "";
    try {
      if (!pending.has(key)) {
        pending.set(key, api("models", { harness: key }).then(({ models }) => {
          catalogs.set(key, models);
        }).finally(() => pending.delete(key)));
      }
      await pending.get(key);
      if (key === harness.value) renderOptions();
    } catch (error) {
      if (key === harness.value) status.textContent = error.message;
    } finally {
      if (key === harness.value) {
        refresh.disabled = false;
        refresh.querySelector("span").textContent = "刷新模型列表";
      }
    }
  }

  function open() {
    show(true);
    renderOptions();
    if (!catalogs.has(harness.value) || pending.has(harness.value)) loadModels();
  }

  refresh.onclick = loadModels;
  toggle.onclick = () => menu.hidden ? open() : show(false);
  model.onclick = open;
  model.oninput = () => show(false);
  options.onclick = event => {
    const item = event.target.closest("[data-model]");
    if (!item) return;
    model.value = item.dataset.model;
    show(false);
    model.focus();
  };
  harness.onchange = () => {
    model.value = "";
    show(false);
    refresh.disabled = false;
    refresh.querySelector("span").textContent = "刷新模型列表";
  };
  picker.addEventListener("focusout", event => {
    if (event.relatedTarget && !picker.contains(event.relatedTarget)) show(false);
  });
  form.addEventListener("pointerdown", event => {
    if (!picker.contains(event.target)) show(false);
  });
  picker.onkeydown = event => {
    if (event.key === "Escape" && !menu.hidden) {
      event.preventDefault();
      event.stopPropagation();
      show(false);
      model.focus();
    } else if (["ArrowDown", "ArrowUp"].includes(event.key)) {
      event.preventDefault();
      if (menu.hidden) open();
      const buttons = [...menu.querySelectorAll("button:enabled")];
      const index = buttons.indexOf(document.activeElement);
      const next = event.key === "ArrowDown" ? index + 1 : (index < 0 ? -1 : index - 1);
      buttons[(next + buttons.length) % buttons.length]?.focus();
    }
  };
}
