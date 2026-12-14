const { app, BrowserWindow, dialog, ipcMain, Menu, Notification, session } = require("electron");
const { spawn } = require("node:child_process");
const { randomBytes } = require("node:crypto");
const { createInterface } = require("node:readline");
const os = require("node:os");
const path = require("node:path");

let window;
let daemon;
let origin;
let quitting = false;

function environment() {
  const home = os.homedir();
  // Finder supplies a shorter PATH than an interactive shell.
  const dirs = [process.env.PATH, path.join(home, ".local/bin"), path.join(home, ".n/bin"),
    path.join(home, ".volta/bin"), "/opt/homebrew/bin", "/usr/local/bin", "/usr/bin", "/bin"];
  return { ...process.env, PATH: dirs.filter(Boolean).join(path.delimiter), PYTHONUNBUFFERED: "1" };
}

function startDaemon(token) {
  const root = app.getAppPath();
  const data = path.join(app.getPath("userData"), "data");
  const command = app.isPackaged ? path.join(process.resourcesPath, "daemon", "wans-daemon")
    : (process.env.WANS_PYTHON || "python3");
  const args = app.isPackaged ? [data] : ["-m", "wans_app.desktop", data];
  const child = spawn(command, args, {
    cwd: app.isPackaged ? process.resourcesPath : root,
    env: environment(), stdio: ["pipe", "pipe", "pipe"],
  });
  daemon = child;
  child.stdin.on("error", () => {}); // A failed spawn is reported by the child.
  child.stdin.write(token + "\n");
  let diagnostics = "";
  child.stderr.on("data", (chunk) => { diagnostics = (diagnostics + chunk).slice(-2500); });

  return new Promise((resolve, reject) => {
    let ready = false;
    const timer = setTimeout(() => reject(new Error("本地服务启动超时")), 30000);
    const lines = createInterface({ input: child.stdout });
    lines.on("line", (line) => {
      const match = /^Wans  (http:\/\/127\.0\.0\.1:\d+)$/.exec(line);
      if (!match || ready) return;
      ready = true;
      clearTimeout(timer);
      resolve(match[1]);
    });
    child.once("error", (err) => { clearTimeout(timer); reject(err); });
    child.once("close", () => {
      clearTimeout(timer);
      if (daemon === child) daemon = null;
      if (quitting) { app.quit(); return; }
      const err = new Error(diagnostics.trim() || "本地服务已退出，请重新打开 Wans。");
      if (ready) fail(err);
      else reject(err);
    });
  });
}

function fail(error) {
  if (quitting) return;
  dialog.showErrorBox("Wans 无法继续运行", error.message);
  app.quit();
}

function showWindow() {
  if (!window || window.isDestroyed()) return;
  if (window.isMinimized()) window.restore();
  window.show();
  window.focus();
}

function trusted(event) {
  const frame = event.senderFrame;
  return window && event.sender === window.webContents && frame &&
    frame === window.webContents.mainFrame && new URL(frame.url).origin === origin;
}

async function launch() {
  const token = randomBytes(32).toString("hex");
  origin = await startDaemon(token);
  if (quitting) return;
  const privateSession = session.fromPartition("wans-desktop", { cache: false });
  privateSession.webRequest.onBeforeSendHeaders((details, callback) => {
    if (new URL(details.url).origin !== origin) return callback({ cancel: true });
    details.requestHeaders["X-Wans-Desktop"] = token;
    callback({ requestHeaders: details.requestHeaders });
  });
  privateSession.setPermissionRequestHandler((_contents, _permission, callback) => callback(false));
  window = new BrowserWindow({
    title: "Wans", width: 1440, height: 940, minWidth: 760, minHeight: 520,
    backgroundColor: "#ffffff", show: false,
    webPreferences: { session: privateSession, preload: path.join(__dirname, "preload.cjs"),
      nodeIntegration: false, contextIsolation: true, sandbox: true, webviewTag: false },
  });
  window.webContents.setWindowOpenHandler(() => ({ action: "deny" }));
  window.webContents.on("will-navigate", (event, target) => {
    if (new URL(target).origin !== origin) event.preventDefault();
  });
  window.on("close", (event) => {
    if (process.platform === "darwin" && !quitting) {
      event.preventDefault();
      window.hide();
    }
  });
  window.once("ready-to-show", showWindow);
  await window.loadURL(origin);
}

function setup() {
  app.setName("Wans");
  Menu.setApplicationMenu(Menu.buildFromTemplate([
    { label: "Wans", submenu: [{ role: "about", label: "关于 Wans" }, { type: "separator" },
      { role: "hide", label: "隐藏 Wans" }, { role: "quit", label: "退出 Wans" }] },
    { label: "编辑", submenu: [{ role: "undo", label: "撤销" }, { role: "redo", label: "重做" },
      { type: "separator" }, { role: "cut", label: "剪切" }, { role: "copy", label: "复制" },
      { role: "paste", label: "粘贴" }, { role: "selectAll", label: "全选" }] },
    { label: "窗口", submenu: [{ role: "minimize", label: "最小化" },
      { role: "togglefullscreen", label: "切换全屏" }, { role: "close", label: "关闭窗口" }] },
  ]));
  ipcMain.handle("wans:choose-repository", async (event) => {
    if (!trusted(event)) return null;
    const selection = await dialog.showOpenDialog(window, {
      title: "选择本地 Git 仓库", buttonLabel: "选择仓库", properties: ["openDirectory"],
    });
    return selection.canceled ? null : selection.filePaths[0];
  });
  ipcMain.on("wans:notify-issue", (event, id, status, title) => {
    if (!trusted(event) || window.isFocused() || !Notification.isSupported() ||
        typeof id !== "string" || typeof title !== "string") return;
    const labels = { waiting_approval: "任务待审批", blocked: "任务已阻塞" };
    if (!Object.hasOwn(labels, status)) return;
    const notification = new Notification({ title: labels[status], body: id + " · " + title.slice(0, 120) });
    notification.on("click", () => {
      showWindow();
      window.loadURL(origin + "/#issue/" + encodeURIComponent(id)).catch(fail);
    });
    notification.show();
  });
  launch().catch(fail);
}

if (!app.requestSingleInstanceLock()) {
  app.quit();
} else {
  app.on("second-instance", showWindow);
  app.on("activate", showWindow);
  app.on("before-quit", (event) => {
    quitting = true;
    if (daemon) {
      event.preventDefault();
      daemon.stdin.end();
    }
  });
  app.on("window-all-closed", () => { if (process.platform !== "darwin") app.quit(); });
  app.whenReady().then(setup).catch(fail);
}
