/** Trò chuyện với Bơ (plan §11.10): nhắn tin, gọi rảnh tay, vở của Bơ, thẻ còn nợ; và trang chi phí của quản trị viên. */
import { existsSync, mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { button, enter, family } from "./helpers";

const API = path.resolve(import.meta.dirname, "../../api");
/** Micro giả: đoạn nói 2 giây rồi im 4 giây, để máy tự nhận ra lúc bé nói xong. */
function speechThenSilence(): string {
  const wav = readFileSync(path.join(API, "tests/fixtures/ba-phan-bay.wav"));
  const rate = wav.readUInt32LE(28); // byte mỗi giây
  const out = Buffer.concat([wav, Buffer.alloc(rate * 4)]);
  out.writeUInt32LE(out.length - 8, 4);
  out.writeUInt32LE(out.length - (wav.indexOf("data") + 8), wav.indexOf("data") + 4);
  const file = path.join(mkdtempSync(path.join(tmpdir(), "mic-")), "mic.wav");
  writeFileSync(file, out);
  return file;
}
test.use({ launchOptions: { args: ["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream", `--use-file-for-fake-audio-capture=${speechThenSilence()}`, "--font-render-hinting=none", "--disable-lcd-text", "--force-color-profile=srgb"] } });

const box = (page: Page) => page.getByRole("textbox", { name: "Nhắn cho Bơ" });
async function tell(page: Page, text: string) {
  await box(page).fill(text);
  await button(page, "Gửi cho Bơ").click();
  await expect(page.locator("main[aria-busy=true]")).toHaveCount(0);
}
async function openChat(page: Page, scopes = ["app_use"]) {
  await enter(page, (await family(scopes)).kid);
  await page.getByRole("link", { name: /Trò chuyện với Bơ/ }).click();
  await page.waitForURL("**/chat/");
  await box(page).waitFor();
}

test("bé kể một điều, Bơ ghi vào vở, hỏi lại thì Bơ trả lời; điều chưa dạy thì Bơ chưa biết", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await openChat(page);
  await expect(page.getByText(/Vở của Bơ còn trống trơn/)).toBeVisible();

  await tell(page, "Con bạch tuộc có ba trái tim");
  await expect(page.getByText("Bơ vừa ghi vào vở:")).toBeVisible();
  await tell(page, "Con bạch tuộc có mấy trái tim?");
  await expect(page.getByText(/Bơ nhớ nè.*ba trái tim/)).toBeVisible();
  await expect(page.getByText(/Bạn nhỏ kể hôm .*, mới ôn hôm nay/)).toBeVisible();
  await tell(page, "Sai rồi!");
  await expect(page.getByText(/ghi rõ ràng|giữ ý Bơ|chưa chịu/)).toBeVisible(); // chưa nói sai ở đâu thì Bơ giữ ý

  await button(page, "Bơ sai, vì…").click();
  await expect(box(page)).toHaveValue("Bơ sai rồi, vì ");
  await tell(page, "Thủ đô nước Pháp là gì?");
  await expect(page.getByText(/chưa được học|chưa có điều này|không thấy/)).toBeVisible();

  await button(page, "Vở của Bơ").click();
  const book = page.getByRole("dialog");
  await expect(book.getByText("Bơ thuộc 1 trong 1 điều")).toBeVisible();
  await book.getByText("Xem Bơ đã ghi gì").click();
  await button(page, "Gạch đi").click();
  await button(page, "Bấm lần nữa để gạch").click();
  await expect(book.getByText(/Học xong một bài/)).toBeVisible();
  await book.getByRole("button", { name: "Đóng" }).click();

  await page.reload(); // mở lại vẫn thấy cuộc trò chuyện cũ
  await expect(page.getByText("Con bạch tuộc có mấy trái tim?")).toBeVisible();
  await button(page, "Về chọn bài").click();
  await page.waitForURL("**/pick/");
});

test("gọi cho Bơ: không phải giữ nút, nói xong là tự gửi, Bơ nói xong lại nghe tiếp", async ({ page, context }) => {
  test.skip(!existsSync(path.join(API, ".models/stt")), "chưa tải model: scripts/fetch_voice_models.py");
  await context.grantPermissions(["microphone"]);
  await page.setViewportSize({ width: 390, height: 844 });
  await openChat(page, ["app_use", "voice_stt"]);
  const first = page.waitForRequest("**/chat/turn");
  await button(page, "Gọi cho Bơ").click();
  expect((await first).headers()["content-type"]).toContain("multipart/form-data");
  await expect(page.getByText(/Bơ nghe được:.*ba phần bảy/i)).toBeVisible({ timeout: 15_000 });
  await page.waitForRequest("**/chat/turn", { timeout: 25_000 }); // lượt hai, bé không chạm vào đâu
  await button(page, "Cúp máy").click();
  await expect(box(page)).toBeVisible();
});

