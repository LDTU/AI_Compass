"""Soạn bài học từ tài liệu tải lên (§11.9): đọc PDF → AI soạn nháp → code kiểm toán → giáo viên duyệt.

Khuôn YAML và bộ kiểm toán nằm ở `content/`, ngoài thư mục `api/`, nên thêm gốc repo vào đường tìm module.
"""

import sys

from app.core.config import REPO_ROOT

if str(REPO_ROOT) not in sys.path:
    sys.path.append(str(REPO_ROOT))
