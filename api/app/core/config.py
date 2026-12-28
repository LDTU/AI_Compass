"""Cấu hình từ biến môi trường (xem .env.example). Khóa bí mật không có giá trị mặc định."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=REPO_ROOT / ".env", extra="ignore", env_ignore_empty=True)

    app_env: Literal["dev", "test", "prod"] = "prod"
    database_url: str  # role app_runtime
    enc_key: SecretStr  # 32 byte base64, AES-256-GCM cho tên thật và liên hệ
    hmac_key: SecretStr  # 32 byte base64, tra cứu đăng nhập
    jwt_private_key: SecretStr  # hạt giống Ed25519 32 byte base64
    cors_origins: str = ""  # các origin của PWA, cách nhau bởi dấu phẩy
    policy_version: str = "privacy-2027-02"

    # openrouter: dùng chung OPENROUTER_KEY, CHAT_MODEL và giá trần với phần trò chuyện
    llm_provider: Literal["mock", "anthropic", "openai_compatible", "openrouter"] = "mock"
    llm_base_url: str = ""  # chỉ cho openai_compatible, vd https://host/v1
    llm_api_key: SecretStr | None = None  # chỉ cho openai_compatible; Claude dùng ANTHROPIC_API_KEY
    llm_analyzer_model: str = "claude-haiku-5-5"
    llm_speaker_model: str = "claude-haiku-5-5"
    # Soạn nháp bài học từ tài liệu giáo viên tải lên (§11.9). Trống = claude-opus-5-6, hoặc LLM_ANALYZER_MODEL khi dùng
    # openai_compatible
    llm_authoring_model: str = ""
    llm_review_model: str = ""  # AI đọc soát bài vừa soạn; trống thì dùng cùng model với phần soạn
    # Trang nào gửi kèm ảnh (model phải xem được ảnh). auto: mọi trang với Claude, chỉ trang chụp với nhà cung cấp khác
    llm_authoring_images: Literal["auto", "all", "scanned", "none"] = "auto"
    llm_authoring_price_in_usd_per_mtok: float = 4
    llm_authoring_price_out_usd_per_mtok: float = 20
    llm_authoring_timeout_s: float = 300
    drafts_per_day: int = 30  # mỗi giáo viên
    llm_disable_thinking: bool = True  # chỉ model nhỏ chấp nhận; xem docs của nhà cung cấp khi đổi model
    llm_price_in_usd_per_mtok: float = 0.10
    llm_price_out_usd_per_mtok: float = 0.50
    usd_vnd: float = 26_000
    analyzer_timeout_s: float = 2.0  # lượt bé đang chờ Bơ trả lời
    # Lượt chấm nền. Để rời khỏi hạn trên: lượt sau có thể phải chờ lời gọi nền này xong rồi mới chấm được
    analyzer_background_timeout_s: float = 3.6

    # Trò chuyện với Bơ (§11.10). Có khóa thì gọi OpenRouter; không có thì dùng câu giả lập, và bản prod đóng tính năng này
    openrouter_key: SecretStr | None = None
    chat_model: str = "deepseek/deepseek-v4.1-flash-1214"
    chat_timeout_s: float = 8
    # Giá cao nhất chấp nhận khi OpenRouter chọn nơi chạy, cũng là mức giữ chỗ ngân sách trước khi gọi. Sau khi gọi thì
    # ghi theo số tiền OpenRouter báo
    chat_price_in_usd_per_mtok: float = 0.08
    chat_price_out_usd_per_mtok: float = 0.40
    embed_provider: Literal["auto", "local", "mock"] = "auto"
    # Bốn mục dưới là mặc định; quản trị viên đổi được ở /admin mà không cần khởi động lại
    chat_enabled: bool = True
    chat_daily_turns: int = 80  # mỗi bé
    system_monthly_cap_vnd: float = 90_000  # mọi khoản AI của cả hệ thống

    voice_provider: Literal["mock", "local", "zen", "commercial"] = "mock"
    voice_models: Path = REPO_ROOT / "api" / ".models"  # cho VOICE_PROVIDER=local
    bo_voice_url: str = ""  # dịch vụ voice/; trống thì Bơ nói bằng Piper
    voice_id: str = "bo_v2"
    stt_vnd_per_minute: float = 0
    tts_vnd_per_1k_chars: float = 0
    voice_note_enabled: bool = True

    session_cost_warn_vnd: float = 2_500
    session_cost_cap_vnd: float = 3_000
    family_monthly_cap_vnd: float = 36_000

    allow_draft_content: bool = False  # phục vụ nội dung giáo viên chưa duyệt
    demo_mode: bool = False
    champion_http_enabled: bool = False

    @model_validator(mode="after")
    def _no_draft_or_mock_in_prod(self) -> Settings:
        unfit = {
            "ALLOW_DRAFT_CONTENT=true (nội dung giáo viên chưa duyệt)": self.allow_draft_content,
            "LLM_PROVIDER=mock": self.llm_provider == "mock",
            "VOICE_PROVIDER=mock (bé nói mà Bơ không nghe được)": self.voice_provider == "mock",
            "DEMO_MODE=true (phiên trình diễn bỏ qua phần Dạy Bơ)": self.demo_mode,
        }
        if self.app_env == "prod" and any(unfit.values()):
            raise ValueError("APP_ENV=prod không chạy với " + ", ".join(name for name, on in unfit.items() if on))
        if self.llm_provider == "openrouter" and self.openrouter_key is None:
            raise ValueError("LLM_PROVIDER=openrouter cần OPENROUTER_KEY")
        return self

    @property
    def chat_ready(self) -> bool:
        return self.openrouter_key is not None or self.app_env != "prod"

    @property
    def models(self) -> dict[str, str]:
        """Model của từng việc trong buổi học và khi soạn bài (phần trò chuyện dùng `chat_model`)."""
        chosen = {
            "analyzer": self.llm_analyzer_model,
            "bo_speaker": self.llm_speaker_model,
            "content_authoring": self.authoring_model,
            "content_review": self.review_model,
        }
        if self.llm_provider != "openrouter":
            return chosen
        # Tên model ở OpenRouter luôn là "hãng/model"; tên khác là của nhà cung cấp trước, còn sót trong .env
        return {work: name if "/" in name else self.chat_model for work, name in chosen.items()}

    @property
    def openrouter_max_price(self) -> dict[str, float]:
        return {"prompt": self.chat_price_in_usd_per_mtok, "completion": self.chat_price_out_usd_per_mtok}

    @property
    def authoring_model(self) -> str:
        default = self.llm_analyzer_model if self.llm_provider.startswith("open") else "claude-opus-5-6"
        return self.llm_authoring_model or default

    @property
    def review_model(self) -> str:
        return self.llm_review_model or self.authoring_model

    @property
    def author_images(self) -> str:
        auto = "all" if self.llm_provider == "anthropic" else "scanned"
        return auto if self.llm_authoring_images == "auto" else self.llm_authoring_images

    @property
    def origins(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
