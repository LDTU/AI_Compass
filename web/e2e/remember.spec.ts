/** Máy nhớ gia đình (plan §13.2): mở lại trình duyệt vẫn vào được, nhưng bé không với tới phần của bố mẹ. */
import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { button, call, family, signIn, unlock } from "./helpers";

test.use({ viewport: { width: 390, height: 844 } });
const picker = "Ai đang dùng máy?";

test("mở lại trình duyệt: bố mẹ vẫn đăng nhập; đưa máy cho con rồi thì chỉ còn hồ sơ con", async ({ context, page }) => {
  const f = await family();
  await signIn(page, f.login);
  await button(page, "Đưa máy cho Mèo Mun").waitFor();
  await page.close();

  const again = await context.newPage(); // tab mới không có sessionStorage của tab cũ
  await again.goto("/");
  await again.getByRole("link", { name: "Vào học tiếp" }).first().click();
  await button(again, "Đưa máy cho Mèo Mun").click();
  await again.waitForURL("**/pick/");
  await again.close();

  const kid = await context.newPage();
  await kid.goto("/family/");
  await kid.waitForURL("**/pick/"); // con đang dùng máy, không vào được trang bố mẹ
  await button(kid, "Thoát hồ sơ").click();
  await expect(kid.getByRole("heading", { name: picker })).toBeVisible();
  await expect(button(kid, /Mèo Mun/)).toBeVisible();
  expect((await new AxeBuilder({ page: kid }).analyze()).violations).toEqual([]);
  expect(await kid.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
  await button(kid, /Mèo Mun/).click();
  await kid.waitForURL("**/pick/");

  await button(kid, "Thoát hồ sơ").click();
  await unlock(kid, "sai-mat-khau");
  await expect(kid.getByRole("dialog").getByText(/không đúng|chưa đúng/)).toBeVisible();
  await kid.getByLabel("Mật khẩu").fill("mat-khau-1");
  await kid.getByRole("dialog").getByRole("button", { name: "Đăng nhập" }).click();
  await kid.waitForURL("**/family/");
});

test("đăng xuất là máy quên; bỏ chọn nhớ thì đóng tab là hết", async ({ context, page }) => {
  const f = await family();
  await signIn(page, f.login);
  await button(page, "Đăng xuất").click();
  await expect(page.getByLabel("Email hoặc số điện thoại")).toBeVisible();
  expect(await page.evaluate(() => localStorage.length)).toBe(0);

  await page.getByLabel("Email hoặc số điện thoại").fill(f.login);
  await page.getByLabel("Mật khẩu").fill("mat-khau-1");
  await page.getByLabel(/^Nhớ đăng nhập trên máy này/).uncheck();
  await button(page, "Đăng nhập").click();
  await button(page, "Đưa máy cho Mèo Mun").waitFor();
  const other = await context.newPage();
  await other.goto("/family/");
  await expect(other.getByLabel("Email hoặc số điện thoại")).toBeVisible();
});

test("hai tab: bé học ở một tab, bố mẹ đọc báo cáo ở tab kia, tải lại vẫn đúng người", async ({ context, page }) => {
  const f = await family();
  await signIn(page, f.login);
  await button(page, "Đưa máy cho Mèo Mun").click();
  await page.waitForURL("**/pick/");
  await button(page, "Thoát hồ sơ").waitFor();
  const adult = await context.newPage();
  await adult.goto("/pick/");
  await button(adult, "Thoát hồ sơ").click();
  await unlock(adult);
  await button(adult, "Đưa máy cho Mèo Mun").waitFor();
  await page.reload();
  await expect(button(page, "Thoát hồ sơ")).toBeVisible();
  await adult.reload();
  await expect(button(adult, "Đưa máy cho Mèo Mun")).toBeVisible();
});

test("hồ sơ có mã PIN thì hỏi mã, chưa đồng ý thì gọi bố mẹ", async ({ page }) => {
  const f = await family();
  await call("POST", "/students", { nickname: "Sóc Nâu", birth_year: 2016 }, f.parent);
  const { student_id } = await call<{ student_id: string }>("POST", "/students", { nickname: "Gấu Con", birth_year: 2016, pin: "2468" }, f.parent);
  await call("POST", "/consents", { action: "grant", student_id, policy_version: "privacy-2027-02", scopes: [{ scope: "app_use", child_assent: { assented: true } }] }, f.parent);
  await signIn(page, f.login);
  await button(page, "Đưa máy cho Mèo Mun").click();
  await button(page, "Thoát hồ sơ").click();
  await button(page, /Sóc Nâu/).click();
  await expect(page.getByRole("dialog", { name: "Phần của bố mẹ" })).toBeVisible();
  await page.keyboard.press("Escape");
  await button(page, /Gấu Con/).click();
  await page.getByLabel("4 chữ số").fill("2468");
  await button(page, "Vào học").last().click();
  await page.waitForURL("**/pick/");
  await expect(page.getByText("Chào Gấu Con!")).toBeVisible();
});
