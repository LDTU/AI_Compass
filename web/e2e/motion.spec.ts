/** Chuyển động và giao diện điện thoại (DESIGN.md §10): tự dừng, tắt được, không che lối đi. */
import { expect, test, type Page } from "@playwright/test";
import { button, enter, family, signIn, startLesson } from "./helpers";

test.use({ viewport: { width: 390, height: 844 } });

const endless = (page: Page) => page.evaluate(() => document.getAnimations().filter((a) => a.effect!.getComputedTiming().endTime === Infinity).length);
const summary = (passed: boolean) => ({ concept: "So sánh phân số", nickname: "Mèo Mun", summary: { text: "Hôm nay Bơ học được 2 điều bạn nhỏ dạy!", closing: { text: "Hẹn gặp lại!", audio_ref: "" }, notebook: [], ai_lesson: null, quiz: { bo_correct: 2, total: 2 }, exam: { passed, can_retake: false, bo_level: 2, level_up: passed }, demo_radar: null } });

test("chờ bé thì không có chuyển động nào lặp mãi", async ({ page }) => {
  const f = await family();
  await page.goto("/");
  expect(await endless(page)).toBe(0);
  await startLesson(page, f.kid);
  expect(await endless(page)).toBe(0);
});

for (const passed of [true, false]) {
  test(`tổng kết, Bơ ${passed ? "thi đỗ thì có" : "chưa đỗ thì không có"} mưa vụn giấy, không cản nút`, async ({ page }) => {
    const f = await family();
    await enter(page, f.kid);
    await page.evaluate((d) => sessionStorage.setItem("hta.done", JSON.stringify(d)), summary(passed));
    await page.goto("/done/");
    await expect(page.locator(".party")).toHaveCount(passed ? 1 : 0);
    expect(await endless(page)).toBe(0);
    await button(page, "Xong rồi!").click();
    await page.waitForURL("**/pick/");
  });
}

test("máy bật giảm chuyển động: mọi thứ đứng yên ngay ở hình cuối", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  const f = await family();
  await enter(page, f.kid);
  await button(page, /So sánh phân số/).waitFor();
  const longest = await page.evaluate(() => Math.max(0, ...document.getAnimations().map((a) => Number(a.effect!.getComputedTiming().endTime))));
  expect(longest).toBeLessThan(5);
});

test("điện thoại: vuốt tay cầm xuống là đóng tờ giấy, kéo nhẹ thì không", async ({ page }) => {
  const f = await family();
  await signIn(page, f.login);
  await button(page, "Thêm hồ sơ con").click();
  const sheet = page.getByRole("dialog");
  await sheet.getByLabel("Biệt danh của con").waitFor();
  await page.evaluate(() => Promise.all(document.getAnimations().map((a) => a.finished)));
  async function pull(far: number) {
    const grip = (await page.locator("[data-grip]").boundingBox())!;
    const [x, y] = [grip.x + grip.width / 2, grip.y + grip.height / 2];
    await page.mouse.move(x, y);
    await page.mouse.down();
    await page.mouse.move(x, y + far, { steps: 5 });
    await page.mouse.up();
  }
  await pull(40);
  await expect(sheet).toBeVisible();
  await pull(200);
  await expect(sheet).toHaveCount(0);
});

test("điện thoại: nút đồng ý luôn trong tầm nhìn, trang phụ huynh không tràn ngang", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 640 });
  const f = await family([]);
  await signIn(page, f.login);
  await page.getByRole("link", { name: "Xem và đồng ý" }).click();
  await expect(button(page, "Đồng ý, đưa máy cho con")).toBeInViewport({ ratio: 0.98 });
  for (const path of ["family", "consent", "data", "report"]) {
    await page.goto(`/${path}/?student=${f.studentId}`);
    await page.getByRole("heading", { level: 1 }).waitFor();
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), path).toBeLessThanOrEqual(0);
  }
});
