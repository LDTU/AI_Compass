import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { button, call, enter, family, RULES, say, signIn, startLesson, toChallenge } from "./helpers";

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
  await expect(page.getByText("Có hai cái bánh to bằng nhau")).toBeVisible();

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
    // Bấm "Xem tổng kết" xong nút còn đó một nhịp trước khi sang màn mới: đừng đuổi theo nó
    await Promise.race([next.click(), page.waitForURL("**/done/")]);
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
    .poll(async () => (await call<{ reports: { content: { safety_notice: unknown } | null }[] }>("GET", `/students/${studentId}/reports`, undefined, parent)).reports.map((r) => r.content?.safety_notice))
    .toEqual([null]);
});

test("con dạy sai rồi nghỉ: báo cáo nêu điều đang nhầm, buổi sau nói khác gì lần trước", async ({ page, context }) => {
  const { kid, login, parent, studentId } = await family();
  const leave = async () => {
    const { session_id } = await call<{ session_id: string }>("POST", "/sessions", { concept_code: "so-sanh-phan-so" }, kid.access_token);
    await call("POST", `/sessions/${session_id}/end`, { reason: "abandoned" }, kid.access_token);
  };
  await startLesson(page, kid);
  await say(page, "chào Bơ");
  await say(page, "1/3 lớn hơn 1/2 đó Bơ");
  await leave();
  await startLesson(page, kid);
  await toChallenge(page);
  await leave();
  await expect.poll(async () => (await call<{ reports: unknown[] }>("GET", `/students/${studentId}/reports`, undefined, parent)).reports.length).toBe(2);

  const adult = await context.newPage();
  await adult.setViewportSize({ width: 360, height: 740 });
  await signIn(adult, login);
  await adult.getByRole("link", { name: "Báo cáo" }).click();
  await expect(adult.getByText(/^So với lần trước con dạy bài này \(\d+\/\d+\): con giảng rõ thêm phần .*“So sánh hai phân số cùng tử số”/)).toBeVisible();
  await expect(adult.getByText("Bơ hiểu lời con dạy là")).toHaveCount(0);
  const which = adult.getByLabel("Buổi học");
  await expect(which.locator("option").first()).toHaveText(/^So sánh phân số, \d+\/\d+ lúc \d+:\d+$/);
  await expect(adult.getByText(/^\d+\/\d+ lúc \d+:\d+, khoảng \d+ phút, con nghỉ giữa chừng$/)).toBeVisible();
  await which.selectOption({ index: 1 });
  await expect(adult.getByText("Bơ hiểu lời con dạy là: Khi tử số giống nhau")).toBeVisible();
  await expect(adult.getByText("Điều đúng là: Hai phân số có cùng tử số")).toBeVisible();
  await expect(adult.getByText("So với lần trước")).toHaveCount(0);
  await expect(adult.getByText("đó Bơ")).toHaveCount(0); // không in nguyên văn câu con dạy sai
  expect(await adult.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
  const { violations } = await new AxeBuilder({ page: adult }).analyze();
  expect(violations.map((v) => v.id)).toEqual([]);
});

test("phiên trình diễn vào thẳng phần Bắt lỗi", async ({ page }) => {
  await enter(page, (await family()).kid);
  await button(page, /Phiên trình diễn/).click();
  await expect(page.getByText("Thám tử ơi")).toBeVisible();
  await button(page, "Bơ sai, vì…").click();
  await expect(page.locator("textarea")).toHaveValue("Bơ nói sai, vì ");
});

test("phím tắt sân khấu: Alt+1 điền câu mẫu, Alt+2 diễn lại từ đầu", async ({ page }) => {
  await enter(page, (await family()).kid);
  await button(page, /Phiên trình diễn/).click();
  const [asked, box] = [page.getByText("Thám tử ơi"), page.locator("textarea")];
  await expect(asked).toBeVisible();
  // Phần nghe phím tải riêng nên có thể tới sau màn học một chút
  const fill = () => expect(async () => {
    await page.keyboard.press("Alt+Digit1");
    await expect(box).toHaveValue(/^Bơ sai rồi, 1\/3 bé hơn 1\/2/, { timeout: 300 });
  }).toPass();
  await fill();
  await page.keyboard.press("Alt+Digit2"); // đổi ý khi chưa gửi: câu điền sẵn không nằm lại ở lượt diễn mới
  await expect(box).toHaveValue("");
  await fill();
  await expect(box).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: "Thẻ Sự Thật" })).toBeVisible();
  await expect(page.locator("main[aria-busy=true]")).toHaveCount(0); // Bơ đang trả lời thì phím bị bỏ qua
  await page.keyboard.press("Alt+Digit2");
  await expect(asked).toBeVisible();
  await expect(box).toHaveValue("");
});

