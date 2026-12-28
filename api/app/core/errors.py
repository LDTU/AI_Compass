"""Lỗi API theo khuôn {"error": {code, message, details}} (§13.1)."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

MESSAGES = {
    "VALIDATION_ERROR": (400, "Dữ liệu gửi lên chưa đúng."),
    "CHILD_ASSENT_REQUIRED": (400, "Bé từ 7 tuổi cần tự đồng ý cho từng mục."),
    "RECIPIENT_REQUIRED": (400, "Cần mã lớp để biết giáo viên nào nhận dữ liệu."),
    "UNAUTHENTICATED": (401, "Phiên đăng nhập đã hết, vui lòng đăng nhập lại."),
    "INVALID_CREDENTIALS": (401, "Thông tin đăng nhập chưa đúng."),
    "ACCOUNT_LOCKED": (403, "Tài khoản này đang bị khóa. Hãy liên hệ người quản lý ứng dụng để mở lại."),
    "FORBIDDEN_ROLE": (403, "Tài khoản này không dùng được chức năng này."),
    "NOT_GUARDIAN": (403, "Hồ sơ bé không thuộc tài khoản này."),
    "NOT_CLASS_OWNER": (403, "Lớp này không thuộc tài khoản này."),
    "CONSENT_REQUIRED": (403, "Cần phụ huynh và bé đồng ý trước."),
    "NOT_FOUND": (404, "Không tìm thấy."),
    "LOGIN_ID_TAKEN": (409, "Email hoặc số điện thoại này đã có tài khoản."),
    "TURN_IN_PROGRESS": (409, "Bơ đang trả lời câu trước."),
    "SESSION_ENDED": (409, "Buổi học này đã kết thúc."),
    "INVALID_PHASE": (409, "Chưa làm được bước này lúc này."),
    "NOT_ENOUGH_STARS": (409, "Chưa đủ sao để đổi món này."),
    "NOTEBOOK_LOCKED": (409, "Bơ đang làm bài nên chưa sửa Não của Bơ được."),
    "ALREADY_VERIFIED": (409, "Câu này đã chấm rồi."),
    "SESSION_OPEN_OTHER_CONCEPT": (409, "Đang có một buổi học khác chưa xong."),
    "DELETION_PENDING": (409, "Dữ liệu của bé đang chờ xóa theo yêu cầu của phụ huynh."),
    "PAUSED_CONFLICT": (409, "Đang có một buổi học tạm dừng."),
    "CLIP_TOO_LARGE": (413, "Đoạn ghi âm quá dài."),
    "CLIP_TOO_SHORT": (422, "Đoạn ghi âm quá ngắn."),
    "FILE_TOO_LARGE": (413, "File quá lớn. Hãy tách lấy phần cần dùng rồi tải lại."),
    "PDF_UNREADABLE": (422, "Không đọc được file này. Hãy thử lưu lại thành PDF rồi tải lên."),
    "PDF_LOCKED": (422, "File PDF đang có mật khẩu. Hãy bỏ mật khẩu rồi tải lại."),
    "PDF_TOO_LONG": (422, "File có hơn 600 trang. Hãy tách ra từng tập."),
    "DRAFT_LOCKED": (409, "Bài này không còn sửa được ở bước hiện tại."),
    "DRAFT_HAS_ERRORS": (409, "Bài còn lỗi cần sửa trước khi duyệt."),
    "DRAFT_CHANGED": (409, "Bài vừa có thay đổi, hãy xem lại rồi duyệt."),
    "PARTS_NOT_CHECKED": (400, "Cần xác nhận đã đọc từng phần trước khi duyệt."),
    "DAILY_LIMIT": (429, "Hôm nay đã soạn đủ số bài cho phép, mai làm tiếp."),
    "RATE_LIMITED": (429, "Thao tác hơi nhanh, chờ một chút rồi thử lại."),
    "CHAT_CLOSED": (503, "Bơ đang nghỉ, lúc khác mình trò chuyện nha."),
    "FEATURE_DISABLED": (503, "Chức năng này chưa mở."),
    "PROVIDER_UNAVAILABLE": (503, "Dịch vụ đang bận, thử lại sau."),
}


class ApiError(Exception):
    def __init__(self, code: str, details: dict[str, Any] | None = None, message: str | None = None) -> None:
        self.code = code
        self.status, default = MESSAGES[code]
        self.message = message or default
        self.details = details or {}
        super().__init__(code)

    def body(self) -> dict[str, Any]:
        return {"error": {"code": self.code, "message": self.message, "details": self.details}}


def install(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api_error(_: Request, exc: ApiError) -> JSONResponse:
        headers = {"Retry-After": "30"} if exc.status == 429 else None
        return JSONResponse(exc.body(), exc.status, headers)

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        # Không trả lại `input`: có thể chứa mật khẩu hoặc lời bé
        fields = [{"field": ".".join(map(str, e["loc"][1:])), "reason": e["type"]} for e in exc.errors()]
        return JSONResponse(ApiError("VALIDATION_ERROR", {"fields": fields}).body(), 400)
