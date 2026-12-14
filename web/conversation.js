import { h, ic, btn, chip, role, roleSelect, time, numeric } from "./ui.js";
import { markdown } from "./markdown.js";

// Old databases have individual messages but no durable turn identifiers.
export function stageRecords(issue, step) {
  const records = [],
    runs = new Map();
  issue.events.forEach((event, index) => {
    if (event.kind === "decision" && event.target === step && event.step > step) {
      records.push({event: {...event, kind: "rework"}});
    }
    if (event.step !== step || event.kind === "handoff") return;
    if (event.run_id) {
      let run = runs.get(event.run_id);
      if (!run) {
        run = { key: event.run_id, first: event, events: [] };
        runs.set(run.key, run);
        records.push(run);
      }
      run.events.push(event);
    } else if (
      event.agent &&
      ["message", "delta", "tool", "usage"].includes(event.kind)
    ) {
      records.push({
        key: "old-" + index,
        first: event,
        events: [event],
        legacy: true,
      });
    } else {
      records.push({ event });
    }
  });
  return records;
}

function displayText(raw) {
  const marker = raw.search(/^---system response---[ \t]*\r?$/m);
  if (marker >= 0) return raw.slice(0,marker).trimEnd();
  try {
    const obj = JSON.parse(raw.trim().replace(/^```json\s*|\s*```$/g, ""));
    if (obj.jump && !obj.artifacts) return "请求跳转至 "+String(obj.jump.idx ?? obj.jump.to)+(obj.jump.reason?" · "+obj.jump.reason:"");
    if (typeof obj.question === "string") return obj.question;
    if (obj.artifacts && typeof obj.artifacts === "object")
      return "交付文件：" + Object.keys(obj.artifacts).join("、");
  } catch {
    /* Ordinary messages are plain text. */
  }
  return raw;
}
function messageCard(run, agents, active, canRetry) {
  const last = run.events.findLast((e) =>
    ["run_end", "run_error", "message"].includes(e.kind),
  );
  const body = last
    ? last.text
    : run.events
        .filter((e) => e.kind === "delta")
        .map((e) => e.text)
        .join("") ||
      (run.legacy ? run.first.text : active ? "正在执行…" : "本轮执行已中断");
  return `<details class="message-card" data-message="${h(run.key)}" open><summary>${role(agents.find((a) => a.id === run.first.agent))}${run.first.role === "collaborator" ? '<small class="collab-tag">协作</small>' : ""}
    <button type="button" class="run-link" data-act="rundetails" data-v="${h(run.key)}" data-step="${run.first.step}">${ic("activity", 14)}运行详情</button>
    <button type="button" class="retry-link" data-act="retrymessage" data-v="${h(run.key)}" ${canRetry ? "" : "disabled"} title="使用本轮原输入重试">${ic("refresh-cw", 14)}重试</button>
    <span class="message-chevron" title="展开或收起消息">${ic("chevron-down", 15)}</span></summary>
    <div class="markdown${last?.kind === "run_error" ? " minus" : ""}">${markdown(displayText(body))}</div></details>`;
}