test("phím tắt sân khấu không có tác dụng ở buổi học thường", async ({ page }) => {
  await startLesson(page, (await family()).kid);
  await toChallenge(page);
  let opened = 0;
  page.on("request", (r) => { if (r.method() === "POST" && r.url().endsWith("/sessions")) opened++; });
  for (const key of ["Alt+Digit1", "Alt+Digit2"]) await page.keyboard.press(key);
  await page.waitForTimeout(500);
  await expect(page.locator("textarea")).toHaveValue("");
  expect(opened).toBe(0);
});

test("tô 3/4 rồi gửi: hình còn trên màn lúc Bơ hỏi tiếp và lúc bé còn đang nghĩ, không ghi sẵn phân số", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 640 });
  await page.clock.install();
  await startLesson(page, (await family()).kid, /Khái niệm phân số/);
  await button(page, "Tô hình").click();
  for (const i of [1, 2, 3]) await button(page, new RegExp(`^Phần ${i},`)).click();
  await button(page, "Cho Bơ xem hình").click();
  await expect(page.locator("main[aria-busy=true]")).toHaveCount(0);
  const shape = page.getByRole("img", { name: "Hình bạn nhỏ vừa tô" });
  await expect(shape).toBeInViewport({ ratio: 0.98 });
  await expect(shape.locator(".bg-bo-600")).toHaveCount(3);
  await expect(shape.locator("..").locator("..")).toHaveText("");
  const nudged = page.waitForResponse((r) => r.url().endsWith("/turn") && r.request().postDataJSON().kind === "silence", { timeout: 25_000 }); // Bơ nói hết câu rồi mới bắt đầu đếm
  await expect(async () => { await page.clock.runFor(9000); await expect(page.locator("main[aria-busy=true]")).toHaveCount(1, { timeout: 100 }); }).toPass(); // bé im 35 giây
  await nudged;
  await expect(page.locator("main[aria-busy=true]")).toHaveCount(0);
  await expect(shape).toBeInViewport({ ratio: 0.98 });
  await say(page, "ba phần tư");
  await expect(shape).toHaveCount(0);
});

test("rút đồng ý thì con không vào học được nữa", async ({ page }) => {
  const f = await family();
  await signIn(page, f.login);
  await page.getByRole("link", { name: "Dữ liệu và đồng ý" }).click();
  await button(page, "Rút đồng ý").click();
  await page.getByRole("dialog").getByRole("button", { name: "Rút đồng ý" }).click();
  await expect(page.getByText("Hiện chưa có mục nào được đồng ý.")).toBeVisible();
  await page.getByRole("link", { name: "Về hồ sơ gia đình" }).click();
  await expect(page.getByRole("link", { name: "Xem và đồng ý" })).toBeVisible();
  await expect(button(page, "Đưa máy cho Mèo Mun")).toHaveCount(0);
});

test("câu Bơ nói sai vẫn nằm trên màn khi bé trả lời chưa rõ", async ({ page }) => {
  await startLesson(page, (await family()).kid);
  await toChallenge(page);
  const claim = page.getByText("Bơ nghĩ 1/3 lớn hơn 1/2");
  const asked = page.getByText("Thám tử ơi");
  await expect(claim.or(asked)).toHaveCount(0); // Bơ báo trước đã, chưa nói câu sai
  await expect(claim).toBeVisible({ timeout: 15_000 });
  await expect(asked).toBeVisible();
  await say(page, "ừm");
  await expect(asked).toBeVisible();
  await expect(claim).toBeVisible();
});

