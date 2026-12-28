"""Trò chuyện với Bơ: kho tri thức pgvector, tin nhắn, chi phí theo USD và mức trần của quản trị viên (plan §11.10).

DB tạo mới đã có sẵn từ 0001, vì 0001 chép nguyên DDL hiện hành ở §12.2. Bản này dành cho DB dựng trước đó, nên mọi câu
lệnh chạy lại được. Bảng mới lấy thẳng từ 0001_core.sql để hai đường không lệch nhau.
"""

import re
from pathlib import Path

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

SQL = Path(__file__).resolve().parents[1] / "sql" / "0001_core.sql"
TABLES = ("bo_knowledge", "bo_chats", "chat_messages", "app_settings")
OLD = "'analyzer','bo_speaker','quiz_phrasing','stt','tts','content_authoring'"


def _components(values: str) -> None:
    op.execute("ALTER TABLE llm_usage DROP CONSTRAINT IF EXISTS llm_usage_component_check")
    op.execute(f"ALTER TABLE llm_usage ADD CONSTRAINT llm_usage_component_check CHECK (component IN ({values}))")


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    ddl = SQL.read_text(encoding="utf-8")
    for table in TABLES:
        body = re.search(rf"^CREATE TABLE {table} \(.*?^\);", ddl, re.S | re.M).group()
        op.get_bind().exec_driver_sql(body.replace("CREATE TABLE", "CREATE TABLE IF NOT EXISTS", 1))
    op.execute("CREATE INDEX IF NOT EXISTS idx_bo_knowledge_owner ON bo_knowledge (ai_student_id)")
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_chat_messages_client ON chat_messages (chat_id, client_id) "
        "WHERE client_id IS NOT NULL"
    )
    op.execute(
        "ALTER TABLE safety_events ADD COLUMN IF NOT EXISTS chat_message_id UUID "
        "REFERENCES chat_messages(id) ON DELETE CASCADE"
    )
    op.execute("ALTER TABLE llm_usage ADD COLUMN IF NOT EXISTS cost_usd NUMERIC(12,8) CHECK (cost_usd >= 0)")
    _components(f"{OLD},'bo_chat'")
    op.execute("GRANT SELECT, INSERT, UPDATE ON bo_chats, chat_messages, app_settings TO app_runtime")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON bo_knowledge TO app_runtime")


def downgrade() -> None:
    op.execute("ALTER TABLE safety_events DROP COLUMN chat_message_id")
    for table in reversed(TABLES):
        op.execute(f"DROP TABLE {table}")
    op.execute("DELETE FROM llm_usage WHERE component = 'bo_chat'")
    _components(OLD)
    op.execute("ALTER TABLE llm_usage DROP COLUMN cost_usd")
