import { spawn } from "node:child_process";
import { existsSync } from "node:fs";
import net from "node:net";
import path from "node:path";
import { fileURLToPath } from "node:url";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const backend = path.join(root, "backend");
const frontend = path.join(root, "frontend");
const backendPort = process.env.BACKEND_PORT || "8000";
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

function portInUse(port) {
  return new Promise((resolve) => {
    const socket = net.connect({ port: Number(port), host: "127.0.0.1" });
    socket.once("connect", () => {
      socket.end();
      resolve(true);
    });
    socket.once("error", () => resolve(false));
  });
}

async function pickPort(preferred, fallbacks) {
  if (process.env.FRONTEND_PORT) return process.env.FRONTEND_PORT;
  for (const port of [preferred, ...fallbacks]) {
    if (!(await portInUse(port))) return String(port);
  }
  throw new Error("No free frontend port found. Set FRONTEND_PORT and retry.");
}

const children = [];

function start(name, command, args, cwd, extraEnv = {}) {
  const child = spawn(command, args, {
    cwd,
    env: { ...process.env, ...extraEnv },
    stdio: "inherit",
    shell: false,
    windowsHide: true,
  });
  child.on("error", (error) => {
    console.error(`${name} failed to start: ${error.message}`);
    shutdown(1);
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
      spawn("taskkill", ["/pid", String(child.pid), "/f", "/t"], { stdio: "ignore" });
    } else {
      child.kill("SIGTERM");
    }
  }
  process.exit(code);
}

process.on("SIGINT", () => shutdown(0));
process.on("SIGTERM", () => shutdown(0));

const frontendPort = await pickPort("3000", ["3001", "3002"]);
if (frontendPort !== "3000" && !process.env.FRONTEND_PORT) {
  console.log(`Port 3000 is in use, so the UI will start on ${frontendPort}.`);
}

console.log(`Starting FastAPI on http://127.0.0.1:${backendPort}`);
start(
  "backend",
  venvPython,
  ["-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", String(backendPort), "--reload"],
  backend,
);

console.log(`Starting Next.js on http://127.0.0.1:${frontendPort}`);
const frontendArgs = ["run", "dev", "--", "--hostname", "127.0.0.1", "--port", String(frontendPort)];
if (process.platform === "win32") {
  start("frontend", "cmd.exe", ["/d", "/s", "/c", "npm.cmd", ...frontendArgs], frontend, {
    BACKEND_URL: `http://127.0.0.1:${backendPort}`,
  });
} else {
  start("frontend", "npm", frontendArgs, frontend, {
    BACKEND_URL: `http://127.0.0.1:${backendPort}`,
  });
}

console.log(`Open http://127.0.0.1:${frontendPort}`);
