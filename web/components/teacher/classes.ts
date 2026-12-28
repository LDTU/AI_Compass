import { useQuery, useQueryClient } from "@tanstack/react-query";
import * as z from "zod/mini";
import { get, patch } from "@/lib/api";
import { noteDisplay, schoolClass, topics, type SchoolClass } from "@/lib/schemas";

const list = z.object({ classes: z.array(schoolClass) });
const KEY = ["classes"];

export const useClasses = (enabled = true) => useQuery({ queryKey: KEY, queryFn: async () => (await get(list, "/classes")).classes, enabled, staleTime: 0 });

/** Sửa lớp rồi thay ngay trong danh sách đang hiện bằng bản server trả về. */
export function useEditClass() {
  const client = useQueryClient();
  return async (id: string, changes: { name?: string; grade?: number; assigned_concept_code?: string | null; new_code?: true }) => {
    const row = await patch(schoolClass, `/classes/${id}`, changes);
    client.setQueryData<SchoolClass[]>(KEY, (old) => old?.map((c) => (c.class_id === id ? row : c)));
  };
}

/** Mọi bài giáo viên này giao được: thư viện chung và bài tự soạn. */
export const useLessons = (enabled = true) => useQuery({ queryKey: ["topics", "teacher"], queryFn: async () => (await get(topics, "/topics")).topics, enabled });

const progress = z.object({
  code: z.string(), name: z.string(), level: noteDisplay, understood: z.number(), parts: z.number(),
  practice: z.array(z.string()), sessions: z.number(), last_at: z.string(),
});
export const roster = z.object({
  students: z.array(z.object({ student_id: z.string(), nickname: z.string(), joined_at: z.string(), lessons: z.nullable(z.array(progress)) })),
});
export type Pupil = z.infer<typeof roster>["students"][number];
