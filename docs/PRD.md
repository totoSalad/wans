# 多 Harness / 多 Agent 研发编排工作台（暂定名：Wans）产品需求文档（PRD）

> **文档状态**：初稿（基于已确认核心方向撰写）
> **最后更新**：2026-12-05
> **适用范围**：产品设计、系统架构设计与 MVP 研发落地

---

## 1. 产品概述与设计目标

### 1.1 背景与定位

当前以 Multica 为代表的多 Agent 任务平台，在 **Issue 驱动、流式对话交互与看板协作** 方面体验优秀；以 AgentBridge 为代表的本地编排工具，则在 **分步 Workflow 编排** 上清晰直观。

本产品旨在打造一款 **本地优先（Local-First）的多 Harness / 多 Agent 研发编排工作台**：以本地 Daemon 为执行核心、Web / 桌面 GUI 为主交互界面（辅以 CLI 启动与运维），统一调度 `antigravity`、`codex`、`dsh`（deepseekharness）等底层编码 Harness，初期聚焦一条清晰可控的 **6 步标准研发 Workflow**（需求分析 → 审批 → 执行 → Code Review → 人工审批 → 合并代码+推送），跑通高质量研发闭环。

### 1.2 核心痛点与解决对照

产品保留 Multica 的看板/Issue 交互质感与分步 Workflow 编排清晰度，重点解决现有方案的 4 个核心痛点：

| 痛点维度 | 现有产品问题（以 Multica 为例） | 本产品解决方案 |
| :--- | :--- | :--- |
| **Token 消耗过大** | 各节点或子任务透传过多完整历史上下文，冗余 tool output 反复 prefill，成本高且易污染注意力。 | **默认节点间上下文隔离**：每次执行新开会话；按节点声明交接文件及可选的代码 Diff。 |
| **缺少代码 Diff 视图** | Issue 页面主要展示对话文本与执行状态，无法直观审查 Agent 对仓库的实际文件改动。 | **内置 Code Diff 工作区**：Issue 详情页原生提供相对基准分支的总 Diff、未提交改动、按 Commit 拆分 Diff 及行级代码对比，并与审批节点打通。 |
| **Workspace 缺乏清理闭环** | 任务结束后 worktree 与临时分支长期滞留本地，磁盘与分支列表持续膨胀。 | **生命周期自动清理**：Issue 完成/关闭时自动或一键回收对应 worktree 目录与本地临时分支（保留只读对话与 Diff 快照归档），并提供全局清理面板。 |
| **Git 脏 Commit 污染** | 编排器/harness 自动产生 `chore(agent): baseline...`、`uncommitted work from the local directory...` 等无意义快照提交及多余 Merge 记录。 | **零脏 Commit 原则**：彻底禁止编排器及 harness 自动快照 commit；仅允许编码 Agent 在独立分支内主动做规范的语义化 commit。 |

---

## 2. 核心领域模型与数据关系

### 2.1 实体关系模型

严格遵循以下层级与基数约束：

- `Project (代码仓库)` `1 -- n` `Issue`
- `Issue` `1 -- 1` `Workflow`（一个 Issue 从工作流模板中实例化一条独立的 Workflow，默认使用标准 6 步研发流，可自由增删或调整步骤）
- `Workflow` `1 -- n` `Node`
- `Node` `1 -- n` `Agent`（每个 Agent 节点有 **1 个主负责 Agent** 与 `0..n` 个协作 Agent，主负责 Agent 可驱动其他协作 Agent）
- `Agent` `1 -- 1` `Model`
- `Agent` `n -- 1` `Harness`（多个 Agent 角色可共用同一类底层 Harness，如均基于 `codex` 或 `dsh`，但绑定不同 Model 与人设）

