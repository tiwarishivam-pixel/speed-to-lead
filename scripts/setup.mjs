import { spawnSync } from "node:child_process";
import { existsSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const backend = path.join(root, "backend");
const frontend = path.join(root, "frontend");
const venvPython =
  process.platform === "win32"
    ? path.join(backend, ".venv", "Scripts", "python.exe")
    : path.join(backend, ".venv", "bin", "python");

function run(command, args, cwd) {
  const result = spawnSync(command, args, { cwd, stdio: "inherit", shell: process.platform === "win32" });
  if (result.status !== 0) {
    process.exit(result.status ?? 1);
  }
}

function findPython() {
  const candidates = process.platform === "win32" ? ["py", "python", "python3"] : ["python3", "python"];
  for (const candidate of candidates) {
    const probe = spawnSync(candidate, ["--version"], { encoding: "utf8", shell: process.platform === "win32" });
    if (probe.status === 0) return candidate;
  }
  throw new Error("Python was not found. Install Python 3.11+ and retry.");
}

if (!existsSync(venvPython)) {
  const launcher = findPython();
  const venvArgs = launcher === "py" ? ["-3", "-m", "venv", ".venv"] : ["-m", "venv", ".venv"];
  console.log("Creating backend virtualenv...");
  run(launcher, venvArgs, backend);
}

console.log("Installing backend requirements...");
run(venvPython, ["-m", "pip", "install", "-r", "requirements.txt"], backend);

console.log("Installing frontend packages...");
run(process.platform === "win32" ? "npm.cmd" : "npm", ["install"], frontend);

console.log("Setup complete. Start the app with: npm run dev");
