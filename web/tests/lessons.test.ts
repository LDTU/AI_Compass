import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { draftInfo, PART_FIELDS, pageProblem, partProblems, placed, readField, writeField, type Part } from "@/lib/lessons";

// Đọc lúc chạy, không `import`: Docker dựng web mà không có thư mục api/
const mock = JSON.parse(readFileSync("../api/app/core/mock_lesson.json", "utf8")) as { parts: Part[] };
const part = mock.parts[0]!;
const paths = [...PART_FIELDS.knowledge, ...PART_FIELDS.wrongs].map(([p]) => p);

it("bản soạn từ trước, chưa có trang nguồn và lời giải, vẫn mở và lưu được", () => {
  const { lie: { right: _right, ...lie }, ...old } = structuredClone(part);
  expect(readField({ ...old, lie }, "lie.right")).toBe("");
  expect(partProblems({ ...old, lie })).toEqual({});
});

it("dữ liệu server trả về giữ đủ các trường mới, để lưu lại không mất", () => {
  const draft = { title: "a", opening: "b", parts: [{ ...part, page: 3, quiz: [{ text: "?", solve: "1 + 1 = 2", correct: "2", wrong: "3" }] }] };
  const info = {
    draft_id: "d", document_id: null, status: "pending_review", title: "a", source_label: "s", page_from: 1, page_to: 1, updated_at: "u",
    draft, findings: [], review: null, refusal: null, mock: false,
  };
  expect(draftInfo.parse(info).draft).toEqual(draft);
});

describe("sửa một phần của bài soạn", () => {
  it("đọc ra rồi ghi vào thì không đổi gì", () => {
    expect(paths.reduce((p, path) => writeField(p, path, readField(p, path)), part)).toEqual(part);
    expect(partProblems(part)).toEqual({});
  });
  it("danh sách mỗi dòng một mục, bỏ dòng trống; lời nhắc trống là không có", () => {
    expect(writeField(part, "lie.steps", "a\n\n b \n").lie.steps).toEqual(["a", "b"]);
    expect(writeField(part, "trap", "  ").trap).toBeNull();
    expect(writeField(part, "lie.right", " ").lie.right).toBeNull();
    expect(part.lie.steps).not.toEqual(["a", "b"]); // bản gốc còn nguyên để bấm "Bỏ thay đổi"
  });
  it("báo ngay ô trống, thiếu bước và bước sai không có thật", () => {
    const one = writeField(writeField(part, "rule", " "), "lie.steps", "chỉ một bước");
    expect(partProblems({ ...one, lie: { ...one.lie, wrong_step: 2 }, quiz: [{ text: "?", correct: "", wrong: "1" }] })).toEqual({
      rule: "empty", "lie.steps": "count", "lie.wrong_step": "step", "quiz.0.correct": "empty",
    });
  });
});

it("khoảng trang", () => {
  expect(pageProblem(3, 4, 6)).toBeNull();
  expect(pageProblem(4, 3, 6)).toBe("limit");
  expect(pageProblem(1, 13, 99)).toBe("limit");
  expect(pageProblem(5, 7, 6)).toBe("outside");
  expect(pageProblem(1.5, 2, 6)).toBe("limit");
});

it("ghép thẻ vào chỗ trống", () => {
  expect(placed({ frame: "Lấy {1} {2}", slots: [["a", "b"], ["c", "d"]], right: [1, 2], mistake: [2, 1], right_sum: null, mistake_sum: null }, [1, 2])).toBe("Lấy a d");
});
