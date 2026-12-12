import { execFileSync, spawn, spawnSync } from "node:child_process";
import { existsSync, readFileSync, rmSync } from "node:fs";
import { fileURLToPath } from "node:url";
import path from "node:path";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "..");
const venvRoot = path.join(root, ".venv");
const venvPython = process.platform === "win32"
  ? path.join(venvRoot, "Scripts", "python.exe")
  : path.join(venvRoot, "bin", "python");
const configuredPython = process.env.GREENINVEST_PYTHON
  || (existsSync(venvPython) ? venvPython : "python");
const serverPython = process.platform === "win32" && existsSync(venvPython)
  ? execFileSync(
      venvPython,
      ["-c", "import sys; print(sys._base_executable)"],
      { encoding: "utf8", windowsHide: true }
    ).trim()
  : configuredPython;
const serverEnvironment = {
  ...process.env,
  ...(process.platform === "win32" && existsSync(venvPython)
    ? {
        PYTHONPATH: path.join(venvRoot, "Lib", "site-packages"),
        VIRTUAL_ENV: venvRoot,
        PATH: `${path.join(venvRoot, "Scripts")}${path.delimiter}${process.env.PATH || ""}`
      }
    : {})
};
const playwrightCli = path.join(
  root,
  "node_modules",
  "playwright",
  "cli.js"
);
const lastRunPath = path.join(root, "test-results", ".last-run.json");
const serverPort = process.env.GREENINVEST_BROWSER_PORT || "8000";
const serverUrl = `http://127.0.0.1:${serverPort}/api/health`;
const playwrightEnvironment = {
  ...process.env,
  GREENINVEST_EXTERNAL_SERVER: "1",
  PWTEST_CHILD_PROCESS_TIMEOUT:
    process.env.PWTEST_CHILD_PROCESS_TIMEOUT || "5000"
};
const rawArgs = process.argv.slice(2);
// Package managers may forward a separator; Playwright treats it as the end of options.
const forwardedArgs = rawArgs[0] === "--" ? rawArgs.slice(1) : rawArgs;

async function isAvailable() {
  try {
    const response = await fetch(serverUrl, {
      signal: AbortSignal.timeout(1_000)
    });
    return response.ok;
  } catch {
    return false;
  }
}

async function waitForServer() {
  const deadline = Date.now() + 60_000;
  while (Date.now() < deadline) {
    if (await isAvailable()) return;
    await new Promise((resolve) => setTimeout(resolve, 200));
  }
  throw new Error(`Timed out waiting for ${serverUrl}.`);
}

const playwrightArgs = ["test", "--max-failures=1", ...forwardedArgs];
const listResult = spawnSync(
  process.execPath,
  [playwrightCli, "test", "--list", ...forwardedArgs],
  {
    cwd: root,
    env: playwrightEnvironment,
    encoding: "utf8",
    windowsHide: true
  }
);
if (listResult.status !== 0) {
  process.stdout.write(listResult.stdout || "");
  process.stderr.write(listResult.stderr || "");
  process.exit(listResult.status ?? 1);
}
const totalMatch = /Total:\s+(\d+)\s+tests?/.exec(listResult.stdout);
if (!totalMatch) {
  throw new Error("Could not determine the number of selected browser tests.");
}
const expectedTests = Number(totalMatch[1]);
rmSync(lastRunPath, { force: true });

if (await isAvailable()) {
  throw new Error(
    `${serverUrl} is already in use. Stop the existing process and rerun npm test.`
  );
}
const server = spawn(
  serverPython,
  [
    "-m",
    "uvicorn",
    "greeninvest.api.main:app",
    "--host",
    "127.0.0.1",
    "--port",
    serverPort,
    "--no-access-log"
  ],
  {
    cwd: root,
    env: serverEnvironment,
    stdio: "ignore",
    windowsHide: true
  }
);
await waitForServer();

const hardTimeoutMs = Number(
  process.env.GREENINVEST_BROWSER_TIMEOUT_MS
    || Math.max(600_000, expectedTests * 150_000)
);
let exitCode = 1;
try {
  const testResult = spawnSync(
    process.execPath,
    [playwrightCli, ...playwrightArgs],
    {
      cwd: root,
      env: playwrightEnvironment,
      stdio: "inherit",
      timeout: hardTimeoutMs,
      windowsHide: true
    }
  );

  exitCode = testResult.status ?? 1;
  if (testResult.error?.code === "ETIMEDOUT") {
    process.stderr.write(`Browser tests timed out after ${hardTimeoutMs} ms.\n`);
    exitCode = 1;
  }
  try {
    const result = JSON.parse(readFileSync(lastRunPath, "utf8"));
    process.stdout.write(
      `Playwright recorded ${result.status} for ${expectedTests} selected tests.\n`
    );
    if (result.status !== "passed") exitCode = 1;
  } catch {
    process.stderr.write("Playwright did not write a final run status.\n");
    exitCode = 1;
  }
} finally {
  server.kill("SIGKILL");
  if (process.platform === "win32" && server.pid) {
    spawnSync("taskkill", ["/pid", String(server.pid), "/T", "/F"], {
      stdio: "ignore",
      timeout: 5_000,
      windowsHide: true
    });
  }
}
process.exit(exitCode);
