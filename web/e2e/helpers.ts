import { expect, type Page } from "@playwright/test";

export const API = "http://localhost:8765/v1";
type Json = Record<string, unknown>;

export async function call<T = Json>(method: string, path: string, body?: unknown, token?: string): Promise<T> {
  const response = await fetch(API + path, {
    method,
    headers: { "Content-Type": "application/json", ...(token && { Authorization: `Bearer ${token}` }) },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!response.ok) throw new Error(`${method} ${path}: ${response.status} ${await response.text()}`);
  return (response.status === 204 ? undefined : response.json()) as Promise<T>;
}

type Auth = Json & { access_token: string };
export type Family = { login: string; parent: string; studentId: string; kid: Auth };

export async function family(scopes = ["app_use"]): Promise<Family> {
  const login = `${crypto.randomUUID()}@example.com`;
  const parent = (await call<Auth>("POST", "/auth/register", { login_id: login, password: "mat-khau-1", nickname: "Mẹ Mun" })).access_token;
  const { student_id } = await call<{ student_id: string }>("POST", "/students", { nickname: "Mèo Mun", birth_year: 2017 }, parent);
  if (scopes.length) await call("POST", "/consents", {
    action: "grant", student_id, policy_version: "privacy-2027-01",
    scopes: scopes.map((scope) => ({ scope, child_assent: { assented: true } })),
  }, parent);
  const kid = scopes.length ? await call<Auth>("POST", "/auth/login", { grant_type: "child_profile", student_id }, parent) : ({} as Auth);
  return { login, parent, studentId: student_id, kid };
}

export async function signIn(page: Page, login: string): Promise<void> {
  await page.goto("/login/");
  await page.getByLabel("Email hoặc số điện thoại").fill(login);
  await page.getByLabel("Mật khẩu").fill("mat-khau-1");
  await button(page, "Đăng nhập").click();
}

/** Máy đang nhớ gia đình: bố mẹ chỉ gõ mật khẩu. */
export async function unlock(page: Page, password = "mat-khau-1"): Promise<void> {
  await button(page, "Phần của bố mẹ").click();
  await page.getByLabel("Mật khẩu").fill(password);
  await page.getByRole("dialog").getByRole("button", { name: "Đăng nhập" }).click();
}

/** Mở app với hồ sơ bé đã chọn sẵn. */
export async function enter(page: Page, kid: Json): Promise<void> {
  await page.addInitScript((auth) => {
    if (!sessionStorage.getItem("hta.auth")) sessionStorage.setItem("hta.auth", JSON.stringify({ ...auth, expires_at: Date.now() + 9e6 }));
  }, kid);
  await page.goto("/pick/");
}

export const button = (page: Page, name: string | RegExp) => page.getByRole("button", { name });

export async function startLesson(page: Page, kid: Json, lesson = /So sánh phân số/): Promise<void> {
  await enter(page, kid);
  await button(page, lesson).click();
  await page.waitForURL("**/learn/");
  await page.locator("textarea").waitFor();
}

export async function say(page: Page, text: string): Promise<void> {
  await page.locator("textarea").fill(text);
  await button(page, "Gửi cho Bơ").click();
  await expect(page.locator("main[aria-busy=true]")).toHaveCount(0);
}

export const RULES = ["cùng mẫu số thì tử số lớn hơn là phân số lớn hơn", "cùng tử số thì mẫu số càng lớn phân số càng bé"];

export async function toChallenge(page: Page): Promise<void> {
  const detective = page.getByText(/^(Bơ sắp nói một câu|Thám tử ơi)/); // báo trước, rồi mới hỏi đúng hay sai
  for (const line of [...RULES, "ví dụ 1/3 bé hơn 1/2", "ví dụ 1/3 bé hơn 1/2"]) {
    if (await detective.isVisible()) return;
    await say(page, line);
  }
  await detective.waitFor();
}
