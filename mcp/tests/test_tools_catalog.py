from datetime import date
from pathlib import Path

import pytest

from ebd_mcp import tools
from ebd_mcp.responses import EbdListResponse, GetEbdResponse, PidResponse, ToolError
from ebd_mcp.store import EbdStore

TODAY = date(2026, 12, 1)


@pytest.fixture(scope="module")
def store(fixture_data_dir: Path) -> EbdStore:
    return EbdStore.load(fixture_data_dir)


def _size(fixture_data_dir: Path, name: str) -> int:
    return (fixture_data_dir / "FV2610" / name).stat().st_size


def test_list_format_versions(store: EbdStore) -> None:
    resp = tools.list_format_versions(store, TODAY)
    entry = next(e for e in resp.format_versions if e.format_version == "FV2610")
    assert entry.is_current
    assert entry.is_latest
    assert sum(e.is_current for e in resp.format_versions) == 1
    assert resp.format_version == "FV2610"
    assert resp.source.format_version == "FV2610"
    assert resp.source.data_commit == store.data_info.commit
    assert resp.source.data_date == store.data_info.date


def test_list_format_versions_if_the_current_one_has_no_data(store: EbdStore) -> None:
    # FV2604 was in force in June 2026, but the fixtures have no data for it: the list must still be answered,
    # because every unknown_format_version error sends the caller here
    resp = tools.list_format_versions(store, date(2026, 6, 1))
    assert resp.format_version == "FV2604"
    assert [e.format_version for e in resp.format_versions] == ["FV2304", "FV2610"]
    assert not any(e.is_current for e in resp.format_versions)
    assert any("FV2604 is in force" in hint and "no EBD data" in hint for hint in resp.hints)


def test_list_ebds_role_and_limit(store: EbdStore) -> None:
    resp = tools.list_ebds(store, TODAY, format_version="FV2610", role="nb")
    assert isinstance(resp, EbdListResponse)
    assert "E_0622" in [e.ebd_code for e in resp.ebds]
    resp = tools.list_ebds(store, TODAY, format_version="FV2610", role="nb", limit=1)
    assert isinstance(resp, EbdListResponse)
    assert resp.truncated is True
    assert resp.total >= 2
    assert len(resp.ebds) == 1
    assert resp.source.format_version == "FV2610"


def test_list_ebds_chapter_substring(store: EbdStore) -> None:
    resp = tools.list_ebds(store, TODAY, chapter="wim")
    assert isinstance(resp, EbdListResponse)
    assert [e.ebd_code for e in resp.ebds] == ["E_2000"]


def test_list_ebds_unknown_fv(store: EbdStore) -> None:
    resp = tools.list_ebds(store, TODAY, format_version="FV9999")
    assert isinstance(resp, ToolError)
    assert resp.error == "unknown_format_version"
    assert "FV2610" in resp.candidates


def test_pid_lookup(store: EbdStore) -> None:
    resp = tools.find_ebds_by_pruefidentifikator(store, TODAY, "55003", "FV2610")
    assert isinstance(resp, PidResponse)
    assert resp.format_version == "FV2610"
    assert [e.ebd_code for e in resp.ebds] == ["E_0622", "E_0623", "E_0624"]
    assert any("ahb-tabellen" in h for h in resp.hints)


def test_pid_without_mapping_hits(store: EbdStore) -> None:
    resp = tools.find_ebds_by_pruefidentifikator(store, TODAY, "55001", "FV2610")
    assert isinstance(resp, ToolError)
    assert resp.error == "no_pid_mapping"
    assert resp.message == "No EBD is mapped to Prüfidentifikator 55001 in FV2610."
    joined = " ".join(resp.hints)
    assert "search_ebds" in joined
    assert "ahb-tabellen" in joined


def test_pid_fv_without_mapping(store: EbdStore) -> None:
    resp = tools.find_ebds_by_pruefidentifikator(store, TODAY, "55003", "FV2304")
    assert isinstance(resp, ToolError)
    assert resp.error == "no_pid_mapping"
    assert "no Prüfidentifikator mapping" in resp.message
    assert "FV2304" in resp.message