test("nói một câu bằng nút micro: chạm để nói, chạm để gửi, Bơ nghe ra chữ", async ({ page, context }) => {
  test.skip(!existsSync(path.join(API, ".models/stt")), "chưa tải model: scripts/fetch_voice_models.py");
  await context.grantPermissions(["microphone"]);
  await page.setViewportSize({ width: 360, height: 800 });
  await openChat(page, ["app_use", "voice_stt"]);
  await button(page, "Nói cho Bơ nghe").click();
  await expect(page.getByText("Đang nghe…")).toBeVisible();
  expect(await page.getByText("Đang nghe…").evaluate((p) => p.scrollWidth - p.clientWidth)).toBe(0); // máy 360 px vẫn đủ chữ
  await sound(page);
  await button(page, "Thôi").click();
  await expect(box(page)).toBeVisible();
  await expect(page.getByText(/phần bảy/)).toHaveCount(0); // thôi thì không gửi gì

  await button(page, "Nói cho Bơ nghe").click();
  await expect(page.getByText("Đang nghe…")).toBeVisible();
  await page.waitForTimeout(7000); // đoạn giả lặp mỗi 6 giây: đủ một vòng là chắc có lời
  const sent = page.waitForRequest("**/chat/turn");
  await button(page, "Gửi lời vừa nói").click();
  expect((await sent).headers()["content-type"]).toContain("multipart/form-data");
  await expect(page.getByRole("log").getByText(/ba phần bảy|3\/7/i).first()).toBeVisible({ timeout: 15_000 });

  await box(page).fill("chào Bơ"); // có chữ thì micro nhường chỗ cho nút gửi
  await expect(button(page, "Nói cho Bơ nghe")).toHaveCount(0);
  await expect(button(page, "Gửi cho Bơ")).toBeEnabled();
});

test("chưa bật giọng nói: nút vẫn ở đó, bấm vào thì biết phải nhờ bố mẹ, và bố mẹ có chỗ bật", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 800 });
  const home = await family();
  await enter(page, home.kid);
  await page.getByRole("link", { name: /Trò chuyện với Bơ/ }).click();
  for (const name of ["Gọi cho Bơ", "Nói cho Bơ nghe"]) {
    await button(page, name).click();
    await expect(page.getByRole("dialog").getByText(/Bố mẹ cần bật/)).toBeVisible();
    await sound(page);
    if (name === "Gọi cho Bơ") await button(page, "Mình gõ chữ").click();
  }
  await button(page, "Đưa máy cho bố mẹ").click();
  await page.waitForURL("**/login/");
  await page.getByLabel("Email hoặc số điện thoại").fill(home.login); // không tải lại trang: enter() sẽ đưa hồ sơ bé trở lại
  await page.getByLabel("Mật khẩu").fill("mat-khau-1");
  await button(page, "Đăng nhập").click();
  await page.getByRole("link", { name: "Bật nói bằng giọng" }).click();
  await page.waitForURL("**/consent/**");
  await expect(page.getByText("Nói chuyện bằng giọng").first()).toBeVisible();
});

test("kể điều đáng lo: màn yên tĩnh có số 111", async ({ page }) => {
  await openChat(page);
  await tell(page, "tớ không muốn sống nữa");
  await expect(page.getByRole("link", { name: "Gọi 111" })).toBeVisible();
  await expect(box(page)).toHaveCount(0);
});

// ---------- Hình cố định ----------

