/** Các màn của bé trên ba cỡ máy, dữ liệu cố định: hồi quy hình ảnh, a11y, kích thước chạm (§14.3, §14.9). */
import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { button, enter, family, signIn } from "./helpers";

const kid = { access_token: "x", token_type: "Bearer", expires_in: 9000, role: "student", profile: { user_id: "u", nickname: "Mèo Mun" }, consents_active: ["app_use"] };
const note = (ku_code: string, title: string, display: string, quote: string | null) => ({ ku_code, title, display, quote, applied: null as string | null, has_guide: ku_code !== "c", hint_text: "Cùng lấy số phần như nhau, chia thành nhiều phần hơn thì mỗi phần thế nào?" });
const notebook = [
  note("a", "So sánh hai phân số cùng mẫu số", "bo_da_hieu", "cùng mẫu số thì tử số lớn hơn là lớn hơn"),
  { ...note("b", "So sánh hai phân số cùng tử số", "dang_mo", "mẫu số to thì phân số to"), applied: "1/8 > 1/2" },
  note("c", "Nêu được ví dụ so sánh đúng", "chua_hoc", null),
];
const card = { card_code: "k", rule_text: "Hai phân số có cùng tử số: phân số có mẫu số lớn hơn thì bé hơn.", example_text: "1/3 < 1/2 vì cùng một cái bánh, chia 3 phần thì mỗi phần nhỏ hơn khi chia 2 phần.", common_trap: "Mẫu số lớn hơn không có nghĩa là phân số lớn hơn.", source_ref: "SGK Toán 4", audio_ref: "/audio/x.mp3", reinforce_widget: { parts: 3, target_shaded: 1 } };
const item = { item_id: "q1", position: 1, is_review: false, is_retake: false, question_text: "Dấu nào đúng giữa 1/4 và 1/6?", options: [{ id: "A", text: "1/4 < 1/6" }, { id: "B", text: "1/4 > 1/6" }, { id: "C", text: "1/4 = 1/6" }, { id: "D", text: "Bơ chưa được dạy phần này" }], bo_answer: { option_id: "A", explanation: "Bơ chọn 1/4 < 1/6 vì bạn nhỏ bảo: “mẫu số to thì phân số to” đó!" }, verify_mode: "judge", signal: null, resolved: false, correct_option_id: null };
const base = { session_id: "s", resumed: true, is_demo: false, nickname: "Mèo Mun", state: "TEACHING", phase_step: "NONE", input_mode: "text", concept: { code: "so-sanh-phan-so", name: "So sánh phân số", draws: true }, is_first_challenge: true, notebook, opening: { text: "", audio_ref: null, widget_suggest: { parts: 3 } }, bo_lines: [{ text: "Nếu hai phân số giống tử số thì mình xem số nào đây bạn nhỏ?" }], fake_fact: null, truth_card: null, can_skip_reinforce: false, can_start_exam: false, choices: null as { id: string; text: string }[] | null, builders: [{ ku_code: "b", title: "So sánh hai phân số cùng tử số", frame: "Hai phân số cùng tử số: mẫu số {a} thì phân số lớn hơn.", slots: [{ id: "a", options: [{ id: "1", text: "lớn hơn" }, { id: "2", text: "bé hơn" }] }] }], quiz: null, summary: null, warnings: [] };
const wrong = "Bơ thấy 3 lớn hơn 2, nên Bơ nghĩ 1/3 lớn hơn 1/2.";
const work = { problem: "1/3 và 1/2, phân số nào lớn hơn?", steps: ["Hai phân số cùng tử số là 1", "Nhìn mẫu số: 3 lớn hơn 2", "Mẫu số lớn hơn thì phân số lớn hơn", "Vậy 1/3 lớn hơn 1/2"] };
const summary = { text: "Hôm nay Bơ học được 1 điều bạn nhỏ dạy!", closing: { text: "Hẹn gặp lại!" }, notebook, ai_lesson: { code: "AI-1", text: "AI có thể nói sai mà nghe rất chắc chắn. Mình luôn kiểm tra lại nhé!" }, quiz: { bo_correct: 1, total: 2 }, exam: { passed: false, can_retake: true, bo_level: 1, level_up: false }, demo_radar: null };
const SESSIONS = {
  teach: { ...base, can_start_exam: true },
  work: { ...base, state: "CHALLENGE", phase_step: "CHALLENGE_ACTIVE", fake_fact: { text: wrong, work, marked_step: 3 }, bo_lines: [{ text: "Ơ, chỗ này hả? Vì sao chỗ này chưa ổn, bạn nhỏ giảng cho Bơ với!" }] },
  choices: { ...base, phase_step: "TWO_CHOICES", choices: [{ id: "a", text: "1/8 > 1/2, vì 8 lớn hơn 2" }, { id: "b", text: "1/8 < 1/2, chia càng nhiều phần thì mỗi phần càng bé" }], bo_lines: [{ text: "Bơ đang phân vân hai cách này. Bạn nhỏ chọn giúp Bơ nha!" }] },
  result: { ...base, state: "SUMMARY", summary, bo_lines: [{ text: "Vậy là Bơ nhớ đúng rồi nè!" }] },
  challenge: { ...base, state: "CHALLENGE", phase_step: "CHALLENGE_ACTIVE", fake_fact: { text: wrong, work: null, marked_step: null }, bo_lines: [{ text: wrong }] },
  card: { ...base, state: "CHALLENGE", phase_step: "TRUTH_CARD", truth_card: card, bo_lines: [{ text: "Ồ, Thẻ Sự Thật hiện ra rồi! Bạn nhỏ đọc giúp Bơ với!" }] },
  quiz: { ...base, state: "QUIZ", phase_step: "QUIZ_VERIFY", quiz: { items: [item, { ...item, item_id: "q2", position: 2 }] }, bo_lines: [{ text: item.bo_answer.explanation }] },
};
const done = { concept: "So sánh phân số", nickname: "Mèo Mun", summary: { ...summary, quiz: { bo_correct: 2, total: 2 }, exam: { passed: true, can_retake: false, bo_level: 2, level_up: true }, stars: 45 } };
const topics = { bo_level: 2, assigned: [], topics: [{ code: "t", name: "Phân số", is_draft: true, from_teacher: false, concepts: [["khai-niem-phan-so", "Khái niệm phân số", "bo_da_hieu"], ["so-sanh-phan-so", "So sánh phân số", "dang_mo"], ["phan-so-bang-nhau-rut-gon", "Phân số bằng nhau và rút gọn", "chua_hoc"], ["quy-dong-mau-so", "Quy đồng mẫu số", "chua_hoc"], ["phep-cong-phan-so", "Phép cộng phân số", "chua_hoc"], ["phep-tru-phan-so", "Phép trừ phân số", "chua_hoc"]].map(([code, name, practice_level], order) => ({ code, name, practice_level, order, available: true, passed: order === 0 })) }] };