def test_get_ebd_summary(store: EbdStore, fixture_data_dir: Path) -> None:
    resp = tools.get_ebd(store, TODAY, "E_0622")
    assert isinstance(resp, GetEbdResponse)
    assert resp.view == "summary"
    assert resp.format_version == "FV2610"
    assert resp.result_codes is not None
    assert "A04" in resp.result_codes
    assert resp.rows is None
    assert resp.pruefidentifikatoren is not None
    assert "55003" in resp.pruefidentifikatoren
    assert len(resp.model_dump_json()) < 0.25 * _size(fixture_data_dir, "E_0622.json")


def test_get_ebd_step(store: EbdStore) -> None:
    resp = tools.get_ebd(store, TODAY, "E_0622", view="step", step_number=50)
    assert isinstance(resp, GetEbdResponse)
    assert resp.description is not None
    assert "Neuanlage" in resp.description
    assert resp.sub_rows is not None
    yes = next(s for s in resp.sub_rows if s.answer == "ja")
    assert yes.result_code == "A04"
    assert resp.source.step_numbers == ["50"]


def test_get_ebd_step_unknown(store: EbdStore) -> None:
    resp = tools.get_ebd(store, TODAY, "E_0622", view="step", step_number="999")
    assert isinstance(resp, ToolError)
    assert resp.error == "unknown_step"
    assert "50" in resp.candidates
    assert len(resp.candidates) == 38


def test_get_ebd_step_missing(store: EbdStore) -> None:
    resp = tools.get_ebd(store, TODAY, "E_0622", view="step")
    assert isinstance(resp, ToolError)
    assert resp.error == "missing_step_number"


def test_get_ebd_step_multi_step_instructions(store: EbdStore) -> None:
    resp = tools.get_ebd(store, TODAY, "E_0210", view="step", step_number="310")
    assert isinstance(resp, GetEbdResponse)
    assert resp.multi_step_instructions is not None
    assert [m.first_step_number_affected for m in resp.multi_step_instructions] == ["300"]


def test_get_ebd_full(store: EbdStore) -> None:
    resp = tools.get_ebd(store, TODAY, "e0622", view="full")
    assert isinstance(resp, GetEbdResponse)
    assert resp.rows is not None
    assert len(resp.rows) == 38


def test_get_ebd_tableless(store: EbdStore) -> None:
    resp = tools.get_ebd(store, TODAY, "E_2000")
    assert isinstance(resp, GetEbdResponse)
    assert resp.ebd.has_table is False
    assert resp.remark


def test_get_ebd_errors(store: EbdStore) -> None:
    bad = tools.get_ebd(store, TODAY, "hello")
    assert isinstance(bad, ToolError)
    assert bad.error == "invalid_ebd_code"
    unknown = tools.get_ebd(store, TODAY, "E_0623", format_version="FV2304")
    assert isinstance(unknown, ToolError)
    assert unknown.error == "unknown_ebd"
    assert "FV2610" in " ".join(unknown.hints)
    fv = tools.get_ebd(store, TODAY, "E_0622", format_version="nope")
    assert isinstance(fv, ToolError)
    assert fv.error == "unknown_format_version"


def test_latest_fv_is_accepted_with_not_in_force_hint(store: EbdStore) -> None:
    resp = tools.get_ebd(store, date(2026, 6, 1), "E_0622", format_version="latest")
    assert isinstance(resp, GetEbdResponse)
    assert resp.format_version == "FV2610"
    assert any("FV2610 is not in force yet" in h for h in resp.hints)


def test_empty_fv_is_current(store: EbdStore) -> None:
    # the fixtures have data for FV2304 and FV2610; in June 2023 FV2304 was in force
    resp = tools.list_ebds(store, date(2023, 6, 1), format_version="")
    assert not isinstance(resp, ToolError)
    assert resp.format_version == "FV2304"


def test_current_fv_without_data_is_an_error(store: EbdStore) -> None:
    # FV2604 was in force in June 2026, but the fixtures have no data for it
    resp = tools.list_ebds(store, date(2026, 6, 1))
    assert isinstance(resp, ToolError)
    assert resp.error == "unknown_format_version"
    assert resp.candidates == ["FV2304", "FV2610"]


def test_future_fv_hint(store: EbdStore) -> None:
    resp = tools.get_ebd(store, date(2026, 6, 1), "E_0622", format_version="FV2610")
    assert isinstance(resp, GetEbdResponse)
    assert any("FV2610 is not in force yet (valid from 2026-10-01)." in h for h in resp.hints)
