---
name: Wans
description: Linear-inspired light minimalist multi-harness Agent orchestration workbench combining Multica's crisp structural restraint with AgentBridge's low-saturation workflow and role semantics.
colors:
  primary: "#18181b"
  primary-hover: "#27272a"
  primary-text: "#ffffff"
  canvas: "#ffffff"
  surface-subtle: "#f9fafb"
  surface-muted: "#f4f4f5"
  surface-hover: "#f1f1f3"
  surface-active: "#ececef"
  border-hairline: "#e4e4e7"
  border-strong: "#d4d4d8"
  ink-primary: "#18181b"
  ink-secondary: "#52525b"
  ink-muted: "#71717a"
  ink-subtle: "#a1a1aa"
  status-active: "#16a34a"
  status-done: "#2563eb"
  status-blocked: "#dc2626"
  status-warning: "#d97706"
  status-daemon-bg: "#ecfdf5"
  status-daemon-text: "#047857"
  approval-accent: "#6d28d9"
  approval-bg: "#f5f3ff"
  approval-border: "#ddd6fe"
  role-lead-bg: "#fef2f2"
  role-lead-text: "#b91c1c"
  role-advisor-bg: "#f3e8ff"
  role-advisor-text: "#6b21a8"
  role-review-bg: "#ecfdf5"
  role-review-text: "#047857"
  role-git-bg: "#eff6ff"
  role-git-text: "#1d4ed8"
  diff-add-bg: "#ecfdf5"
  diff-add-text: "#15803d"
  diff-del-bg: "#fef2f2"
  diff-del-text: "#b91c1c"
typography:
  display:
    fontFamily: "Inter, -apple-system, BlinkMacSystemFont, 'PingFang SC', 'Hiragino Sans GB', 'Microsoft YaHei', sans-serif"
    fontSize: "1.25rem"
    fontWeight: 600
    lineHeight: 1.35
    letterSpacing: "-0.02em"
  headline:
    fontFamily: "Inter, -apple-system, BlinkMacSystemFont, 'PingFang SC', 'Hiragino Sans GB', 'Microsoft YaHei', sans-serif"
    fontSize: "0.9375rem"
    fontWeight: 600
    lineHeight: 1.4
    letterSpacing: "-0.01em"
  title:
    fontFamily: "Inter, -apple-system, BlinkMacSystemFont, 'PingFang SC', 'Hiragino Sans GB', 'Microsoft YaHei', sans-serif"
    fontSize: "0.875rem"
    fontWeight: 600
    lineHeight: 1.45
    letterSpacing: "-0.005em"
  body:
    fontFamily: "Inter, -apple-system, BlinkMacSystemFont, 'PingFang SC', 'Hiragino Sans GB', 'Microsoft YaHei', sans-serif"
    fontSize: "0.875rem"
    fontWeight: 400
    lineHeight: 1.6
    letterSpacing: "0em"
  ui-compact:
    fontFamily: "Inter, -apple-system, BlinkMacSystemFont, 'PingFang SC', 'Hiragino Sans GB', 'Microsoft YaHei', sans-serif"
    fontSize: "0.8125rem"
    fontWeight: 500
    lineHeight: 1.4
    letterSpacing: "0em"
  label:
    fontFamily: "Inter, -apple-system, BlinkMacSystemFont, 'PingFang SC', 'Hiragino Sans GB', 'Microsoft YaHei', sans-serif"
    fontSize: "0.75rem"
    fontWeight: 500
    lineHeight: 1.35
    letterSpacing: "0.01em"
  mono-code:
    fontFamily: "'JetBrains Mono', 'SF Mono', Menlo, Monaco, Consolas, monospace"
    fontSize: "0.75rem"
    fontWeight: 500
    lineHeight: 1.45
    letterSpacing: "0em"
rounded:
  xs: "4px"
  sm: "6px"
  md: "8px"
  lg: "10px"
  pill: "9999px"
spacing:
  xs: "4px"
  sm: "8px"
  md: "12px"
  lg: "16px"
  xl: "24px"
  2xl: "32px"
