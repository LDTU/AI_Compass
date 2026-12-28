"""Góc của Bơ: sao kiếm được khi học và đồ đã đổi (plan §11.4.9).

DB tạo mới đã có sẵn từ 0001, vì 0001 chép nguyên DDL hiện hành ở §12.2. Bản này dành cho DB dựng trước đó, nên mọi câu
lệnh chạy lại được.
"""

from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None

STARS = """
    CREATE TABLE IF NOT EXISTS bo_stars (
      ai_student_id UUID NOT NULL REFERENCES ai_students(id) ON DELETE CASCADE,
      reason        TEXT NOT NULL CHECK (reason ~ '^(ku|keep|catch|pass):' AND char_length(reason) <= 200),
      amount        SMALLINT NOT NULL CHECK (amount > 0),
      session_id    UUID REFERENCES sessions(id) ON DELETE SET NULL,
      earned_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
      PRIMARY KEY (ai_student_id, reason)
    )
"""
ITEMS = """
    CREATE TABLE IF NOT EXISTS bo_items (
      ai_student_id UUID NOT NULL REFERENCES ai_students(id) ON DELETE CASCADE,
      item          TEXT NOT NULL CHECK (item ~ '^(mu|kinh|co|choi)-[a-z-]{1,30}$'),
      price         SMALLINT NOT NULL CHECK (price >= 0),
      worn          BOOLEAN NOT NULL DEFAULT false,
      bought_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
      PRIMARY KEY (ai_student_id, item)
    )
"""


def upgrade() -> None:
    op.execute(STARS)
    op.execute(ITEMS)
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_bo_items_worn ON bo_items (ai_student_id, split_part(item, '-', 1)) WHERE worn"
    )
    op.execute("GRANT SELECT, INSERT ON bo_stars TO app_runtime")
    op.execute("GRANT SELECT, INSERT, UPDATE ON bo_items TO app_runtime")


def downgrade() -> None:
    op.execute("DROP TABLE bo_items")
    op.execute("DROP TABLE bo_stars")
