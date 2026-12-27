"""Vòng Bí kíp → Dạy Bơ → Bơ đi thi (plan §11.4.7–11.4.8, §11.5.5–11.5.6, §11.6.6).

DB tạo mới đã có các cột và giá trị này từ 0001, vì 0001 chép nguyên DDL hiện hành ở §12.2. Bản này dành cho DB
dựng trước đó, nên mọi câu lệnh chạy lại được.
"""

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

COLUMNS = (
    ("knowledge_units", "rule_builder_json", "JSONB"),
    ("misconceptions", "ladder_json", "JSONB"),
    ("misconceptions", "work_json", "JSONB"),
    ("knowledge_cards", "secret_words_json",
     "JSONB NOT NULL DEFAULT '[]' CHECK (jsonb_typeof(secret_words_json) = 'array')"),
    ("sessions", "support_json", "JSONB NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(support_json) = 'object')"),
    ("quiz_attempts", "is_retake", "BOOLEAN NOT NULL DEFAULT false"),
)  # fmt: skip

# (bảng, tên CHECK, cột, giá trị cũ, giá trị thêm)
CHECKS = (
    ("sessions", "sessions_phase_step_check", "phase_step",
     "NONE CHALLENGE_ANNOUNCE CHALLENGE_ACTIVE TRUTH_CARD REINFORCE HINT_REVIEW QUIZ_ITEM QUIZ_VERIFY QUIZ_REPAIR QUIZ_CARD",
     "RULE_REVIEW TWO_CHOICES"),
    ("turns", "turns_turn_kind_check", "turn_kind",
     "WARMUP TEACHING PHASE_TRANSITION CHALLENGE_ANNOUNCE CHALLENGE_ACTIVE TRUTH_CARD REINFORCE QUIZ QUIZ_REPAIR "
     "NOTEBOOK_FIX SUMMARY",
     "RULE_REVIEW TWO_CHOICES"),
    ("turns", "turns_input_mode_check", "input_mode", "voice_ptt text widget silence none", "tiles mark choice"),
    ("turns", "turns_action_check", "action",
     "ASK_NAIVE ASK_EXAMPLE ECHO_CHECK UNDERSTOOD FAKE_FACT CHALLENGE_PROBE ASK_REPEAT REDIRECT REFUSE_HELP NUDGE "
     "SAFETY_REPLY TRUTH_CARD REINFORCE_PROMPT QUIZ_EXPLAIN QUIZ_REACT PHASE_INTRO SUMMARY",
     "RULE_REVIEW TWO_CHOICES"),
    ("student_memory_items", "student_memory_items_updated_by_check", "updated_by",
     "analyzer math_check student_notebook_fix reinforce quiz_repair", "rule_builder two_choices"),
)  # fmt: skip


def _replace(table: str, name: str, check: str) -> None:
    op.execute(f"ALTER TABLE {table} DROP CONSTRAINT IF EXISTS {name}")
    op.execute(f"ALTER TABLE {table} ADD CONSTRAINT {name} CHECK ({check})")


def _in(column: str, values: str) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values.split())})"


def upgrade() -> None:
    for table, column, kind in COLUMNS:
        op.execute(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {column} {kind}")
    for table, name, column, old, new in CHECKS:
        _replace(table, name, _in(column, f"{old} {new}"))
    _replace("quiz_attempts", "quiz_attempts_position_check", "position BETWEEN 1 AND 6")


def downgrade() -> None:
    """Chỉ chạy được khi chưa có dòng nào dùng giá trị mới; có rồi thì PostgreSQL từ chối, không mất dữ liệu."""
    _replace("quiz_attempts", "quiz_attempts_position_check", "position BETWEEN 1 AND 3")
    for table, name, column, old, _ in CHECKS:
        _replace(table, name, _in(column, old))
    for table, column, _ in COLUMNS:
        op.execute(f"ALTER TABLE {table} DROP COLUMN {column}")
