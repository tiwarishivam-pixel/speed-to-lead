import { spawn } from "node:child_process";
import { existsSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const backend = path.join(root, "backend");
const frontend = path.join(root, "frontend");
const backendPort = process.env.BACKEND_PORT || "8000";
const frontendPort = process.env.FRONTEND_PORT || "3000";
const venvPython =
  process.platform === "win32"
    ? path.join(backend, ".venv", "Scripts", "python.exe")
    : path.join(backend, ".venv", "bin", "python");

if (!existsSync(venvPython)) {
  console.error("Backend venv is missing. Run: npm run setup");
  process.exit(1);
}
if (!existsSync(path.join(frontend, "node_modules"))) {
  console.error("Frontend packages are missing. Run: npm run setup");
  process.exit(1);
}

const children = [];

function start(name, command, args, cwd, extraEnv = {}) {
  const child = spawn(command, args, {
    cwd,
    env: { ...process.env, ...extraEnv },
    stdio: "inherit",
    shell: process.platform === "win32",
  });
  child.on("exit", (code, signal) => {
    if (signal) return;
    if (code && code !== 0) {
      console.error(`${name} exited with code ${code}`);
      shutdown(code);
    }
  });
  children.push(child);
  return child;
}

function shutdown(code = 0) {
  for (const child of children) {
    if (!child.pid) continue;
    if (process.platform === "win32") {
      spawn("taskkill", ["/pid", String(child.pid), "/f", "/t"], { stdio: "ignore", shell: true });
    } else {
      child.kill("SIGTERM");
    }
  }
  process.exit(code);
}

process.on("SIGINT", () => shutdown(0));
process.on("SIGTERM", () => shutdown(0));

console.log(`Starting FastAPI on http://127.0.0.1:${backendPort}`);
start(
  "backend",
  venvPython,
  ["-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", String(backendPort), "--reload"],
  backend,
);

console.log(`Starting Next.js on http://127.0.0.1:${frontendPort}`);
start(
  "frontend",
  process.platform === "win32" ? "npm.cmd" : "npm",
  ["run", "dev", "--", "--hostname", "127.0.0.1", "--port", String(frontendPort)],
  frontend,
  { BACKEND_URL: `http://127.0.0.1:${backendPort}` },
);

console.log(`Open http://127.0.0.1:${frontendPort}`);
