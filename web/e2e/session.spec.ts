import { expect, test } from "@playwright/test";
import { button, call, enter, family, RULES, say, startLesson, toChallenge } from "./helpers";

test("gia đình mới: đăng ký, đồng ý, học trọn buổi, đọc báo cáo", async ({ page }) => {
  const login = `${crypto.randomUUID()}@example.com`;
  await page.goto("/register/");
  await page.getByLabel("Tên hiển thị").fill("Mẹ Mun");
  await page.getByLabel("Email hoặc số điện thoại").fill(login);
  await page.getByLabel("Mật khẩu").fill("mat-khau-1");
  await button(page, "Tạo tài khoản").click();
  await button(page, "Thêm hồ sơ con").click();
  await page.getByLabel("Biệt danh của con").fill("Mèo Mun");
  await page.getByLabel("Năm sinh").fill("2017");
  await button(page, "Lưu hồ sơ").click();
  await page.getByLabel("Dùng Học Trò AI").check();
  await button(page, "Đồng ý, đưa máy cho con").click();
  await button(page, "Con muốn dạy Bơ").click();
  await button(page, "Đưa máy cho Mèo Mun").click();
  await button(page, /So sánh phân số/).click();
  await expect(page.getByText("Có hai cái bánh bằng nhau")).toBeVisible();

  await toChallenge(page);
  await expect(button(page, "Sổ tay Bơ")).toBeVisible();
  await say(page, "Bơ nói sai, vì chia 3 phần thì miếng nhỏ hơn chia 2 phần nên 1/3 bé hơn 1/2");
  await expect(page.getByRole("heading", { name: "Thẻ Sự Thật" })).toBeVisible();
  await expect(page.locator("textarea")).toHaveCount(0); // phải xem thẻ trước
  await button(page, "Đã xem xong").click();
  await button(page, /^Phần 1,/).click();
  await button(page, "Cho Bơ xem hình").click();
  await button(page, "Cho Bơ làm bài").click();

  for (let i = 0; i < 12 && !page.url().includes("/done"); i++) {
    const next = page.getByRole("button", { name: /^(Bơ làm đúng|Câu tiếp theo|Dạy Bơ câu này|Đã xem xong|Xem tổng kết|Để sau)$/ }).first();
    await next.click();
    await page.waitForTimeout(250);
  }
  await expect(page.getByRole("heading", { name: "Cảm ơn bạn nhỏ đã dạy Bơ!" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Góc AI hôm nay" })).toBeVisible();
  await button(page, "Xong rồi!").click();
  await button(page, "Thoát hồ sơ").click();

  // Bé không vào được trang của bố mẹ: phải đăng nhập lại
  await page.goto("/family/");
  await expect(page).toHaveURL(/login/);
  await page.getByLabel("Email hoặc số điện thoại").fill(login);
  await page.getByLabel("Mật khẩu").fill("mat-khau-1");
  await button(page, "Đăng nhập").click();
  await page.getByRole("link", { name: "Báo cáo" }).click();
  await expect(page.getByText("Con đã giảng rõ các phần chính của bài")).toBeVisible();
  await expect(page.getByText("con chỉ ra được chỗ sai")).toBeVisible();
  await expect(page.getByText("không phải điểm số")).toBeVisible();
});

test("nghỉ giữa lúc Bơ đang nói sai thì thấy Thẻ Sự Thật trước, quay lại học tiếp được", async ({ page }) => {
  await startLesson(page, (await family()).kid);
  await toChallenge(page);
  await button(page, "Nghỉ").click();
  await page.getByRole("dialog").getByRole("button", { name: "Nghỉ" }).click();
  await expect(page.getByRole("heading", { name: "Thẻ Sự Thật" })).toBeVisible();
  await button(page, "Đã xem xong").click();
  await button(page, "Dạy tiếp").click();
  await expect(page.getByText("Bắt lỗi")).toBeVisible();
  await button(page, "Đã xem xong").click();
  await expect(button(page, "Cho Bơ xem hình")).toBeVisible();
});

test("tải lại trang thì tiếp tục đúng chỗ", async ({ page }) => {
  await startLesson(page, (await family()).kid);
  await say(page, RULES[0]!);
  await expect(page.getByRole("group", { name: "Buổi học: Dạy Bơ" })).toBeVisible();
  await page.reload();
  await button(page, "Gặp Bơ!").click();
  await expect(page.getByRole("group", { name: "Buổi học: Dạy Bơ" })).toBeVisible();
});

test("mạng rớt giữa câu trả lời: gửi lại không tính bé nói hai lần", async ({ page }) => {
  const { kid } = await family();
  await startLesson(page, kid);
  const sent: { client_turn_id: string }[] = [];
  await page.route("**/turn", async (route) => {
    sent.push(route.request().postDataJSON());
    if (sent.length > 1) return route.continue();
    await route.fetch(); // server đã nhận và xử lý, nhưng máy bé không nhận được trả lời
    await route.abort();
  });
  await page.locator("textarea").fill(RULES[0]!);
  await button(page, "Gửi cho Bơ").click();
  await expect(page.getByText("mạng chập chờn")).toBeVisible();
  await button(page, "Gửi lại").click();
  await expect(page.getByText("mạng chập chờn")).toBeHidden();
  await expect(page.getByRole("group", { name: "Buổi học: Dạy Bơ" })).toBeVisible();
  expect(sent[1]!.client_turn_id).toBe(sent[0]!.client_turn_id);
  const open = await call<{ teaching_turns: number }>("POST", "/sessions", { concept_code: "so-sanh-phan-so" }, kid.access_token);
  expect(open.teaching_turns).toBeLessThanOrEqual(1);
});

test("bé kể chuyện không an toàn: dừng bài, hiện 111, báo cáo không nhắc tới", async ({ page }) => {
  const { kid, parent, studentId } = await family();
  await startLesson(page, kid);
  await say(page, "bố đánh con đau lắm");
  await expect(page.getByRole("link", { name: "Gọi 111" })).toHaveAttribute("href", "tel:111");
  await expect(page.getByText("Đó không phải lỗi của bạn nhỏ")).toBeVisible();
  await expect(page.locator("textarea")).toHaveCount(0);
  await expect
    .poll(async () => (await call<{ reports: { content: { safety_notice: unknown } }[] }>("GET", `/students/${studentId}/reports`, undefined, parent)).reports.map((r) => r.content.safety_notice))
    .toEqual([null]);
});

test("phiên trình diễn vào thẳng phần Bắt lỗi", async ({ page }) => {
  await enter(page, (await family()).kid);
  await button(page, /Phiên trình diễn/).click();
  await expect(page.getByText("Thám tử ơi")).toBeVisible();
  await button(page, "Bơ sai, vì…").click();
  await expect(page.locator("textarea")).toHaveValue("Bơ nói sai, vì ");
});

test("rút đồng ý thì con không vào học được nữa", async ({ page }) => {
  const f = await family();
  await page.goto("/login/");
  await page.getByLabel("Email hoặc số điện thoại").fill(f.login);
  await page.getByLabel("Mật khẩu").fill("mat-khau-1");
  await button(page, "Đăng nhập").click();
  await page.getByRole("link", { name: "Dữ liệu và đồng ý" }).click();
  await button(page, "Rút đồng ý").click();
  await page.getByRole("dialog").getByRole("button", { name: "Rút đồng ý" }).click();
  await expect(page.getByText("Hiện chưa có mục nào được đồng ý.")).toBeVisible();
  await page.getByRole("link", { name: "Về hồ sơ gia đình" }).click();
  await expect(page.getByRole("link", { name: "Xem và đồng ý" })).toBeVisible();
  await expect(button(page, "Đưa máy cho Mèo Mun")).toHaveCount(0);
});