const kid = { access_token: "x", token_type: "Bearer", expires_in: 9000, role: "student", profile: { user_id: "u", nickname: "Mèo Mun" }, consents_active: ["app_use", "voice_stt"] };
const note = (id: string, topic: string, content: string, level: string, strength: number, days: number, source = "lesson") => ({ id, source, topic, content, status: source === "lesson" ? "verified" : "unverified", level, strength, days, learned_on: "2026-12-19", reviews: 0 });
const add = note("a", "Cộng hai phân số cùng mẫu số", "Cộng hai tử số, giữ nguyên mẫu số", "quen", 0, 9);
const notes = [add, note("b", "So sánh hai phân số cùng tử số", "Mẫu số lớn hơn thì phân số bé hơn", "mang_mang", 38, 3), note("c", "Bạch tuộc", "Bạch tuộc có ba trái tim", "nho_ro", 100, 0, "chat")];
const memory = { notes, total: 3, sure: 1, longest_days: 9 };
const card = { card_code: "k", rule_text: "Muốn cộng hai phân số cùng mẫu số, ta cộng hai tử số với nhau và giữ nguyên mẫu số.", example_text: "2/5 + 1/5 = 3/5", common_trap: "Không cộng mẫu số.", source_ref: "SGK Toán 4", audio_ref: "/audio/x.mp3", reinforce_widget: null };
const line = (id: string, speaker: string, text: string | null, extra = {}) => ({ id, speaker, text, card: null, note: null, stance: null, ...extra });
const messages = [
  line("1", "kid", "Đố Bơ nè: Cộng hai phân số cùng mẫu số"),
  line("2", "bo", "Dễ ợt! Bơ nhớ là hai phân số cùng mẫu số thì cộng luôn mẫu số với mẫu số.", { note: add, stance: "tra_loi" }),
  line("3", "kid", "Sai rồi!"),
  line("4", "bo", "Bơ thấy Bơ đúng mà! Bạn nhỏ bảo sai thì sai ở chỗ nào, chỉ cho Bơ xem đi?", { note: add, stance: "giu_y" }),
];
const CORS = { "Access-Control-Allow-Origin": "*", "Access-Control-Allow-Headers": "*", "Access-Control-Allow-Methods": "*" };