components:
  button-primary:
    backgroundColor: "{colors.primary}"
    textColor: "{colors.primary-text}"
    typography: "{typography.ui-compact}"
    rounded: "{rounded.sm}"
    padding: "6px 12px"
    height: "32px"
  button-primary-hover:
    backgroundColor: "{colors.primary-hover}"
  button-secondary:
    backgroundColor: "{colors.canvas}"
    textColor: "{colors.ink-primary}"
    typography: "{typography.ui-compact}"
    rounded: "{rounded.sm}"
    padding: "6px 12px"
    height: "32px"
  button-ghost:
    backgroundColor: "transparent"
    textColor: "{colors.ink-secondary}"
    typography: "{typography.ui-compact}"
    rounded: "{rounded.sm}"
    padding: "6px 10px"
    height: "30px"
  card-default:
    backgroundColor: "{colors.canvas}"
    textColor: "{colors.ink-primary}"
    rounded: "{rounded.md}"
    padding: "12px 14px"
  card-approval:
    backgroundColor: "{colors.approval-bg}"
    textColor: "{colors.ink-primary}"
    rounded: "{rounded.md}"
    padding: "14px 16px"
  input-default:
    backgroundColor: "{colors.canvas}"
    textColor: "{colors.ink-primary}"
    typography: "{typography.body}"
    rounded: "{rounded.md}"
    padding: "8px 12px"
    height: "36px"
  chip-code:
    backgroundColor: "{colors.surface-muted}"
    textColor: "{colors.ink-primary}"
    typography: "{typography.mono-code}"
    rounded: "{rounded.xs}"
    padding: "1px 6px"
  role-identity:
    backgroundColor: "transparent"
    textColor: "{colors.ink-secondary}"
    typography: "{typography.label}"
    avatarSize: "20px"
    gap: "6px"
  nav-item:
    backgroundColor: "transparent"
    textColor: "{colors.ink-secondary}"
    typography: "{typography.ui-compact}"
    rounded: "{rounded.sm}"
    padding: "5px 8px"
    height: "30px"
  nav-item-active:
    backgroundColor: "{colors.surface-active}"
    textColor: "{colors.ink-primary}"
---

# Design System: Wans

## Overview

**Creative North Star: "Precision Quiet Workbench"**

Wans 是一个本地优先（Local-First）的多 Harness / 多 Agent 研发编排工作台，服务于高频、长时间专注的代码研发与流程审批场景（Operate 模式）。整体视觉取法 **Linear Light / Vercel Geist / Notion** 的现代极简工程工具美学：以高纯度冷中性灰白画布为绝对基底，依靠 `1px` 极细分割线与精确字阶建立秩序，将色彩克制地留给状态微图标、角色头像与人工审批卡。

在骨架之上，系统融合 **Multica 的看板与文档式 Issue 详情流** 以及 **AgentBridge 的分步流程编排语义**：左侧栏保持紧凑高密度以容纳项目树与 Issue 列表；主工作区（尤其是 Issue 流式对话流）保持充分的阅读留白；Workflow 编排页与审批卡片通过低饱和色彩快速区分“Agent 自动执行步”与“需要人拍板的门控步”。

**Key Characteristics:**
- **95/5 极简中性比例**：95% 区域由纯白、浅冷灰与炭黑文字构成，仅 5% 面积使用低饱和语义点缀色。
- **零厚重阴影的细线边界**：以极淡灰底差和 `1px` hairline border 划分面板与卡片，不滥用大阴影、渐变或毛玻璃。
- **利落小圆角与工程排版**：主体采用 `6px ~ 8px` 小圆角，结合 `13px ~ 14px` 无衬线正文与 `12px` 等宽代码徽章。
- **流程语义一眼可辨**：普通 Agent 节点保持素净白底，人工审批（`human_approval`）节点使用淡紫底色高亮，确保“该停下来拍板”的节点绝不被忽略。

## Colors

调色板基于 Zinc 冷中性灰体系构建，确保多 Agent 流式长文本、代码 Diff 和高密度看板在浅色环境下长时间阅读不刺眼、信息焦点清晰。

