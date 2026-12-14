// Build the private Python runtime included in Wans.app.
const fs = require("node:fs");
const path = require("node:path");
const { spawnSync } = require("node:child_process");

const root = path.resolve(__dirname, "..");
const build = path.join(root, "build");
const envDir = path.join(build, "python-env");
const python = path.join(envDir, "bin", "python");
const env = { ...process.env, PYINSTALLER_CONFIG_DIR: path.join(build, "pyinstaller-cache") };

function run(cmd, args) {
  const result = spawnSync(cmd, args, { cwd: root, env, stdio: "inherit" });
  if (result.error) throw result.error;
  if (result.status !== 0) process.exit(result.status ?? 1);
}

if (process.platform !== "darwin") throw new Error("dist:mac 需要在 macOS 上运行");
if (!fs.existsSync(python)) run(process.env.WANS_PYTHON || "python3", ["-m", "venv", envDir]);
run(python, ["-m", "pip", "install", "--disable-pip-version-check", "PyInstaller==6.19.0"]);
run(python, ["-m", "PyInstaller", "--noconfirm", "--onedir", "--name", "wans-daemon",
  "--add-data", path.join(root, "config") + ":config",
  "--paths", root, "--add-data", path.join(root, "web") + ":web",
  "--add-data", path.join(root, "wans_app", "dsh_catalog") + ":wans_app/dsh_catalog",
  "--add-data", path.join(root, "skills", "wans") + ":skills/wans",
  "--add-data", path.join(root, "skills", "prd") + ":skills/prd", "--specpath", build,
  "--workpath", path.join(build, "freeze"), "--distpath", path.join(build, "sidecar"),
  path.join(root, "wans_app", "desktop.py")]);
// Electron 44 fetches its matching runtime on first use. Reuse it for packaging.
require("electron");
