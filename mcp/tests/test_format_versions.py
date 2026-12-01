from datetime import date
from pathlib import Path

import pytest

from ebd_mcp.format_versions import FormatVersionInfo, FormatVersions, UnknownFormatVersionError, today_berlin

TODAY = date(2026, 12, 1)


@pytest.fixture(name="fvs")
def _fvs(fixture_data_dir: Path) -> FormatVersions:
    return FormatVersions.load(fixture_data_dir / "format_versions.json")


def test_load(fvs: FormatVersions) -> None:
    assert fvs.latest == "FV2610"
    assert fvs.versions[0] == FormatVersionInfo("FV2304", date(2023, 4, 1))
    assert fvs.versions == sorted(fvs.versions, key=lambda v: v.valid_from)


def test_default_is_current_not_latest(fvs: FormatVersions) -> None:
    assert fvs.resolve(None, TODAY) == "FV2610"
    assert fvs.resolve(None, date(2026, 9, 30)) == "FV2604"
    assert fvs.current(date(2026, 9, 30)) == "FV2604"


@pytest.mark.parametrize("value", ["current", "CURRENT", " Current "])
def test_current(fvs: FormatVersions, value: str) -> None:
    assert fvs.resolve(value, date(2026, 4, 1)) == "FV2604"


@pytest.mark.parametrize("value", ["", "   "])
def test_empty_means_current(fvs: FormatVersions, value: str) -> None:
    assert fvs.resolve(value, date(2026, 4, 1)) == "FV2604"


@pytest.mark.parametrize("value", ["latest", "LATEST", " Latest "])
def test_latest(fvs: FormatVersions, value: str) -> None:
    assert fvs.resolve(value, date(2026, 4, 1)) == "FV2610"


@pytest.mark.parametrize("value", ["fv2610", " FV2610 ", "FV2610"])
def test_fv_case_whitespace(fvs: FormatVersions, value: str) -> None:
    assert fvs.resolve(value, TODAY) == "FV2610"


def test_dates(fvs: FormatVersions) -> None:
    assert fvs.resolve("2025-06-05", TODAY) == "FV2410"
    assert fvs.resolve("2025-06-06", TODAY) == "FV2504"
    assert fvs.resolve("2099-01-01", TODAY) == "FV2610"


@pytest.mark.parametrize("value", ["2020-01-01", "FV9999", "gestern"])
def test_unknown(fvs: FormatVersions, value: str) -> None:
    with pytest.raises(UnknownFormatVersionError) as exc:
        fvs.resolve(value, TODAY)
    assert "FV2304" in str(exc.value)
    assert "current" in str(exc.value)
    assert "latest" in str(exc.value)
    assert "FV2304" in exc.value.valid_values
    assert isinstance(exc.value, ValueError)


def test_current_before_first_raises(fvs: FormatVersions) -> None:
    with pytest.raises(UnknownFormatVersionError):
        fvs.current(date(2020, 1, 1))


def test_today_berlin() -> None:
    assert isinstance(today_berlin(), date)
