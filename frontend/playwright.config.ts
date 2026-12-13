import { defineConfig, devices } from "@playwright/test";
import { existsSync, readFileSync } from "node:fs";
import path from "node:path";

const frontendDir = process.cwd();
const rootDir = path.resolve(frontendDir, "..");
const backendEnvPath = path.join(rootDir, "backend", ".env");
const backendEnv = existsSync(backendEnvPath) ? readFileSync(backendEnvPath, "utf8") : "";

function backendSetting(key: string) {
  const line = backendEnv.split(/\r?\n/).find((entry) => entry.startsWith(`${key}=`));
  return line?.slice(key.length + 1).trim().replace(/^['"]|['"]$/g, "") ?? "";
}

const supabaseUrl = process.env.NEXT_PUBLIC_SUPABASE_URL || backendSetting("SUPABASE_URL");
const supabaseKey = process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY || backendSetting("SUPABASE_PUBLISHABLE_KEY");
const pythonPath = process.platform === "win32"
  ? path.join(rootDir, ".venv", "Scripts", "python.exe")
  : path.join(rootDir, ".venv", "bin", "python");
const chromePath = process.env.E2E_CHROME_PATH || "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  forbidOnly: Boolean(process.env.CI),
  retries: process.env.CI ? 1 : 0,
  reporter: "list",
  timeout: 45_000,
  use: {
    baseURL: "http://127.0.0.1:3000",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    launchOptions: { executablePath: existsSync(chromePath) ? chromePath : undefined },
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: [
    {
      command: `"${pythonPath}" -m uvicorn app.main:app --host 127.0.0.1 --port 8000`,
      cwd: path.join(rootDir, "backend"),
      url: "http://127.0.0.1:8000/api/v1/health",
      reuseExistingServer: !process.env.CI,
      timeout: 60_000,
    },
    {
      command: "npm run dev -- --hostname 127.0.0.1",
      cwd: frontendDir,
      url: "http://127.0.0.1:3000/api/health",
      reuseExistingServer: !process.env.CI,
      timeout: 120_000,
      env: {
        API_INTERNAL_URL: "http://127.0.0.1:8000",
        NEXT_PUBLIC_SUPABASE_URL: supabaseUrl,
        NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY: supabaseKey,
      },
    },
  ],
});