### Primary
- **Obsidian Ink (`primary`)**：用于主行动按钮（如“+ 新建任务”、“通过并推进”、“用它发起任务”）、当前选中态文字与关键标题，提供最强的工程聚焦感。
- **Obsidian Hover (`primary-hover`)**：主按钮悬停反馈，轻微提亮一阶以保持克制。
- **Pure White (`primary-text`)**：主按钮反白文字。

### Neutral
- **Pure Canvas (`canvas`)**：主阅读区、看板卡片、编辑器画布与输入框的默认背景色，保证代码与正文最大可读性。
- **Subtle Sidebar (`surface-subtle`)**：左侧主导航栏、项目 Dashboard 看板列底色及次级工作区背景，与纯白卡片形成温和的层级分离。
- **Muted Chip (`surface-muted`)**：Inline 代码徽章、Worktree 提示横幅、折叠式工具执行块及次级分组背景。
- **Hover / Active Wash (`surface-hover`, `surface-active`)**：导航条目、下拉菜单及列表项的悬停与选中底色。
- **Hairline Border (`border-hairline`, `border-strong`)**：全局分栏分割线、卡片边框与按钮描边；`border-strong` 仅用于输入框聚焦前、选中步骤卡片高亮框及关键分隔。
- **Ink Hierarchy (`ink-primary` → `ink-secondary` → `ink-muted` → `ink-subtle`)**：分别承担正文/标题、辅助说明、元数据（更新时间/耗时/Token）、占位符与禁用文本。

### Semantic & Role Pills
- **微状态色（`status-active` / `status-done` / `status-blocked` / `status-warning`）**：仅用于 12px~14px 状态圆点/图标、进度条及左侧全局 Daemon 状态卡（`status-daemon-bg` / `status-daemon-text`），禁止大面积铺色。
- **人工审批高亮（`approval-accent` / `approval-bg` / `approval-border`）**：专属于 `human_approval` 步骤卡片与 Issue 流中的内联审批决策卡，一眼提示用户介入拍板。
- **角色标识**：头像和名字并列展示，卡片上的流程阶段使用浅灰底色。
- **Code Diff 语义色（`diff-add-*` / `diff-del-*`）**：专用于 Code Diff 视图与变更统计 `+N / -M`，采用低对比度浅绿与浅红底色，确保代码语法高亮依然清晰。

### Named Rules
**The 95/5 Quiet Canvas Rule.** 任何完整视口中，中性灰白与炭黑文字必须占 95% 以上面积；禁止使用大面积彩色渐变背景或全彩标题栏。

**The Micro-Semantic Accent Rule.** 状态色（绿/蓝/红/琥珀）严格限制在状态图标、1px 边框、小徽章或进度条内；唯有 `human_approval` 节点允许使用极浅紫底色（`approval-bg`）做整卡语义提示。

## Typography

**Body & UI Font:** `Inter`搭配 `-apple-system, BlinkMacSystemFont, "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif`
**Mono Font:** `"JetBrains Mono", "SF Mono", Menlo, Monaco, Consolas, monospace`

**Character:** 中英文混排紧凑利落、层级靠字重与灰阶而非超大字号拉开；所有数字指标、Token 账单、耗时与行号强制开启 `font-variant-numeric: tabular-nums` 等宽对齐。

### Hierarchy
- **Display** (`600`, `20px / 1.25rem`, `line-height: 1.35`, `letter-spacing: -0.02em`)：Issue 详情页大标题、项目 Dashboard 主标题。
- **Headline** (`600`, `15px / 0.9375rem`, `line-height: 1.4`, `letter-spacing: -0.01em`)：页面分区标题、Workflow 画布主标题、右侧属性栏标题。
- **Title** (`600`, `14px / 0.875rem`, `line-height: 1.45`)：看板列标题、Workflow 步骤标题、Issue 流中每个步骤分组头。
- **Body** (`400`, `14px / 0.875rem`, `line-height: 1.6`)：Issue `User Request` 正文、Agent 流式回复内容（Markdown 正文最大阅读行宽建议控制在 `65ch ~ 75ch`）。
- **UI Compact** (`500`, `13px / 0.8125rem`, `line-height: 1.4`)：左侧导航条目、看板卡片标题、按钮、表单标签、Tab 切换项。
- **Label** (`500`, `12px / 0.75rem`, `line-height: 1.35`, `letter-spacing: 0.01em`)：Issue 编号（`WANS-47`）、更新时间、Harness/Model 标签、角色名与元数据。
- **Mono Code** (`500`, `12px / 0.75rem`, `line-height: 1.45`)：分支名（`wans/wans-47-fix-login`）、Commit Hash（`7c6760136`）、文件路径、Code Diff 代码行与 Token 数值。