```mermaid
erDiagram
    PROJECT ||--o{ ISSUE : "1..n"
    PROJECT {
        string id PK
        string name
        string repo_path "本地 Git 仓库绝对路径"
        string default_base_branch "默认基准分支 (如 main)"
        string worktree_root "worktree 存放根目录"
    }

    ISSUE ||--|| WORKFLOW : "1..1"
    ISSUE {
        string id PK
        string code "如 WANS-47"
        string project_id FK
        string title
        string user_request "任务需求描述"
        string status "todo | running | waiting_approval | blocked | done | cancelled"
        string priority
        string worktree_path "关联独立 worktree 路径"
        string branch_name "关联任务分支名"
        string base_branch "创建时的基准分支"
        string workspace_status "active | cleaned | orphan"
    }

    WORKFLOW ||--|{ NODE : "1..n"
    WORKFLOW {
        string id PK
        string issue_id FK
        string template_id "来源工作流模板 ID"
        string name
        int max_messages "默认消息/轮次上限"
        int current_node_index
    }

    NODE ||--|{ NODE_AGENT : "1..n"
    NODE {
        string id PK
        string workflow_id FK
        int step_order
        string title
        string node_type "agent | human_approval"
        string system_prompt "节点级系统提示词"
        string lead_agent_id FK "主负责 Agent (仅 agent 节点)"
        json inputs "依赖文件路径列表"
        json outputs "输出文件路径列表"
        boolean attach_git_diff "是否附带当前代码改动"
        int reject_target_step "被打回时回退的目标步骤序号"
        int max_loops "打回/自动返工最大轮次"
        int timeout_minutes "超时提醒阈值"
        string status "pending | running | waiting_approval | passed | rejected | failed"
    }

    NODE_AGENT {
        string node_id FK
        string agent_id FK
        string role_type "lead | collaborator"
    }

    AGENT ||--|| MODEL : "1..1"
    AGENT }o--|| HARNESS : "n..1"
    AGENT {
        string id PK
        string name "角色名称 (如 总控 / 方案军师 / 代码审查)"
        string harness_id FK "antigravity | codex | dsh"
        string model_id FK "精确模型标识"
        string system_prompt "角色级系统提示词"
        string permission_mode "read_only | workspace_write"
        json skills "专属 Skill 列表（含按需加载的工具/规范）"
        boolean is_builtin
    }

    HARNESS {
        string id PK
        string name "antigravity | codex | dsh"
        string cli_command
        boolean supports_session_resume
        boolean supports_readonly_mode
    }

    MODEL {
        string id PK
        string provider
        string model_name
        float input_price_per_1m
        float cached_input_price_per_1m
        float output_price_per_1m
    }
```

### 2.2 核心实体说明

#### Project（项目）
- 关联一个本地 Git 代码仓库路径（如 `/Users/you/code/wans`）。
- 维护默认基准分支（`main` / `master` / `develop`）、项目级自定义指令（如项目构建命令、测试规范，按需注入）及该项目下的所有 Issue。

#### Issue（任务）
- 用户发起研发任务的最小业务单元，支持创建子任务或关联父任务。
- 启动后自动为该 Issue 分配隔离的 Git Worktree 与任务分支，并驱动绑定的 Workflow 实例执行。

#### Workflow（工作流）
- **纯数据驱动，不写死步骤**：编排引擎完全读取数据库中的有序 `steps[]` 配置执行，支持自由增删步骤、调整顺序、新建与复制模板。
- **开箱内置默认流**：系统默认预置 1 套 **“标准 6 步研发流”**（需求分析 → 审批 → 执行 → Code Review → 人工审批 → 合并代码+推送），初期聚焦 `agent` 和 `human_approval` 两类节点，简单清晰且随时可自定义扩展。
- **Workflow Instance（工作流实例）**：Issue 启动时基于选定模板快照实例化，后续修改模板不影响正在运行中的 Issue。

