import { existsSync } from "node:fs";
import path from "node:path";
import { expect, test } from "@playwright/test";
import { button, call, enter, family, signIn } from "./helpers";

const API = path.resolve(import.meta.dirname, "../../api");
const CLIP = path.join(API, "tests/fixtures/ba-phan-bay.wav"); // micro giả phát lặp lại đoạn này
test.use({ launchOptions: { args: ["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream", `--use-file-for-fake-audio-capture=${CLIP}`] } });

const open = async (page: import("@playwright/test").Page) => {
  await enter(page, (await family(["app_use", "voice_stt"])).kid);
  await button(page, /So sánh phân số/).click();
  await page.waitForURL("**/learn/");
};

test("giữ nút để nói: gửi một đoạn ghi âm, chạm quá nhanh thì nhắc giữ lâu hơn", async ({ page, context }) => {
  await context.grantPermissions(["microphone"]);
  await open(page);
  await button(page, /Giữ/).hover();
  await page.mouse.down();
  await page.mouse.up();
  await expect(page.getByText("Giữ lâu hơn chút nha")).toBeVisible();

  await page.mouse.down();
  await expect(page.getByText("Bơ đang nghe…")).toBeVisible();
  await expect(page.getByRole("img", { name: "Bơ đang lắng nghe" })).toBeVisible();
  await page.waitForTimeout(900);
  const sent = page.waitForRequest("**/turn");
  await page.mouse.up();
  const request = await sent;
  expect(request.headers()["content-type"]).toContain("multipart/form-data");
  expect((await request.response())!.status()).toBe(200);
});

test("nói thật: Bơ nghe ra đúng phân số", async ({ page, context }) => {
  test.skip(!existsSync(path.join(API, ".models/stt")), "chưa tải model: scripts/fetch_voice_models.py");
  await context.grantPermissions(["microphone"]);
  await open(page);
  await button(page, /Giữ/).hover();
  await page.mouse.down();
  await page.waitForTimeout(6000); // đoạn mẫu dài 2 giây, chờ chắc chắn có một lượt trọn câu
  await page.mouse.up();
  // Đọc trên màn, không đọc thân phản hồi: Chrome không giữ lại thân của dòng sự kiện cho công cụ kiểm
  await expect(page.getByText(/Bạn nhỏ: .*ba phần bảy bé hơn năm phần bảy/i)).toBeVisible({ timeout: 15_000 });
});

test("Bơ nói bằng tiếng dựng sẵn", async ({ page }) => {
  const opening = page.waitForResponse(/\/audio\/anchor\/bo_v1\/.*\.mp3/);
  await open(page);
  const file = await opening;
  expect(file.headers()["content-type"]).toBe("audio/mpeg");
  // Có sóng âm thật thì biên độ miệng Bơ mới khác 0 lúc trình phát chạy
  await expect(page.getByRole("img", { name: "Bơ đang nói" })).toBeVisible();
});

test("phụ huynh nghe Bơ kể lại buổi học", async ({ page }) => {
  test.skip(!existsSync(path.join(API, ".models/tts")), "chưa tải model: scripts/fetch_voice_models.py");
  const { kid, login } = await family();
  const { session_id } = await call<{ session_id: string }>("POST", "/sessions", { concept_code: "so-sanh-phan-so" }, kid.access_token);
  await call("POST", `/sessions/${session_id}/end`, { reason: "abandoned" }, kid.access_token);
  await signIn(page, login);
  await page.getByRole("link", { name: "Báo cáo" }).first().click();
  await button(page, "Nghe Bơ kể lại buổi học").click();
  const audio = page.locator("audio");
  await expect.poll(() => audio.evaluate((a: HTMLAudioElement) => a.duration)).toBeGreaterThan(5);
});

test("từ chối micro: chuyển sang gõ chữ, không hỏi lại", async ({ page }) => {
  await page.addInitScript(() => {
    navigator.mediaDevices.getUserMedia = () => Promise.reject(new DOMException("no", "NotAllowedError"));
    navigator.permissions.query = () => Promise.resolve({ state: "prompt" } as PermissionStatus);
  });
  await open(page);
  await button(page, "Bật micro").click();
  await expect(page.locator("textarea")).toBeVisible();
  await expect(page.getByText("Micro đang tắt")).toBeVisible();
  await expect(page.getByRole("dialog")).toHaveCount(0);
});

test("phiên trình diễn, máy còn đang hỏi micro: Alt+1 chuyển thẳng sang gõ câu mẫu", async ({ page }) => {
  await page.addInitScript(() => { navigator.permissions.query = () => Promise.resolve({ state: "prompt" } as PermissionStatus); });
  await enter(page, (await family(["app_use", "voice_stt"])).kid);
  await button(page, /Phiên trình diễn/).click();
  await expect(page.getByRole("dialog")).toBeVisible();
  const box = page.locator("textarea");
  await expect(async () => {
    await page.keyboard.press("Alt+Digit1");
    await expect(box).toBeFocused({ timeout: 300 });
  }).toPass();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(box).toHaveValue(/^Cộng hai tử số thôi/);
  await page.keyboard.press("Enter");
  await expect(box).toHaveValue("");
});

test.describe("mở trong Zalo", () => {
  test.use({ userAgent: "Mozilla/5.0 (Linux; Android 14) Chrome/120 Mobile Safari/537.36 Zalo android/12091234" });
  test("chỉ cách mở bằng trình duyệt, vẫn học được bằng chữ", async ({ page }) => {
    await open(page);
    await expect(page.getByText("Zalo không cho trang này dùng micro.")).toBeVisible();
    await button(page, "Học bằng gõ chữ ngay").click();
    await expect(page.locator("textarea")).toBeVisible();
  });
});
