"""21 bảng Khối A và quyền của app_runtime (plan §12.2, §12.3)"""

from pathlib import Path

from alembic import op
from sqlalchemy.util import await_only

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

SQL = Path(__file__).resolve().parents[1] / "sql"


def upgrade() -> None:
    # Giao thức mở rộng của asyncpg chỉ nhận một câu lệnh mỗi lần, nên gọi thẳng execute() của driver.
    raw = op.get_bind().connection.driver_connection
    for name in ("0001_core.sql", "0001_grants.sql"):
        sql = (SQL / name).read_text(encoding="utf-8")
        await_only(raw.execute(sql))


def downgrade() -> None:
    raise NotImplementedError("Bản gốc: tạo lại DB thay vì hạ cấp")