test("lúc nói lại cho Bơ, bé mở xem lại thẻ được và biết cần tô bao nhiêu", async ({ page }) => {
  await startLesson(page, (await family()).kid);
  await toChallenge(page);
  await say(page, "Bơ nói sai, vì chia 3 phần thì miếng nhỏ hơn chia 2 phần nên 1/3 bé hơn 1/2");
  await button(page, "Đã xem xong").click();
  await expect(page.getByText(/^Tô .* cho Bơ xem nha$/)).toBeVisible();
  await expect(button(page, "Bỏ qua bước này")).toHaveCount(0); // phải thử một lần đã
  await button(page, "Xem lại thẻ").click();
  await expect(page.getByRole("heading", { name: "Thẻ Sự Thật" })).toBeFocused();
  await button(page, "Đã xem xong").click();
  await button(page, "Cho Bơ xem hình").click(); // chưa tô ô nào
  await button(page, "Bỏ qua bước này").click();
  await expect(button(page, "Cho Bơ làm bài")).toBeVisible();
});

test("bấm Quay lại rồi chọn bài khác: thấy Thẻ Sự Thật của bài cũ trước khi sang bài mới", async ({ page }) => {
  await startLesson(page, (await family()).kid);
  await toChallenge(page);
  await page.goBack();
  await button(page, /Khái niệm phân số/).click();
  await button(page, "Bắt đầu bài mới").click();
  await expect(page.getByRole("heading", { name: "Thẻ Sự Thật" })).toBeVisible();
  await button(page, "Đã xem xong").click();
  await expect(page.getByRole("heading", { level: 1, name: "Khái niệm phân số" })).toBeVisible();
  await expect(page.getByRole("group", { name: "Buổi học: Khởi động" })).toBeVisible();
});

test("hết giờ đăng nhập giữa buổi: có lối về trang đăng nhập", async ({ page }) => {
  await startLesson(page, (await family()).kid);
  await page.route("**/turn", (route) => route.fulfill({ status: 401, json: { error: { code: "UNAUTHENTICATED", message: "x" } }, headers: { "Access-Control-Allow-Origin": "*" } }));
  await page.locator("textarea").fill(RULES[0]!);
  await button(page, "Gửi cho Bơ").click();
  await button(page, "Về trang đăng nhập").click();
  await expect(page).toHaveURL(/login/);
});

test("trang phụ huynh hết giờ đăng nhập thì về trang đăng nhập, không để màn trống", async ({ page }) => {
  const { login } = await family();
  await signIn(page, login);
  await expect(button(page, "Đưa máy cho Mèo Mun")).toBeVisible();
  await page.route("**/consents*", (route) => route.fulfill({ status: 401, json: { error: { code: "UNAUTHENTICATED", message: "x" } }, headers: { "Access-Control-Allow-Origin": "*" } }));
  await page.getByRole("link", { name: "Dữ liệu và đồng ý" }).click();
  await expect(page).toHaveURL(/login/);
  await expect(page.getByLabel("Mật khẩu")).toBeVisible();
});

test("đã yêu cầu xóa dữ liệu: hồ sơ hiện hạn xóa, không mời đồng ý lại", async ({ page }) => {
  const f = await family();
  await signIn(page, f.login);
  await page.getByRole("link", { name: "Dữ liệu và đồng ý" }).click();
  await button(page, "Yêu cầu xóa").click();
  await page.getByRole("dialog").getByRole("button", { name: "Yêu cầu xóa" }).click();
  await expect(page.getByText("Đã nhận yêu cầu xóa")).toBeVisible();
  await expect(page.getByRole("link", { name: "Thêm mục đồng ý" })).toHaveCount(0);
  await page.getByRole("link", { name: "Về hồ sơ gia đình" }).click();
  await expect(page.getByText("Đã nhận yêu cầu xóa")).toBeVisible();
  await expect(page.getByRole("link", { name: "Xem và đồng ý" })).toHaveCount(0);
  await page.goto(`/consent/?student=${f.studentId}`);
  await expect(page.getByText("không thể đồng ý thêm")).toBeVisible();
  await expect(page.getByRole("checkbox")).toHaveCount(0);
});

