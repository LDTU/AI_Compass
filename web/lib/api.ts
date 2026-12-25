import { shared } from "@/copy/shared";
import type * as z from "zod/mini";
import { getAuth, setAuth } from "./auth";

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/v1";
export const DEMO = process.env.NEXT_PUBLIC_DEMO_MODE === "true";

export class ApiError extends Error {
  constructor(
    readonly code: string,
    message: string,
    readonly details: Record<string, unknown> = {},
  ) {
    super(message);
  }
}

const OFFLINE = () => new ApiError("OFFLINE", shared.offline);

/** Tín hiệu tự ngắt sau `ms`, gia hạn được: mạng rớt mà không báo lỗi thì `fetch` treo mãi, màn học kẹt theo. */
export function watchdog(ms: number) {
  const controller = new AbortController();
  let timer: ReturnType<typeof setTimeout>;
  const extend = () => {
    clearTimeout(timer);
    timer = setTimeout(() => controller.abort(OFFLINE()), ms);
  };
  extend();
  return { signal: controller.signal, extend, stop: () => clearTimeout(timer), abort: () => controller.abort() };
}

const WAIT_MS = 30_000;
export async function request(path: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers);
  const token = getAuth()?.access_token;
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (typeof init.body === "string") headers.set("Content-Type", "application/json");
  let response: Response;
  const limit = init.signal ? null : watchdog(WAIT_MS);
  try {
    response = await fetch(API_URL + path, { ...init, headers, signal: init.signal ?? limit?.signal });
  } catch (cause) {
    if (init.signal?.aborted) throw cause;
    throw OFFLINE();
  } finally {
    limit?.stop();
  }
  if (response.ok) return response;
  const body = await response.json().catch(() => null);
  const error = body?.error;
  if (response.status === 401 && token && error?.code === "UNAUTHENTICATED") setAuth(null);
  throw new ApiError(error?.code ?? "UNKNOWN", error?.message ?? shared.oops, error?.details);
}

async function json<S extends z.ZodMiniType>(schema: S, method: string, path: string, body?: unknown): Promise<z.infer<S>> {
  const response = await request(path, { method, body: body === undefined ? undefined : JSON.stringify(body) });
  return schema.parse(await response.json());
}

/** Tiếng của câu ghép riêng cho từng bé: lời giải thích đáp án (mã câu) hoặc `summary`. Không có thì blob rỗng. */
export const voiceOf = (session: string, line: string) => request(`/sessions/${session}/voice/${line}`).then((r) => r.blob());

export const get = <S extends z.ZodMiniType>(schema: S, path: string) => json(schema, "GET", path);
export const post = <S extends z.ZodMiniType>(schema: S, path: string, body?: unknown) => json(schema, "POST", path, body);
export const patch = <S extends z.ZodMiniType>(schema: S, path: string, body: unknown) => json(schema, "PATCH", path, body);
