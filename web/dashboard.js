import {
  h,
  ic,
  btn,
  badge,
  states,
  chip,
  empty,
  role,
  roleSelect,
  relative,
  numeric,
  totals,
  stepOf,
  dateKey,
  issueLink,
  table,
  trend,
  opt,
} from "./ui.js";
const heading = (icon, title, aside = "") =>
  `<div class="panelhead"><h2>${ic(icon, 17)}${title}</h2>${aside}</div>`;
const sorted = (list) =>
  [...list].sort((a, b) => b.updated.localeCompare(a.updated));
export const smallSteps = (i) =>
  `<span class="tracks" title="${h(stepOf(i).title)}">${i.template.steps.map((_, n) => `<i class="${i.skipped?.[n] ? "skipped" : n < i.idx ? "filled" : n === i.idx ? "current" : ""}"></i>`).join("")}</span>`;
function metric(label, value, icon, detail, cls = "") {
  return `<div class="metric"><div class="metriclabel">${ic(icon, 15)}${label}</div><strong>${value}</strong><div class="metricnote">${cls ? '<i class="dot ' + cls + '"></i>' : ""}${detail}</div></div>`;
}
export function overview(s, ui) {
  const sample =
    ui.homeScope === "demo" ||
    (!ui.homeScope && !s.projects.some((p) => !p.demo));
  const all = sorted(s.issues.filter((i) => (i.project === "demo") === sample)),
    pending = all.filter((i) => i.status === "waiting_approval"),
    running = all.filter((i) => i.status === "running"),
    blocked = all.filter((i) => i.status === "blocked");
  const priced = sample || s.agents.some(a => a.priced ?? a.priceIn != null);
  const usage = totals(
    all
      .flatMap((i) => i.events)
      .filter((e) => dateKey(e.at) === dateKey(new Date())),
  );
  const filtered = all.filter(
    (i) =>
      (!ui.filter || i.status === ui.filter) &&
      (!ui.query ||
        (i.title + i.id).toLowerCase().includes(ui.query.toLowerCase())),
  );
  return `<div class="pagehome overview"><div class="pagetitle"><div><h1>工作台概览</h1><p>${ic("calendar-days", 14)}${new Date().toLocaleDateString("zh-CN", { year: "numeric", month: "long", day: "numeric", weekday: "long" })} <span>·</span> ${s.projects.length > 1 ? `<select id="homeScope" aria-label="概览数据范围">${opt("demo", "示例项目", sample ? "demo" : "real")}${opt("real", "本地项目", sample ? "demo" : "real")}</select>` : "示例项目"}</p></div>${btn("newissue", "新建任务", "plus", "primary")}</div>
 <section class="metrics">${metric("运行中任务", running.length, "activity", "分布在 " + new Set(running.map((i) => i.project)).size + " 个项目", "green")}${metric("待我审批", pending.length, "git-pull-request", "等待人工决策", "purple")}${metric("已阻塞任务", blocked.length, "circle-alert", "需要检查执行现场", "red")}${metric("今日 Token", numeric(usage.input + usage.output), "cpu", "缓存 " + numeric(usage.cached) + " · " + (priced || usage.cost ? (sample ? "示例 $" : "预估 $") + usage.cost.toFixed(4) : "单价未配置"))}</section>
 <div class="overviewgrid"><section class="panel approvals">${heading("git-pull-request", "审批队列", '<span class="count">' + pending.length + "</span>" + (pending.length > 3 ? btn("approvals", "查看全部", "arrow-right", "ghost small queueall") : ""))}${
   pending.length
     ? pending
         .slice(0, 3)
         .map((i) =>
           issueLink(
             i,
             `<span class="gateicon">${ic("git-pull-request", 18)}</span><span class="approvaltext"><span class="approvalmeta">${chip(i.id)}<span class="gate">${h(stepOf(i).title)}</span></span><strong>${h(i.title)}</strong><small>${smallSteps(i)} 第 ${i.idx + 1} / ${i.template.steps.length} 步</small></span><span class="reviewlink">去审批 ${ic("arrow-right", 13)}</span>`,
             "approvalrow",
           ),
         )
         .join("")
     : empty("当前没有待审批的任务")
 }</section>
 <section class="panel trendpanel">${heading("activity", "任务趋势", `<select class="quietselect" id="period" aria-label="趋势周期">${opt(7, "近 7 天", ui.days)}${opt(14, "近 14 天", ui.days)}</select>`)}<div class="trendbody">${trend(all, ui.days)}</div></section></div>
 <section class="recent"><div class="sectionhead"><h2>近期任务 <span class="count">${all.length}</span></h2><div class="row">${btn("search", "搜索", "search", "small")}<select id="filter" aria-label="筛选任务状态">${opt("", "全部状态", ui.filter)}${Object.entries(
   states,
 )
   .map(([k, v]) => opt(k, v[0], ui.filter))
   .join(
     "",
   )}</select></div></div>${ui.query ? `<div class="queryline">搜索「${h(ui.query)}」 ${btn("clearquery", "清除")}</div>` : ""}${table(filtered, s.agents)}</section></div>`;
}
export function board(s, p, ui) {
  const all = sorted(s.issues.filter((i) => i.project === p.id));
  const start = new Date();
  start.setHours(0, 0, 0, 0);
  start.setDate(start.getDate() - ui.boardDays + 1);
  const list = all.filter(
    (i) =>
      (!ui.boardDays || Date.parse(i.updated) >= start.getTime()) &&
      (!ui.filter || i.status === ui.filter) &&
      (!ui.agent || stepOf(i).agent === ui.agent),
  );
  const columns = Object.keys(states).filter(
    (k) => k !== "cancelled" || all.some((i) => i.status === k),
  );
  return `<div class="boardpage"><div class="boardmain"><div class="pagetitle"><div><h1>${h(p.name)} <span class="weak">/</span> 项目看板</h1><p>${ic("git-branch", 14)}${chip(p.base)} ${p.demo ? "示例项目" : "本地项目"}</p></div>${btn("newissue", "新建任务", "plus", "primary")}</div><div class="boardtools"><div class="seg">${btn("kanban", "看板", "columns-3", !ui.list ? "on" : "")}${btn("list", "列表", "list", ui.list ? "on" : "")}</div><div class="boardfilters"><select id="boarddays" aria-label="按任务更新时间筛选" title="按任务更新时间筛选">${opt(0, "全部时间", ui.boardDays)}${opt(7, "最近 7 天", ui.boardDays)}${opt(14, "最近 14 天", ui.boardDays)}</select>${roleSelect('id="agentfilter" aria-label="筛选负责人"', s.agents, ui.agent, "全部负责人")}</div></div>
 ${
   ui.list
     ? table(list, s.agents)
     : `<div class="kanban">${columns
         .map(
           (k) =>
             `<section class="column"><div class="colhead">${badge(k)} <span class="count">${list.filter((i) => i.status === k).length}</span></div>${
               list
                 .filter((i) => i.status === k)
                 .map((i) =>
                   issueLink(
                     i,
                     `<span class="spread"><span class="row">${chip(i.id)}${i.work_mode === "current_branch" ? '<span class="mode-tag direct">当前分支</span>' : ""}</span><span class="subtle">第 ${i.idx + 1}/${i.template.steps.length} 步</span></span><strong>${h(i.title)}</strong><span class="cardstage"><span>${i.status === "todo" ? "起始阶段" : i.status === "cancelled" ? "关闭时阶段" : "流程阶段"}</span><b>${h(stepOf(i).title)}</b></span><span class="spread">${role(s.agents.find((a) => a.id === stepOf(i).agent))}<small>${relative(i.updated)}</small></span>`,
                     "kcard",
                   ),
                 )
                 .join("") || '<p class="coldash">暂无任务</p>'
             }</section>`,
         )
         .join("")}</div>`
 }</div>
 <aside class="inspector"><h2>项目属性</h2><dl><dt>仓库</dt><dd>${chip(p.repo)}</dd><dt>基准分支</dt><dd>${chip(p.base)}</dd></dl><hr><h2>状态分布</h2>${columns.map((k) => `<div class="spread distribution">${badge(k)}<b>${all.filter((i) => i.status === k).length}</b></div>`).join("")}<hr><h2>近期动态</h2>${all
   .slice(0, 4)
   .map((i) =>
     issueLink(
       i,
       `${chip(i.id)} ${h(i.title)} <small>${relative(i.updated)}</small>`,
       "activityentry",
     ),
   )
   .join("")}</aside></div>`;
}