test("chạm đúp ở câu hỏi đầu không tính là con đồng ý câu sau", async ({ page }) => {
  const f = await family([]);
  await signIn(page, f.login);
  await page.getByRole("link", { name: "Xem và đồng ý" }).click();
  await page.getByLabel(/^Dùng Học Trò AI/).check();
  await page.getByLabel(/^Nói chuyện bằng giọng/).check();
  await button(page, "Đồng ý, đưa máy cho con").click();
  const yes = page.locator("main button").first();
  await expect(yes).toBeEnabled();
  const box = (await yes.boundingBox())!;
  await page.mouse.dblclick(box.x + box.width / 2, box.y + box.height / 2);
  await expect(page.getByRole("heading", { name: "Bơ hỏi con nè" })).toBeVisible();
  await button(page, "Con không muốn").click();
  await expect(button(page, "Đưa máy cho Mèo Mun")).toBeVisible();
  const { consents } = await call<{ consents: { scope: string }[] }>("GET", `/consents?student_id=${f.studentId}`, undefined, f.parent);
  expect(consents.map((c) => c.scope)).toEqual(["app_use"]);
});

test("chỉ dùng bàn phím: sang bước mới thì focus đi theo, không rơi về đầu trang", async ({ page }) => {
  const press = async (name: string | RegExp) => { await button(page, name).focus(); await page.keyboard.press("Enter"); };
  const region = (name: string) => expect(page.getByRole("region", { name, exact: true })).toBeFocused();
  await startLesson(page, (await family()).kid);
  await toChallenge(page);
  await say(page, "Bơ nói sai, vì chia 3 phần thì miếng nhỏ hơn chia 2 phần nên 1/3 bé hơn 1/2");
  await expect(page.getByRole("heading", { name: "Thẻ Sự Thật" })).toBeFocused();
  await press("Đã xem xong");
  await region("Bắt lỗi");
  await press(/^Phần 1,/);
  await press("Cho Bơ xem hình");
  await expect(button(page, "Cho Bơ làm bài")).toBeVisible();
  await region("Bơ làm bài");
  await press("Cho Bơ làm bài");
  await expect(button(page, "Bơ làm đúng")).toBeVisible();
  await region("Bơ làm bài");
  await press("Nghỉ");
  await page.getByRole("dialog").getByRole("button", { name: "Nghỉ" }).focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: /^(Bơ nghỉ một lát|Thẻ Sự Thật)$/ })).toBeFocused();
});

test("điện thoại: Bơ hiểu thêm một phần thì icon Sổ tay có dấu, mở ra xem là hết", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 740 });
  await startLesson(page, (await family()).kid);
  const news = button(page, "Sổ tay Bơ, có phần Bơ mới hiểu");
  await expect(news).toHaveCount(0);
  // Lời giảng được chấm ở nền theo cặp nên Sổ tay cập nhật ở lượt sau đó
  for (const line of [RULES[0]!, "mình nghĩ vậy đó", "tại vì nó như vậy"]) await say(page, line);
  await expect(page.getByText(/^Bơ đã hiểu “So sánh hai phân số/)).toHaveCount(1);
  await news.click();
  await page.getByRole("dialog").getByText("Bơ đã hiểu").first().waitFor();
  await page.getByRole("dialog").getByRole("button", { name: "Đóng" }).click();
  await expect(news).toHaveCount(0);
  await expect(button(page, "Sổ tay Bơ")).toBeVisible();
});