#### Node（节点）
- 节点分为两类：`agent`（Agent 执行节点，如需求分析、执行、Code Review、合并代码+推送）和 `human_approval`（人工审批节点）。
- 每个 `agent` 节点必须指定 **1 个主负责 Agent（Lead Agent）**，并可配置 **0~N 个协作 Agent**；主负责 Agent 负责执行节点主任务并可按需驱动协作 Agent。
- 每个节点独立拥有 **节点系统提示词**、**依赖文件和输出文件**、**是否附带代码 Diff** 与 **打回目标步骤**。

#### Agent & Model & Harness
- **1 Agent = 1 Harness + 1 Model + 1 角色定义（均支持随时切换）**：在角色管理中，每个 Agent 绑定的 **Harness**（`antigravity` / `codex` / `dsh`）与 **Model** 均可随时按需切换（切换 Harness 时联动展示该 Harness 支持的可用模型列表）。
- 每轮执行记录实际使用的 Harness 和 Model。首次执行、打回、重试和临时提问均新开会话。
- 不同的 Agent 核心通过以下维度进行差异化配置：
  - **角色系统提示词（System Prompt）**：每个 Agent 拥有独立的系统提示词，定义身份、视角、输出格式与职责边界（如方案架构师、主程、代码审查官、文案交互顾问、Git 管家）。
  - **专属 Skills 集合**：每个 Agent 挂载各自专用的 Skill 列表（如代码审查清单、单测规范、前端交互设计规范、Git 提交规范等），按角色能力按需加载。
  - **所属 Harness 与绑定 Model**：指定底层执行器（`antigravity` / `codex` / `dsh`）及绑定的具体模型 ID，支持随时切换。
  - **文件权限策略**：只读（`read_only`，严禁改文件，适合方案评审与 Code Review） vs 可写（`workspace_write`，允许在当前 worktree 改代码并提交）。
  - **展示标识**：头像、主题色徽章与简称（用于流式对话区区分不同发言者）。

---

## 3. 核心业务流程与 Workflow 编排引擎

### 3.1 数据驱动编排与默认 6 步研发流

编排引擎完全基于有序步骤配置（`steps[]`）驱动，**不在代码中写死步骤数量或顺序**。用户可在界面上自由增删步骤、调整顺序或保存多套模板；系统开箱默认预置一套 **标准 6 步研发流**，兼顾自动化推进与关键节点人工把关：

```mermaid
flowchart LR
    S1["1. 需求分析<br/>(Agent · 只读)"] --> S2["2. 审批<br/>(人工拍板)"]
    S2 -- 通过 --> S3["3. 执行<br/>(Agent · 编码提交)"]
    S2 -- 打回修改 --> S1
    S3 --> S4["4. Code Review<br/>(Agent · 只读)"]
    S4 -- 审查通过 / 提交人工验收 --> S5["5. 人工审批<br/>(人工验收 Diff)"]
    S4 -. 可选: 自动打回修复 .-> S3
    S5 -- 通过 --> S6["6. 合并代码 + 推送<br/>(Git Agent · 处理冲突并推送)"]
    S5 -- 打回修改 --> S3
    S6 --> Done(["Daemon 清理 Worktree 与临时分支"])
```

各节点职责与流转规则如下：

| 步骤 | 节点名称 | 节点类型 | 权限与上下文策略 | 输入与产出 | 推进与打回规则 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **1** | 需求分析 | `agent` | Antigravity，只读，新会话 | 依赖文件无；输出 `需求文档.md` | 提交方案审批。 |
| **2** | 方案审批 | `human_approval` | 人工 | 审阅需求文档 | 通过进入执行，打回至需求分析并附批注。 |
| **3** | 执行 | `agent` | Antigravity，可写，新会话 | 依赖 `需求文档.md`；在任务分支实现代码，无额外交接文件 | 进入 Code Review。 |
| **4** | Code Review | `agent` | Codex，只读，新会话 | 依赖 `需求文档.md` 与当前代码 Diff；审查意见记录在执行流，无额外交接文件 | 提交人工验收，或按节点配置打回修复。 |
| **5** | 人工验收 | `human_approval` | 人工 | 审阅执行记录与代码 Diff | 通过进入交付，打回至执行并附批注。 |
| **6** | 合并代码与推送 | `agent` | dsh，可写，新会话 | 依赖文件无；无输出文件 | 检查任务分支，合并、推送、校验并清理工作区。 |