### Named Rules
**The Inline Code Chip Rule.** 凡是出现在正文或元数据中的 Git 分支名、Commit Hash、Issue 编号、CLI 命令、文件名，一律使用 `mono-code` 配合 `surface-muted` 底色与 `4px` 圆角渲染为行内代码块。

## Layout

整体采用 **固定左侧高密度导航栏 + 自适应主工作区** 的桌面工具骨架（桌面端默认宽度 `>= 1280px`），各页面按任务场景采用不同密度：

1. **左侧主导航栏（固定 `232px` 宽，可折叠）**
   - 背景为 `surface-subtle`，右侧 `1px solid border-hairline` 分割。
   - 一级菜单（`概览`、`对话`、`工作流 / 模板`、`角色`、`工作区`）采用 `30px` 紧凑行高；`对话` 展开二级**项目列表**，项目下展开三级 **Dashboard** 与 **Issue 列表**（支持长标题单行截断 `truncate` 并保留右侧计数）。
   - 左下角固定 **Daemon 运行状态卡**：极浅绿底（`status-daemon-bg`）展示本地运行状态与活跃子进程数，内置紧凑型 **“全部暂停”** 熔断按钮。
2. **项目 Dashboard 页（参考图 1）**
   - 主体为横向可滚动看板区（列间距 `12px`，列内卡片间距 `8px`，列头含微状态图标 + 列名 + 数量）。
   - 右侧固定 `300px ~ 320px` 项目属性与度量面板（`1px` 左边框分隔），垂直排布：基础属性列表（2 列对齐）、状态分布与近期动态。
3. **Workflow 可视化编排页（参考图 2 三栏布局）**
   - **左栏（`240px`）**：模板列表（初期内置“标准 6 步研发流”，支持新建与复制）。
   - **中栏（自适应画布，内边距 `24px 32px`）**：垂直居中步骤卡片流（卡片间距 `12px`，中间由细竖线与小箭头连接），底部附 `+ 在末尾加一步` 虚线框区域。
   - **右栏（`320px`）**：当前选中步骤的属性编辑器，字段采用垂直紧凑表单（间距 `12px`）。
4. **Issue 详情页（参考图 3 + 增强）**
   - 顶部固定 Sticky Header：面包屑、Issue 标题、状态徽章、**6 步 Workflow 紧凑进度条**、以及快捷操作按钮（重跑、清理 Workspace）。
   - **Tab 1（执行流）**：采用 Notion 式宽松居中布局（内容区 `max-width: 820px`，水平居中，左右留白），自上而下依次为：`User Request` 需求卡 → Worktree 状态横幅 → 按步骤分组的消息卡（含本阶段输入框与审批操作）。
   - **Tab 2（Code Diff）**：切换为 **全宽布局**（取消 `820px` 限宽），左侧 `260px` 变更文件树 + Commit 列表，右侧自适应 Unified / Split 双栏代码对比区。

## Elevation & Depth

本系统采用 **极简扁平 + 细线分层（Flat with Hairline Borders）** 策略，不使用拟物厚阴影或深色背板：

- **静止层级**：完全依赖背景色微差（`surface-subtle` vs `canvas`）与 `1px solid border-hairline` 区分区域，阴影为 `none`。
- **交互浮起层级**：
  - 看板卡片 / Workflow 步骤卡微阴影：`0 1px 2px rgba(24, 24, 27, 0.04)`；选中或悬停边框由 `border-hairline` 切换为 `border-strong` 或 `ink-primary`。
  - 下拉菜单、Popover、Modal 弹层：`0 4px 16px rgba(24, 24, 27, 0.08), 0 0 0 1px #e4e4e7`。
  - 内联审批卡：`0 2px 8px rgba(24, 24, 27, 0.04)`，确保在长流式滚动中保持清晰边界。

