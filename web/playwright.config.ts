import { defineConfig } from "@playwright/test";

// API thật + PostgreSQL thật, LLM giả lập; nghe thật khi đã chạy scripts/fetch_voice_models.py. Cần TEST_DATABASE_ADMIN_URL và `npm run build` với
// NEXT_PUBLIC_API_URL=http://localhost:8765/v1 NEXT_PUBLIC_DEMO_MODE=true
export default defineConfig({
  testDir: "e2e",
  timeout: 45_000,
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  reporter: [["list"]],
  use: {
    baseURL: "http://localhost:3000", locale: "vi-VN", actionTimeout: 8000, serviceWorkers: "block",
    // Nét chữ phụ thuộc cấu hình hinting của từng máy; tắt đi để ảnh chuẩn dùng chung được cho máy dev và CI
    launchOptions: { args: ["--font-render-hinting=none", "--disable-lcd-text", "--force-color-profile=srgb"] },
  },
  snapshotPathTemplate: "{testDir}/__screenshots__/{arg}{ext}",
  // Khoảng vài chữ cái ở màn điện thoại. Mức 1% trước đây bỏ lọt cả một dòng chữ đã đổi
  expect: { toHaveScreenshot: { maxDiffPixelRatio: 0.001, animations: "disabled" } },
  webServer: [
    { command: "uv run python -m tests.e2e_server 8765", cwd: "../api", url: "http://localhost:8765/healthz", reuseExistingServer: !process.env.CI, stdout: process.env.CI ? "pipe" : "ignore", gracefulShutdown: { signal: "SIGTERM", timeout: 5000 } },
    { command: "node scripts/serve.mjs 3000", url: "http://localhost:3000", reuseExistingServer: !process.env.CI },
  ],
});
