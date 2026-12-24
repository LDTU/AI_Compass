"""Câu hỏi 2 phút cho bố mẹ trên từng KU (plan §11.8.1).

DB tạo mới đã có cột này từ 0001, vì 0001 chép nguyên DDL hiện hành ở §12.2. Bản này dành cho DB dựng trước đó.
"""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE knowledge_units ADD COLUMN IF NOT EXISTS parent_prompt TEXT CHECK (char_length(parent_prompt) <= 200)"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE knowledge_units DROP COLUMN parent_prompt")