### 3.2 极简编排引擎实现方式

围绕上述数据驱动的节点配置，编排引擎无需复杂 DAG 调度器，仅由 **外层线性状态机 + 2 类节点执行器 + Daemon 清理钩子** 组成：

1. **外层状态机（Daemon Core）**：
   - 维护 `current_step (1..N)`、状态（`todo | running | waiting_approval | blocked | done | cancelled`）与全局消息预算，按当前 Workflow 实例快照中的 `steps[]` 推进。
   - 任何流式事件先追加写入本地 SQLite，再通过 SSE 推给前端，刷新页面或重启 Daemon 不丢状态。
2. **两类节点执行器（Node Runners）**：
   - **`AgentNodeRunner`**（服务第 1、3、4、6 步）：通过 `ContextCompiler` 按节点声明读取文件和 Diff，拉起主负责 Agent 的 Harness 进程，并在节点结束后验证并保存声明的交接文件。
     - **主 Agent 驱动协作 Agent**：通过内置轻量本地 MCP 工具（如 `delegate_agent(agent, task)`，或 CLI 命令兜底）暴露给当前节点配置的协作 Agent；协作 Agent 的流式回复同步渲染到 Issue 对话流中，且限制委派深度为 1，防止套娃。
   - **`ApprovalNodeRunner`**（服务第 2、5 步）：将 Workflow 挂起为 `waiting_approval`（不运行任何子进程），等待用户在前端点击 **通过**（推进 `step + 1`）或 **打回**（携带批注跳转至 `reject_target_step`）。
3. **Daemon 收尾清理钩子**：
   - 第 6 步 Git 管家 Agent 完成合并与推送并退出进程后，由 Daemon 在 worktree 外部校验远端已成功推送，再确定性执行 `git worktree remove` 与本地临时分支删除（避免 Agent 在 worktree 目录内自我删除导致路径异常）。
4. **人工评论插话（Ad-hoc 介入）**：
   - 在挂起、阻塞或节点间隙，用户可在对应阶段的输入框直接发消息（或 `@指定Agent`），在新会话内回答这次提问，不破坏当前流程指针。

### 3.3 节点级配置清单

用户在“工作流 / 模板”配置页可针对每个节点编辑以下参数（并可自由增删步骤或调整上下顺序）：

- **基础信息**：节点名称、节点类型（`agent` 或 `human_approval`）、节点系统提示词（给这一步的具体要求）。
- **角色指派**（仅 `agent` 节点）：主负责 Agent（1 个）、协作 Agent 列表（0..N 个）。
- **流转与上下文控制**：
  - 文件交接：逐节点配置依赖文件、输出文件和是否附带 Diff。
  - 打回目标步骤（如审批或审查被打回时退回第几步）。
  - 审查不通过时的默认动作（如 Code Review 节点）：直接转人工审批 / 先自动打回目标步修复（可配最大轮次）。
  - 是否附带当前代码改动（`git diff` 摘要或补丁）。
- **熔断与提醒**：节点超时提醒阈值、Workflow 级全局消息上限。

---

## 4. 多 Harness 适配与文件交接

### 4.1 统一 CLI Harness 适配层

系统通过本地 Daemon 管理子进程，抽象统一的 `HarnessAdapter` 接口，首批适配 **`antigravity`**、**`codex`**、**`dsh`（deepseekharness）**，后续可扩展其他 CLI 工具：