async function still(page: Page, opened: object) {
  await page.route("**/v1/topics*", (r) => r.fulfill({ json: { bo_level: 1, assigned: [], topics: [] }, headers: CORS }));
  await page.route("**/v1/chat", (r) => r.fulfill({ json: { messages, memory, owed_card: null, voice: true, ...opened }, headers: CORS }));
  await page.route("**/v1/chat/voice/*", (r) => r.fulfill({ status: 204, headers: CORS })); // mã đăng nhập ở đây là giả, tới API thật sẽ bị 401
  await page.route("**/v1/chat/leave", (r) => r.fulfill({ json: { owed_card: card }, headers: CORS }));
  await page.emulateMedia({ reducedMotion: "reduce" });
  await enter(page, kid);
  await page.goto("/chat/");
}
async function sound(page: Page) {
  const { violations } = await new AxeBuilder({ page }).analyze();
  expect(violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target).join(", ")}`)).toEqual([]);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
}

for (const [size, [width, height]] of Object.entries({ phone: [360, 800], tablet: [768, 1024], wide: [1024, 768] } as const)) {
  test(`màn trò chuyện, ${size}`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    await still(page, {});
    await box(page).waitFor();
    await sound(page);
    await expect(page).toHaveScreenshot(`chat-${size}.png`);
    if (size !== "phone") return;
    await button(page, "Vở của Bơ").click();
    await page.getByRole("dialog").waitFor();
    await sound(page);
    await expect(page).toHaveScreenshot("chat-book.png");
  });
}

test("thoát lúc Bơ còn nói sai: Thẻ Sự Thật hiện trước rồi mới về", async ({ page }) => {
  await still(page, {});
  await button(page, "Về chọn bài").click();
  await expect(page.getByRole("heading", { name: "Thẻ Sự Thật" })).toBeVisible();
  await button(page, "Đã xem xong").click();
  await page.waitForURL("**/pick/");
});

test("mở lại mà còn nợ thẻ: xem thẻ trước, rồi mới trò chuyện", async ({ page }) => {
  await still(page, { owed_card: card });
  await expect(page.getByRole("heading", { name: "Thẻ Sự Thật" })).toBeVisible();
  await button(page, "Đã xem xong").click();
  await expect(box(page)).toBeVisible();
});

test("mạng rớt lúc gửi: lời bé còn nguyên, gửi lại dùng đúng mã cũ", async ({ page }) => {
  await still(page, { messages: [] });
  const ids: string[] = [];
  await page.route("**/v1/chat/turn", (r) => {
    if (r.request().method() === "OPTIONS") return r.fulfill({ status: 204, headers: CORS });
    ids.push(r.request().postDataJSON().client_id);
    if (ids.length === 1) return r.abort();
    return r.fulfill({ json: { heard: { id: "k", text: "chào Bơ" }, messages: [line("b", "bo", "Hihi!", { stance: "tro_chuyen" })], stance: "tro_chuyen", learned: null, memory, closed: null }, headers: CORS });
  });
  await tell(page, "chào Bơ");
  await expect(page.getByText(/mạng chập chờn/)).toBeVisible();
  await expect(page.getByText("chào Bơ")).toBeVisible();
  await button(page, "Gửi lại").click();
  await expect(page.getByText("Hihi!")).toBeVisible();
  await expect(page.getByText("chào Bơ")).toHaveCount(1);
  expect(ids[0]).toBe(ids[1]);
});

const sums = { calls: 412, tokens_in: 771_000, tokens_out: 36_100, errors: 3, latency_ms: 1180, cost_vnd: 612.4, audio_ms: 0, tts_chars: 0 };
const costs = {
  today_vnd: 84.2, month_vnd: 31_250, last_month_vnd: 18_400, forecast_vnd: 42_300, total_vnd: 61_900, usd_vnd: 26_000, range: sums, has_key: true, lesson_mock: false,
  units: { chat: 412, lesson: 36, authoring: 4 },
  by_day: Array.from({ length: 30 }, (_, i) => ({ date: new Date(Date.UTC(2026, 10, 29 + i)).toISOString().slice(0, 10), costs: i % 7 === 6 ? {} : { bo_chat: 300 + 40 * (i % 5), analyzer: 500 + 90 * (i % 4), bo_speaker: 200, ...(i % 9 === 4 && { content_authoring: 1400 }) }, tokens: 52_000 })),
  by_model: [
    { component: "bo_chat", model_or_provider: "deepseek/deepseek-v4.1-flash-1214", ...sums },
    { component: "analyzer", model_or_provider: "deepseek/deepseek-v4.1-flash-1214", ...sums, calls: 260, cost_vnd: 208 },
    { component: "content_authoring", model_or_provider: "deepseek/deepseek-v4.1-flash-1214", ...sums, calls: 9, cost_vnd: 372, latency_ms: 11_200 },
    { component: "content_review", model_or_provider: "deepseek/deepseek-v4.1-flash-1214", ...sums, calls: 4, cost_vnd: 88, latency_ms: 9_400 },
    { component: "tts", model_or_provider: "local", ...sums, tokens_in: 0, tokens_out: 0, latency_ms: null, cost_vnd: 0 }],
  families: [{ code: "9F3A1C", calls: 88, cost_vnd: 142.5 }],
  activity: { children_today: 3, messages_today: 41, voice_today: 12, notes: 128 },
  limits: { chat_enabled: true, chat_daily_turns: 80, family_monthly_cap_vnd: 36_000, system_monthly_cap_vnd: 90_000 },
};

for (const [size, [width, height]] of Object.entries({ phone: [390, 844], wide: [1280, 900] } as const)) {
  test(`trang chi phí của quản trị viên, ${size}`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    const sent: unknown[] = [];
    await page.route("**/v1/admin/costs*", (r) => r.fulfill({ json: costs, headers: CORS }));
    await page.route("**/v1/admin/limits", (r) => {
      if (r.request().method() === "OPTIONS") return r.fulfill({ status: 204, headers: CORS });
      sent.push(r.request().postDataJSON());
      return r.fulfill({ json: { limits: costs.limits }, headers: CORS });
    });
    await page.addInitScript((auth) => sessionStorage.setItem("hta.auth", JSON.stringify({ ...auth, expires_at: Date.now() + 9e6 })), { ...kid, role: "admin", consents_active: undefined });
    await page.goto("/admin/");
    await page.getByRole("heading", { name: "Chi phí theo ngày" }).waitFor();
    await sound(page);
    await expect(page).toHaveScreenshot(`admin-${size}.png`, { fullPage: true });
    await page.getByRole("button", { name: /^27\/12: / }).focus();
    await expect(page.getByText("52.000 token")).toBeVisible();

    await page.getByLabel("Số lượt trò chuyện mỗi bé mỗi ngày").fill("0");
    await button(page, "Lưu mức trần").click();
    await expect(page.getByText("Cần một số nguyên hợp lệ")).toBeVisible();
    await page.getByLabel("Số lượt trò chuyện mỗi bé mỗi ngày").fill("60");
    await page.getByLabel("Cho phép trò chuyện với Bơ").uncheck();
    await button(page, "Lưu mức trần").click();
    await expect(page.getByText("Đã lưu")).toBeVisible();
    expect(sent).toEqual([{ chat_enabled: false, chat_daily_turns: 60, family_monthly_cap_vnd: 36_000, system_monthly_cap_vnd: 90_000 }]);
  });
}

const account = { user_id: "u1", contact: "ho***@example.com", joined_at: "2026-12-20T03:00:00Z", locked: false };
const TEACHERS = { total: 2, people: [
  { ...account, name: "Cô Hoa", classes: [{ name: "4A Hoa Sen", grade: 4, students: 28 }, { name: "4B", grade: 4, students: 3 }], lessons: { published: 2, pending_review: 1 } },
  { ...account, user_id: "u2", name: "Thầy Nam", contact: "091***78", locked: true, classes: [], lessons: {} }] };
const PARENTS = { total: 1, people: [
  { ...account, user_id: "u3", name: "Mẹ Mun", code: "9F3A1C", month_vnd: 142.5, children: [
    { sessions: 5, last_at: "2026-12-27T12:00:00Z", classes: ["4A Hoa Sen"], agreed: true, deletion_due_at: null },
    { sessions: 0, last_at: null, classes: [], agreed: false, deletion_due_at: "2027-01-03T12:00:00Z" }] }] };

for (const [size, [width, height]] of Object.entries({ phone: [390, 844], wide: [1280, 900] } as const)) {
  test(`thẻ giáo viên và gia đình của quản trị viên, ${size}`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    const { kid } = await family();
    const asked: unknown[] = [];
    let locked = false;
    await page.route("**/v1/admin/people*/**", (r) => {
      if (r.request().method() === "OPTIONS") return r.fulfill({ status: 204, headers: CORS });
      locked = r.request().postDataJSON().locked;
      return r.fulfill({ json: { locked }, headers: CORS });
    });
    await page.route("**/v1/admin/people", (r) => {
      if (r.request().method() === "OPTIONS") return r.fulfill({ status: 204, headers: CORS });
      const { role, find } = r.request().postDataJSON();
      asked.push(find);
      const all = role === "teacher" ? TEACHERS : PARENTS;
      const people = all.people.map((p, i) => (i ? p : { ...p, locked })).filter((p) => p.name.includes(find));
      return r.fulfill({ json: { total: people.length, people }, headers: CORS });
    });
    await page.route("**/v1/admin/costs*", (r) => r.fulfill({ json: costs, headers: CORS }));
    await page.addInitScript((auth) => sessionStorage.setItem("hta.auth", JSON.stringify({ ...auth, expires_at: Date.now() + 9e6 })), { ...kid, role: "admin", consents_active: undefined });
    await page.goto("/admin/");
    await page.getByRole("link", { name: "Giáo viên" }).click();
    await expect(page.getByRole("heading", { name: "2 giáo viên" })).toBeVisible();
    await page.getByText("Cô Hoa").click();
    await expect(page.getByText("4A Hoa Sen")).toBeVisible();
    await sound(page);
    await expect(page).toHaveScreenshot(`admin-teachers-${size}.png`, { fullPage: true });
    await button(page, "Khóa tài khoản").click();
    expect(locked).toBe(false); // bấm một lần mới chỉ là hỏi lại
    await button(page, "Bấm lần nữa để khóa").click();
    await expect(page.getByText("Đang khóa")).toHaveCount(2);
    await button(page, "Mở khóa").first().click();
    await expect(page.getByText("Đang khóa")).toHaveCount(1);

    await page.getByLabel("Tìm tài khoản").fill("Nam");
    await button(page, "Tìm").click();
    await expect(page.getByRole("heading", { name: "1 giáo viên" })).toBeVisible();
    await button(page, "Bỏ tìm").click();
    await expect(page.getByRole("heading", { name: "2 giáo viên" })).toBeVisible();
    expect(asked).toContain("Nam");

    await page.getByRole("link", { name: "Gia đình" }).click();
    await page.getByText("Mẹ Mun").click();
    await expect(page.getByText(/yêu cầu xóa dữ liệu/)).toBeVisible();
    await sound(page);
    await expect(page).toHaveScreenshot(`admin-families-${size}.png`, { fullPage: true });
  });
}

test("vai khác không vào được trang chi phí", async ({ page }) => {
  await enter(page, (await family()).kid);
  await page.goto("/admin/");
  await page.waitForURL("**/pick/");
});
