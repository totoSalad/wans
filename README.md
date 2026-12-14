# Wans

Wans 是基于 Electron 的本地研发工作台。macOS 桌面版自带 Python Daemon、SQLite 和前端资源，双击应用即可启动。运行真实任务时，仍需本机的 Git 和已登录的编码 Harness。

## 打开桌面应用

在 Apple 芯片 Mac 上双击 `dist/mac-arm64/Wans.app`，也可以将它拖入「应用程序」。仓库中的 `./wans ui` 优先打开已构建的应用。首次启动提供示例项目。在「对话 → 接入项目」点击「选择文件夹」可以使用 macOS 原生选择器。

桌面版使用 `~/Library/Application Support/Wans/data/` 长期保存数据库和工作区。每次启动由 Electron 创建一个专用的本机服务，自动选择空闲端口。关闭窗口会隐藏到 Dock 并继续运行任务，按 ⌘Q 会停止调度，等待后台工作收尾后退出应用。窗口在后台时，进入待审批或阻塞状态的任务会触发系统通知，点击通知可打开对应任务。通知展示取决于 macOS 通知设置。

## 开发和打包

开发模式需要 Node.js 22.12+、npm 和 Python 3.9+。在项目目录运行：

```sh
npm ci
npm start
```

在 macOS 上构建当前 CPU 架构的应用：

```sh
# 可用 WANS_PYTHON 指定用于创建构建虚拟环境的 Python，例如 Homebrew Python 3.13
npm run dist:mac
```

构建会在 `build/` 创建 Python 虚拟环境，冻结后端，生成并校验本机 ad-hoc 签名的 .app。公开分发需要单独配置 Developer ID 签名和 Apple 公证。

## 浏览器与运维 CLI

`./wans start` 可以单独启动浏览器版服务，默认地址为 http://127.0.0.1:4388 ，默认数据目录为项目的 `.wans/`。`./wans status`、`./wans workspace list` 和 `./wans workspace clean ISSUE-ID` 连接这个服务，`--port` 可调整端口。桌面应用中通过「工作区」管理桌面任务。

## 使用

1. 首次启动提供 Wans 示例项目，可以体验审批、打回、Diff 和账单。示例项目使用模拟输出、用量与费率。
2. 在「对话 → 接入项目」选择已有本地 Git 仓库的根目录和基准分支。在「角色」设置实际可用的模型 ID、文件权限和计价。清空模型 ID 可使用 CLI 自身的默认模型。
3. 在项目看板新建任务，选择工作流模板与项目改动方式（「独立工作区（Worktree 新分支）」或「直接在当前分支操作（主仓库目录）」），打开任务后点击「开始执行」。实例保存模板快照。审批时可以先检查 Diff，再通过或填写打回意见。
4. 标准模板第 6 步由「Git 管家」负责代码提交与交付：默认先对当前需求完成语义化 `git commit`，随后停留在当前节点待命，等待用户确认是仅本地保留、推送当前分支，还是将本次需求的 commit 通过 `git cherry-pick` 逐个线性迁移到指定目标分支（不使用 `git merge`）。完成用户指示的操作后继续待命，由用户手动关闭流程：在「独立工作区」模式下关闭会删除 worktree 与临时分支；在「直接在当前分支操作」模式下关闭仅归档 Diff 快照，默认不删除分支。自定义模板也可仅执行分析或审查。
5. 在工作区页可检查并清理受管 worktree。CLI 可使用 `./wans workspace clean ISSUE-ID` 清理干净且已合入或已迁移的工作区。丢弃未提交或未迁移的内容需要在界面再次确认。

## 节点和交接文件

标准模板保留方案审批和人工验收。方案架构师使用 Antigravity 的 Orchestrator (Neon)（`gemini-pro-orchestrator-neon`）生成 `需求文档.md`，执行使用 Antigravity / `gemini-4-hydrogen-high` 读取需求文档并修改分支，审查使用 Codex / `gpt-6.2-astra` 读取需求文档和当前代码 Diff，Git 管家通过 dsh 按角色与节点提示词执行语义化提交及按用户确认的 `git cherry-pick` 线性迁移。后面三个 Agent 默认没有必交文件。

模板编辑器可逐节点设置依赖文件和输出文件，每行一个相对路径。每次调用（含打回、重试和提问）均新开会话，在该 Issue 的分支工作区运行。工作台优先读取本任务的同名产物，也可读取当前工作区中的 UTF-8 文件。文档由 Daemon 保存到数据目录的 `artifacts/`，可从 Issue 的「交接文件」打开，归档后仍可查看。审批意见会传给打回的节点。

Issue 执行流按阶段保留讨论。展开阶段即可留言；工作流挂起时也可以指定 Agent 就该阶段提问。Agent 在执行中需要用户确认时，当前节点等待回答，用户点击「回复并继续」后从该节点新开会话。每轮回复可单独收起，点击「运行详情」可按时间查看、搜索和筛选本轮模型输出及工具事件。历史记录仅显示当时已采集的数据。

## 工作流分流

「角色」和「工作流 / 模板」直接以平台配置目录 `config/defaults.json` 与 `config/prompts/*.md` 为准（支持运行期间实时热加载，无需重启；在界面中保存也会回写到这些文件）。任务、执行记录和流程快照保存在各自数据目录的 SQLite 中。

主 Agent 先输出给用户阅读的正文，末尾以两行独占的 `---system response---` 包住 JSON 对象。流程按其中显式返回的 `jump` 推进。`{}` 或没有跳转的正常回复会停在当前节点，用户可在该阶段「回复并继续」。工作台仅校验指令、目标和必交产物。末节点以最后的 idx + 1 表示完成。旧配置使用的跳步 CLI 和 JSON 交付仍可读取；顺序推进也需要显式 jump。

默认方案架构师在正文说明规模、理由、置信度和最多三个待确认问题。由角色根据本地提示词判断：置信度达到 0.8 且没有待确认问题时，在目标存在的情况下请求 idx + 2；其余情况返回空系统块。该规则对大、小需求都适用。

有输出文件的主节点获得本轮专用的 `wans artifact write <端点> <文件名>` 命令。可通过标准输入传入完整 UTF-8 正文，也可用文件工具写入本轮草稿目录的同名文件，再在命令末尾加 `--draft` 提交。工作台在命令成功时保存版本、更新任务产物面板并记录生成或修改。端点只接受本轮声明的文件，轮次结束即关闭。各 Harness 的终端权限适用于该命令。

## 执行器

- Codex 使用 `codex exec --json`，Antigravity 使用 `agy --print --output-format stream-json`，DeepSeek Harness 使用 `dsh --profile headless --json`。查找顺序为系统 PATH、用户的 `~/.local/bin`。真实任务会使用对应 CLI 的本地认证，并可能产生模型费用。
- 本机 dsh 适配使用 headless 的 `--permission-mode` 与模型配置 patch。工作流的每轮输出、Agent 角色、配置模型、Token 和交付摘要写入本地 SQLite，通过 SSE 更新界面。
- 方案架构师默认使用内置的 `prd` 技能，按需求规模生成可验收目标或完整 PRD。角色优先使用任务仓库中的 `.agents/skills/<名称>/SKILL.md`。协作角色由主 Agent 按需指派，委派深度限制为一层。全局暂停会中止执行中的 Harness。