- **标准执行契约**：
  - `startSession(workspacePath, model, systemPrompt, userPrompt, permissionMode)`：在指定 worktree 目录下启动新会话。
  - `streamEvents()`：将不同 CLI 的 stdout / JSONL 事件流归一化为内部标准事件（`thinking`、`message_delta`、`tool_call`、`tool_result`、`usage`、`error`、`done`）。
  - `abort()`：优雅中止正在运行的子进程（支持单节点取消与全局“全部暂停”）。
- **只读与安全约束**：对于 `read_only` 权限的 Agent，Adapter 在启动参数层开启只读/沙盒标志；若底层 Harness 不支持硬只读，编排器在节点结束后执行 `git status` 检查，防止只读节点意外改动工作区。
- **用量采集**：统一提取并记录每次调用的 `input_tokens`、`cached_input_tokens`、`output_tokens`、`duration_ms` 与真实模型标识。

### 4.2 新会话与文件交接

同一任务的 Agent 在该项目的同一分支工作区内执行，每次调用都创建新会话。公共输入包括原始需求、角色与节点指令、仓库和任务分支信息。打回意见交给被打回的节点。对话记录保留在 Issue 中，下游按本步骤配置读取文件。

每个 Agent 节点可配置零至多个依赖文件和输出文件，以及是否附带当前代码 Diff。依赖从本任务已生成的交接文件或当前工作区内指定的相对路径读取。执行器负责把输出保存为任务文件，只读 Agent 也可以产出文档。缺少依赖或实际输出不符合约定时，节点进入阻塞状态。交接文件可在 Issue 详情中打开，随任务保留。

---

## 5. Workspace（Worktree）、Code Diff 与 Git 治理

### 5.1 隔离 Worktree 与分支管理

- 每个启动执行的 Issue 自动通过 `git worktree add` 在项目的专属工作区目录（如 `~/.wans/worktrees/<project>/<issue-code>`）创建独立工作副本，避免污染用户正在使用的主工作目录。
- 分支命名规范：`wans/<issue-code>-<slug>`（例如 `wans/wans-47-fix-login`），基于项目设置的 `base_branch`（或用户指定分支）检出。
- 同一 Issue 内的多个节点共享同一个 Worktree，按顺序（或单写多读约定）基于最新文件系统状态接力工作。

### 5.2 零脏 Commit 规范（彻底解决图 4 问题）

针对 Multica 自动插入 `chore(agent): baseline...`、`chore(agent): uncommitted work...` 等垃圾提交的问题，制定严格约束：

1. **禁止自动快照 Commit**：编排器 Daemon 及所有 Harness 适配层 **严禁** 自动执行 `git commit` 来做基线同步或保存中间状态。
2. **文件状态直接接力**：节点之间的代码状态直接通过 Worktree 磁盘文件传递；编排器通过 `git diff HEAD` 和 `git diff <base_branch>...HEAD` 实时获取增量变化，无需借助临时 commit。
3. **主目录不自动回写**：Worktree 永远独立运行，不反向向用户本地未提交的脏工作区做自动同步/快照。
4. **允许 Agent 自主规范提交**：编码类 Agent（`workspace_write`）在完成逻辑清晰的阶段性改动后，可根据系统提示词规范主动执行语义化 `git commit`（如遵循 Conventional Commits：`feat(...)`、`fix(...)`、`refactor(...)`）。

### 5.3 内置 Code Diff 视图

在 Issue 详情页提供原生 Code Diff 面板，无需切出到外部 IDE 即可完成代码审查：

- **多视角切换**：
  - **总变更（All Changes）**：`git diff <base_branch>...WORKTREE`（包含已提交 + 未提交的全部改动，真实反映该 Issue 的最终交付物）。
  - **工作区未提交（Uncommitted）**：仅查看当前尚未 commit 的改动。
  - **按 Commit 查看（Commits）**：列出任务分支上的语义化 commit 列表，支持单条查看与校验 Commit Message 规范性。
