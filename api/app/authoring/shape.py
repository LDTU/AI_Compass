"""Khuôn JSON gửi cho LLM.

Có nhà cung cấp xếp khóa theo bảng chữ cái rồi mới cho model viết, nên model phải ghi `correct` trước khi viết `text`, tức là
chọn đáp án khi chưa có câu hỏi. Mỗi khóa vì vậy mang một chữ cái đứng đầu (`a_text`, `b_solve`, `c_correct`): xếp
kiểu nào thì thứ tự viết vẫn là thứ tự khai báo trong lớp Pydantic.
"""

from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel

_LIMITS = {
    "minLength": None, "maxLength": "tối đa {} ký tự", "minItems": "ít nhất {} mục", "maxItems": "tối đa {} mục",
    "minimum": "từ {}", "maximum": "đến {}",
}  # fmt: skip


def schema_of(model: type[BaseModel]) -> dict[str, Any]:
    return _strict(_plain(model.model_json_schema()))


def unlettered(data: Any) -> Any:
    """Câu trả lời của LLM với tên khóa như trong lớp Pydantic."""
    if isinstance(data, list):
        return [unlettered(d) for d in data]
    if isinstance(data, dict):
        return {re.sub(r"^[a-z]_", "", k): unlettered(v) for k, v in data.items()}
    return data


def lettered(data: Any, schema: dict[str, Any], node: dict[str, Any] | None = None) -> Any:
    """Ngược lại: viết `data` theo đúng khóa của `schema`, để đưa bản trước cho LLM sửa tiếp."""
    node = schema if node is None else node
    if "$ref" in node:
        node = schema["$defs"][node["$ref"].rsplit("/", 1)[-1]]
    for choice in node.get("anyOf", ()):
        if data is not None and choice.get("type") != "null":
            return lettered(data, schema, choice)
    if isinstance(data, list) and "items" in node:
        return [lettered(d, schema, node["items"]) for d in data]
    if isinstance(data, dict) and "properties" in node:
        names = {k[2:]: k for k in node["properties"]}
        keys = [k for k in names if k in data]
        return {names[k]: lettered(data[k], schema, node["properties"][names[k]]) for k in keys}
    return data


def _plain(node: Any) -> Any:
    """Chỉ dùng các từ khóa mọi nhà cung cấp hiểu; giới hạn độ dài chuyển thành lời dặn."""
    if isinstance(node, list):
        return [_plain(n) for n in node]
    if not isinstance(node, dict):
        return node
    notes = [
        say.format(node[key]) for key, say in _LIMITS.items() if say and key in node and not isinstance(node[key], dict)
    ]
    out = {k: _plain(v) for k, v in node.items() if k not in _LIMITS and k not in ("title", "description")}
    if "properties" in node:
        out["properties"] = {k: _plain(v) for k, v in node["properties"].items()}
    if notes:
        out["description"] = ", ".join(notes)
    return out


def _strict(node: Any) -> Any:
    """Đánh chữ cái cho khóa. Mọi trường đều bắt buộc, `null` phải nói rõ: khuôn chặt của các nhà cung cấp đòi thế."""
    if isinstance(node, list):
        return [_strict(n) for n in node]
    if not isinstance(node, dict):
        return node
    out = {k: _strict(v) for k, v in node.items() if k not in ("default", "properties")}
    if isinstance(properties := node.get("properties"), dict):
        out["properties"] = {f"{chr(97 + i)}_{k}": _strict(v) for i, (k, v) in enumerate(properties.items())}
        out["required"] = list(out["properties"])
    return out
