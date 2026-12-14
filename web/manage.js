import {
  h,
  ic,
  btn,
  badge,
  chip,
  empty,
  role,
  roleSelect,
  issueLink,
  field,
  txt,
  area,
  opt,
  iconBtn,
} from "./ui.js";
export const newstep = (kind, aid) => ({
  title: kind === "agent" ? "Agent 执行" : "人工审批",
  type: kind,
  agent: kind === "agent" ? aid : "",
  collaborators: [],
  delegate_limit: kind === "agent" ? 2 : 0,
  prompt: "",
  inputs: [],
  outputs: [],
  diff: false,
  reject: 0,
  timeout: 20,
});
export function workflows(s, ui) {
  const t = ui.draft,
    steps = t.steps,
    k = ui.step,
    st = steps[k],
    human = st?.type === "human_approval";
  return `<div class="managehead"><div><h1>工作流 / 模板</h1><p>配置研发步骤、角色指派与审批条件。</p></div>${btn("usetemplate", "用它发起任务", "plus", "primary", steps.length ? "" : "disabled")}</div><div class="editor"><aside class="templatelist"><div class="spread"><h2>模板库</h2>${iconBtn("newtemplate", "新建模板", "plus")}</div>${s.templates.map((v) => `<button class="templateitem ${v.id === t.id ? "sel" : ""}" data-act="picktemplate" data-v="${v.id}">${ic("workflow")}<span><b>${h(v.name)}</b><small>${v.steps.length} 个步骤 · ${v.budget} 轮上限</small></span></button>`).join("")}</aside>
 <div class="canvas"><div class="spread templateheading"><h2>${h(t.name)}</h2><div class="row">${btn("templatesettings", "模板设置", "settings-2", "small")}${iconBtn("copytemplate", "复制模板", "copy")}</div></div><div class="canvasmeta">${steps.length} 个步骤 · ${steps.filter((v) => v.type === "human_approval").length} 个人工审批节点</div>
 ${steps.map((v, n) => `<div class="node ${v.type === "human_approval" ? "human" : ""} ${n === k ? "selected" : ""}"><button class="nodebody" data-act="pickstep" data-v="${n}"><small>${String(n + 1).padStart(2, "0")} / ${v.type === "human_approval" ? "人工审批" : "Agent 节点"}</small><strong>${h(v.title)}</strong>${v.type === "agent" ? `<span>${role(s.agents.find((a) => a.id === v.agent))} ${v.collaborators.map((id) => role(s.agents.find((a) => a.id === id))).join(" ")} <small>${h(s.agents.find((a) => a.id === v.agent)?.harness)} · 新会话</small></span>` : `<small>通过后推进 · 打回至第 ${v.reject + 1} 步</small>`}</button><div class="nodeops">${iconBtn("up", "上移", "arrow-up", `data-v="${n}" ${n === 0 ? "disabled" : ""}`)}${iconBtn("down", "下移", "arrow-down", `data-v="${n}" ${n === steps.length - 1 ? "disabled" : ""}`)}${iconBtn("remove", "删除步骤并保存", "trash-2", `data-v="${n}"`)}</div></div>`).join("")}
 ${steps.length ? "" : empty("模板暂时没有步骤，可在下方添加节点")}<div class="addsteps">${btn("addstep", "Agent 节点", "plus", "", 'data-v="agent"')}${btn("addstep", "人工审批", "plus", "", 'data-v="human_approval"')}</div></div>
 <aside class="props"><form id="props">${
   st
     ? `<h2>步骤属性</h2>${field("节点名称", txt("title", st.title, true))}${field("节点类型", `<select name="type">${opt("agent", "Agent 节点", st.type)}${opt("human_approval", "人工审批", st.type)}</select>`)}
 ${field("节点系统提示词", area("prompt", st.prompt))}${
   !human
     ? `${field("主负责 Agent", roleSelect('name="agent"', s.agents, st.agent))}<fieldset><legend>协作 Agent</legend>${s.agents
         .filter((a) => a.id !== st.agent)
         .map(
           (a) =>
             `<label class="check"><input type="checkbox" name="collab" value="${a.id}" ${st.collaborators.includes(a.id) ? "checked" : ""}>${role(a)}</label>`,
         )
         .join(
           "",
         )}</fieldset>${field("最大委派轮数", `<input type="number" name="delegate_limit" min="0" max="10" value="${st.delegate_limit ?? 2}">`)}<div class="node-context">每次执行新开会话，使用当前任务分支和项目仓库。${k < steps.length-1 ? "可在节点提示词中指定何时跳转及目标节点。" : ""}</div>${field("依赖文件（每行一个相对路径）", area("inputs", (st.inputs || []).join("\n")))}${field("输出文件（每行一个文件名或相对路径）", area("outputs", (st.outputs || []).join("\n")))}<label class="check"><input type="checkbox" name="diff" ${st.diff ? "checked" : ""}>交接当前代码 Diff</label>`
     : ""
 }
 ${
   human && k > 0
     ? field(
         "打回目标",
         `<select name="reject">${steps
           .slice(0, k)
           .map((v, n) => opt(n, n + 1 + ". " + v.title, st.reject))
           .join("")}</select>`,
       )
     : ""
 }${field("节点超时（分钟）", `<input type="number" name="timeout" min="1" max="240" value="${st.timeout}">`)}<button class="btn primary">${ic("check", 14)} 保存步骤修改</button>`
     : ""
 }</form></aside></div>`;
}
export function roles(s) {
  return `<div class="pagehome"><div class="pagetitle"><div><h1>Agent 角色</h1><p>管理工作流中的角色、模型与工作区权限。</p></div>${btn("newagent", "新建角色", "plus", "primary")}</div><div class="rolegrid">${s.agents.map((a) => `<article class="rolecard"><div class="spread"><h2>${role(a)}</h2>${iconBtn("editagent", "编辑角色", "settings-2", `data-v="${a.id}"`)}</div><p>${h(a.prompt.replace(/^# [^\n]+\n+/, ""))}</p><div class="role-model">${chip(a.harness)} ${chip(a.model || "CLI 默认模型")}</div><div class="spread"><small>${a.permission === "read_only" ? "只读权限" : "工作区可写"}</small><small>${s.harnesses[a.harness] ? "CLI 已安装" : "CLI 未安装"}</small></div></article>`).join("")}</div></div>`;
}
export function spaces(s, rows) {
  return `<div class="pagehome"><div class="pagetitle"><div><h1>工作区</h1><p>检查任务分支、磁盘用量与工作区状态。</p></div>${btn("reloadspaces", "刷新", "refresh-cw")}</div>${
    !rows
      ? empty("正在读取工作区…")
      : rows.error
        ? empty(rows.error)
        : rows.length
          ? `<div class="tablescroll"><table><thead><tr><th>关联任务</th><th>路径 / 分支</th><th>状态</th><th>磁盘占用</th><th>操作</th></tr></thead><tbody>${rows
              .map((w) => {
                let i = s.issues.find((v) => v.id === w.id);
                return `<tr><td>${i ? issueLink(i, chip(i.id) + " " + h(i.title)) : chip(w.id)}</td><td>${chip(w.path)}<br>${chip(w.branch)}</td><td>${i ? badge(i.status) : "孤儿工作区"}<small>${w.dirty ? " · 有未提交改动" : ""}</small></td><td>${w.size == null ? "—" : (w.size / 1048576).toFixed(1) + " MB"}</td><td>${btn("clean", "清理", "", "small", `data-v="${h(w.id)}"`)}</td></tr>`;
              })
              .join("")}</tbody></table></div>`
          : empty("暂无需要管理的工作区")
  }</div>`;
}