- **对比体验**：左侧变更文件树（标注 `A / M / D / R` 与增删行数 `+N / -M`），右侧支持 Unified 与 Split（双栏）代码高亮对比。
- **审批联动**：在处于 `waiting_approval` 的节点内，界面内联展示当前变更概览，并可一键跳转到 Code Diff Tab 逐行检查后再点“验收通过”。

### 5.4 任务完成、合并推送与 Workspace 清理闭环

1. **交付合并与推送（Workflow 第 6 步，由 Git 管家 Agent 执行）**：
   - 第 5 步人工验收通过后，Workflow 自动进入第 6 步“合并代码 + 推送”，由配置的 Git Agent 结合专属 Git Skill 执行：拉取目标分支最新代码、使用标准 `git merge` 将任务分支合入目标分支（保留分支内语义化 commit 历史，禁止使用 Squash Merge）、智能处理可能出现的代码冲突并做规范提交，最后执行 `git push` 推送至远端；
   - **安全红线**：Git Agent 严禁执行 `--force` 强推或生成自动快照脏 commit；若遇到跨模块高风险冲突无法安全自动解决，应立即中止并由状态机置为 `blocked`，保留现场交人工介入。
2. **自动/一键清理（由 Daemon 在第 6 步退出后执行）**：
   - 第 6 步 Git Agent 成功完成合并推送并退出后，Daemon 校验远端已成功更新，随后在 worktree 外部执行清理（或用户手动关闭/取消 Issue 时触发）：
     - 执行 `git worktree remove` 销毁磁盘工作目录；
     - 删除本地临时任务分支 `wans/<issue-code>-*`；
     - 将 Issue 的 `workspace_status` 标记为 `cleaned`，状态置为 `done`。
3. **防误删保护**：若用户手动关闭/取消任务时 Worktree 内仍存在未提交修改或未合入 `base_branch` 的 commit，执行删除前必须弹出二次确认（展示未合并改动警告，防止误删代码）。
4. **历史可追溯归档**：清理 Worktree 后，Issue 的全部对话流、结构化产出、Token 账单以及最后一次生成的 **静态 Diff 快照** 保留在本地数据库中，随时可只读回看。
5. **全局 Workspaces 管理页**：提供独立管理界面列出所有活跃与残留的 Worktree（显示路径、占用磁盘空间、关联 Issue 状态、是否含未合并改动），支持一键清理孤儿工作区。

---

## 6. 界面架构与交互设计（GUI + CLI）

产品采用 **本地 Web / 桌面 GUI 为主** 的交互形态，吸收 **图 1（Multica 看板）**、**图 2（AgentBridge 编排界面）** 与 **图 3（Multica Issue 详情）** 的布局优势，并通过 CLI 提供启动与快捷运维。

### 6.1 全局导航结构

结合用户指定的层级结构与参考图 2 的侧边栏布局：

- **左侧主导航栏**：
  - **概览**：全局正在运行的任务、待我拍板的审批队列、今日 Token 消耗与成本概览。
  - **对话（工作区树形目录）**：
    - **二级目录：项目列表**（显示各已接入的代码仓库名称及进行中 Issue 计数，支持 `+ 新建项目`）。
    - **三级目录（展开项目后）**：
      - **Dashboard**：该项目专属的看板与进度总览页（参考图 1）。
      - **Issue 列表 / Issue 详情**：点击任意 Issue 进入多 Agent 编排执行与流式对话页（参考图 3）。
  - **工作流 / 模板**：可视化 Workflow 编排器（完整保留图 2 三栏结构，开箱预置 1 套标准 6 步研发流，支持新建/复制模板与自由增删步骤）。
  - **角色**：Agent 角色库（管理每个 Agent 的系统提示词、专属 Skills、读写权限，支持随时切换绑定的 Harness 与 Model）。
  - **工作区**：所有项目关联的 Worktree 列表、分支状态与磁盘清理中心。