### Named Rules
**The Flat-By-Default Rule.** 面板、列表、侧边栏在静止状态下禁止使用阴影；只有浮层（Dropdown/Dialog）、被拖拽的卡片才允许使用轻量阴影。

## Shapes

- **利落小圆角哲学**：全局以 `6px`（按钮、导航项、小控件）和 `8px`（看板卡片、步骤卡片、输入框、审批卡、横幅）为核心圆角，保持精密开发工具的克制轮廓。
- **微徽章与胶囊**：行内代码块与小型计数 Badge 使用 `4px`（`xs`）微圆角；Harness/Model 标签使用 `9999px`（`pill`）全圆角以便在纯文字流中一眼剥离。
- **1px 描边统一**：所有描边统一使用 `1px` 实线（`border-hairline`），仅“+ 在末尾加一步”的占位添加区使用 `1px dashed border-strong` 虚线框表达“待添加”语义。

## Components

### Buttons
- **Shape:** 小圆角（`6px`），高度 `30px ~ 32px`，水平内边距 `12px`，微动效 `transition: background-color 120ms ease, border-color 120ms ease`。
- **Primary:** 炭黑底（`primary`）+ 纯白字（`primary-text`），悬停提亮至 `primary-hover`；单页内同时只保留 1~2 个高优先级主按钮（如“用它发起任务”、“通过并推进”）。
- **Secondary / Outline:** 纯白底（`canvas`）+ `1px solid border-hairline` + 主文字色，悬停底色变为 `surface-hover`（用于“复制成新模板”、“重跑”、“查看 Diff”）。
- **Ghost / Danger-Text:** 透明底，悬停浮出 `surface-hover`；删除/打回/全部暂停等危险操作平时保持描边或浅灰，仅在文字或悬停时呈现 `status-blocked` 红色以防视觉噪音。

### Inputs & Comment Composer
- **Style:** 纯白底、`1px solid border-hairline`、`8px` 圆角，占位符使用 `ink-subtle`。
- **Focus:** 边框变为 `ink-primary` 并附带极淡外环 `0 0 0 2px rgba(24, 24, 27, 0.08)`。
- **阶段评论框**：多行自适应文本框，内嵌 `@Agent` 提及触发器、附件图标与右侧紧凑型发送按钮（`primary` 小方圆按钮）。

### Sidebar Navigation
- **Style:** 紧凑树形结构，行高 `30px`，图标 `15px` 线性风格（统一使用 Lucide Icons `strokeWidth={1.75}`）。
- **Active State:** 背景填充 `surface-active`，文字加粗至 `500/600` 并切换为 `ink-primary`。
- **Project Tree:** 项目节点可折叠；展开后固定先列 `Dashboard`，再列近期活跃的 `Issue` 项，每个 Issue 前缀微状态圆点（进行中绿、阻塞红、待办空心灰圈、完成蓝勾）。

### Kanban Cards（项目 Dashboard）
- **Corner Style:** `8px` 圆角，白底，`1px solid border-hairline`，内边距 `12px 14px`。
- **Structure:** 严格三段式，避免信息过载：
  1. 顶部元数据行：左侧等宽 `Issue 编号`（如 `WANS-38`）+ 右侧当前所处 Workflow 步骤微标签（如 `4/6 CR`）；
  2. 中部标题：最多 2 行，使用 `ui-compact`（`13px`, `500`）；
  3. 底部信息行：左侧主负责 Agent 圆形头像与名字 + 右侧相对更新时间（`12px`, `ink-subtle`）。

### Workflow Step Cards（流程编排页，参考图 2）
- **普通 Agent 节点（`agent`）**：白底 `canvas` + `1px solid border-hairline`（选中编辑态为 `1.5px solid ink-primary`），内部展示：序号 + 节点名 + 节点类型标签 + 主负责及协作 Agent 的头像与名字+ 执行器与「新会话」提示。右侧提供小号 `↑` `↓` `×` 图标按钮。
- **人工审批节点（`human_approval`）**：底色固定为极浅紫 `approval-bg`，边框 `1px solid approval-border`，标题前缀 `★` 与 `等你拍板` 紫字徽章，下方一行说明审核对象与打回目标步（如“通过 → 执行 · 打回 → 退回第 1 步”）。

