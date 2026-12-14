export const h = (v) =>
  String(v ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
export const ic = (name, size = 16) =>
  `<svg class="icon" width="${size}" height="${size}" aria-hidden="true"><use href="/icons.svg#${name}"></use></svg>`;
export const states = {
  todo: ["待办", "circle-dashed"],
  running: ["运行中", "circle-dot"],
  waiting_approval: ["待审批", "octagon-pause"],
  blocked: ["已阻塞", "circle-alert"],
  done: ["已完成", "circle-check"],
  cancelled: ["已关闭", "circle-pause"],
};
export const badge = (s) =>
  `<span class="badge ${s}">${ic(states[s][1], 13)}${states[s][0]}</span>`;
export const chip = (t) => `<code>${h(t)}</code>`;
export const btn = (action, label, icon = "", cls = "", attr = "") =>
  `<button type="button" class="btn ${cls}" data-act="${h(action)}" ${attr}>${icon ? ic(icon, 15) : ""}${h(label)}</button>`;
export const iconBtn = (action, label, icon, attr = "") =>
  `<button type="button" class="iconbtn" data-act="${action}" aria-label="${h(label)}" title="${h(label)}" ${attr}>${ic(icon)}</button>`;
export const opt = (v, label, current) =>
  `<option value="${h(v)}" ${v === current ? "selected" : ""}>${h(label)}</option>`;
export const field = (label, control) =>
  `<label class="field"><span>${label}</span>${control}</label>`;
export const txt = (name, value = "", required = false, place = "") =>
  `<input name="${name}" value="${h(value)}" ${required ? "required" : ""} placeholder="${h(place)}">`;
export const area = (name, value = "", required = false) =>
  `<textarea rows="3" name="${name}" ${required ? "required" : ""}>${h(value)}</textarea>`;
export const numeric = (n) =>
  Intl.NumberFormat("en", {
    notation: n >= 10000 ? "compact" : "standard",
    maximumFractionDigits: 1,
  }).format(n);
export const relative = (d) => {
  const mins = Math.max(0, Math.floor((Date.now() - new Date(d)) / 60000));
  return mins === 0
    ? "刚刚"
    : mins < 60
      ? mins + " 分钟前"
      : mins < 1440
        ? Math.floor(mins / 60) + " 小时前"
        : Math.floor(mins / 1440) + " 天前";
};
export const time = (d) =>
  new Date(d).toLocaleTimeString("zh-CN", {
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
export const empty = (t) =>
  `<div class="empty">${ic("inbox", 24)}<span>${h(t)}</span></div>`;
const builtInAvatars = new Set(["reviewer", "engineer", "planner", "git"]);

export function avatar(a, preview) {
  const builtin = builtInAvatars.has(a.id) ? `/avatar-${a.id}.webp` : "";
  const custom = a.avatar_version
    ? "/api/avatar?" + new URLSearchParams({ id: a.id, v: a.avatar_version })
    : "";
  const src = preview ?? (custom || builtin);
  return src
    ? `<img class="avatar" src="${h(src)}" alt="" width="20" height="20">`
    : `<span class="avatar initial" aria-hidden="true">${h(Array.from(a.name || "新")[0])}</span>`;
}

export const role = (a, prefix = "") =>
  a
    ? `<span class="role">${avatar(a)}<span>${h(prefix + a.name)}</span></span>`
    : '<span class="muted">人工审批</span>';

export function roleSelect(
  attributes,
  agents,
  current,
  placeholder,
  prefix = "",
) {
  const options = agents
    .map(
      (a) =>
        `<option value="${h(a.id)}" ${a.id === current ? "selected" : ""}>${role(a, prefix)}</option>`,
    )
    .join("");
  return `<select class="role-select" ${attributes}><button type="button"><selectedcontent></selectedcontent></button>${placeholder ? opt("", placeholder, current) : ""}${options}</select>`;
}
export const dateKey = (d) => new Date(d).toLocaleDateString("sv-SE");
export const totals = (events) =>
  events.reduce(
    (acc, e) => {
      for (const k of Object.keys(acc)) acc[k] += Number(e[k]) || 0;
      return acc;
    },
    { input: 0, cached: 0, output: 0, cost: 0, saved: 0 },
  );
export const issueLink = (i, body, cls = "") =>
  `<a class="${cls}" href="#issue/${encodeURIComponent(i.id)}">${body}</a>`;
export const stepOf = (i) =>
  i.template.steps[Math.min(i.idx, i.template.steps.length - 1)];
export function table(issues, agents) {
  return issues.length
    ? `<div class="tablescroll"><table><thead><tr><th>任务</th><th>状态</th><th>当前步骤</th><th>负责人</th><th>更新时间</th></tr></thead><tbody>${issues.map((i) => `<tr data-link="issue/${h(i.id)}"><td>${issueLink(i, `${chip(i.id)}${i.work_mode === "current_branch" ? '<span class="mode-tag direct">当前分支</span>' : ""} <strong>${h(i.title)}</strong>`, "taskname")}</td><td>${badge(i.status)}</td><td><span class="stepnum">${i.idx + 1}/${i.template.steps.length}</span> ${h(stepOf(i).title)}</td><td>${role(agents.find((a) => a.id === stepOf(i).agent))}</td><td class="muted">${relative(i.updated)}</td></tr>`).join("")}</tbody></table></div>`
    : empty("没有符合条件的任务");
}
export function trend(issues, days = 7) {
  const dates = Array.from({ length: days }, (_, i) => {
    let d = new Date();
    d.setDate(d.getDate() - days + i + 1);
    return dateKey(d);
  });
  const counts = dates.map(
    (day) => issues.filter((i) => dateKey(i.created) === day).length,
  );
  const done = dates.map(
    (day) =>
      issues.filter((i) => i.status === "done" && dateKey(i.updated) === day)
        .length,
  );
  const max = Math.max(...counts, ...done, 2),
    top = Math.ceil(max / 2) * 2;
  const x = (i) => 26 + (i * 252) / (days - 1),
    y = (v) => 87 - (v / top) * 73;
  const points = (a) => a.map((v, i) => x(i) + "," + y(v)).join(" ");
  return `<div class="legend"><span><i></i>新建任务</span><span><i class="light"></i>已完成</span></div><svg class="chart" viewBox="0 0 290 110" role="img" aria-label="最近 ${days} 天任务趋势，新建 ${counts.join("、")}，完成 ${done.join("、")}">${[0, 1, 2].map((i) => `<line x1="26" y1="${y((i * top) / 2)}" x2="278" y2="${y((i * top) / 2)}"/><text x="5" y="${y((i * top) / 2) + 3}">${(i * top) / 2}</text>`).join("")}<polyline class="series secondary" points="${points(done)}"/><polyline class="series" points="${points(counts)}"/>${dates.map((d, i) => `<circle cx="${x(i)}" cy="${y(counts[i])}" r="2.4"><title>${d} · 新建 ${counts[i]} · 完成 ${done[i]}</title></circle>${days === 7 || i % 3 === 0 || i === days - 1 ? `<text text-anchor="middle" x="${x(i)}" y="106">${d.slice(5).replace("-", "/")}</text>` : ""}`).join("")}</svg>`;
}