- **左下角全局状态栏**：显示本地 Daemon 运行状态（如“一切正常 · 本地运行中”）、当前活跃子进程数，以及 **“全部暂停”** 紧急熔断按钮。

### 6.2 核心页面设计

#### 页面 1：项目 Dashboard（参考图 1）
- **主体看板区**：按 Issue 状态分列展示（`待办`、`运行中`、`待审批/审核中`、`已阻塞`、`已完成`），支持拖拽或快捷筛选；卡片展示 `Issue 编号`、标题、当前所处 Workflow 步骤标签（1~6 步）、主负责 Agent 徽章与更新时间。
- **右侧项目信息与度量面板**：
  - 项目基础属性（仓库路径、默认分支）；
  - 状态分布与近期动态流。

#### 页面 2：Workflow 可视化编排页（参考图 2 三栏结构）
- **左栏（模板列表）**：展示已保存的 Workflow 模板（开箱预置 1 套“标准 6 步研发流”，显示步数、默认消息上限与步骤简述，支持新建与复制）。
- **中栏（可视化流程编排画布）**：
  - 顶部栏：模板名称、消息上限配置、“复制成新模板”、“+ 新建模板”、“用它发起任务...”。
  - 垂直步骤流卡片：按序展示各步骤（默认预置 6 步：`1. 需求分析` → `2. 审批` → `3. 执行` → `4. Code Review` → `5. 人工审批` → `6. 合并代码 + 推送`），每步清晰标出节点类型（`Agent 节点` / `★ 人工审批`）、主/协 Agent 胶囊、打回流向指示，并支持 `↑` `↓` `×` 调整顺序或删除。
  - 底部快速添加栏：`+ 在末尾加一步`（初期提供添加 `Agent 节点` 与 `★ 人工审批` 两种选项）。
- **右栏（当前步骤属性编辑器）**：实时编辑选中节点的名称、节点类型、系统提示词、主/协 Agent 指派、依赖文件与输出文件、是否附带代码 Diff、打回目标步骤及超时提醒。

#### 页面 3：Issue 详情与多 Agent 流式对话页（参考图 3 + 增强）
- **顶部 Header**：面包屑（`项目 > Issue 编号`）、Issue 标题、当前状态徽章、**当前激活的 Workflow 步骤进度条**（高亮显示已完成/进行中/待审批步骤）、操作按钮（重跑、关闭并清理 Workspace）。
- **核心 Tab 切换**：
  - **Tab 1：执行流（Workflow & 对话）**
    - **需求卡片**：展示 `User Request` 与子任务。
    - **Worktree 状态横幅**：明确告知当前隔离运行的仓库路径、分支名及是否含未提交改动。
    - **多 Agent 流式发言动态流**（主体核心区）：
      - 按 Workflow 步骤分组折叠/展开，清晰标识发言 Agent 的 **名称 + Harness 标签 + Model 标签 + 主/协角色定位**；
      - 每轮 Agent 回复独立显示头像、名称、运行详情入口和收起操作。运行详情按时间展示本轮模型输出和工具调用，支持搜索与筛选。
      - 审批节点（第 2 步方案审批、第 5 步人工验收）触发时，直接在流中插入 **内联审批决策卡片**（附带方案摘要或 Diff 摘要链接、“通过并推进”、“打回修改”及批注框）。
    - **阶段内输入框**：在对应阶段发表评论、提问或附加文本文件。Agent 要求澄清时暂停推进，用户回复后继续该阶段。
  - **Tab 2：Code Diff**
    - 展示当前 Worktree 的文件变更树、Commit 历史、行级 Diff 对比，以及一键合回/清理入口。
  - **Tab 3：Token 与上下文账单**
    - 按节点与 Agent 拆解输入 Token、Cache 命中 Token、输出 Token 与预估费用，直观验证上下文隔离的省流效果。

### 6.3 辅助 CLI 设计

