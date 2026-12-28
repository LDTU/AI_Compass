"""Tài liệu giáo viên tải lên và bản nháp bài học (plan §11.9).

DB tạo mới đã có hai bảng này từ 0001, vì 0001 chép nguyên DDL hiện hành ở §12.2. Bản này dành cho DB dựng trước đó, nên
mọi câu lệnh chạy lại được.
"""

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

TABLES = (
    """
    CREATE TABLE IF NOT EXISTS source_documents (
      id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
      teacher_id          UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      file_name           TEXT NOT NULL CHECK (char_length(file_name) BETWEEN 1 AND 200),
      grade               SMALLINT NOT NULL CHECK (grade BETWEEN 1 AND 12),
      textbook_series     TEXT NOT NULL
                          CHECK (textbook_series IN ('ket-noi-tri-thuc','chan-troi-sang-tao','canh-dieu','khac')),
      page_count          SMALLINT NOT NULL CHECK (page_count BETWEEN 1 AND 600),
      pages_json          JSONB NOT NULL CHECK (jsonb_typeof(pages_json) = 'array'),
      lessons_json        JSONB NOT NULL DEFAULT '[]' CHECK (jsonb_typeof(lessons_json) = 'array'),
      pdf                 BYTEA NOT NULL,
      rights_confirmed_at TIMESTAMPTZ NOT NULL,
      created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
      expires_at          TIMESTAMPTZ NOT NULL DEFAULT now() + interval '30 days'
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_source_documents_teacher ON source_documents (teacher_id, created_at DESC)
    """,
    """
    CREATE TABLE IF NOT EXISTS content_drafts (
      id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
      document_id       UUID REFERENCES source_documents(id) ON DELETE SET NULL,
      teacher_id        UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      grade             SMALLINT NOT NULL CHECK (grade BETWEEN 1 AND 12),
      textbook_series   TEXT NOT NULL,
      source_label      TEXT NOT NULL,
      page_from         SMALLINT NOT NULL CHECK (page_from >= 1),
      page_to           SMALLINT NOT NULL,
      status            TEXT NOT NULL DEFAULT 'generating'
                        CHECK (status IN ('generating','failed','audit_failed','pending_review',
                                          'approved','published','withdrawn')),
      audit_status      TEXT CHECK (audit_status IN ('passed','failed')),
      draft_json        JSONB,
      audit_report_json JSONB NOT NULL DEFAULT '[]' CHECK (jsonb_typeof(audit_report_json) = 'array'),
      request_note      TEXT CHECK (char_length(request_note) <= 500),
      reviewed_by       UUID REFERENCES users(id) ON DELETE RESTRICT,
      reviewed_at       TIMESTAMPTZ,
      published_topic_id UUID REFERENCES topics(id) ON DELETE SET NULL,
      created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
      updated_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
      CHECK (page_to BETWEEN page_from AND page_from + 11),
      CHECK (status NOT IN ('approved','published')
             OR (audit_status = 'passed' AND reviewed_by IS NOT NULL AND draft_json IS NOT NULL))
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_content_drafts_teacher ON content_drafts (teacher_id, created_at DESC)
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_content_drafts_queue ON content_drafts (updated_at) WHERE status = 'approved'
    """,
)
SERIES = "'ket-noi-tri-thuc', 'chan-troi-sang-tao', 'canh-dieu'"


def _series(values: str) -> None:
    op.execute("ALTER TABLE topics DROP CONSTRAINT IF EXISTS topics_textbook_series_check")
    op.execute(f"ALTER TABLE topics ADD CONSTRAINT topics_textbook_series_check CHECK (textbook_series IN ({values}))")


def upgrade() -> None:
    _series(f"{SERIES}, 'khac'")
    for statement in TABLES:
        op.execute(statement)
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON source_documents, content_drafts TO app_runtime")


def downgrade() -> None:
    """Mất tài liệu và bản nháp; bài đã phát hành vẫn còn trong kho tĩnh."""
    op.execute("DROP TABLE content_drafts")
    op.execute("DROP TABLE source_documents")
    _series(SERIES)
