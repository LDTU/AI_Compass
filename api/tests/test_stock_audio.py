"""Tiếng dựng sẵn trong web/public/audio phải đúng với content/ và cách đọc hiện tại."""

from __future__ import annotations

import json
import sys

from app.core.config import REPO_ROOT
from app.voice.speaker import voice_key

sys.path.append(str(REPO_ROOT / "scripts"))
from build_stock_tts import PUBLIC, digest, lines


def test_every_line_has_its_current_audio():
    manifest = json.loads((PUBLIC / "audio" / "manifest.json").read_text())
    wanted = {ref: digest(voice_key(voice), text) for ref, voice, text in lines()}
    stale = [ref for ref in wanted | manifest if wanted.get(ref) != manifest.get(ref)]
    assert not stale, (
        "chạy: cd api && uv run python ../scripts/build_stock_tts.py --provider local --bo-voice-url http://127.0.0.1:8001"
    )
    files = {f"/{p.relative_to(PUBLIC).as_posix()}" for p in (PUBLIC / "audio").rglob("*.mp3")}
    assert files == set(wanted)
