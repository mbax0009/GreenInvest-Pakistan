import { devices } from "playwright/test";
import { execFileSync } from "node:child_process";
import { existsSync } from "node:fs";
import { fileURLToPath } from "node:url";
import path from "node:path";

const root = path.dirname(fileURLToPath(import.meta.url));
const browserPort = process.env.GREENINVEST_BROWSER_PORT || "8000";
const browserBaseUrl = process.env.GREENINVEST_BROWSER_BASE_URL
  || `http://127.0.0.1:${browserPort}`;
const venvPython = process.platform === "win32"
  ? path.join(root, ".venv", "Scripts", "python.exe")
  : path.join(root, ".venv", "bin", "python");
const python = process.env.GREENINVEST_PYTHON
  || (existsSync(venvPython) ? venvPython : "python");
const serverPython = process.platform === "win32" && existsSync(venvPython)
  ? execFileSync(
      venvPython,
      ["-c", "import sys; print(sys._base_executable)"],
      { encoding: "utf8", windowsHide: true }
    ).trim()
  : python;
const serverEnvironment = process.platform === "win32" && existsSync(venvPython)
  ? {
      PYTHONPATH: path.join(root, ".venv", "Lib", "site-packages"),
      VIRTUAL_ENV: path.join(root, ".venv"),
      PATH: `${path.join(root, ".venv", "Scripts")}${path.delimiter}${process.env.PATH || ""}`
    }
  : undefined;

export default {
  testDir: "./tests/browser",
  testMatch: ["public-v4.spec.mjs", "impact-owner.spec.mjs"],
  timeout: 45_000,
  expect: {
    timeout: 10_000
  },
  fullyParallel: false,
  workers: 1,
  reporter: [["line"]],
  webServer: process.env.GREENINVEST_EXTERNAL_SERVER === "1"
    ? undefined
    : {
        command: `"${serverPython}" -m uvicorn greeninvest.api.main:app --host 127.0.0.1 --port ${browserPort} --no-access-log`,
        env: serverEnvironment,
        url: `${browserBaseUrl}/api/health`,
        reuseExistingServer: false,
        timeout: 90_000
      },
  use: {
    baseURL: browserBaseUrl,
    headless: true,
    viewport: { width: 1280, height: 800 },
    actionTimeout: 10_000,
    navigationTimeout: 30_000,
    trace: "retain-on-failure",
    screenshot: "only-on-failure"
  },
  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"], browserName: "chromium" }
    },
    ...(process.platform === "win32"
      ? [
          {
            name: "edge",
            use: {
              ...devices["Desktop Edge"],
              browserName: "chromium",
              channel: "msedge"
            }
          }
        ]
      : []),
    {
      name: "firefox",
      use: {
        ...devices["Desktop Firefox"],
        browserName: "firefox",
        launchOptions: process.platform === "win32"
          ? {
              env: {
                ...process.env,
                MOZ_DISABLE_CONTENT_SANDBOX: "1"
              }
            }
          : undefined
      }
    },
    {
      name: "webkit",
      use: { ...devices["Desktop Safari"], browserName: "webkit" }
    }
  ]
};
