from datetime import date
from pathlib import Path

import pytest
from efoli import EdifactFormatVersion

from ebd_mcp import tools
from ebd_mcp.responses import ResultCodeResponse, ToolError
from ebd_mcp.store import EbdStore

TODAY = date(2026, 12, 1)


@pytest.fixture(scope="module")
def store(fixture_data_dir: Path) -> EbdStore:
    return EbdStore.load(fixture_data_dir)


def _ok(resp: ResultCodeResponse | ToolError) -> ResultCodeResponse:
    assert isinstance(resp, ResultCodeResponse), resp
    return resp


def test_a04_in_e0622(store: EbdStore) -> None:
    resp = _ok(tools.get_result_code(store, TODAY, "E_0622", " a04 ", "FV2610"))
    assert resp.result_code == "A04"
    assert resp.format_version == "FV2610"
    assert len(resp.occurrences) == 1
    occ = resp.occurrences[0]
    assert occ.step_number == "50"
    assert occ.answer == "ja"
    assert occ.note is not None
    assert "Falscher Prozess" in occ.note
    assert occ.question
    assert resp.route_count == 5
    first = resp.routes[0]
    assert (first[0].step_number, first[-1].step_number, first[-1].answer) == ("10", "50", "ja")
    assert all(resp.questions.get(step.step_number) for step in first)
    assert resp.routes_truncated is False
    assert resp.paths_unavailable_reason is None
    assert any(s.step_number == "50" and s.answers == ["ja"] for s in resp.certain_steps)
    assert resp.questions["50"] == occ.question
    assert resp.source.ebd_code == "E_0622"
    assert resp.source.step_numbers == ["50"]
    assert resp.source.release_information is not None
    assert resp.source.release_information.version == "4.3"


def test_response_is_small(store: EbdStore, fixture_data_dir: Path) -> None:
    resp = _ok(tools.get_result_code(store, TODAY, "E_0622", "A04", "FV2610"))
    size = (fixture_data_dir / "FV2610" / "E_0622.json").stat().st_size
    assert len(resp.model_dump_json().encode("utf-8")) < 0.5 * size


@pytest.mark.parametrize("max_routes", [5, 1, 0])
def test_questions_map_holds_exactly_the_referenced_steps(store: EbdStore, max_routes: int) -> None:
    resp = _ok(tools.get_result_code(store, TODAY, "E_0622", "A04", "FV2610", max_routes=max_routes))
    referenced = {s.step_number for route in resp.routes for s in route} | {c.step_number for c in resp.certain_steps}
    assert set(resp.questions) == referenced
    assert list(resp.questions) == sorted(resp.questions, key=int)


def test_max_routes_truncates(store: EbdStore) -> None:
    resp = _ok(tools.get_result_code(store, TODAY, "E_0622", "A04", "FV2610", max_routes=1))
    assert len(resp.routes) == 1
    assert resp.routes_truncated is True


def test_wildcard_code_with_several_sub_rows(store: EbdStore) -> None:
    resp = _ok(tools.get_result_code(store, TODAY, "E_0061", "a**", "FV2610"))
    assert len(resp.occurrences) >= 2
    assert resp.has_wildcard_outcome is True
    assert any("wildcard" in h and "ebd_references" in h for h in resp.hints)


def test_other_code_mentions_wildcard(store: EbdStore) -> None:
    resp = _ok(tools.get_result_code(store, TODAY, "E_0061", "A01", "FV2610"))
    assert any("A**" in h for h in resp.hints)


def test_occurrences_expose_ebd_references(store: EbdStore) -> None:
    # In the fixture E_0622 no sub-row carries both a result code and ebd_references (checked), so only the field
    # itself is asserted here.
    table = store.get(EdifactFormatVersion.FV2610, "E_0622")
    assert not any(s.result_code and s.ebd_references for r in table.rows for s in r.sub_rows)
    resp = _ok(tools.get_result_code(store, TODAY, "E_0622", "A06", "FV2610"))
    assert all(occ.ebd_references == [] for occ in resp.occurrences)


def test_multi_step_instruction_from_step_300(store: EbdStore) -> None:
    resp = _ok(tools.get_result_code(store, TODAY, "E_0210", "A30", "FV2610"))
    occ = resp.occurrences[0]
    assert occ.step_number == "301"
    assert occ.multi_step_instructions is not None
    assert [m.first_step_number_affected for m in occ.multi_step_instructions] == ["300"]
    assert any("The check does not stop at the first result here" in h for h in resp.hints)


def test_no_multi_step_instruction_before_300(store: EbdStore) -> None:
    resp = _ok(tools.get_result_code(store, TODAY, "E_0210", "A01", "FV2610"))
    assert resp.occurrences[0].multi_step_instructions is None
    assert not any("The check does not stop at the first result here" in h for h in resp.hints)


def test_looping_routes_are_flagged(store: EbdStore) -> None:
    resp = _ok(tools.get_result_code(store, TODAY, "E_0210", "A30", "FV2610"))
    assert resp.route_count is None
    assert resp.routes == []
    assert resp.routes_truncated is True
    assert any("loop" in h for h in resp.hints)


def test_graph_failure_keeps_occurrences(store: EbdStore) -> None:
    resp = _ok(tools.get_result_code(store, TODAY, "E_0404", "A50", "FV2304"))
    assert [o.step_number for o in resp.occurrences] == ["4"]
    assert resp.routes == []
    assert resp.route_count is None
    assert resp.paths_unavailable_reason is not None
    assert resp.paths_unavailable_reason.startswith("EndeInWrongColumnError: ")
    assert len(resp.paths_unavailable_reason) <= len("EndeInWrongColumnError: ") + 200
    assert resp.paths_unavailable_reason.endswith("...")
    assert "Routes are unavailable, see paths_unavailable_reason." in resp.hints
    assert not any("EndeInWrongColumnError" in h for h in resp.hints)


def test_unknown_result_code(store: EbdStore) -> None:
    resp = tools.get_result_code(store, TODAY, "E_0622", "A99", "FV2610")
    assert isinstance(resp, ToolError)
    assert resp.error == "unknown_result_code"
    assert "A04" in resp.candidates


def test_tableless_ebd(store: EbdStore) -> None:
    resp = tools.get_result_code(store, TODAY, "E_2000", "A01", "FV2610")
    assert isinstance(resp, ToolError)
    assert resp.error == "no_table"
    assert "G_0051" in resp.message


def test_unknown_ebd_and_fv(store: EbdStore) -> None:
    resp = tools.get_result_code(store, TODAY, "E_9999", "A01", "FV2610")
    assert isinstance(resp, ToolError)
    assert resp.error == "unknown_ebd"
    resp = tools.get_result_code(store, TODAY, "E_0622", "A04", "FV9999")
    assert isinstance(resp, ToolError)
    assert resp.error == "unknown_format_version"
