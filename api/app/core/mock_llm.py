"""LLM giả lập, chạy offline và tất định."""

from __future__ import annotations

import asyncio
import json
import re
from collections.abc import AsyncIterator
from pathlib import Path

import yaml

from app.core.llm_client import LLMResult, LLMUsage

RULES = yaml.safe_load(Path(__file__).with_name("mock_rules.yaml").read_text(encoding="utf-8"))
SAMPLE_LESSON = Path(__file__).with_name("mock_lesson.json").read_text(encoding="utf-8")
SAMPLE_ABOUT = "Bài mẫu có sẵn, không lấy từ tài liệu"


class MockLLMClient:
    def __init__(self, latency_s: float = 0.0) -> None:
        self.latency_s = latency_s
        self.calls: list[tuple[str, str]] = []  # (component, user payload), để test quét rò rỉ

    def model_for(self, component: str) -> str:
        return f"mock-{component}"

    async def complete_json(self, *, component, system, user, schema, max_tokens, timeout_s) -> LLMResult:
        self.calls.append((component, user))
        await asyncio.sleep(self.latency_s)
        ctx = json.loads(user)
        if component == "bo_chat":
            text = json.dumps(_chat(ctx), ensure_ascii=False)
            return LLMResult(text, _usage(self.model_for(component), system + user, text))
        text = json.dumps({"turns": [_judge(ctx, turn) for turn in ctx["turns"]]}, ensure_ascii=False)
        return LLMResult(text, _usage(self.model_for(component), system + user, text))

    async def stream_text(self, *, component, system, user, max_tokens, timeout_s, on_usage) -> AsyncIterator[str]:
        self.calls.append((component, user))
        await asyncio.sleep(self.latency_s)
        ctx = json.loads(user)
        text = _speak(ctx)
        for word in re.findall(r"\S+\s*", text):
            yield word
        on_usage(_usage(self.model_for(component), system + user, text))

    async def compose_json(self, *, component, system, user, images, schema, max_tokens, timeout_s) -> LLMResult:
        """Luôn trả một bài mẫu đã qua kiểm toán, để thử cả luồng tải tài liệu khi chưa có khóa LLM."""
        from app.authoring.author import as_reply
        from app.authoring.draft import LessonDraft

        self.calls.append((component, user))
        await asyncio.sleep(self.latency_s)
        if component == "content_review":
            text = '{"parts": []}'
        else:
            lesson = as_reply(LessonDraft.model_validate_json(SAMPLE_LESSON))
            page = int(m.group(1)) if (m := re.search(r'"page": (\d+)', user)) else 1
            lesson["parts"] = [part | {"page": page} for part in lesson["parts"]]
            text = json.dumps({"about": SAMPLE_ABOUT, "kind": "lesson", "lesson": lesson}, ensure_ascii=False)
        return LLMResult(text, _usage(self.model_for(component), system + user, text))

    async def aclose(self) -> None:
        return None


def _judge(ctx: dict, turn: dict) -> dict:
    say = turn["say"].lower()
    out = []
    for ku in ctx["ku"]:
        rules = RULES.get(ku["title"], {})
        if any(re.search(p, say) for p in rules.get("wrong", [])):
            mc = next((m["m"] for m in ctx["mc"] if m["k"] == ku["k"]), None)
            out.append({"k": ku["k"], "st": "taught_wrong", "wrong": mc})
        elif any(re.search(p, say) for p in rules.get("correct", [])):
            out.append({"k": ku["k"], "st": "taught_correct", "wrong": None})
    caught = "na"
    if ctx.get("active_mc"):
        rejects = re.search(r"\b(sai|nhầm|không đúng)\b", say)
        caught = "missed" if not rejects else ("caught_and_explained" if out else "suspected_only")
    gist, idea = (say[:60], "full") if out else ("", "none")
    return {
        "at": turn["t"], "intent": "teach", "gist": gist, "idea": idea,
        "ku": out[:2], "caught": caught, "safety": False,
    }  # fmt: skip


def _chat(ctx: dict) -> dict:
    """Đọc lời bé bằng vài luật từ khóa, đủ để thử mọi nhánh của phần trò chuyện khi chưa có khóa OpenRouter."""
    say = ctx["be_noi"].lower()
    words = set(re.findall(r"\w{2,}", say)) - {"bơ", "có", "là", "gì", "bao", "nhiêu", "không", "thì", "và", "sao", "rồi"}
    shared = {
        x["n"]: len(words & set(re.findall(r"\w{2,}", f"{x['chu_de']} {x['noi_dung']}".lower()))) for x in ctx["ghi_chu"]
    }
    note = max(shared, key=shared.get) if shared and max(shared.values()) >= 2 else None
    out = {"intent": "small_talk", "note": note, "points_out": False, "fact": None, "topic": None, "conflicts": False}
    if re.search(r"\b(sai|nhầm|không đúng|không phải)\b", say):
        out |= {"intent": "reject", "points_out": len(words) > 4 or bool(re.search(r"\d", say))}
    elif "?" in say or re.search(r"\b(là gì|bao nhiêu|mấy|thế nào|vì sao|tại sao|nhớ)\b", say):
        out |= {"intent": "ask"}
    elif re.search(r"\b(đúng rồi|giỏi|chuẩn)\b", say):
        out |= {"intent": "agree"}
    elif len(words) >= 3:
        out |= {"intent": "teach", "fact": ctx["be_noi"], "topic": " ".join(ctx["be_noi"].split()[:4])}
    said = next((x["noi_dung"] for x in ctx["ghi_chu"] if x["n"] == note), None)
    reply = f"Bơ nhớ nè: {said}" if said and out["intent"] == "ask" else "Ồ, vậy hả bạn nhỏ?"
    return out | {"doubt": False, "safety": False, "reply": reply}


def _speak(ctx: dict) -> str:
    if ctx["action"] == "UNDERSTOOD":
        return "Ồ, Bơ hiểu rồi! Bơ ghi y lời bạn nhỏ vào vở nha!"
    return f"Ồ, Bơ ghi lại rồi nha! {ctx.get('naive_prompt') or 'Bạn nhỏ kể thêm cho Bơ nghe với!'}"


def _usage(model: str, prompt: str, reply: str) -> LLMUsage:
    return LLMUsage(model, tokens_in=len(prompt) // 3, tokens_out=len(reply) // 3)