### Agent Role & Harness / Model Pills
- **角色头像与名字**：常规头像为 20px 圆形，名字使用中性文字色和透明背景；角色库使用 34px 头像。自定义角色缺少图片时显示名字首字。
- **Harness / Model Badge:** 紧凑型浅灰描边徽章（`surface-muted` 底 + `border-hairline` 框 + `mono-code` 字体），紧跟在角色名旁，例如 `codex · gpt-5-codex` 或 `dsh · deepseek-chat`，确保用户随时清楚当前发言由哪个 Harness 与模型产出。

### Worktree Notice Banner（参考图 3）
- **Style:** 浅灰底 `surface-subtle` + `1px solid border-hairline` + `8px` 圆角，左侧带 Git 分支微图标，文字 `12px` `ink-muted`，路径与分支名使用行内 `chip-code` 高亮，清晰告知独立 Worktree 隔离状态与清理规则。

### Agent Stream Timeline & Collapsible Tool Execution
- **分组容器**：按 Workflow 步骤（`1. 需求分析`、`3. 执行`、`4. Code Review`、`6. 合并推送`）组织对话块，顶部展示步骤状态、主 Agent 与总耗时/Token 统计。
- **Agent 消息卡**：白底细边框，每轮回复独立收起。模型标识、耗时与工具信息放在运行详情中。
- **单次运行详情**：消息头展示 Agent 头像、名字、运行详情与折叠箭头。详情以模型和工具时间轴、可搜索和筛选的事件清单呈现当前运行。旧记录显示已采集的信息。
- **内联审批决策卡**：Workflow 停在 `waiting_approval` 时，在流末尾插入淡紫描边（`approval-border`）决策卡：展示方案摘要或变更文件统计 + “跳转到 Code Diff” 快捷链 + 打回批注输入框 + “打回修改”与“通过并推进”按钮。

### Code Diff Viewer
- **Layout:** 左栏文件变更树（展示 `A / M / D / R` 单字母徽章与等宽 `+N / -M` 统计），顶部切换条提供 `总变更 (All)` / `未提交 (Uncommitted)` / `按 Commit` 及 `Unified / Split` 视图切换。
- **Code Lines:** 行号列右对齐且禁用文本选中（`user-select: none`），增删行分别使用 `diff-add-bg` 与 `diff-del-bg` 全行底色，保留清晰的代码语法高亮。

## Do's and Don'ts

### Do:
- **Do** 严格遵守 95/5 中性灰白比例，让多 Agent 发言正文、代码 Diff 和状态微图标成为视觉焦点。
- **Do** 统一使用 `1px solid #e4e4e7` 细线分割面板与卡片，保持“The Flat-By-Default Rule”。
- **Do** 将所有 Git 分支名、Commit Hash、Issue 编号与路径渲染为等宽 `chip-code` 徽章，所有统计数字开启 `tabular-nums`。
- **Do** 把 Agent 的 tool call 过程默认折叠为单行摘要条，只让最终分析、方案、Review 结论和关键状态直接呈现在主对话流中。
- **Do** 用极浅紫（`#f5f3ff`）清晰区分 `human_approval` 人工拍板节点与常规自动节点。

### Don't:
- **Don't** 使用彩色渐变背景、霓虹发光效果、玻璃拟态（backdrop-blur 卡片堆砌）或厚重的 `box-shadow`。
- **Don't** 使用大于 `10px` 的卡片圆角，避免整体气质偏离精密开发工具滑向消费级社交软件。
- **Don't** 在 Issue 对话流中默认全展开成百上千行的文件读取日志或命令行输出，这会直接摧毁流式对话的可读性。
- **Don't** 把 Harness/Model 标签做成高饱和实心亮色块（如纯红/纯蓝大块背景），低饱和浅底深字才耐看。
- **Don't** 在未留出全宽空间的情况下强行把 Split 双栏 Code Diff 塞进 `820px` 窄文档流中。
