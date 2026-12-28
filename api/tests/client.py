"""Client mỏng cho test tích hợp: đăng ký gia đình, mở phiên, đi từng lượt."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4

POLICY = "privacy-2027-02"
SS = "so-sanh-phan-so"


@dataclass
class Turned:
    events: list[tuple[str, dict[str, Any]]]

    def all(self, name: str) -> list[dict[str, Any]]:
        return [d for n, d in self.events if n == name]

    @property
    def done(self) -> dict[str, Any]:
        assert self.events[-1][0] == "done", self.events
        return self.events[-1][1]

    @property
    def said(self) -> list[str]:
        return [s["text"] for s in self.all("sentence")]

    @property
    def card(self) -> dict[str, Any] | None:
        return next(iter(self.all("truth_card")), None)


@dataclass
class Kid:
    api: Api
    parent: dict[str, str]
    student_id: str
    headers: dict[str, str]
    session: dict[str, Any] = field(default_factory=dict)

    @property
    def path(self) -> str:
        return f"/sessions/{self.session['session_id']}"

    async def call(self, method: str, path: str, body: Any = None, status: int = 200) -> Any:
        return await self.api.call(method, path, body, self.headers, status)

    async def start(self, concept: str = SS, status: int = 201, **kw) -> dict[str, Any]:
        result = await self.call("POST", "/sessions", {"concept_code": concept, **kw}, status)
        if status < 300:
            self.session = result
        return result

    async def turn(self, text: str | None = None, *, widget=None, client_turn_id=None, status: int = 200, **act) -> Turned:
        """`act`: một trong `tiles={"ku_code", "pick"}`, `choice="a"`, `mark=2`."""
        body: dict[str, Any] = {"client_turn_id": client_turn_id or str(uuid4()), "kind": "silence"}
        if text is not None:
            body |= {"kind": "utterance", "text": text}
        if widget:
            body |= {"kind": "widget", "widget": {"shaded": widget[0], "parts": widget[1]}}
        for kind, value in act.items():
            body |= {"kind": kind, kind: value}
        response = await self.api.http.post(f"{self.path}/turn", json=body, headers=self.headers)
        assert response.status_code == status, response.text
        await self.api.app.drain()  # cho Analyzer nền chạy xong để test tất định
        return Turned(parse_sse(response.text)) if status == 200 else Turned([("error", response.json())])

    async def turn_raw(self, text: str, client_turn_id: str | None = None) -> Any:
        body = {"client_turn_id": client_turn_id or str(uuid4()), "kind": "utterance", "text": text}
        return await self.api.http.post(f"{self.path}/turn", json=body, headers=self.headers)

    async def event(self, name: str, status: int = 200) -> dict[str, Any]:
        return await self.call("POST", f"{self.path}/event", {"event": name}, status)

    async def snapshot(self) -> dict[str, Any]:
        return await self.call("GET", self.path)

    async def quiz(self) -> list[dict[str, Any]]:
        return (await self.call("POST", f"{self.path}/quiz"))["items"]

    async def verify(self, item: str, signal: str, status: int = 200) -> dict[str, Any]:
        return await self.call("POST", f"{self.path}/quiz/{item}/verify", {"signal": signal}, status)

    async def end(self, reason: str = "completed", status: int = 202, **kw) -> dict[str, Any]:
        result = await self.call("POST", f"{self.path}/end", {"reason": reason, **kw}, status)
        await self.api.app.drain()
        return result

    async def report(self) -> dict[str, Any]:
        return await self.api.call("GET", f"/students/{self.student_id}/report", None, self.parent)


@dataclass
class Api:
    http: Any
    app: Any

    async def call(self, method: str, path: str, body: Any = None, headers: dict | None = None, status: int = 200) -> Any:
        response = await self.http.request(method, path, json=body, headers=headers or {})
        assert response.status_code == status, f"{method} {path}: {response.status_code} {response.text}"
        return response.json() if response.content else None

    async def register(self, role: str = "parent", nickname: str = "Mẹ Mun", **kw) -> dict[str, str]:
        body = {"role": role, "login_id": f"{uuid4().hex}@example.com", "password": "mat-khau-1", "nickname": nickname, **kw}
        token = (await self.call("POST", "/auth/register", body, status=201))["access_token"]
        return {"Authorization": f"Bearer {token}"}

    async def kid(self, *, scopes=("app_use",), birth_year: int = 2017, real_name: str | None = "Nguyễn Bảo An") -> Kid:
        parent = await self.register(real_name="Trần Thị Hoa")
        child = {"nickname": "Mèo Mun", "birth_year": birth_year, "real_name": real_name}
        student_id = (await self.call("POST", "/students", child, parent, 201))["student_id"]
        if scopes:
            await self.grant(parent, student_id, *scopes)
        login = {"grant_type": "child_profile", "student_id": student_id}
        token = (await self.call("POST", "/auth/login", login, parent))["access_token"]
        return Kid(self, parent, student_id, {"Authorization": f"Bearer {token}"})

    async def grant(
        self, parent: dict, student_id: str, *scopes: str, status: int = 201, assent: bool = True, **extra
    ) -> Any:
        body = {
            "action": "grant",
            "student_id": student_id,
            "policy_version": POLICY,
            "scopes": [{"scope": s, "child_assent": {"assented": assent}, **extra} for s in scopes],
        }
        return await self.call("POST", "/consents", body, parent, status)


def parse_sse(text: str) -> list[tuple[str, dict[str, Any]]]:
    out = []
    for block in text.replace("\r\n", "\n").split("\n\n"):
        fields = dict(line.split(": ", 1) for line in block.splitlines() if ": " in line and not line.startswith(":"))
        if "event" in fields:
            out.append((fields["event"], json.loads(fields["data"])))
    return out
