"""Log JSON có cấu trúc. Chỉ ghi ID, mã luật, số đo; không bao giờ ghi lời bé, tên, token (P21)."""

from __future__ import annotations

import json
import logging
import sys
from datetime import UTC, datetime
from typing import Any

_logger = logging.getLogger("hoctroai")
_FORBIDDEN = {"text", "masked_text", "quote", "nickname", "real_name", "token", "password", "audio", "login_id", "email"}


class _Json(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        row = {
            "ts": datetime.now(UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "event": record.getMessage(),
            **getattr(record, "fields", {}),
        }
        if record.exc_info:
            # Chỉ loại lỗi và vị trí: thông điệp của DB/SDK có thể kèm dữ liệu
            exc = record.exc_info[1]
            tb = record.exc_info[2]
            while tb and tb.tb_next:
                tb = tb.tb_next
            row["exc"] = type(exc).__name__
            row["at"] = f"{tb.tb_frame.f_code.co_filename}:{tb.tb_lineno}" if tb else None
        return json.dumps(row, ensure_ascii=False, default=str)


def setup() -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(_Json())
    _logger.handlers = [handler]
    _logger.setLevel(logging.INFO)
    _logger.propagate = False


def _emit(level: int, event: str, exc_info: bool, fields: dict[str, Any]) -> None:
    if leaked := _FORBIDDEN & fields.keys():
        raise ValueError(f"Không được ghi log các trường {sorted(leaked)}")
    _logger.log(level, event, extra={"fields": fields}, exc_info=exc_info)


def info(event: str, **fields: Any) -> None:
    _emit(logging.INFO, event, False, fields)


def warning(event: str, **fields: Any) -> None:
    _emit(logging.WARNING, event, False, fields)


def exception(event: str, **fields: Any) -> None:
    _emit(logging.ERROR, event, True, fields)
