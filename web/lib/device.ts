/** Máy này đang nhớ gia đình nào. Thẻ lưu ở đây chỉ mở được hồ sơ bé; phần của bố mẹ vẫn hỏi mật khẩu.
 * Không phụ thuộc gì để trang đầu dùng được mà không nặng thêm. */
export const HOME = "hta.home";
/** Giáo viên không có hồ sơ bé nên không có `token`. */
export type Home = { token?: string; nickname: string; expires_at: number };

export function getHome(): Home | null {
  try {
    const home: Home | null = JSON.parse(localStorage.getItem(HOME) ?? "null");
    return home && home.expires_at > Date.now() ? home : null;
  } catch {
    return null; // storage bị chặn hoặc dữ liệu hỏng: coi như máy chưa nhớ ai
  }
}

export function forget(): void {
  try {
    localStorage.removeItem(HOME);
  } catch {
    // không ghi được thì cũng không có gì để xóa
  }
}
