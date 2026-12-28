import { expect, test, type Page } from "@playwright/test";
import { button, call, enter, family, say } from "./helpers";

type Auth = Record<string, unknown> & { access_token: string };
const PDF = "../api/tests/fixtures/giao-trinh-mau.pdf";
const LESSON = "Chu vi hình chữ nhật (bài mẫu)";

async function teacher(page: Page): Promise<Auth> {
  const auth = await call<Auth>("POST", "/auth/register", { login_id: `${crypto.randomUUID()}@example.com`, password: "mat-khau-1", nickname: "Cô Hoa", role: "teacher" });
  await page.addInitScript((a) => sessionStorage.setItem("hta.auth", JSON.stringify({ ...a, expires_at: Date.now() + 9e6 })), auth);
  return auth;
}

test("PDF → chọn trang → sửa → duyệt → bé trong lớp học được, thu hồi thì hết thấy", async ({ page, browser }) => {
  test.setTimeout(90_000);
  const auth = await teacher(page);
  const { invite_code } = await call<{ invite_code: string }>("POST", "/classes", { name: "3A", grade: 3 }, auth.access_token);
  const home = await family();
  await call("POST", "/classes/join", { student_id: home.studentId, invite_code }, home.parent);

  await page.goto("/teacher/");
  await page.getByRole("link", { name: "Tải tài liệu" }).click();
  await expect(page.getByText(/đang chạy với AI giả lập/)).toBeVisible();
  await button(page, "Tải lên").click();
  await expect(page.getByText("Chọn một file PDF.")).toBeVisible();
  await page.getByLabel("File PDF").setInputFiles(PDF);
  await page.getByLabel("Khối lớp").selectOption("3");
  await page.getByRole("checkbox").check();
  await button(page, "Tải lên").click();

  await button(page, /^Bài 1\. Chu vi/).click();
  await expect(page.getByRole("img", { name: "Trang 3" })).toBeVisible();
  await page.getByLabel("Đến trang").fill("60");
  await expect(page.getByText("tối đa 12 trang")).toBeVisible();
  await page.getByLabel("Đến trang").fill("4");
  await button(page, "Soạn bài từ 2 trang này").click();
  await expect(page.getByRole("heading", { name: LESSON })).toBeVisible({ timeout: 20_000 });

  await expect(page.getByText("Đây là bài mẫu do AI giả lập trả về", { exact: false })).toBeVisible();

  // Báo lỗi một phần: ghi lại để đội sửa, không đổi trạng thái bài
  await button(page, "Báo lỗi ở phần 1").click();
  await page.getByLabel("Lỗi gì?").selectOption("unclear");
  await page.getByLabel("Nói thêm (không bắt buộc)").fill("Câu gợi ý khó hiểu");
  await button(page, "Gửi báo lỗi").click();
  await expect(page.getByText("Đã gửi, cảm ơn bạn.")).toBeVisible();

  // Sửa thành phép tính sai: máy báo lỗi, không cho duyệt
  const approve = button(page, "Duyệt, đưa vào lớp của tôi");
  await expect(approve).toBeDisabled();
  const example = page.getByLabel("Ví dụ", { exact: true });
  await button(page, "Sửa phần này").nth(1).click();
  const right = await example.inputValue();
  await example.fill("Hình dài 7 cm, rộng 4 cm có chu vi là (7 + 4) × 2 = 23 (cm).");
  await button(page, "Lưu và kiểm tra lại").click();
  await expect(page.getByText("Còn 1 chỗ phải sửa trước khi duyệt, ở phần 2.")).toBeVisible();
  await expect(approve).toBeDisabled();
  await button(page, "Sửa phần này").nth(1).click();
  await example.fill(right);
  await button(page, "Lưu và kiểm tra lại").click();
  await expect(page.getByRole("checkbox")).toHaveCount(3);
  for (const tick of await page.getByRole("checkbox").all()) await tick.check();
  await approve.click();
  await expect(page.getByText("Học sinh trong lớp của bạn đã thấy bài này")).toBeVisible({ timeout: 20_000 });
  await button(page, "Giao cho lớp 3A").click();
  await expect(page.getByText("Lớp 3A đang được giao bài này.")).toBeVisible();

  const kid = await (await browser.newContext()).newPage();
  await enter(kid, home.kid);
  await expect(kid.getByRole("heading", { name: "Bài thầy cô giao" })).toBeVisible();
  await button(kid, new RegExp(LESSON.replace(/[()]/g, "\\$&"))).click();
  await kid.waitForURL("**/learn/");
  await say(kid, "mình không biết");
  await expect(button(kid, "Tô hình")).toHaveCount(0);

  await button(page, "Thu hồi bài").click();
  await button(page, "Bấm lần nữa để thu hồi").click();
  await expect(page.getByText("Lớp không còn thấy bài này")).toBeVisible();
  await expect(button(page, "Mở lại để duyệt")).toBeVisible();
});

test("màn duyệt bài không tràn ngang trên điện thoại", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 800 });
  const auth = await teacher(page);
  const form = new FormData();
  const { readFile } = await import("node:fs/promises");
  form.set("file", new Blob([new Uint8Array(await readFile(PDF))], { type: "application/pdf" }), "Giáo trình.pdf");
  Object.entries({ grade: "3", textbook_series: "khac", rights_confirmed: "true" }).forEach(([k, v]) => form.set(k, v));
  const doc = await (await fetch("http://localhost:8765/v1/documents", { method: "POST", body: form, headers: { Authorization: `Bearer ${auth.access_token}` } })).json();
  const { draft_id } = await call<{ draft_id: string }>("POST", `/documents/${doc.document_id}/drafts`, { page_from: 3, page_to: 4 }, auth.access_token);
  for (const path of ["/teacher/lessons/", `/teacher/lessons/?document=${doc.document_id}`, `/teacher/lessons/?draft=${draft_id}`]) {
    await page.goto(path);
    await expect(page.getByText(/đã tải|Bài 1\.|Kiến thức đúng/).first()).toBeAttached({ timeout: 20_000 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(360);
  }
});
