import { conversation } from "./conversation.js";
import {
  h,
  ic,
  btn,
  badge,
  chip,
  empty,
  role,
  roleSelect,
  relative,
  numeric,
  totals,
  stepOf,
  issueLink,
  time,
  opt,
} from "./ui.js";
function lines(patch) {
  let old = 0,
    newer = 0,
    started = false;
  const out = [];
  for (const line of patch.split("\n")) {
    if (line.startsWith("@@")) {
      const m = line.match(/^@@ -(\d+)(?:,\d+)? \+(\d+)/);
      if (m) {
        old = Number(m[1]);
        newer = Number(m[2]);
        started = true;
      }
      out.push({ type: "hunk", text: line });
      continue;
    }
    if (!started || !line || line.startsWith("\\")) continue;
    const type = line[0] === "+" ? "add" : line[0] === "-" ? "del" : "context";
    out.push({
      type,
      old: type === "add" ? "" : old++,
      next: type === "del" ? "" : newer++,
      text: line,
    });
  }
  return out;
}
function highlight(source) {
  return source
    .split(
      /(\b(?:return|export|function|const|let|if|else|import|from|def|class|async|await|true|false|null)\b)/g,
    )
    .map((part, n) =>
      n % 2 ? '<b class="keyword">' + h(part) + "</b>" : h(part),
    )
    .join("");
}
function diffPanel(data, ui) {
  if (!data) return empty("正在读取代码变更…");
  if (data.error) return empty(data.error);
  const commit = data.commits[ui.commit || 0],
    files = ui.scope === "commits" ? commit?.files || [] : data[ui.scope];
  const file = files[ui.file] || files[0],
    rows = lines(file?.patch || "");
  const line = (row, side) =>
    `<div class="codeline ${row?.type || ""}"><span>${row?.[side] ?? ""}</span><pre>${highlight(row?.text || " ")}</pre></div>`;
  const pairs = [];
  for (let n = 0; n < rows.length;) {
    const r = rows[n];
    if (r.type === "del" || r.type === "add") {
      const del = [],
        add = [];
      while (n < rows.length && rows[n].type === "del") del.push(rows[n++]);
      while (n < rows.length && rows[n].type === "add") add.push(rows[n++]);
      for (let j = 0; j < Math.max(del.length, add.length); j++)
        pairs.push([del[j], add[j]]);
    } else {
      pairs.push([r, r]);
      n++;
    }
  }
  return `<div class="difftools"><div class="seg">${[
    ["all", "总变更"],
    ["working", "未提交"],
    ["commits", "按 Commit"],
  ]
    .map(([k, v]) =>
      btn("scope", v, "", ui.scope === k ? "on" : "", `data-v="${k}"`),
    )
    .join(
      "",
    )}</div><div class="seg">${["Unified", "Split"].map((k) => btn("diffmode", k, "", ui.mode === k ? "on" : "", `data-v="${k}"`)).join("")}</div></div><div class="diffgrid"><aside><h3>变更文件 <span class="count">${files.length}</span></h3>${ui.scope === "commits" ? `<select id="commit" aria-label="选择提交">${data.commits.map((c, j) => opt(j, c.hash.slice(0, 7) + " " + c.title, j === ui.commit ? j : -1)).join("")}</select>` : ""}${files.map((f, j) => `<button class="file ${f === file ? "sel" : ""}" data-act="file" data-v="${j}">${ic("file-code-2", 14)} ${h(f.name)} <b>${h(f.status)}</b></button>`).join("")}</aside><section>${file ? `<div class="patchhead">${chip(file.name)} <span class="plus">+${h(file.add)}</span> <span class="minus">−${h(file.delete)}</span></div>${rows.length ? (ui.mode === "Split" ? `<div class="splitdiff">${pairs.map(([l, r]) => line(l, "old") + line(r, "next")).join("")}</div>` : rows.map((r) => `<div class="codeline ${r.type}"><span>${r.old ?? ""}</span><span>${r.next ?? ""}</span><pre>${highlight(r.text)}</pre></div>`).join("")) : empty("二进制文件或文件属性变更")}` : empty("此范围没有代码变更")}</section></div>`;
}
function bill(i, s) {
  const events = i.events.filter(
    (e) => e.input || e.output || e.kind === "usage",
  );
  const u = totals(events);
  return `<div class="read billing"><h2>Token 与上下文账单</h2><div class="billsummary">${[
    ["输入", u.input],
    ["缓存命中", u.cached],
    ["输出", u.output],
  ]
    .map(([k, v]) => `<div><small>${k} Token</small><b>${numeric(v)}</b></div>`)
    .join(
      "",
    )}</div><p>预估费用 $${u.cost.toFixed(4)} · 缓存节省 $${u.saved.toFixed(4)}（${i.project === "demo" ? "示例费率" : "按角色配置单价"}）</p><div class="tablescroll"><table><thead><tr>${["步骤 / 角色", "输入", "缓存", "输出", "耗时"].map((v) => "<th>" + v + "</th>").join("")}</tr></thead><tbody>${events.map((e) => `<tr><td>${h(i.template.steps[e.step]?.title)} · ${e.agent ? role(s.agents.find((a) => a.id === e.agent)) : "系统"}</td><td>${numeric(e.input || 0)}</td><td>${numeric(e.cached || 0)}</td><td>${numeric(e.output || 0)}</td><td>${e.duration || 0}s</td></tr>`).join("")}</tbody></table></div>${events.length ? "" : empty("暂无调用记录")}</div>`;
}
function artifactPanel(issue) {
  const names = Object.keys(issue.artifacts || {});
  return `<section class="artifact-panel" aria-label="任务产物">
    <h2>${ic("files")}任务产物 <span class="count">${names.length}</span></h2>
    ${names.length ? `<p>点击文件在 VS Code 中打开</p>
      <ul>${names.map((name) => `<li><button type="button" class="artifact-file" data-act="artifact" data-v="${h(name)}" title="在 VS Code 中打开 ${h(name)}">
        ${ic("file-code-2", 16)}<code>${h(name)}</code>${ic("arrow-up-right", 14)}</button></li>`).join("")}</ul>`
      : "<p>暂无产物。节点生成的文件会显示在这里。</p>"}
  </section>`;
}
export function taskInfo(i, s) {
  const subs = s.issues.filter((a) => a.parent === i.id);
  const direct = i.work_mode === "current_branch";
  const branchText = chip(i.branch || (direct ? "当前分支" : ""));
  const noticeText = direct
    ? i.path
      ? "直接操作当前分支 · " + i.path
      : i.workspace === "archived" || i.workspace === "cleaned"
        ? "任务已归档（当前分支代码已保留）"
        : i.workspace === "active"
          ? "示例项目 · 直接操作当前分支"
          : "启动后直接在项目当前分支操作（允许已有未提交改动）"
    : i.path ||
      (i.workspace === "cleaned"
        ? "工作区已归档"
        : i.workspace === "active"
          ? "示例工作区"
          : "启动后创建独立工作区");
  return `<section class="task-request"><div class="spread"><h2>${ic("messages-square")}任务需求</h2>${!["done", "cancelled"].includes(i.status) ? btn("editrequest", "编辑", "", "small") : ""}</div>
    <button type="button" class="request-preview" data-act="viewrequest" aria-label="查看完整任务需求">${h(i.request)}</button>
    ${btn("viewrequest", "查看全文", "", "small")}
    ${subs.length ? `<div class="task-children">${subs.map((v) => issueLink(v, chip(v.id) + " " + h(v.title))).join(" ")}</div>` : ""}</section>
    <section class="task-branch"><h2>${ic("git-branch", 15)}分支与工作区</h2>${branchText}<p>${h(noticeText)}</p></section>
    ${artifactPanel(i)}`;
}
function stream(i, s) {
  return `<div class="issue-stream"><div class="task-info-toggle">${btn("taskinfo", "任务信息", "panel-left", "small")}</div><div class="stream-layout"><div class="read stream-main">${conversation(i, s)}</div><aside class="task-sidebar" aria-label="任务信息">${taskInfo(i, s)}</aside></div></div>`;
}
export function issuePage(i, s, ui, diff) {
  const tabs = [
    ["stream", "执行流", "activity"],
    ["diff", "Code Diff", "code-2"],
    ["bill", "Token 账单", "cpu"],
  ];
  const direct = i.work_mode === "current_branch";
  return `<div class="issuehead"><div class="pagetitle"><div><div class="row">${chip(i.id)} ${badge(i.status)} <span class="mode-tag ${direct ? "direct" : ""}">${direct ? "当前分支" : "独立工作区"}</span></div><h1>${h(i.title)}</h1></div><div class="row">${["todo", "blocked"].includes(i.status) && !i.pending_question && !i.awaiting_reply ? btn("start", i.status === "todo" ? "开始执行" : "重试节点", "play", "primary") : ""}${s.jobs.includes(i.id) ? btn("stop", "暂停", "pause") : ""}${!["done", "cancelled"].includes(i.status) ? btn("closeissue", "关闭任务", "", "small") : i.status === "done" && i.workspace === "active" && !direct ? btn("closeissue", "清理工作区", "", "small") : ""}</div></div><div class="steprail">${i.template.steps.map((st,n)=>{
    const skipped=i.skipped?.[n];
    const passed=n<i.idx || i.status==="done";
    const state=skipped?"skipped":n===i.idx?"now":passed?"passed":"";
    const icon=skipped?"arrow-right":passed?"circle-check":st.type==="human_approval"?"octagon-pause":"circle-dot";
    return `<span class="${state}">${ic(icon,13)} ${n+1}. ${h(st.title)}${skipped?" · 已跳过":""}</span>`;
  }).join("")}</div><div class="tabs">${tabs.map(([k, t, icon]) => btn("tab", t, icon, ui.tab === k ? "active" : "", `data-v="${k}"`)).join("")}</div></div>${ui.tab === "bill" ? bill(i, s) : ui.tab === "diff" ? diffPanel(diff, ui) : stream(i, s)}`;
}
