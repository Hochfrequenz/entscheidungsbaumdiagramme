from pathlib import Path

import pytest

_TESTS_DIR = Path(__file__).parent
_FIXTURE_DATA_DIR = _TESTS_DIR / "fixtures" / "data"
_REAL_DATA_DIR = _TESTS_DIR.parent / "data"


@pytest.fixture(scope="session")
def fixture_data_dir() -> Path:
    """Small committed subset of the data repo (same layout)."""
    return _FIXTURE_DATA_DIR


@pytest.fixture(scope="session")
def real_data_dir() -> Path:
    """The full data submodule at mcp/data; skips if it is not checked out."""
    if not (_REAL_DATA_DIR / "format_versions.json").exists():
        pytest.skip("data submodule mcp/data is not initialised")
    return _REAL_DATA_DIR