定位为 GUI 的启动器与轻量运维伴侣：
- `wans start` / `wans ui`：启动本地 Daemon 并在浏览器（或桌面窗口）打开界面。
- `wans status`：在终端查看当前运行中的 Issue 与活跃子进程。
- `wans workspace list` / `wans workspace clean`：检查并清理孤儿 Worktree 与临时分支。

---

## 7. 非功能需求与可观测性

### 7.1 Token 与成本可观测性
- 所有节点调用均持久化记录 `input_tokens`、`cached_input_tokens`、`output_tokens`、调用耗时及换算费用。
- 支持在 **概览** 与 **Issue 账单 Tab** 查看“总消耗 vs Cache 节省估算”，帮助用户不断优化 Workflow 的节点拆分与文件交接。

### 7.2 并发、持久化与容错
- **并发执行**：由于每个 Issue 运行在独立的 Git Worktree 中，系统支持多个 Issue 并行跑 Workflow 而不互相锁死仓库；同时提供全局最大并发进程数配置，避免本机资源打满。
- **状态持久化**：使用本地数据库（如 SQLite）持久化项目、Issue、Workflow 实例、节点状态、流式日志与 Diff 归档；Daemon 重启后自动检测未完成的运行中任务，标记为可恢复/可重试状态。
- **异常熔断**：单节点超时或 Harness 进程异常退出时，自动暂停当前 Workflow 推进并进入 `blocked` 状态，保留现场 Worktree 与已输出日志，支持用户一键重试该节点。

### 7.3 本地优先与安全边界
- **零代码上云**：编排器本身完全运行在本地，不设中心化云端代码托管，直接复用用户本机已配置的 `antigravity`、`codex`、`dsh` CLI 认证与环境变量。
- **防误操作**：严格隔离只读节点与可写节点权限；清理含有未合入代码的 Worktree 时必须强校验确认。

---

## 8. 分期路线图与待确认事项

### 8.1 分期规划

| 阶段 | 目标与交付范围 |
| :--- | :--- |
| **Phase 1：MVP（跑通数据驱动 6 步工作流闭环）** | 1. 本地 Daemon + SQLite 存储 + Web GUI 基础框架（左侧导航、Issue 详情流式页、基础列表）。<br>2. 统一 Harness 适配层：打通 `antigravity`、`codex`、`dsh` 的新会话执行、系统提示词与 Skills 注入及流式输出解析。<br>3. 数据驱动编排引擎：由 `steps[]` 配置驱动，开箱预置 6 步标准流（含打回重跑、主 Agent 驱动协作 Agent、按节点传递文件与 Diff）。<br>4. Git 治理闭环：Worktree 自动创建、零脏 commit 约束、Code Diff 视图、第 6 步 Git Agent 合并推送与清理。 |
| **Phase 2：V1.0（可视化编排与可观测性完善）** | 1. 完整图 2 三栏 Workflow 可视化编排器（模板新建/复制、步骤自由增删调序）与 Agent 角色管理页（支持随时切换 Harness 与 Model、配置系统提示词与 Skills）。<br>2. 项目 Dashboard 看板、状态分布（参考图 1）。<br>3. Token / Cache 账单面板与全局 Workspaces 残留回收中心。 |
| **Phase 3：V1.5（按需扩展）** | 1. 桌面端打包（如 Tauri）与系统通知提醒（待审批/阻塞弹窗）。<br>2. 视实际需要再评估是否扩展并行对比等新节点类型。<br>3. 自定义 Harness 接入向导与 GitHub/GitLab PR 集成。 |

### 8.2 进入技术设计前待补充确认的问题

1. **`dsh`（deepseekharness）接口细节**：进入适配层开发前，需确认 `dsh` 本机 CLI 的具体启动参数、流式输出格式（JSONL / 纯文本）、是否支持指定 `--model`以及是否提供只读权限参数。
