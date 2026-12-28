/** Đăng nhập, chọn hồ sơ và đăng xuất trên máy của gia đình. Tách khỏi `auth.ts` vì /learn không cần tới (trần JS). */
import * as z from "zod/mini";
import { request } from "./api";
import { getAuth, setAuth } from "./auth";
import { forget, getHome, HOME, type Home } from "./device";
import { auth, type Auth } from "./schemas";

const signedIn = z.extend(auth, { device_token: z.optional(z.string()) });
const profiles = z.object({
  students: z.array(z.object({ student_id: z.string(), nickname: z.string(), has_pin: z.boolean(), ready: z.boolean() })),
});
export type Profile = z.infer<typeof profiles>["students"][number];

/** Bấm đăng xuất là máy quên hẳn, khác với hết giờ. */
export function signOut(): void {
  forget();
  setAuth(null);
}

const send = async (method: string, path: string, body?: object, token = getHome()?.token) =>
  (await request(path, { method, headers: token ? { Authorization: `Bearer ${token}` } : {}, body: body && JSON.stringify(body) })).json();

/** Đăng nhập người lớn. `remember`: mở lại trình duyệt vẫn còn, và bé tự chọn được hồ sơ. */
export async function signIn(path: "/auth/login" | "/auth/register", body: object, remember: boolean): Promise<Auth["role"]> {
  const { device_token, ...me } = signedIn.parse(await send("POST", path, { ...body, remember }));
  forget(); // máy chỉ nhớ một gia đình
  if (remember) {
    try {
      localStorage.setItem(HOME, JSON.stringify({ token: device_token, nickname: me.profile.nickname, expires_at: Date.now() + me.expires_in * 1000 } satisfies Home));
    } catch {
      // không nhớ được thì vẫn dùng được trong tab này
    }
  }
  setAuth(me);
  return me.role;
}

export const unlock = (password: string) => signIn("/auth/login", { grant_type: "unlock", password }, true);
export const listProfiles = async () => profiles.parse(await send("GET", "/auth/profiles")).students;

/** Vào hồ sơ bé, bằng token phụ huynh đang mở hoặc bằng thẻ của máy. */
export async function enterAs(student_id: string, pin?: string): Promise<void> {
  setAuth(auth.parse(await send("POST", "/auth/login", { grant_type: "child_profile", student_id, pin })));
}

/** Trang chính của từng vai. */
export const START = { parent: "/family/", teacher: "/teacher/", student: "/pick/", admin: "/admin/" } as const;
export const startOf = () => { const me = getAuth(); return me && START[me.role]; };