test("hàng ký hiệu: chạm rồi gõ tiếp ngay, con trỏ không nhảy", async ({ page }) => {
  await startLesson(page, (await family()).kid);
  const box = page.locator("textarea");
  await expect(button(page, "mẫu số")).toHaveCount(0); // chưa gõ thì chưa chiếm chỗ
  await box.fill("1");
  await button(page, "/").click();
  await page.keyboard.type("3");
  await button(page, "<").click();
  await page.keyboard.type("1/2 ");
  await button(page, "vì").click();
  await expect(box).toHaveValue("1/3 < 1/2 vì ");
  await expect(box).toBeFocused();
});

test("bé bí trên máy nhỏ: lần đầu có gợi ý, lần sau có thanh phân số, phần cuối lời Bơ luôn trong màn", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 640 });
  await startLesson(page, (await family()).kid);
  const stage = page.getByRole("region", { name: "Dạy Bơ" });
  const spoken = stage.locator("[aria-live=polite] p");
  const endInView = () => expect.poll(async () => {
    const [box, line] = [await stage.boundingBox(), await spoken.last().boundingBox()];
    return !!box && !!line && line.y + line.height <= box.y + box.height + 1 && line.y >= box.y - line.height;
  }).toBe(true);
  await say(page, "con không biết");
  await expect(spoken.filter({ hasText: "Sổ tay ghi nè" })).toBeVisible();
  await expect(spoken.last()).toHaveText(/giống mẫu số thì mình xem số nào/, { timeout: 15_000 }); // Bơ hỏi lại câu đang hỏi
  await endInView();
  await say(page, "em chịu");
  await expect(button(page, "Cho Bơ xem hình")).toBeVisible();
  await expect(spoken.last()).toHaveText(/tô/);
  await endInView();
});

test("giáo viên tạo lớp rồi chép được tin nhắn giao bài cho phụ huynh", async ({ page, context }) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await page.goto("/register/");
  await page.getByLabel("Bạn là").selectOption("teacher");
  await page.getByLabel("Tên hiển thị").fill("Cô Hoa");
  await page.getByLabel("Email hoặc số điện thoại").fill(`${crypto.randomUUID()}@example.com`);
  await page.getByLabel("Mật khẩu").fill("mat-khau-1");
  await page.getByLabel("Mã mời giáo viên").fill("GIAOVIEN");
  await button(page, "Tạo tài khoản").click();
  await page.getByLabel("Thêm lớp").fill("4A3");
  await button(page, "Tạo lớp").click();
  const copied = async () => {
    await button(page, "Chép tin nhắn mời phụ huynh").click();
    await expect(page.getByRole("status")).toContainText("Đã chép");
    return page.evaluate(() => navigator.clipboard.readText());
  };
  const lesson = page.getByLabel("Bài lớp vừa học");
  await expect(lesson).toHaveValue("");
  const home = new URL("/", page.url()).href;
  const code = (await page.locator("strong").textContent())!;
  const general = await copied();
  for (const part of ["lớp 4A3", code, "Cô Hoa", `${home} `]) expect(general).toContain(part);
  await lesson.selectOption("So sánh phân số");
  await expect(page.getByLabel("Tin nhắn mời")).toHaveCount(0); // tin cũ không còn khớp với bài đang chọn
  const sent = await copied();
  for (const part of ["bài “So sánh phân số”", `${home}?bai=so-sanh-phan-so `]) expect(sent).toContain(part);
  await expect(page.getByText(sent.split("\n")[0]!)).toBeVisible();

  // Máy không cho chép (trình duyệt trong Zalo): vẫn đưa tin nhắn ra để chép tay
  await page.evaluate(() => Object.defineProperty(navigator, "clipboard", { value: undefined }));
  await button(page, "Chép tin nhắn mời phụ huynh").click();
  await expect(page.getByText("Máy không cho chép tự động")).toBeVisible();
  await expect(page.getByText(sent.split("\n")[0]!)).toBeVisible();
  const { violations } = await new AxeBuilder({ page }).analyze();
  expect(violations.map((v) => v.id)).toEqual([]);

  // Không tải được danh sách bài: mất ô chọn, tin nhắn chung vẫn chép được
  await page.route("**/topics*", (route) => route.abort());
  await page.reload();
  expect(await copied()).toBe(general);
  await expect(lesson).toHaveCount(0);
});

