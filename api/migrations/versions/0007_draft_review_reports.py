"""Lượt AI soát bài, từ chối trang không phải Toán tiểu học, và nút "Báo lỗi" (plan §11.9).

DB tạo mới đã có sẵn từ 0001, vì 0001 chép nguyên DDL hiện hành ở §12.2. Bản này dành cho DB dựng trước đó, nên mọi câu
lệnh chạy lại được.
"""

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

COMPONENTS = "'analyzer','bo_speaker','quiz_phrasing','stt','tts','content_authoring','bo_chat'"
STATUSES = "'generating','failed','audit_failed','pending_review','approved','published','withdrawn'"
COLUMNS = (
    "review_json JSONB CHECK (jsonb_typeof(review_json) = 'array')",
    "refusal_code TEXT CHECK (refusal_code IN ('not_math','above_primary','no_lesson'))",
    "refusal_note TEXT CHECK (char_length(refusal_note) <= 300)",
    "ai_version TEXT CHECK (char_length(ai_version) <= 200)",
)
REPORTS = """
    CREATE TABLE IF NOT EXISTS draft_reports (
      id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
      draft_id          UUID REFERENCES content_drafts(id) ON DELETE SET NULL,
      teacher_id        UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      part              SMALLINT NOT NULL CHECK (part BETWEEN 0 AND 4),
      kind              TEXT NOT NULL CHECK (kind IN ('wrong_math','unclear','off_page','false_alarm','too_hard','other')),
      note              TEXT CHECK (char_length(note) <= 500),
      snapshot_json     JSONB NOT NULL CHECK (jsonb_typeof(snapshot_json) = 'object'),
      created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
      resolved_at       TIMESTAMPTZ
    )
"""


def _values(table: str, column: str, values: str) -> None:
    op.execute(f"ALTER TABLE {table} DROP CONSTRAINT IF EXISTS {table}_{column}_check")
    op.execute(f"ALTER TABLE {table} ADD CONSTRAINT {table}_{column}_check CHECK ({column} IN ({values}))")


def upgrade() -> None:
    _values("llm_usage", "component", f"{COMPONENTS},'content_review'")
    _values("content_drafts", "status", f"{STATUSES},'refused'")
    for column in COLUMNS:
        op.execute(f"ALTER TABLE content_drafts ADD COLUMN IF NOT EXISTS {column}")
    op.execute(REPORTS)
    op.execute("CREATE INDEX IF NOT EXISTS idx_draft_reports_open ON draft_reports (created_at) WHERE resolved_at IS NULL")
    op.execute("CREATE INDEX IF NOT EXISTS idx_draft_reports_draft ON draft_reports (draft_id)")
    op.execute("GRANT SELECT, INSERT ON draft_reports TO app_runtime")


def downgrade() -> None:
    op.execute("DROP TABLE draft_reports")
    for column in COLUMNS:
        op.execute(f"ALTER TABLE content_drafts DROP COLUMN {column.split()[0]}")
    op.execute("UPDATE content_drafts SET status = 'failed' WHERE status = 'refused'")
    _values("content_drafts", "status", STATUSES)
    op.execute("DELETE FROM llm_usage WHERE component = 'content_review'")
    _values("llm_usage", "component", COMPONENTS)
