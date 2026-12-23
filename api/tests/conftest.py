from __future__ import annotations

import pytest
from content.build import build_concepts
from content.schema import load_bundle


@pytest.fixture(scope="session")
def concepts():
    return build_concepts(load_bundle())


@pytest.fixture(scope="session")
def ss(concepts):
    """Khái niệm "So sánh phân số", fixture chuẩn của Phụ lục A."""
    return concepts["so-sanh-phan-so"]