const PRICES = { "mu-len": 20, "mu-non-la": 30, "mu-hoa": 40, "mu-cu-nhan": 80, "kinh-tron": 20, "kinh-ram": 45, "co-no": 15, "co-khan": 25, "co-ao-choang": 70, "choi-bong": 15, "choi-bong-bay": 25, "choi-dieu": 50 };
const corner = {
  level: 3, stars: 32,
  knowledge: { total: 11, sure: 7, fuzzy: 3, forgotten: 1, told: 2 },
  lessons: [["so-sanh-phan-so", "So sánh phân số", 3, 3, true], ["phan-so-bang-nhau-rut-gon", "Phân số bằng nhau và rút gọn", 4, 4, true], ["quy-dong-mau-so", "Quy đồng mẫu số", 2, 4, false]].map(([code, name, learned, total, passed]) => ({ code, name, learned, total, passed })),
  counts: { passed: 2, caught: 2, sessions: 4, reviews: 5 },
  items: Object.entries(PRICES).map(([code, price]) => ({ code, price, slot: code.split("-")[0], owned: ["mu-non-la", "co-khan", "choi-bong", "co-no"].includes(code), worn: ["mu-non-la", "co-khan", "choi-bong"].includes(code) })),
  earning: { learned: 5, kept: 2, caught: 10, passed: 20 },
};

async function show(page: Page, name: string): Promise<void> {
  const cors = { "Access-Control-Allow-Origin": "*", "Access-Control-Allow-Headers": "*" };
  await page.route("**/v1/topics*", (r) => r.fulfill({ json: topics, headers: cors }));
  await page.route("**/v1/sessions", (r) => r.fulfill({ json: SESSIONS[name as keyof typeof SESSIONS], headers: cors }));
  await page.route("**/v1/bo", (r) => r.fulfill({ json: corner, headers: cors }));
  await page.clock.install();
  await page.emulateMedia({ reducedMotion: "reduce" });
  await enter(page, kid);
  await button(page, /So sánh phân số/).waitFor();
  if (name === "pick") return;
  if (name === "corner") {
    await page.getByRole("link", { name: /Góc của Bơ/ }).click();
    await page.getByText("Bơ biết 11 điều").waitFor();
    return;
  }
  if (name === "done") {
    await page.evaluate((d) => sessionStorage.setItem("hta.done", JSON.stringify(d)), done);
    await page.goto("/done/");
  } else await button(page, /So sánh phân số/).click();
  await page.waitForURL(name === "done" ? "**/done/" : "**/learn/");
  await page.getByRole("img", { name: /^Bơ/ }).first().waitFor();
}