function stageComposer(issue, state, step) {
  if (["done", "cancelled"].includes(issue.status)) return "";
  const question =
    issue.pending_question?.step === step ? issue.pending_question : null;
  const canAsk =
    ["blocked", "waiting_approval"].includes(issue.status) &&
    !state.jobs.includes(issue.id);
  const turn = step === issue.idx ? issue.awaiting_reply : "";
  const target = question || turn
    ? `<span class="reply-label">回复 ${h(state.agents.find((a) => a.id === issue.template.steps[step].agent)?.name || "Agent")}</span>`
    : canAsk
      ? roleSelect(
          'name="agent" aria-label="提问对象"',
          state.agents,
          "",
          "普通评论",
          "@",
        )
      : "<small>阶段评论</small>";
  const tag = h(issue.template.steps[step].title);
  return `<form class="composer" id="stage-comment-${step}" data-step="${step}" data-turn="${h(turn || "")}" data-question="${h(question?.id || "")}">
    ${question ? '<p class="question-prompt">等待你回答</p>' : ""}
    <textarea name="text" rows="2" required aria-label="${tag}回复" placeholder="${turn ? "回复当前角色，继续本节点…" : question ? "回答这个问题，继续当前阶段…" : "在「" + tag + "」留言…"}"></textarea>
    <div class="spread"><div class="row">${target}<label class="filelabel" title="附加文本文件">${ic("paperclip", 15)}<input type="file" class="stage-attach" accept="text/*,.md,.json,.log,.js,.py,.ts" aria-label="附加文本文件"></label></div>
    <button class="btn primary">${ic("send", 14)}${question || turn ? "回复并继续" : "发送"}</button></div></form>`;
}
export function conversation(issue, state) {
  return issue.template.steps
    .map((step, n) => {
      const records = stageRecords(issue, n);
      const decision = n === issue.idx && issue.status === "waiting_approval";
      return `<details class="stepgroup" data-group="${n}" ${n === issue.idx || n === issue.idx - 1 ? "open" : ""}>
      <summary>${ic("chevron-right", 14)} <span class="stepcount">${n + 1}</span> ${h(step.title)} ${issue.skipped?.[n] ? '<small class="skipped-tag">已跳过</small>' : n < issue.idx ? ic("circle-check", 14) : ""}${issue.pending_question?.step === n ? "<small>待回答</small>" : ""}</summary>
      ${records
        .map((record) => {
          if (!record.event)
            return messageCard(
              record,
              state.agents,
              state.jobs.includes(issue.id),
              !state.jobs.includes(issue.id) && !state.paused && !["done", "cancelled"].includes(issue.status),
            );
          const e = record.event;
          if (!["comment", "answer", "decision", "rework", "delegate"].includes(e.kind) &&
              !(step.type === "human_approval" && e.kind === "message")) return "";
          if (e.kind === "delegate") {
            const fromAgent =
              state.agents.find((a) => a.id === e.from_agent)?.name ||
              e.from_agent ||
              "主节点";
            const toAgent =
              state.agents.find((a) => a.id === e.to_agent)?.name ||
              e.to_agent ||
              "协作者";
            return `<article class="stage-note delegate-note"><div><b>委派协作 · ${h(fromAgent)} → ${h(toAgent)}（第 ${Number(e.round || 1)} 轮）</b> <time>${time(e.at)}</time></div><div class="markdown">${markdown(e.text)}</div></article>`;
          }
          const author = ["comment", "answer"].includes(e.kind)
            ? "你"
            : e.kind === "decision" ||
                (step.type === "human_approval" && e.kind === "message")
              ? "人工审批"
              : "工作流";
          return `<article class="stage-note"><div><b>${e.kind === "rework" ? "打回意见" : author}</b> <time>${time(e.at)}</time></div><div class="markdown${e.kind === "error" ? " minus" : ""}">${markdown(e.text)}</div></article>`;
        })
        .join("")}
      ${
        decision
          ? `<section class="decision"><h2>${ic("git-pull-request")}等待${h(step.title)}</h2>
        ${btn("tab", "查看 Code Diff", "code-2", "ghost", 'data-v="diff"')}
        <textarea id="note" data-step="${n}" rows="2" aria-label="审批批注" placeholder="填写审批批注（打回时必填）"></textarea>
        <div class="end">${btn("reject", "打回修改")}${btn("approve", "通过并推进", "check", "primary")}</div></section>`
          : ""
      }
      ${stageComposer(issue, state, n)}</details>`;
    })
    .join("");
}

