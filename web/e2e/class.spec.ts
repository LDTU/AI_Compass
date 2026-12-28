/** Lớp học giữa giáo viên và gia đình (plan §11.8.5): mời, vào lớp, chia sẻ, giao bài, rời lớp. */
import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { button, call, enter, family, signIn } from "./helpers";

const mail = () => `${crypto.randomUUID()}@example.com`;
const clean = async (page: Page) => {
  const { violations } = await new AxeBuilder({ page }).analyze();
  expect(violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target).join(", ")}`)).toEqual([]);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
};

type Token = { access_token: string };
type Room = { class_id: string; invite_code: string };
async function school(name = "4A3"): Promise<Room & { token: string; login: string }> {
  const login = mail();
  const { access_token: token } = await call<Token>("POST", "/auth/register", { role: "teacher", login_id: login, password: "mat-khau-1", nickname: "Cô Hoa" });
  return { ...(await call<Room>("POST", "/classes", { name }, token)), token, login };
}

test("giáo viên tự đăng ký, tạo lớp, giao bài, chép lời mời", async ({ page, context }) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await page.setViewportSize({ width: 360, height: 800 });
  await page.goto("/");
  await page.getByRole("link", { name: "Tôi là giáo viên" }).click();
  await expect(page.getByRole("radio", { name: /^Giáo viên/ })).toBeChecked();
  await expect(page.getByLabel(/Mã mời/)).toHaveCount(0);
  await page.getByLabel("Tên hiển thị").fill("Cô Hoa");
  await page.getByLabel("Email hoặc số điện thoại").fill(mail());
  await page.getByLabel("Mật khẩu").fill("mat-khau-1");
  await button(page, "Tạo tài khoản").click();
  await expect(page.getByRole("heading", { name: "Chào Cô Hoa" })).toBeVisible();
  await clean(page);
  await button(page, "Tạo lớp đầu tiên").click();
  await button(page, "Tạo lớp").last().click();
  await expect(page.getByText("Nhập tên lớp.")).toBeVisible();
  await page.getByLabel("Tên lớp").fill("4A3");
  await button(page, "Tạo lớp").last().click();
  await expect(page.getByRole("heading", { name: "Lớp 4A3" })).toBeVisible();

  const code = (await page.locator("strong").textContent())!;
  const read = () => page.evaluate(() => navigator.clipboard.readText());
  await page.getByLabel("Bài đang giao").selectOption("So sánh phân số");
  await expect(page.getByText("Đã lưu.")).toBeVisible();
  await button(page, "Chép lời mời").click();
  await expect(page.getByRole("status").filter({ hasText: "Đã chép" })).toBeVisible();
  const sent = await read();
  for (const part of ["lớp 4A3", "Cô Hoa", "bài “So sánh phân số”", `/?lop=${code} `]) expect(sent).toContain(part);
  await expect(page.getByLabel("Nội dung mời")).toContainText(sent.split("\n")[0]!);
  await button(page, "Chép link").click();
  await expect.poll(read).toBe(`${new URL("/", page.url()).href}?lop=${code}`);

  // Máy không cho chép (trình duyệt trong Zalo): vẫn đưa nội dung ra để chép tay
  await page.evaluate(() => Object.defineProperty(navigator, "clipboard", { value: undefined }));
  await button(page, "Chép lời mời").click();
  await expect(page.getByText("Máy không cho chép tự động")).toBeVisible();
  await clean(page);

  await button(page, "Sửa lớp").click();
  await page.getByLabel("Tên lớp").fill("4A5");
  await button(page, "Lưu").click();
  await expect(page.getByRole("heading", { name: "Lớp 4A5" })).toBeVisible();
  await button(page, "Sửa lớp").click();
  await button(page, "Đổi mã lớp").click();
  await button(page, "Bấm lần nữa để đổi mã").click();
  await expect(page.locator("strong")).not.toHaveText(code);
  await button(page, "Sửa lớp").click();
  await button(page, "Xóa lớp").click();
  await button(page, "Bấm lần nữa để xóa lớp").click();
  await expect(page.getByRole("heading", { name: "Ba việc để bắt đầu" })).toBeVisible();
});

test("phụ huynh mới mở link mời: tạo tài khoản, thêm con là con ở trong lớp", async ({ page }) => {
  const room = await school();
  await page.setViewportSize({ width: 360, height: 800 });
  await page.goto(`/?lop=${room.invite_code}`);
  await expect(page.getByText(`lời mời vào lớp ${room.invite_code}`)).toBeVisible();
  await page.getByRole("link", { name: "Tạo tài khoản cho gia đình" }).first().click();
  await page.getByLabel("Tên hiển thị").fill("Mẹ Mun");
  await page.getByLabel("Email hoặc số điện thoại").fill(mail());
  await page.getByLabel("Mật khẩu").fill("mat-khau-1");
  await button(page, "Tạo tài khoản").click();
  await expect(page.getByRole("heading", { name: "Cô Hoa mời con vào lớp 4A3" })).toBeVisible();
  await clean(page);
  await button(page, "Thêm hồ sơ con").click();
  await expect(page.getByLabel(/^Mã lớp/)).toHaveValue(room.invite_code);
  await page.getByLabel("Biệt danh của con").fill("Mèo Mun");
  await page.getByLabel("Năm sinh").fill("2017");
  await page.getByLabel(/^Mã lớp/).fill("SAIMA1");
  await button(page, "Lưu hồ sơ").click();
  await expect(page.getByText("Không có lớp nào dùng mã này")).toBeVisible();
  await page.getByLabel(/^Mã lớp/).fill(room.invite_code);
  await button(page, "Lưu hồ sơ").click();
  await expect(page.getByText("Người nhận dữ liệu: Cô Hoa — Lớp 4A3")).toBeVisible();
  await page.getByRole("link", { name: "Về hồ sơ gia đình" }).click();
  await expect(page.getByRole("heading", { name: "Lớp 4A3" })).toBeVisible();
  await expect(page.getByText("mời con vào lớp")).toHaveCount(0); // đã vào thì thôi nhắc
  await expect(page.getByText("Cô Hoa chỉ thấy biệt danh của con.")).toBeVisible();
});

test("vào lớp bằng mã, thấy bài được giao, cho xem tiến độ rồi rời lớp", async ({ page, browser }) => {
  const room = await school();
  await call("PATCH", `/classes/${room.class_id}`, { assigned_concept_code: "phep-cong-phan-so" }, room.token);
  const f = await family();
  await page.setViewportSize({ width: 360, height: 800 });
  await signIn(page, f.login);
  await button(page, "Vào lớp bằng mã").click();
  await button(page, "Tìm lớp").click();
  await expect(page.getByText("Nhập mã lớp gồm 6 ký tự.")).toBeVisible();
  await page.getByLabel("Mã lớp").fill(room.invite_code.toLowerCase());
  await button(page, "Tìm lớp").click();
  await expect(page.getByText("Lớp 4A3, giáo viên Cô Hoa")).toBeVisible();
  await button(page, "Cho Mèo Mun vào lớp").last().click();
  await expect(page.getByRole("heading", { name: "Lớp 4A3" })).toBeVisible();
  await clean(page);

  const kid = await (await browser.newContext()).newPage();
  await enter(kid, f.kid);
  await expect(kid.getByRole("heading", { level: 2 })).toHaveText(["Bài thầy cô giao", "Bài khác"]);
  await expect(kid.getByRole("listitem").nth(0)).toContainText("Phép cộng phân số");
  await expect(kid.getByRole("listitem")).toHaveCount(6);
  await kid.close();

  const desk = await (await browser.newContext()).newPage();
  await signIn(desk, room.login);
  await desk.getByRole("link", { name: /4A3/ }).click();
  await button(desk, /Mèo Mun/).click();
  await expect(desk.getByText("Tiến độ chỉ hiện khi cả phụ huynh và em đồng ý")).toBeVisible();
  await desk.keyboard.press("Escape");
  await button(desk, "Xem radar của lớp").click();
  await expect(desk.getByText("Cần ít nhất 3 em")).toBeVisible();

  await page.getByRole("link", { name: "Cho xem tiến độ" }).click();
  await expect(page.getByLabel(/^Chia sẻ tiến độ/)).toBeChecked();
  await expect(page.getByText("Người nhận dữ liệu: Cô Hoa — Lớp 4A3")).toBeVisible();
  await button(page, "Đồng ý, đưa máy cho con").click();
  await button(page, "Con đồng ý cho giáo viên xem").click();
  await expect(page.getByText("Cô Hoa xem được tiến độ của con.")).toBeVisible();
  await desk.reload();
  await expect(button(desk, /Mèo Mun/)).toContainText("Chưa học xong bài nào");

  await button(page, "Rời lớp").click();
  await button(page, "Bấm lần nữa để rời lớp").click();
  await expect(page.getByRole("heading", { name: "Lớp 4A3" })).toHaveCount(0);
  await desk.reload();
  await expect(desk.getByText("Chưa có em nào vào lớp")).toBeVisible();
});

test("sửa hồ sơ con: đổi tên, đặt rồi bỏ mã PIN", async ({ page }) => {
  const f = await family();
  await signIn(page, f.login);
  await button(page, "Sửa hồ sơ").click();
  await page.getByLabel("Biệt danh của con").fill("Sóc Nâu");
  await page.getByLabel(/^Mã PIN/).fill("2468");
  await page.getByLabel(/^Tên thật/).fill("Nguyễn Bảo An");
  await clean(page);
  await button(page, "Lưu thay đổi").click();
  await expect(page.getByRole("heading", { name: "Sóc Nâu" })).toBeVisible();
  await button(page, "Đưa máy cho Sóc Nâu").click();
  await expect(page.getByRole("heading", { name: "Mã PIN của Sóc Nâu" })).toBeVisible();
  await page.keyboard.press("Escape");

  await button(page, "Sửa hồ sơ").click();
  await page.getByLabel("Biệt danh của con").fill("nguyen bao an"); // trùng tên thật đang lưu
  await button(page, "Lưu thay đổi").click();
  await expect(page.getByText("Hãy chọn biệt danh khác tên thật.")).toBeVisible();
  await page.getByLabel("Biệt danh của con").fill("Sóc Nâu");
  await page.getByLabel("Bỏ mã PIN").check();
  await button(page, "Lưu thay đổi").click();
  await button(page, "Đưa máy cho Sóc Nâu").click();
  await page.waitForURL("**/pick/");
});