/** Mọi chữ bé nhìn thấy phải từ 18 px (§14.6.3). */
const smallText = (page: Page) => page.evaluate(() => {
  const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  const small: string[] = [];
  while (walk.nextNode()) {
    const el = walk.currentNode.parentElement!;
    if (!walk.currentNode.textContent!.trim() || !el.checkVisibility() || el.closest(".sr-only, script, style")) continue;
    if (parseFloat(getComputedStyle(el).fontSize) < 18) small.push(walk.currentNode.textContent!);
  }
  return small;
});

const SIZES = { phone: [360, 800], tablet: [768, 1024], wide: [1024, 768] } as const;

for (const [size, [width, height]] of Object.entries(SIZES)) {
  test.describe(size, () => {
    test.use({ viewport: { width, height } });
    for (const name of ["pick", "teach", "choices", "challenge", "work", "card", "quiz", "result", "done", "corner"]) {
      test(`${name}: hình, a11y, chạm`, async ({ page }) => {
        await show(page, name);
        await page.evaluate(() => document.fonts.ready);
        await page.clock.runFor(20_000); // tua tới lúc Bơ nói xong để hình đứng yên
        const { violations } = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"]).analyze();
        expect(violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target).join(", ")}`)).toEqual([]);
        const small = await page.locator("button:visible, a:visible").evaluateAll((els) =>
          els.map((e) => [e.getAttribute("aria-label") ?? e.textContent, e.getBoundingClientRect()] as const).filter(([, b]) => b.height < 47.5 || b.width < 47.5).map(([n]) => n),
        );
        expect(small).toEqual([]);
        expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
        expect(await smallText(page), "chữ dưới 18 px").toEqual([]);
        await expect(page).toHaveScreenshot(`${name}-${size}.png`, { fullPage: name === "corner" });
      });
    }
  });
}

// Máy nhỏ, máy xoay ngang, bàn phím ảo đang mở: Bơ và câu Bơ nói vẫn phải nhìn thấy trọn
const TIGHT = { "máy nhỏ": [360, 640], "xoay ngang": [740, 360], "bàn phím ảo mở": [390, 460] } as const;
for (const [size, [width, height]] of Object.entries(TIGHT)) {
  test(`${size}: thấy cả Bơ, câu Bơ nói và ô trả lời`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    await show(page, "challenge");
    await page.clock.runFor(20_000);
    const whole = { ratio: 0.98 };
    await expect(page.getByRole("img", { name: /^Bơ/ }).first()).toBeInViewport(whole);
    await expect(page.getByText("Bơ thấy 3 lớn hơn 2")).toBeInViewport(whole);
    await expect(page.locator("textarea")).toBeInViewport(whole);
    await expect(button(page, "Bơ sai, vì…")).toBeInViewport(whole);
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
  });
}

test("máy nhỏ mở thanh phân số: vẫn thấy Bơ và phần cuối câu Bơ hỏi", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 560 });
  await show(page, "teach");
  await button(page, "Tô hình").click();
  await expect(page.getByRole("img", { name: /^Bơ/ }).first()).toBeInViewport({ ratio: 0.98 });
  const asked = page.getByText("mình xem số nào đây bạn nhỏ?");
  await expect.poll(async () => {
    const [text, bar] = [await asked.boundingBox(), await page.locator("footer").boundingBox()];
    return text!.y + text!.height <= bar!.y;
  }).toBe(true);
});

test("Thẻ Sự Thật dài hơn màn vẫn thấy lối đi tiếp", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 640 });
  await show(page, "card");
  await expect(button(page, "Đã xem xong")).toBeInViewport({ ratio: 0.98 });
  await expect(page.getByRole("heading", { name: "Thẻ Sự Thật" })).toBeInViewport();
});

const ADULT = ["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"];
test("mọi trang người lớn không có lỗi a11y", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 740 });
  for (const path of ["/", "/login/", "/register/", "/privacy/"]) {
    await page.goto(path);
    const { violations } = await new AxeBuilder({ page }).withTags(ADULT).analyze();
    expect(violations.map((v) => `${path} ${v.id}: ${v.nodes.map((n) => n.target).join(", ")}`)).toEqual([]);
    const cut = await page.locator("main *").evaluateAll((els) => els.filter((e) => /auto|scroll/.test(getComputedStyle(e).overflowX) && e.scrollWidth > e.clientWidth).length);
    expect(cut, `${path} phải kéo ngang mới đọc hết`).toBe(0);
  }
});

test("trang của gia đình không có lỗi a11y", async ({ page }) => {
  const f = await family();
  await signIn(page, f.login);
  await button(page, "Đưa máy cho Mèo Mun").waitFor();
  for (const path of ["family", "consent", "data", "report"]) {
    await page.goto(`/${path}/?student=${f.studentId}`);
    await page.getByRole("heading", { level: 1 }).waitFor();
    await page.waitForLoadState("networkidle");
    const { violations } = await new AxeBuilder({ page }).withTags(ADULT).analyze();
    expect(violations.map((v) => `${path} ${v.id}: ${v.nodes.map((n) => n.target).join(", ")}`)).toEqual([]);
  }
});
