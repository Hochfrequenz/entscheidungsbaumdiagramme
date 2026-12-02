import logging
import shutil
from pathlib import Path

import pytest
from efoli import EdifactFormatVersion

from ebd_mcp import store as store_module
from ebd_mcp.store import DataInfo, EbdStore, UnknownEbdError, normalize_ebd_code


@pytest.fixture(scope="module")
def store(fixture_data_dir: Path) -> EbdStore:
    return EbdStore.load(fixture_data_dir)


def test_get(store: EbdStore) -> None:
    assert store.get(EdifactFormatVersion.FV2610, "E_0622").metadata.role == "NB"


def test_get_normalizes_code(store: EbdStore) -> None:
    assert store.get(EdifactFormatVersion.FV2610, "e622").metadata.ebd_code == "E_0622"


def test_ebds_sorted_and_excludes_non_tables(store: EbdStore) -> None:
    codes = [t.metadata.ebd_code for t in store.ebds(EdifactFormatVersion.FV2610)]
    assert codes == sorted(codes)
    assert "E_0622" in codes
    assert len(codes) == 6


def test_ebds_unknown_folder_is_empty(store: EbdStore) -> None:
    assert store.ebds(EdifactFormatVersion.FV2504) == []


def test_ebds_by_pid(store: EbdStore) -> None:
    assert [t.metadata.ebd_code for t in store.ebds_by_pid(EdifactFormatVersion.FV2610, "55003")] == [
        "E_0622",
        "E_0623",
        "E_0624",
    ]
    assert [t.metadata.ebd_code for t in store.ebds_by_pid(EdifactFormatVersion.FV2610, " 55003 ")] == [
        "E_0622",
        "E_0623",
        "E_0624",
    ]
    assert store.ebds_by_pid(EdifactFormatVersion.FV2610, "55001") == []


def test_has_pid_mapping(store: EbdStore) -> None:
    assert store.has_pid_mapping(EdifactFormatVersion.FV2304) is False
    assert store.has_pid_mapping(EdifactFormatVersion.FV2610) is True
    assert store.has_pid_mapping(EdifactFormatVersion.FV2504) is False


@pytest.mark.parametrize("raw", ["e0622", "E_622", "E 0622", " E_0622 ", "E0622"])
def test_normalize(raw: str) -> None:
    assert normalize_ebd_code(raw) == "E_0622"


def test_normalize_other_prefixes() -> None:
    assert normalize_ebd_code("s_12") == "S_0012"
    assert normalize_ebd_code("G 1") == "G_0001"


@pytest.mark.parametrize("raw", ["", "X_0622", "E_12345", "E_", "hello"])
def test_normalize_invalid(raw: str) -> None:
    with pytest.raises(ValueError, match="EBD"):
        normalize_ebd_code(raw)


def test_unknown_ebd(store: EbdStore) -> None:
    with pytest.raises(UnknownEbdError) as err:
        store.get(EdifactFormatVersion.FV2304, "E_0622")
    assert "FV2610" in err.value.available_in
    assert err.value.format_version == "FV2304"
    assert err.value.ebd_code == "E_0622"
    assert "E_0622" in str(err.value)
    assert len(err.value.similar) <= 5


def test_unknown_ebd_similar(store: EbdStore) -> None:
    with pytest.raises(UnknownEbdError) as err:
        store.get(EdifactFormatVersion.FV2610, "E_0625")
    assert "E_0624" in err.value.similar


def test_broken_file_is_skipped(fixture_data_dir: Path, tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    target = tmp_path / "data"
    shutil.copytree(fixture_data_dir, target)
    (target / "FV2610" / "E_9999.json").write_text("{not json", encoding="utf-8")
    with caplog.at_level(logging.WARNING):
        loaded = EbdStore.load(target)
    assert "E_9999.json" in caplog.text
    assert len(loaded.ebds(EdifactFormatVersion.FV2610)) == 6


def test_duplicate_ebd_code_warns_and_later_file_wins(
    fixture_data_dir: Path, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    target = tmp_path / "data"
    shutil.copytree(fixture_data_dir, target)
    shutil.copy(target / "FV2610" / "E_0622.json", target / "FV2610" / "E_0622b.json")
    with caplog.at_level(logging.WARNING):
        loaded = EbdStore.load(target)
    assert "Duplicate EBD code E_0622" in caplog.text
    assert "E_0622.json" in caplog.text
    assert "E_0622b.json" in caplog.text
    assert len(loaded.ebds(EdifactFormatVersion.FV2610)) == 6


def test_no_duplicate_warning_for_fixture_data(fixture_data_dir: Path, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING):
        EbdStore.load(fixture_data_dir)
    assert "Duplicate" not in caplog.text


def test_first_format_version_with_pid_mapping(store: EbdStore) -> None:
    assert store.first_format_version_with_pid_mapping() == "FV2610"


def test_data_info_from_env(monkeypatch: pytest.MonkeyPatch, fixture_data_dir: Path) -> None:
    monkeypatch.setenv("EBD_DATA_COMMIT", "abc1234")
    monkeypatch.setenv("EBD_DATA_DATE", "2026-11-19")
    assert EbdStore.load(fixture_data_dir).data_info == DataInfo("abc1234", "2026-11-19")


def test_data_info_from_git(monkeypatch: pytest.MonkeyPatch, fixture_data_dir: Path) -> None:
    monkeypatch.delenv("EBD_DATA_COMMIT", raising=False)
    monkeypatch.delenv("EBD_DATA_DATE", raising=False)
    monkeypatch.setattr(store_module, "_git_log", lambda _: "deadbee|2026-01-02")
    assert EbdStore.load(fixture_data_dir).data_info == DataInfo("deadbee", "2026-01-02")


def test_data_info_git_failure(monkeypatch: pytest.MonkeyPatch, fixture_data_dir: Path) -> None:
    monkeypatch.delenv("EBD_DATA_COMMIT", raising=False)
    monkeypatch.delenv("EBD_DATA_DATE", raising=False)
    monkeypatch.setattr(store_module, "_git_log", lambda _: None)
    assert EbdStore.load(fixture_data_dir).data_info == DataInfo(None, None)


def test_format_version_directory_unknown_to_efoli_is_skipped_with_a_warning(
    fixture_data_dir: Path, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    data_dir = tmp_path / "data"
    shutil.copytree(fixture_data_dir, data_dir)
    shutil.copytree(fixture_data_dir / "FV2610", data_dir / "FV9904")
    with caplog.at_level(logging.WARNING):
        store = EbdStore.load(data_dir)
    assert [v.format_version for v in store.format_versions.versions] == ["FV2304", "FV2610"]
    assert "the installed efoli does not know the format version FV9904" in caplog.text


def test_format_version_without_known_start_is_skipped_with_a_warning(
    fixture_data_dir: Path, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    # efoli does not know from when FV2104 (its first format version) was in force
    data_dir = tmp_path / "data"
    shutil.copytree(fixture_data_dir, data_dir)
    shutil.copytree(fixture_data_dir / "FV2610", data_dir / "FV2104")
    with caplog.at_level(logging.WARNING):
        store = EbdStore.load(data_dir)
    assert [v.format_version for v in store.format_versions.versions] == ["FV2304", "FV2610"]
    assert "efoli does not know from when FV2104 is in force" in caplog.text