function clock(ms) {
  if (ms == null) return "—";
  const sec = ms / 1000;
  return sec >= 60
    ? Math.floor(sec / 60) + "m " + Math.floor(sec % 60) + "s"
    : Number(sec.toFixed(1)) + "s";
}
function trace(run) {
  const rows = [],
    calls = new Map();
  for (const e of run.events) {
    if (e.kind === "tool_start" || e.kind === "tool") {
      const previous = e.call_id && calls.get(e.call_id);
      if (previous && e.kind === "tool") {
        previous.end = e.elapsed_ms;
        previous.text += e.text ? "\n" + e.text : "";
        calls.delete(e.call_id);
      } else {
        const row = {
          type: "tool",
          title: e.tool_name || "工具调用",
          text: e.text,
          at: e.elapsed_ms,
        };
        if (e.call_id && e.kind === "tool_start") calls.set(e.call_id, row);
        rows.push(row);
      }
    } else if (["message", "delta", "run_error", "run_end"].includes(e.kind)) {
      const last = rows.at(-1);
      if (e.kind === "delta" && last?.delta) {
        last.text += e.text;
        continue;
      }
      if (e.kind === "message" && last?.delta && e.text.startsWith(last.text)) {
        last.text = e.text;
        last.delta = false;
        continue;
      }
      if (e.kind === "run_end" && last?.text === e.text) continue;
      rows.push({
        type: e.kind === "run_error" ? "error" : "model",
        title: e.kind === "run_error" ? "执行错误" : "模型",
        text: e.text,
        at: e.elapsed_ms,
        delta: e.kind === "delta",
      });
    }
  }
  return rows;
}
export function runDetail(run, agents, query = "", filter = "all") {
  const rows = trace(run),
    usage =
      run.events.find((e) => e.kind === "usage") ||
      run.events.find((e) => e.input != null) ||
      run.first;
  const finish = run.events.find((e) =>
    ["run_end", "run_error"].includes(e.kind),
  );
  const extent =
    finish?.elapsed_ms ??
    run.events.at(-1)?.elapsed_ms ??
    (usage.duration != null ? usage.duration * 1000 : null);
  const scale = Math.max(1, extent || 0);
  const pct = (ms) => Math.max(0, Math.min(100, (100 * ms) / scale));
  const tools = rows.filter((r) => r.type === "tool");
  const timed =
    !!finish &&
    !run.legacy &&
    tools.every((r) => r.at != null && r.end != null);
  // Concurrent tool calls occupy a single interval on the elapsed-time axis.
  const intervals = [];
  for (const r of tools
    .filter((r) => r.end != null)
    .sort((a, b) => a.at - b.at)) {
    const last = intervals.at(-1);
    if (last && r.at <= last[1]) last[1] = Math.max(last[1], r.end);
    else intervals.push([r.at, r.end]);
  }
  const toolMs = intervals.reduce((sum, [start, end]) => sum + end - start, 0);
  const segments = (type, start, end, label) =>
    `<i class="${type}" style="left:${Math.min(99.5, pct(start))}%;width:${pct(end - start)}%" title="${h(label)} · ${clock(start)}"></i>`;
  const lanes = ["model", "tool"]
    .map((type) => {
      let bars = "";
      if (type === "model" && timed) {
        let cursor = 0;
        for (const [start, end] of intervals) {
          if (start > cursor)
            bars += segments(type, cursor, start, "模型侧（估算）");
          cursor = end;
        }
        if (extent > cursor)
          bars += segments(type, cursor, extent, "模型侧（估算）");
      } else {
        bars = rows
          .filter((r) => r.type === type && r.at != null)
          .map((r) => segments(type, r.at, r.end ?? r.at, r.title))
          .join("");
      }
      const duration = type === "tool" ? toolMs : Math.max(0, extent - toolMs);
      return `<div class="trace-lane"><span>${type === "model" ? "模型" : "工具"}</span><small>${timed ? clock(duration) : "—"}</small><div>${bars}</div></div>`;
    })
    .join("");
  const visible = rows.filter(
    (r) =>
      (filter === "all" || r.type === filter) &&
      (r.title + r.text).toLowerCase().includes(query.toLowerCase()),
  );
  const list = visible
    .map(
      (
        r,
      ) => `<details class="trace-entry"><summary><time>${r.at == null ? "—" : "+" + clock(r.at)}</time>
    ${ic(r.type === "tool" ? "square-terminal" : r.type === "error" ? "circle-alert" : "bot", 15)}
    <span>${h(r.type === "tool" ? r.title + "  " + r.text : r.text)}</span><small>${r.end != null && r.at != null ? clock(r.end - r.at) : ""}</small></summary><pre>${h(r.text)}</pre></details>`,
    )
    .join("");
  return {
    header: `<div class="trace-meta">${run.first.sample ? "<small>示例运行</small>" : ""}${role(agents.find((a) => a.id === run.first.agent))} ${chip([run.first.harness, run.first.model].filter(Boolean).join(" · ") || "未记录模型")} <small>${time(run.first.at)} · ${finish || run.legacy ? "耗时" : "已记录"} ${clock(extent)}</small>
      ${usage.input != null ? `<small>${numeric((usage.input || 0) + (usage.output || 0))} Token</small>` : ""}</div>
    <div class="trace-chart"><div class="trace-axis"><span>0s</span><span>${clock(extent == null ? null : extent / 2)}</span><span>${clock(extent)}</span></div>${lanes}
    ${run.legacy ? "<small>历史记录未采集分段时间</small>" : timed ? "<small>模型侧时间按非工具区间估算，含准备和等待。</small>" : "<small>时间轴标出已记录的事件。</small>"}</div>`,
    list: list || '<p class="trace-empty">没有匹配的运行步骤</p>',
    count: visible.length,
  };
}
