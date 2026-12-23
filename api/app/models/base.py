from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Ràng buộc và index nằm ở migrations/sql; model chỉ khai báo cột để truy vấn.

    Cột JSONB đặt `none_as_null`: mặc định SQLAlchemy ghi JSON `null` thay vì SQL NULL, làm sai CHECK và
    điều kiện `eval_json IS NULL` của hàng đợi chấm.
    """
