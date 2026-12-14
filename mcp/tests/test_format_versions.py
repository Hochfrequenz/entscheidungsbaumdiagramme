from datetime import date

import pytest
from efoli import EdifactFormatVersion

from ebd_mcp.format_versions import FormatVersionInfo, FormatVersions, UnknownFormatVersionError, today_berlin

TODAY = date(2026, 12, 1)


#: the format versions with EBD data in the data repo
_WITH_DATA = ["FV2304", "FV2310", "FV2404", "FV2410", "FV2504", "FV2510", "FV2604", "FV2610"]


@pytest.fixture(name="fvs")
def _fvs() -> FormatVersions:
    return FormatVersions(EdifactFormatVersion(fv) for fv in reversed(_WITH_DATA))


def test_versions_come_from_efoli(fvs: FormatVersions) -> None:
    assert fvs.latest == "FV2610"
    assert fvs.versions[0] == FormatVersionInfo(EdifactFormatVersion.FV2304, date(2023, 4, 1))
    assert [v.format_version for v in fvs.versions] == _WITH_DATA
    assert fvs.versions == sorted(fvs.versions, key=lambda v: v.valid_from)
    # the dates are efoli's, e.g. FV2504 was postponed to June
    assert FormatVersionInfo(EdifactFormatVersion.FV2504, date(2025, 6, 6)) in fvs.versions


def test_only_format_versions_with_data_are_known() -> None:
    fvs = FormatVersions([EdifactFormatVersion.FV2610, EdifactFormatVersion.FV2304])
    assert [v.format_version for v in fvs.versions] == ["FV2304", "FV2610"]
    assert fvs.resolve("2026-12-01", TODAY) == "FV2610"
    # FV2604 exists (efoli) and was in force on that day, but there is no data for it
    with pytest.raises(UnknownFormatVersionError) as exc:
        fvs.resolve("2026-05-01", TODAY)
    assert exc.value.valid_values == ["FV2304", "FV2610"]
    assert "FV2604 is in force on 2026-05-01, but no EBD data is loaded for it." in str(exc.value)
    assert "efoli" not in str(exc.value)
    with pytest.raises(UnknownFormatVersionError):
        fvs.resolve("FV2604", TODAY)


def test_current_without_data_names_the_format_version_in_force() -> None:
    fvs = FormatVersions([EdifactFormatVersion.FV2304, EdifactFormatVersion.FV2604])
    assert fvs.in_force(TODAY) == "FV2610"
    with pytest.raises(UnknownFormatVersionError) as exc:
        fvs.current(TODAY)
    assert "FV2610 is in force on 2026-12-01, but no EBD data is loaded for it." in str(exc.value)
    assert "efoli" not in str(exc.value)
    assert "FV2304, FV2604" in str(exc.value)


@pytest.mark.parametrize("day", ["2010-01-01", "2020-01-01", "2022-01-01", "2023-03-31"])
def test_day_before_the_data_starts_names_no_format_version_in_force(fvs: FormatVersions, day: str) -> None:
    # before 2021-04-01 efoli answers with its first format version (FV2104), which was not in force then;
    # 2022-01-01 is inside efoli's range, but before the data starts
    with pytest.raises(UnknownFormatVersionError) as exc:
        fvs.resolve(day, TODAY)
    message = str(exc.value)
    assert f"No EBD data for {day}; the data starts with FV2304 (valid from 2023-04-01)." in message
    assert "efoli" not in message
    assert "FV2104" not in message
    assert "Valid values: FV2304, " in message


def test_latest_is_the_newest_format_version_with_data() -> None:
    assert FormatVersions([EdifactFormatVersion.FV2304, EdifactFormatVersion.FV2510]).latest == "FV2510"


def test_no_data_at_all() -> None:
    with pytest.raises(ValueError, match="No format version"):
        FormatVersions([])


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
    with pytest.raises(UnknownFormatVersionError) as exc:
        fvs.current(date(2020, 1, 1))
    assert "No EBD data for 2020-01-01; the data starts with FV2304" in str(exc.value)


def test_today_berlin() -> None:
    assert isinstance(today_berlin(), date)
