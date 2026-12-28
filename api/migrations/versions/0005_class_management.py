"""Giao bài cho lớp, xóa lớp và rời lớp (plan §11.8.5).

DB tạo mới đã có sẵn từ 0001, vì 0001 chép nguyên DDL hiện hành ở §12.2. Bản này dành cho DB dựng trước đó, nên mọi câu
lệnh chạy lại được.
"""

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def _reasons(values: str) -> None:
    op.execute("ALTER TABLE consents DROP CONSTRAINT IF EXISTS consents_revoke_reason_check")
    op.execute(f"ALTER TABLE consents ADD CONSTRAINT consents_revoke_reason_check CHECK (revoke_reason IN ({values}))")


def upgrade() -> None:
    op.execute(
        "ALTER TABLE classes ADD COLUMN IF NOT EXISTS assigned_concept_code TEXT "
        "CHECK (assigned_concept_code ~ '^[a-z0-9-]{1,80}$')"
    )
    _reasons("'parent', 'superseded', 'left_class'")
    op.execute("GRANT DELETE ON classes, class_members TO app_runtime")


def downgrade() -> None:
    op.execute("REVOKE DELETE ON classes, class_members FROM app_runtime")
    op.execute("UPDATE consents SET revoke_reason = 'parent' WHERE revoke_reason = 'left_class'")
    _reasons("'parent', 'superseded'")
    op.execute("ALTER TABLE classes DROP COLUMN assigned_concept_code")
