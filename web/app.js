import {
  h,
  ic,
  btn,
  iconBtn,
  avatar,
  field,
  txt,
  area,
  opt,
  chip,
  states,
  empty,
  relative,
  issueLink,
} from "./ui.js";
import { overview, board } from "./dashboard.js";
import { runDetail, stageRecords } from "./conversation.js";
import { issuePage, taskInfo } from "./issue.js";
import { markdown } from "./markdown.js";
import { workflows, roles, spaces, newstep } from "./manage.js";
import { bindModelPicker, modelField } from "./model-picker.js";

const root = document.querySelector("#app"),
  dialog = document.querySelector("#dialog");
let s,
  source,
  diff = null,
  workspaces = null,
  refreshTimer,
  toastTimer,
  dialogMode = "",
  dialogData = {};
const stageDrafts = new Map();
const ui = {
  filter: "",
  agent: "",
  query: "",
  days: 7,
  boardDays: 0,
  list: false,
  collapsed: false,
  mobile: false,
  tree: true,
  expanded: new Set(["demo"]),
  allProjects: new Set(),
  step: 0,
  draft: null,
  tab: "stream",
  scope: "all",
  mode: "Unified",
  file: 0,
  commit: 0,
};
const route = () => {
  const [page = "home", id = ""] = location.hash.slice(1).split("/");
  return [page || "home", decodeURIComponent(id)];
};
const nav = (path) => {
  location.hash = path;
};
const current = () => s?.issues.find((i) => i.id === route()[1]);
const project = () =>
  s.projects.find(
    (p) =>
      p.id === (route()[0] === "project" ? route()[1] : current()?.project),
  ) || s.projects[0];
