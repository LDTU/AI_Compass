"""Khuôn request. Mọi trường lạ đều bị từ chối."""

from __future__ import annotations

from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

Scope = Literal["app_use", "voice_stt", "teacher_csv_share", "public_video_demo", "research_voice_spike", "wizard_of_oz"]
Pin = Annotated[str, StringConstraints(pattern=r"^\d{4}$")]
InviteCode = Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, pattern=r"^[A-Za-z0-9]{6,10}$")]


def _name(limit: int):
    return Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=limit)]


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RegisterBody(Body):
    role: Literal["parent", "teacher"] = "parent"
    login_id: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=120)]
    password: str = Field(min_length=8, max_length=128)
    nickname: _name(40)
    real_name: _name(80) | None = None
    remember: bool = False

    @field_validator("login_id")
    @classmethod
    def _email_or_phone(cls, value: str) -> str:
        digits = sum(ch.isdigit() for ch in value)
        if not ("@" in value[1:-1] or 9 <= digits <= 12):
            raise ValueError("cần email hoặc số điện thoại")
        return value


class LoginBody(Body):
    grant_type: Literal["password", "child_profile", "unlock"]
    login_id: str | None = Field(default=None, max_length=120)
    password: str | None = Field(default=None, max_length=128)
    student_id: UUID | None = None
    pin: Pin | None = None
    remember: bool = False

    @model_validator(mode="after")
    def _complete(self) -> LoginBody:
        if self.grant_type == "password" and not (self.login_id and self.password):
            raise ValueError("thiếu login_id hoặc password")
        if self.grant_type == "unlock" and not self.password:
            raise ValueError("thiếu password")
        if self.grant_type == "child_profile" and self.student_id is None:
            raise ValueError("thiếu student_id")
        return self


class ChildBody(Body):
    nickname: _name(20)
    birth_year: int = Field(ge=2010, le=2025)
    relationship: Literal["mother", "father", "guardian", "other"] = "guardian"
    real_name: _name(80) | None = None  # để bộ lọc biết mà che, không bao giờ vào prompt
    pin: Pin | None = None


class EditChildBody(Body):
    """Mục nào không gửi thì giữ nguyên; `real_name` và `pin` gửi null là bỏ."""

    nickname: _name(20) = ""
    birth_year: int = Field(default=0, ge=2010, le=2025)
    relationship: Literal["mother", "father", "guardian", "other"] = "guardian"
    real_name: _name(80) | None = None
    pin: Pin | None = None


class ClassBody(Body):
    name: _name(80)
    grade: int = Field(default=4, ge=1, le=12)
    textbook_series: Literal["ket-noi-tri-thuc", "chan-troi-sang-tao", "canh-dieu"] = "ket-noi-tri-thuc"


class EditClassBody(Body):
    """Mục nào không gửi thì giữ nguyên; `assigned_concept_code` gửi null là thôi giao bài."""

    name: _name(80) = ""
    grade: int = Field(default=4, ge=1, le=12)
    assigned_concept_code: Annotated[str, StringConstraints(pattern=r"^[a-z0-9-]{1,80}$")] | None = None
    new_code: bool = False


class LeaveClassBody(Body):
    student_id: UUID


class JoinClassBody(Body):
    student_id: UUID
    invite_code: InviteCode


class ChildAssent(Body):
    assented: bool
    method: Literal["child_tap_on_parent_device", "paper_form"] = "child_tap_on_parent_device"


class GrantScope(Body):
    scope: Scope
    class_invite_code: InviteCode | None = None
    child_assent: ChildAssent | None = None


class GrantBody(Body):
    action: Literal["grant"]
    student_id: UUID
    policy_version: str = Field(max_length=40)
    scopes: list[GrantScope] = Field(min_length=1, max_length=6)


class RevokeBody(Body):
    action: Literal["revoke"]
    student_id: UUID
    scopes: list[Scope] = Field(min_length=1, max_length=6)
    revoked_by: Literal["parent", "child_assent"] = "parent"
    request_deletion: bool = False
    consent_id: UUID | None = None  # chỉ rút đúng một bản, khi con chia sẻ cho nhiều giáo viên


class SessionBody(Body):
    concept_code: Annotated[str, StringConstraints(pattern=r"^[a-z0-9-]{1,80}$")]
    input_mode: Literal["voice_ptt", "text", "widget"] = "text"
    class_invite_code: InviteCode | None = None
    replace_paused: bool = False
    demo: bool = False
    demo_from: Literal["challenge", "teaching"] = "challenge"


class Widget(Body):
    parts: int = Field(ge=1, le=12)
    shaded: int = Field(ge=0, le=12)

    @model_validator(mode="after")
    def _fits(self) -> Widget:
        if self.shaded > self.parts:
            raise ValueError("tô nhiều hơn số phần")
        return self


Code = Annotated[str, StringConstraints(pattern=r"^[a-z0-9_-]{1,64}$")]


class Tiles(Body):
    """Bé lắp xong một câu: phần nào của bài, và ô nào đặt thẻ nào."""

    ku_code: Code
    pick: dict[Code, Code] = Field(min_length=1, max_length=4)


class TurnBody(Body):
    client_turn_id: UUID
    kind: Literal["utterance", "widget", "silence", "tiles", "choice", "mark"]
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)] | None = None
    widget: Widget | None = None
    tiles: Tiles | None = None
    choice: Literal["a", "b"] | None = None
    mark: int | None = Field(default=None, ge=1, le=6)

    @model_validator(mode="after")
    def _matches_kind(self) -> TurnBody:
        content = {
            "utterance": self.text, "widget": self.widget, "tiles": self.tiles, "choice": self.choice, "mark": self.mark
        }  # fmt: skip
        if {k for k, v in content.items() if v is not None} != {self.kind} - {"silence"}:
            raise ValueError("nội dung không khớp kind")
        return self


class ChatBody(Body):
    client_id: UUID
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
    note_id: UUID | None = None  # bé bấm hỏi đúng một điều trong vở của Bơ


class BuyBody(Body):
    item: Annotated[str, StringConstraints(max_length=40)]


class WearBody(Body):
    worn: bool


class FindPeopleBody(Body):
    role: Literal["teacher", "parent"]
    find: Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] = ""


class LockBody(Body):
    locked: bool


class LimitsBody(Body):
    """Mục nào không gửi thì giữ nguyên."""

    chat_enabled: bool | None = None
    chat_daily_turns: int | None = Field(default=None, ge=1, le=500)
    family_monthly_cap_vnd: int | None = Field(default=None, ge=0, le=10_000_000)
    system_monthly_cap_vnd: int | None = Field(default=None, ge=0, le=100_000_000)


class EventBody(Body):
    event: Literal[
        "ack_truth_card", "skip_reinforce", "close_hint", "ack_quiz_card", "skip_repair",
        "start_teaching", "close_rule", "start_exam",
    ]  # fmt: skip


class MemoryBody(Body):
    action: Literal["forget"]


class VerifyBody(Body):
    signal: Literal["correct", "wrong", "skipped"]


class EndBody(Body):
    reason: Literal["completed", "user_exit", "abandoned"]
    quiz_item_id: str | None = Field(default=None, max_length=64)  # câu quiz bé đang nhìn, nếu có