test("mở link giao bài: bài đó đứng đầu màn chọn bài, các bài khác vẫn mở được", async ({ page }) => {
  const { kid } = await family();
  const lessons = page.getByRole("listitem");
  const follow = async (code: string) => {
    await page.goto(`/?bai=${code}`);
    await expect.poll(() => page.evaluate(() => localStorage.getItem("hta.lesson"))).toBe(code);
    await enter(page, kid);
    await expect(lessons).toHaveCount(6);
  };
  await follow("so-sanh-phan-so");
  await expect(page.getByRole("heading", { level: 2 })).toHaveText(["Bài thầy cô giao", "Bài khác"]);
  await expect(lessons.nth(0)).toContainText("So sánh phân số");
  await expect(lessons.nth(1)).toContainText("Khái niệm phân số");
  for (const lesson of await lessons.getByRole("button").all()) await expect(lesson).toBeEnabled();
  const { violations } = await new AxeBuilder({ page }).analyze();
  expect(violations.map((v) => v.id)).toEqual([]);

  await follow("bai-khong-co");
  await expect(page.getByRole("heading", { level: 2 })).toHaveCount(0);
  await expect(lessons.nth(0)).toContainText("Khái niệm phân số");
});

test("trang đầu: trả lời xong thấy Thẻ Sự Thật, xem được báo cáo mẫu khi chưa có tài khoản", async ({ page }) => {
  await page.goto("/");
  for (const answer of ["Bơ nói đúng", "Bơ nói sai"]) {
    await button(page, answer).click();
    await expect(page.getByRole("heading", { name: "Thẻ Sự Thật" })).toBeFocused();
    await button(page, "Xem lại từ đầu").click();
  }
  await button(page, "Xem báo cáo mẫu").first().click();
  const sheet = page.getByRole("dialog");
  await expect(sheet.getByText("Buổi học minh họa")).toBeVisible();
  await expect(sheet.getByText("Thử hỏi con trong 2 phút")).toBeVisible();
  await sheet.getByRole("button", { name: "Đóng" }).click();
  await expect(sheet).toHaveCount(0);
});

test("đồng ý: nút luôn bấm được và nói rõ còn thiếu gì", async ({ page }) => {
  const f = await family([]);
  const login = `${crypto.randomUUID()}@example.com`;
  const { access_token } = await call<{ access_token: string }>("POST", "/auth/register", { role: "teacher", login_id: login, password: "mat-khau-1", nickname: "Cô Hoa", teacher_invite_code: "GIAOVIEN" });
  const { invite_code } = await call<{ invite_code: string }>("POST", "/classes", { name: "4A3" }, access_token);
  await signIn(page, f.login);
  await page.getByRole("link", { name: "Xem và đồng ý" }).click();
  const submit = button(page, "Đồng ý, đưa máy cho con");
  await submit.click();
  await expect(page.getByText("Con cần mục này để vào học")).toBeVisible();
  const use = page.getByLabel(/^Dùng Học Trò AI/);
  await expect(use).toBeFocused();
  await use.check();
  await page.getByLabel(/^Chia sẻ tiến độ/).check();
  await submit.click();
  const code = page.getByLabel("Mã lớp giáo viên gửi");
  await expect(code).toBeFocused();
  await expect(code).toHaveAccessibleDescription(/Nhập mã lớp gồm 6 ký tự/);
  await code.fill(invite_code);
  await submit.click(); // chưa thấy tên người nhận thì chưa được đi tiếp
  await expect(page.getByText("Người nhận dữ liệu: Cô Hoa")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Bơ hỏi con nè" })).toHaveCount(0);
  await submit.click();
  await expect(page.getByRole("heading", { name: "Bơ hỏi con nè" })).toBeVisible();
});