const links = {
  home: "工作台概览",
  project: "Dashboard",
  issue: "任务详情",
  templates: "工作流 / 模板",
  roles: "Agent 角色",
  spaces: "工作区",
};
function toast(msg) {
  const el = document.querySelector("#toast");
  el.textContent = msg;
  el.classList.add("visible");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove("visible"), 3300);
}
async function api(path, data) {
  const res = await fetch(
    "/api/" + path,
    data
      ? {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-Wans": "local" },
          body: JSON.stringify(data),
        }
      : {},
  );
  const body = await res.json();
  if (!res.ok) throw Error(body.error || "请求失败");
  return body;
}
async function load() {
  const next = await api("state");
  if (s && next.rev < s.rev) return;
  if (s && window.wansDesktop) {
    const previous = new Map(s.issues.map((issue) => [issue.id, issue]));
    for (const issue of next.issues) {
      const old = previous.get(issue.id);
      if (
        old &&
        (old.status !== issue.status || old.idx !== issue.idx) &&
        ["waiting_approval", "blocked"].includes(issue.status)
      ) {
        window.wansDesktop.notifyIssue(issue.id, issue.status, issue.title);
      }
    }
  }
  s = next;
}
async function refresh() {
  await load();
  if (route()[0] === "issue" && ui.tab === "diff") await getDiff();
  render();
}
async function act(op, data) {
  const res = await api(op, data);
  await load();
  return res.result;
}
async function getDiff() {
  const id = current()?.id;
  if (!id) return;
  const data = await api("diff?id=" + encodeURIComponent(id)).catch((e) => ({
    error: e.message,
  }));
  if (current()?.id === id) diff = data;
}
async function getSpaces() {
  workspaces = await api("workspaces").catch((e) => ({ error: e.message }));
  render();
}
function startEvents() {
  source = new EventSource("/api/events?rev=" + s.rev);
  source.onmessage = (e) => {
    if (+e.data === s.rev) return;
    clearTimeout(refreshTimer);
    refreshTimer = setTimeout(
      () => refresh().catch((e) => toast(e.message)),
      100,
    );
  };
  source.onerror = () => {
    document.querySelector(".online")?.classList.add("offline");
    const el = document.querySelector(".online span");
    if (el) el.textContent = "正在重连";
  };
  source.onopen = () => {
    document.querySelector(".online")?.classList.remove("offline");
    const el = document.querySelector(".online span");
    if (el) el.textContent = "本地在线";
  };
}
function side() {
  const [page, id] = route();
  const navitem = (path, label, icon) =>
    `<a href="#${path}" class="navitem ${path === page ? "selected" : ""}">${ic(icon)}<span>${label}</span></a>`;
  return `<aside class="sidebar"><div class="brand"><a href="#home"><img src="/wans.svg" alt=""><strong>Wans</strong></a>${iconBtn("collapse", "折叠侧栏", "panel-left")}</div>
 <div class="sidebody"><button class="searchbox" data-act="search">${ic("search", 15)} 搜索任务 <kbd>⌘ K</kbd></button>
 <div class="navgroup">工作台</div><nav>${navitem("home", "概览", "layout-dashboard")}<button class="navitem" data-act="tree">${ic("messages-square")}<span>对话</span>${ic(ui.tree ? "chevron-down" : "chevron-right", 13)}</button>
 ${
   ui.tree
     ? `<div class="projecttree">${s.projects
         .map((p) => {
           const items = s.issues
               .filter((i) => i.project === p.id)
               .sort((a, b) => b.updated.localeCompare(a.updated)),
             ex = ui.expanded.has(p.id);
           return `<button class="projectlink" data-act="expand" data-v="${p.id}">${ic(ex ? "chevron-down" : "chevron-right", 12)}${ic("folder", 14)}<b>${h(p.name)}</b>${p.demo ? "<small>示例</small>" : ""}</button>${
             ex
               ? `<div class="treeitems"><a class="${page === "project" && id === p.id ? "sel" : ""}" href="#project/${p.id}">${ic("columns-3", 13)}Dashboard</a>${items
                   .slice(0, ui.allProjects.has(p.id) ? items.length : 4)
                   .map((i) =>
                     issueLink(
                       i,
                       `<i class="dot ${i.status}"></i><span>${h(i.title)}</span>`,
                       "sideissue " + (id === i.id ? "sel" : ""),
                     ),
                   )
                   .join(
                     "",
                   )}${items.length > 4 ? `<button class="more" data-act="allproject" data-v="${p.id}">${ui.allProjects.has(p.id) ? "收起任务" : "查看全部 " + items.length + " 个任务"} ${ic("chevron-right", 11)}</button>` : ""}</div>`
               : ""
           }`;
         })
         .join(
           "",
         )}<button class="addproject" data-act="newproject">${ic("plus", 13)}接入项目</button></div>`
     : ""
 }
 <div class="navgroup">编排管理</div>${navitem("templates", "工作流 / 模板", "workflow")}${navitem("roles", "角色", "users")}${navitem("spaces", "工作区", "folders")}</nav></div>
 <div class="sidefoot"><div class="daemon"><div class="spread"><span class="row"><i class="livepoint"></i><b>本地 Daemon</b></span>${iconBtn("settings", "调度设置", "settings-2")}</div><div class="spread"><small>${s.paused ? "调度已暂停" : s.active + " 个活跃进程"}</small><button data-act="pause">${ic(s.paused ? "play" : "pause", 11)}${s.paused ? "恢复" : "全部暂停"}</button></div></div><div class="localuser"><span class="terminal">${ic("square-terminal", 16)}</span><b>本地工作空间</b><small>Local</small></div></div></aside>`;
}
function render() {
  const [page, id] = route(),
    i = current(),
    p = project();
  if (!ui.draft) ui.draft = structuredClone(s.templates[0]);
  const active = document.activeElement,
    focusId = active?.id,
    focusName = active?.name,
    formId = active?.form?.id;
  const focusSel = focusId
    ? "#" + CSS.escape(focusId)
    : formId && focusName
      ? "#" + CSS.escape(formId) + ' [name="' + CSS.escape(focusName) + '"]'
      : null;
  const previousStage = root.dataset.stage;
  const previousQuestion = root.dataset.question;
  const note = document.querySelector("#note");
  const oldNote = note && { value: note.value, step: note.dataset.step };
  const pos = active?.selectionStart,
    end = active?.selectionEnd;
  const oldRoute = root.dataset.route,
    same = oldRoute === location.hash;
  const oldmain = document.querySelector("main")?.scrollTop || 0,
    oldSide = document.querySelector(".sidebody")?.scrollTop || 0;
  const messages = new Map(
    [...document.querySelectorAll("[data-message]")].map((el) => [
      el.dataset.message,
      el.open,
    ]),
  );
  const openGroups = Object.fromEntries(
    [...document.querySelectorAll("[data-group]")].map((e) => [
      e.dataset.group,
      e.open,
    ]),
  );
  const body =
    page === "home"
      ? overview(s, ui)
      : page === "project" && s.projects.some((v) => v.id === id)
        ? board(s, p, ui)
        : page === "templates"
          ? workflows(s, ui)
          : page === "roles"
            ? roles(s)
            : page === "spaces"
              ? spaces(s, workspaces)
              : page === "issue" && i
                ? issuePage(i, s, ui, diff)
                : empty("找不到这个页面");
  root.dataset.stage = String(i?.idx ?? "");
  root.dataset.question = i?.awaiting_reply || i?.pending_question?.id || "";
  root.dataset.route = location.hash;
  root.innerHTML = `<div class="shell ${ui.collapsed ? "collapsed" : ""} ${ui.mobile ? "mobileopen" : ""}">${side()}<button class="scrim" data-act="collapse" aria-label="收起导航"></button><div class="workspace"><header><div class="crumb">${iconBtn("collapse", "切换导航", "panel-left")}<span>工作空间</span>${ic("chevron-right", 13)}${page === "issue" || page === "project" ? `<a href="#project/${p.id}">${h(p.name)}</a>${ic("chevron-right", 13)}` : ""}<b>${page === "issue" ? h(id) : h(links[page] || "页面")}</b></div><div class="online"><i></i><span>本地在线</span></div></header><main>${body}</main></div></div>`;
  for (const form of document.querySelectorAll("form.composer")) {
    const draft = stageDrafts.get(stageKey(form));
    if (draft) {
      form.elements.text.value = draft.text;
      if (form.elements.agent) form.elements.agent.value = draft.agent || "";
    }
  }
  if (same) {
    document.querySelector("main").scrollTop = oldmain;
    for (const el of document.querySelectorAll("[data-group]"))
      if (el.dataset.group in openGroups)
        el.open = openGroups[el.dataset.group];
    if (i && (previousStage !== root.dataset.stage || (root.dataset.question && previousQuestion !== root.dataset.question))) {
      const activeStage = document.querySelector(`details[data-group="${i.idx}"]`);
      if (activeStage) activeStage.open = true;
    }
    const restore = (q, v) => {
      const el = document.querySelector(q);
      if (el && v != null) el.value = v;
    };
    if (oldNote?.step === document.querySelector("#note")?.dataset.step)
      restore("#note", oldNote?.value);
    for (const el of document.querySelectorAll("[data-message]"))
      if (messages.has(el.dataset.message))
        el.open = messages.get(el.dataset.message);
    if (focusSel && !dialog.open) {
      const el = document.querySelector(focusSel);
      el?.focus({ preventScroll: true });
      if (el?.setSelectionRange && pos != null)
        try {
          el.setSelectionRange(pos, end);
        } catch {}
    }
  }
  if (dialog.open && dialogMode === "rundetails") refreshRunDetails();
  document.querySelector(".sidebody").scrollTop = oldSide;
  document.title =
    (page === "issue" && i ? i.title : links[page] || "工作台") + " · Wans";
}
function modal(mode, title, content, submitLabel = "保存", data = {}) {
  dialog.dataset.mode = mode;
  dialogMode = mode;
  dialogData = data;
  dialog.innerHTML = `<div class="dialoghead"><h2>${h(title)}</h2>${iconBtn("dismiss", "关闭", "x")}</div><form id="modalform">${content}<p class="formerror" role="alert"></p>${submitLabel ? `<div class="modalfoot">${btn("dismiss", "取消")}<button class="btn primary">${h(submitLabel)}</button></div>` : ""}</form>`;
  if (!dialog.open) dialog.showModal();
}
function stageKey(form) {
  return JSON.stringify([
    current()?.id,
    form.dataset.step,
    form.dataset.turn || form.dataset.question,
  ]);
}
function rememberStage(form) {
  stageDrafts.set(stageKey(form), {
    text: form.elements.text.value,
    agent: form.elements.agent?.value,
  });
}
function refreshRunDetails() {
  const issue = current();
  if (!issue || issue.id !== dialogData.issue) return;
  const run = stageRecords(issue, dialogData.step).find(
    (r) => r.key === dialogData.run,
  );
  if (!run) return;
  const view = runDetail(
    run,
    s.agents,
    dialog.querySelector("#trace-query").value,
    dialog.querySelector("#trace-filter").value,
  );
  dialog.querySelector(".trace-header").innerHTML = view.header;
  dialog.querySelector(".trace-count").textContent = view.count + " 个步骤";
  const list = dialog.querySelector(".trace-list");
  if (list.traceHTML !== view.list) {
    list.innerHTML = view.list;
    list.traceHTML = view.list;
  }
}
function createIssue(tid) {
  const p = project();
  modal(
    "issue",
    "新建任务",
    field(
      "项目",
      `<select name="project" id="projectpick">${s.projects.map((v) => opt(v.id, v.name + (v.demo ? "（示例项目）" : ""), p.id)).join("")}</select>`,
    ) +
      field("任务标题", txt("title", "", true, "例如：优化工作流审批记录")) +
      field("需求描述", area("request", "", true)) +
      field(
        "工作流模板",
        `<select name="template">${s.templates.map((t) => opt(t.id, t.name, tid || s.templates[0].id)).join("")}</select>`,
      ) +
      field(
        "项目改动方式",
        `<select name="work_mode">${opt("workspace", "独立工作区（Worktree 新分支）", "workspace")}${opt("current_branch", "直接在当前分支操作（主仓库目录）", "workspace")}</select>`,
      ) +
      field(
        "父任务（可选）",
        '<select name="parent" id="parentpick"></select>',
      ) +
      field(
        "优先级",
        '<select name="priority"><option>普通</option><option>高</option><option>低</option></select>',
      ),
    "创建任务",
  );
  parentOptions();
  dialog.querySelector("[name=title]").focus();
}
function parentOptions() {
  const id = dialog.querySelector("#projectpick").value;
  dialog.querySelector("#parentpick").innerHTML =
    opt("", "无父任务", "") +
    s.issues
      .filter((i) => i.project === id)
      .map((i) => opt(i.id, i.id + " " + i.title, ""))
      .join("");
}
function search() {
  modal(
    "search",
    "搜索任务",
    `<div class="searchinput">${ic("search")}<input id="searchquery" aria-label="搜索任务" placeholder="输入任务标题或 Issue 编号" autocomplete="off"></div><div id="results"></div>`,
    "",
  );
  results();
  dialog.querySelector("input").focus();
}
function results() {
  const q = dialog.querySelector("input").value.toLowerCase();
  const found = s.issues
    .filter((i) => (i.title + i.id).toLowerCase().includes(q))
    .slice(0, 20);
  dialog.querySelector("#results").innerHTML =
    found
      .map((i) =>
        issueLink(
          i,
          `${chip(i.id)} <span>${h(i.title)}</span>${ic("arrow-up-right", 13)}`,
          "result",
        ),
      )
      .join("") || empty("没有匹配的任务");
}
function agentForm(id) {
  const a = s.agents.find((v) => v.id === id) || {
    permission: "read_only",
    harness: "codex",
  };
  modal(
    "agent",
    id ? "编辑角色" : "新建角色",
    `<div class="avatar-editor"><span id="avatar-preview">${avatar(a)}</span>
      <label class="btn small upload-avatar">选择头像<input id="avatar-file" type="file" accept="image/jpeg,image/png,image/webp" aria-label="选择头像"></label>
      ${btn("resetavatar", "恢复默认", "", "ghost small", a.avatar_version ? "" : "hidden")}</div>` +
      field("角色名称", txt("name", a.name, true)) +
      field(
        "Harness",
        `<select name="harness" id="harnesspick">${Object.keys(s.harnesses)
          .map((k) =>
            opt(k, k + (s.harnesses[k] ? "" : "（未安装）"), a.harness),
          )
          .join("")}</select>`,
      ) +
      modelField(a.model) +
      field(
        "文件权限",
        `<select name="permission">${opt("read_only", "只读", a.permission)}${opt("workspace_write", "工作区可写", a.permission)}</select>`,
      ) +
      field("角色系统提示词", area("prompt", a.prompt)) +
      field("专属 Skills（每行一个名称）", area("skills", a.skills)) +
      `<details><summary>用量计价（美元 / 百万 Token）</summary>${[
        ["priceIn", "输入"],
        ["priceCache", "缓存输入"],
        ["priceOut", "输出"],
      ]
        .map(([k, n]) =>
          field(
            n,
            `<input type="number" min="0" step="any" name="${k}" placeholder="未配置" value="${a.priced === false ? "" : (a[k] ?? "")}">`,
          ),
        )
        .join("")}</details>`,
    "保存角色",
    { id },
  );
  bindModelPicker(dialog.querySelector("form"), s.agents, api);
}
async function selectAvatar(input) {
  const file = input.files[0];
  if (!file) return;
  const draft = dialogData;
  const save = dialog.querySelector(".modalfoot .primary");
  const reset = dialog.querySelector('[data-act="resetavatar"]');
  save.disabled = reset.disabled = input.disabled = true;
  const error = dialog.querySelector(".formerror");
  error.textContent = "";
  let bitmap;
  try {
    if (!["image/png", "image/jpeg", "image/webp"].includes(file.type))
      throw Error("请选择 PNG、JPEG 或 WebP 图片");
    bitmap = await createImageBitmap(file);
    if (dialogData !== draft || !dialog.open) return;
    const side = Math.min(bitmap.width, bitmap.height);
    const canvas = document.createElement("canvas");
    canvas.width = canvas.height = 160;
    const ctx = canvas.getContext("2d");
    ctx.imageSmoothingQuality = "high";
    ctx.drawImage(
      bitmap,
      (bitmap.width - side) / 2,
      (bitmap.height - side) / 2,
      side,
      side,
      0,
      0,
      160,
      160,
    );
    const url = canvas.toDataURL("image/png");
    draft.avatarData = url.split(",")[1];
    dialog.querySelector("#avatar-preview").innerHTML = avatar({}, url);
    reset.hidden = false;
  } catch (err) {
    error.textContent =
      err instanceof DOMException ? "图片读取失败，请重新选择" : err.message;
  } finally {
    bitmap?.close();
    input.value = "";
    save.disabled = reset.disabled = input.disabled = false;
  }
}
function updateDraft() {
  const f = document.querySelector("#props");
  if (!f) return;
  const data = Object.fromEntries(new FormData(f)),
    t = ui.draft,
    st = t.steps[ui.step];
  if (!st) return;
  const paths = (text) =>
    (text || "")
      .split(/\r?\n/)
      .map((v) => v.trim())
      .filter(Boolean);
  Object.assign(st, {
    title: data.title,
    type: data.type,
    prompt: data.prompt,
    timeout: Number(data.timeout),
    reject: data.type === "human_approval" ? Number(data.reject || 0) : 0,
    agent: data.type === "agent" ? data.agent || s.agents[0].id : "",
    collaborators:
      data.type === "agent"
        ? [...f.querySelectorAll("[name=collab]:checked")]
            .map((el) => el.value)
            .filter((v) => v !== data.agent)
        : [],
    delegate_limit:
      data.type === "agent" ? Number(data.delegate_limit ?? 2) : 0,
    inputs: paths(data.inputs),
    outputs: paths(data.outputs),
    diff: !!data.diff,
  });
}
function arrange(action, n) {
  const t = ui.draft,
    targets = new Map(t.steps.map((st) => [st, t.steps[st.reject]])),
    selected = t.steps[n];
  if (action === "remove") t.steps.splice(n, 1);
  else {
    let j = n + (action === "up" ? -1 : 1);
    [t.steps[n], t.steps[j]] = [t.steps[j], t.steps[n]];
  }
  t.steps.forEach((st, j) => {
    const target = t.steps.indexOf(targets.get(st));
    st.reject = st.type === "human_approval" ? (target >= 0 && target < j ? target : Math.max(0, j - 1)) : 0;
  });
  ui.step =
    action === "remove"
      ? Math.max(0, Math.min(n, t.steps.length - 1))
      : t.steps.indexOf(selected);
}
function closeForm(id, confirm = false) {
  const issue = s.issues.find((v) => v.id === id);
  const direct = issue?.work_mode === "current_branch";
  if (direct) {
    modal(
      "close",
      "关闭任务",
      `<p>${chip(id)} 将关闭任务并归档执行记录与当前代码 Diff，不会删除或修改当前分支中的代码。</p>`,
      "确认关闭",
      { id, confirm: "" },
    );
    return;
  }
  modal(
    "close",
    confirm ? "确认丢弃未合入的改动？" : "关闭并清理工作区",
    `<p>${chip(id)} ${confirm ? "工作区含未提交或未合入的代码。继续会删除这些改动及任务分支。" : "将归档执行记录与 Diff，并删除关联的工作区与临时分支。"}</p>`,
    confirm ? "确认丢弃并清理" : "关闭并清理",
    { id, confirm: confirm ? id : "" },
  );
}
document.addEventListener("click", async (e) => {
  const link = e.target.closest('a[href^="#"]');
  if (link) {
    if (dialog.open) dialog.close();
    ui.mobile = false;
  }
  const el = e.target.closest("[data-act]");
  if (!el) {
    const tr = e.target.closest("[data-link]");
    if (tr && !link) nav(tr.dataset.link);
    return;
  }
  const a = el.dataset.act,
    v = el.dataset.v,
    i = current(),
    id = i?.id;
  try {
    switch (a) {
      case "dismiss":
        dialog.close();
        return;
      case "collapse":
        if (innerWidth <= 850) ui.mobile = !ui.mobile;
        else ui.collapsed = !ui.collapsed;
        break;
      case "search":
        search();
        return;
      case "tree":
        ui.tree = !ui.tree;
        break;
      case "expand":
      case "allproject": {
        let set = a === "expand" ? ui.expanded : ui.allProjects;
        set.has(v) ? set.delete(v) : set.add(v);
        break;
      }
      case "settings":
        modal(
          "limit",
          "调度设置",
          field(
            "全局最大并发进程数",
            `<input required name="limit" type="number" min="1" max="16" value="${s.limit}">`,
          ),
        );
        return;
      case "pause":
        await act("pause", {});
        break;
      case "newproject":
        modal(
          "project",
          "接入本地项目",
          field("项目名称", txt("name", "", true)) +
            field(
              "Git 仓库绝对路径",
              txt("repo", "", true, "/Users/you/code/project") +
                (window.wansDesktop
                  ? btn("pickrepo", "选择文件夹…", "folder", "small")
                  : ""),
            ) +
            field("默认基准分支", txt("base", "main", true)) +
            field("项目指令", area("instructions", "")),
          "接入项目",
        );
        return;
      case "pickrepo": {
        const folder = await window.wansDesktop.chooseRepository();
        if (folder && dialog.open && dialogMode === "project") {
          dialog.querySelector('[name="repo"]').value = folder;
          const name = dialog.querySelector('[name="name"]');
          if (!name.value.trim()) name.value = folder.split("/").at(-1) || "";
        }
        return;
      }
      case "newissue":
        createIssue();
        return;
      case "taskinfo":
        modal("taskinfo", "任务信息", taskInfo(i, s), "", { issue: id });
        return;
      case "viewrequest":
        modal("requestview", "任务需求", `<div class="markdown request-full">${markdown(i.request)}</div>${!["done", "cancelled"].includes(i.status) ? `<div class="modalfoot">${btn("editrequest", "编辑需求", "", "primary")}</div>` : ""}`, "", { issue: id });
        return;
      case "editrequest":
        modal("requestedit", "编辑任务需求", field("任务需求", `<textarea name="request" rows="12" required>${h(i.request)}</textarea>`) + "<p>保存后从下一轮执行生效。</p>", "保存需求", { issue: id, expected_request: i.request });
        return;
      case "approvals":
        ui.filter = "waiting_approval";
        render();
        document.querySelector(".recent").scrollIntoView();
        return;
      case "clearquery":
        ui.query = "";
        break;
      case "kanban":
      case "list":
        ui.list = a === "list";
        break;
      case "start":
      case "stop":
        await act(a, { id });
        break;
      case "retrymessage":
        e.preventDefault();
        if (el.disabled) return;
        el.disabled = true;
        try {
          await act("retry", { id, run: v });
        } finally {
          el.disabled = false;
        }
        break;
      case "approve":
      case "reject": {
        const note = document.querySelector("#note");
        if (a === "reject" && !note.value.trim()) {
          note.focus();
          toast("请填写打回意见");
          return;
        }
        await act(a, { id, step: i.idx, text: note.value });
        note.value = "";
        break;
      }
      case "closeissue":
      case "clean":
        closeForm(v || id);
        return;
      case "tab":
        ui.tab = v;
        if (v === "diff") {
          diff = null;
          render();
          await getDiff();
        }
        break;
      case "scope":
        ui.scope = v;
        ui.file = 0;
        break;
      case "file":
        ui.file = Number(v);
        break;
      case "diffmode":
        ui.mode = v;
        break;
      case "resetavatar": {
        dialogData.avatarData = "";
        const name = dialog.querySelector('[name="name"]').value;
        dialog.querySelector("#avatar-preview").innerHTML = avatar({
          id: dialogData.id,
          name,
        });
        el.hidden = true;
        return;
      }
      case "newagent":
      case "editagent":
        agentForm(v);
        return;
      case "reloadspaces":
        await getSpaces();
        return;
      case "rundetails": {
        e.preventDefault();
        modal(
          "rundetails",
          "运行详情",
          `<div class="trace-header"></div><div class="trace-toolbar">
          <input type="search" id="trace-query" placeholder="搜索这次运行…" aria-label="搜索这次运行"><span class="trace-count"></span>
          <select id="trace-filter" aria-label="筛选运行步骤"><option value="all">全部步骤</option><option value="model">模型</option><option value="tool">工具</option><option value="error">错误</option></select></div><div class="trace-list"></div>`,
          "",
          { issue: id, run: v, step: Number(el.dataset.step) },
        );
        refreshRunDetails();
        return;
      }
      case "artifact":
        await api("artifact/open", { id, name: v });
        return;
      case "templatesettings":
        modal(
          "templatesettings",
          "模板设置",
          field("模板名称", txt("name", ui.draft.name, true)) +
            field(
              "消息上限",
              `<input type="number" min="1" max="500" required name="budget" value="${ui.draft.budget}">`,
            ),
          "保存设置",
          { id: ui.draft.id },
        );
        dialog.querySelector('[name="name"]').focus();
        return;
      case "usetemplate":
        updateDraft();
        if (
          JSON.stringify(ui.draft) !==
          JSON.stringify(s.templates.find((t) => t.id === ui.draft.id))
        ) {
          await act("template", ui.draft);
        }
        createIssue(ui.draft.id);
        return;
      case "picktemplate":
        ui.draft = structuredClone(s.templates.find((t) => t.id === v));
        ui.step = 0;
        break;
      case "pickstep":
        updateDraft();
        ui.step = Number(v);
        break;
      case "up":
      case "down":
        updateDraft();
        arrange(a, Number(v));
        break;
      case "remove": {
        if (ui.deleting) return;
        updateDraft();
        const original = structuredClone(ui.draft),
          oldStep = ui.step;
        ui.deleting = true;
        arrange(a, Number(v));
        const editor = document.querySelector(".editor");
        editor.inert = true;
        try {
          await act("template", ui.draft);
          toast("节点已删除，模板已保存");
        } catch (error) {
          ui.draft = original;
          ui.step = oldStep;
          throw error;
        } finally {
          ui.deleting = false;
          render();
        }
        return;
      }
      case "addstep":
        updateDraft();
        ui.draft.steps.push(newstep(v, s.agents[0].id));
        ui.step = ui.draft.steps.length - 1;
        break;
      case "newtemplate":
      case "copytemplate":
        updateDraft();
        modal(
          "template",
          a === "newtemplate" ? "新建模板" : "复制模板",
          field(
            "模板名称",
            txt(
              "name",
              a === "copytemplate" ? ui.draft.name + " 副本" : "",
              true,
            ),
          ),
          "保存模板",
          { copy: a === "copytemplate" },
        );
        return;
    }
    render();
  } catch (err) {
    toast(err.message);
  }
});
document.addEventListener("submit", async (e) => {
  e.preventDefault();
  const form = e.target,
    submit = form.querySelector("[type=submit],button:not([type])");
  if (submit?.disabled) return;
  if (submit) submit.disabled = true;
  const d = Object.fromEntries(new FormData(form));
  try {
    if (form.id === "modalform") {
      let id;
      switch (dialogMode) {
        case "taskinfo":
        case "requestview":
          return;
        case "requestedit":
          await act("request", { id: dialogData.issue, request: d.request, expected_request: dialogData.expected_request });
          toast("任务需求已保存");
          break;
        case "rundetails":
          return;
        case "search":
          dialog.querySelector(".result")?.click();
          return;
        case "templatesettings": {
          // Only persist the template metadata. Step edits stay in the editor's draft.
          const saved = s.templates.find((t) => t.id === dialogData.id);
          await act("template", {
            ...saved,
            name: d.name.trim(),
            budget: Number(d.budget),
          });
          const updated = s.templates.find((t) => t.id === dialogData.id);
          ui.draft.name = updated.name;
          ui.draft.budget = updated.budget;
          toast("模板设置已保存");
          break;
        }
        case "template": {
          let t = dialogData.copy
            ? structuredClone(ui.draft)
            : { budget: 40, steps: [newstep("agent", s.agents[0].id)] };
          delete t.id;
          t.name = d.name;
          id = await act("template", t);
          ui.draft = structuredClone(s.templates.find((v) => v.id === id));
          ui.step = 0;
          break;
        }
        case "project":
          id = await act("project", d);
          ui.expanded.add(id);
          nav("project/" + id);
          break;
        case "issue":
          id = await act("issue", d);
          ui.expanded.add(d.project);
          nav("issue/" + id);
          break;
        case "close":
          await act("close", dialogData);
          if (route()[0] === "spaces") await getSpaces();
          break;
        case "agent":
        case "limit":
          await act(dialogMode, { ...d, ...dialogData });
          break;
      }
      dialog.close();
    } else if (form.matches("form.composer")) {
      const key = stageKey(form),
        question = form.dataset.question;
      await act(form.dataset.turn ? "continue" : question ? "answer" : "comment", {
        turn: form.dataset.turn,
        id: current().id,
        step: Number(form.dataset.step),
        question,
        ...d,
      });
      if (stageDrafts.get(key)?.text === d.text) stageDrafts.delete(key);
      form.reset();
    } else if (form.id === "props") {
      updateDraft();
      await act("template", ui.draft);
      toast("步骤修改已保存");
    }
    render();
  } catch (err) {
    if (
      dialog.open &&
      dialogMode === "close" &&
      err.message.includes("再次确认")
    ) {
      closeForm(dialogData.id, true);
      return;
    }
    if (dialog.open)
      dialog.querySelector(".formerror").textContent = err.message;
    else toast(err.message);
  } finally {
    if (submit) submit.disabled = false;
  }
});
document.addEventListener("input", (e) => {
  if (e.target.id === "trace-query") return refreshRunDetails();
  if (e.target.closest("form.composer")) rememberStage(e.target.form);
  if (e.target.id === "searchquery") results();
  if (e.target.closest("#props")) updateDraft();
});
document.addEventListener("change", async (e) => {
  const el = e.target;
  if (el.id === "trace-filter") return refreshRunDetails();
  if (el.name === "agent" && el.form?.matches(".composer")) {
    rememberStage(el.form);
    return;
  }
  if (el.id === "avatar-file") return selectAvatar(el);
  if (el.id === "projectpick") return parentOptions();
  if (el.id === "homeScope") ui.homeScope = el.value;
  else if (el.id === "period") ui.days = Number(el.value);
  else if (el.id === "filter") ui.filter = el.value;
  else if (el.id === "boarddays") ui.boardDays = Number(el.value);
  else if (el.id === "agentfilter") ui.agent = el.value;
  else if (el.id === "commit") {
    ui.commit = Number(el.value);
    ui.file = 0;
  } else if (el.matches(".stage-attach") && el.files[0]) {
    const file = el.files[0];
    if (file.size > 64000) return toast("请选择小于 64 KB 的文本附件");
    const key = stageKey(el.form),
      id = el.form.id;
    const content = await file.text();
    const draft = stageDrafts.get(key) || { text: "", agent: "" };
    draft.text += "\n[" + file.name + "]\n" + content;
    stageDrafts.set(key, draft);
    const form = document.getElementById(id);
    if (form && stageKey(form) === key) form.elements.text.value = draft.text;
    return;
  } else if (el.closest("#props")) {
    updateDraft();
    if (!["type", "agent", "diff"].includes(el.name)) return;
  } else return;
  render();
});
dialog.addEventListener("click", (e) => {
  if (e.target === dialog) {
    const r = dialog.getBoundingClientRect();
    if (
      e.clientX < r.left ||
      e.clientX > r.right ||
      e.clientY < r.top ||
      e.clientY > r.bottom
    )
      dialog.close();
  }
});
document.addEventListener("keydown", (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
    e.preventDefault();
    search();
  }
  if (e.key === "Escape" && ui.mobile) {
    ui.mobile = false;
    render();
  }
});
window.addEventListener("hashchange", () => {
  if (!s) return;
  if (dialog.open) dialog.close();
  ui.tab = "stream";
  ui.file = 0;
  ui.commit = 0;
  ui.scope = "all";
  ui.filter = "";
  ui.agent = "";
  ui.mobile = false;
  diff = null;
  render();
  if (route()[0] === "spaces") getSpaces();
});
async function init() {
  try {
    await load();
    render();
    startEvents();
    if (route()[0] === "spaces") getSpaces();
  } catch (e) {
    root.innerHTML =
      '<div class="empty">无法连接本地 Daemon：' + h(e.message) + "</div>";
  }
}
init();
