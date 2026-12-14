"""Acceptance tests against the full real data (submodule ``mcp/data``); skipped if it is not checked out."""

import logging
from datetime import date
from pathlib import Path
from typing import Literal

import pytest
from efoli import EdifactFormatVersion
from rebdhuhn import convert_table_to_graph
from rebdhuhn.models import EbdOutcomes
from rebdhuhn.outcomes import explain_outcomes

from ebd_mcp.format_versions import today_berlin
from ebd_mcp.outcomes import explain
from ebd_mcp.responses import (
    EbdListResponse,
    ExplainResponse,
    GetEbdResponse,
    ResultCodeResponse,
    SearchResponse,
    ToolError,
)
from ebd_mcp.store import EbdStore
from ebd_mcp.tools import explain_ebd_outcomes, get_ebd, get_result_code, list_ebds, search_ebds

_TODAY = date(2026, 12, 1)
_FV = EdifactFormatVersion.FV2610
# FVs checked exhaustively for "every code of every EBD" (all FVs are checked for loading without warnings)
_FVS_ALL_CODES = (EdifactFormatVersion.FV2610, EdifactFormatVersion.FV2304)
_SAME_QUESTION = " – if you assume an answer for it, assume it for all of them."  # noqa: RUF001


@pytest.fixture(scope="module")
def real_store(real_data_dir: Path) -> EbdStore:
    return EbdStore.load(real_data_dir)


def test_acceptance_example_in_two_calls(real_store: EbdStore) -> None:
    """Spec §9: 'Anmeldung ablehnbar' -> E_0622 -> A04 -> step 50, 'Falscher Prozess'."""
    found = search_ebds(real_store, _TODAY, "Anmeldung ablehnbar", _FV)
    assert isinstance(found, SearchResponse)
    assert "E_0622" in [hit.brief.ebd_code for hit in found.hits]
    result = get_result_code(real_store, _TODAY, "E_0622", "A04", _FV)
    assert isinstance(result, ResultCodeResponse)
    assert [o.step_number for o in result.occurrences] == ["50"]
    assert "Falscher Prozess" in result.model_dump_json()


def test_all_format_versions_load_without_warnings(real_data_dir: Path, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING):
        store = EbdStore.load(real_data_dir)
    skipped = [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]
    assert skipped == []
    assert all(store.ebds(v.format_version) for v in store.format_versions.versions)


def test_efoli_and_the_data_know_the_same_format_versions(real_store: EbdStore, real_data_dir: Path) -> None:
    """
    efoli and the data submodule are bumped independently (both by dependabot). This fails CI if they are out of
    step: a data directory efoli does not know yet is not loaded, and a format version in force without data makes
    every call without format_version an error.
    The second check depends on today's date on purpose: it turns red on the day a format version comes into force
    for which the data submodule has no directory yet, which is the day the server would start answering with errors.
    """
    directories = sorted(path.name for path in real_data_dir.glob("FV*") if path.is_dir())
    assert [v.format_version for v in real_store.format_versions.versions] == directories
    in_force = real_store.format_versions.in_force(today_berlin())
    assert in_force in directories, f"{in_force} is in force today, but mcp/data has no directory for it"


def test_precomputed_outcomes_match_the_installed_rebdhuhn(real_store: EbdStore) -> None:
    """
    The server serves the committed *.outcomes.json instead of computing them. They must equal what the installed
    rebdhuhn computes, for every format version that has them; otherwise a bump of rebdhuhn or of the data lets the
    served outcomes drift from the computed ones (what-if calls and old format versions are still computed).
    """
    compared = 0
    mismatches: list[str] = []
    for info in real_store.format_versions.versions:
        fv = info.format_version
        for table in real_store.ebds(fv):
            code = table.metadata.ebd_code
            path = real_store.outcomes_file(fv, code)
            if path is None:
                continue
            stored = EbdOutcomes.model_validate_json(path.read_bytes())
            try:
                computed = explain_outcomes(convert_table_to_graph(table))
            except Exception as exc:
                mismatches.append(f"{fv} {code}: {type(exc).__name__}")
                continue
            compared += 1
            if stored != computed:
                diff = [k for k in type(stored).model_fields if getattr(stored, k) != getattr(computed, k)]
                mismatches.append(f"{fv} {code}: {','.join(diff)}")
    assert compared > 0, "no *.outcomes.json found"
    assert mismatches == [], f"{len(mismatches)} differ: {mismatches[:10]}"


@pytest.mark.parametrize("fv", _FVS_ALL_CODES)
def test_every_code_of_every_ebd_gives_routes_or_reason(real_store: EbdStore, fv: EdifactFormatVersion) -> None:
    checked = 0
    for table in real_store.ebds(fv):
        codes = {str(s.result_code) for row in table.rows for s in row.sub_rows if s.result_code is not None}
        for code in codes:
            result = get_result_code(real_store, _TODAY, table.metadata.ebd_code, str(code), fv)
            assert not isinstance(result, ToolError), (table.metadata.ebd_code, code, result)
            # Real data also has codes whose routes are too many / loop: then none are listed, but the response
            # says so (routes_truncated + hint) instead of silently returning nothing.
            explained = result.routes or result.paths_unavailable_reason or (result.routes_truncated and result.hints)
            assert explained, (table.metadata.ebd_code, code)
            checked += 1
    assert checked > 0


@pytest.mark.parametrize("ebd_code", ["E_0406", "E_0407"])
def test_get_result_code_is_small_compared_to_the_ebd_file(
    real_store: EbdStore, real_data_dir: Path, ebd_code: str
) -> None:
    """The largest invoice EBDs: every single-code lookup must stay far below the size of the raw table."""
    size = (real_data_dir / _FV / f"{ebd_code}.json").stat().st_size
    table = real_store.get(_FV, ebd_code)
    codes = {str(s.result_code) for row in table.rows for s in row.sub_rows if s.result_code is not None}
    largest = 0
    for code in codes:
        result = get_result_code(real_store, _TODAY, ebd_code, code, _FV)
        assert isinstance(result, ResultCodeResponse)
        largest = max(largest, len(result.model_dump_json().encode("utf-8")))
    assert largest < 0.2 * size


def test_same_question_hint_on_real_data(real_store: EbdStore) -> None:
    """Step 405 says 'Nicht-EEG-/- KWKG', 605/805 'Nicht-EEG-/-KWKG': grouped as one question."""
    resp = get_ebd(real_store, _TODAY, "E_0622", _FV, view="questions")
    assert isinstance(resp, GetEbdResponse)
    assert f"Same question at steps 405, 605, 805{_SAME_QUESTION}" in resp.hints


@pytest.mark.parametrize(
    ("ebd_code", "steps"),
    [
        pytest.param("E_0622", "410, 620, 800", id="comma"),
        pytest.param("E_0504", "15, 27", id="commas-inside"),
        pytest.param("E_0406", "515, 700", id="question-mark-vs-colon"),
        pytest.param("E_0407", "515, 700", id="question-mark-vs-colon-0407"),
        pytest.param("E_0608", "40, 520", id="spaces-at-quotes"),
    ],
)
@pytest.mark.parametrize("fv", [EdifactFormatVersion.FV2510, EdifactFormatVersion.FV2604, _FV])
def test_same_question_ignores_punctuation_on_real_data(
    real_store: EbdStore, fv: EdifactFormatVersion, ebd_code: str, steps: str
) -> None:
    resp = get_ebd(real_store, _TODAY, ebd_code, fv, view="questions")
    assert isinstance(resp, GetEbdResponse)
    assert f"Same question at steps {steps}{_SAME_QUESTION}" in resp.hints


def test_same_question_keeps_comparison_signs_apart_on_real_data(real_store: EbdStore) -> None:
    """E_0406: 491 'Leistung < 0?' / 492 'Leistung = 0?' and 735 '≥ 2.500 Stunden' / 755 '< 2.500 Stunden'."""
    resp = get_ebd(real_store, _TODAY, "E_0406", _FV, view="questions")
    assert isinstance(resp, GetEbdResponse)
    prefix = "Same question at steps "
    groups = [
        set(h.removeprefix(prefix).split(_SAME_QUESTION)[0].split(", ")) for h in resp.hints if h.startswith(prefix)
    ]
    assert groups
    for pair in ({"491", "492"}, {"735", "755"}):
        assert not any(pair <= group for group in groups), pair


_ASSUME_VIEWS: tuple[Literal["summary", "questions"], ...] = ("summary", "questions")
_CONTRADICTION_22_28 = (
    "Contradicting assumptions: steps 22, 28 ask the same question but are assumed differently (22=ja, 28=nein)."
)


def test_contradicting_assumptions_on_real_data(real_store: EbdStore) -> None:
    """Issue #796: 22 and 28 of E_0622 ask the same question; 22=ja/28=nein is reported, 22=ja/28=ja is not."""
    contradicting = {"22": True, "28": False}
    for view in _ASSUME_VIEWS:
        resp = get_ebd(real_store, _TODAY, "E_0622", _FV, view=view, assume=contradicting)
        assert isinstance(resp, GetEbdResponse)
        assert _CONTRADICTION_22_28 in resp.hints, view
    explained = explain_ebd_outcomes(real_store, _TODAY, "E_0622", ["A04"], contradicting, _FV)
    assert isinstance(explained, ExplainResponse)
    assert _CONTRADICTION_22_28 in explained.hints
    alike = {"22": True, "28": True}
    for view in _ASSUME_VIEWS:
        resp = get_ebd(real_store, _TODAY, "E_0622", _FV, view=view, assume=alike)
        assert isinstance(resp, GetEbdResponse)
        assert not any(h.startswith("Contradicting assumptions") for h in resp.hints), view
        assert not any(h.startswith("Same question at steps 22, 28") for h in resp.hints), view
    explained = explain_ebd_outcomes(real_store, _TODAY, "E_0622", ["A04"], alike, _FV)
    assert isinstance(explained, ExplainResponse)
    assert not any(h.startswith("Contradicting assumptions") for h in explained.hints)


def test_pruefidentifikatoren_null_vs_empty_on_real_data(real_store: EbdStore) -> None:
    """Issue 797: null = FV has no PID mapping (plus hint), [] = mapping exists but EBD has no PID."""
    old = get_ebd(real_store, _TODAY, "E_0622", EdifactFormatVersion.FV2504)
    assert isinstance(old, GetEbdResponse)
    assert old.pruefidentifikatoren is None
    assert any("first format version with a Prüfidentifikator mapping is FV2510" in h for h in old.hints)
    with_pids = get_ebd(real_store, _TODAY, "E_0622", _FV)
    assert isinstance(with_pids, GetEbdResponse)
    assert with_pids.pruefidentifikatoren == ["55003", "55080"]
    without = get_ebd(real_store, _TODAY, "E_0005", _FV)
    assert isinstance(without, GetEbdResponse)
    assert without.pruefidentifikatoren == []


def _search_codes(store: EbdStore, query: str) -> set[str]:
    resp = search_ebds(store, _TODAY, query, _FV, limit=100)
    assert isinstance(resp, SearchResponse)
    return {hit.brief.ebd_code for hit in resp.hits}


def test_inflected_search_words_on_real_data(real_store: EbdStore) -> None:
    """Issue #806: plural/genitive search words find the EBDs with the base form."""
    assert _search_codes(real_store, "Kündigungen") == {"E_0200", "E_0607", "E_0614", "E_2000", "E_3001"}
    assert _search_codes(real_store, "Marktlokationen Anmeldungen") == {
        "E_0510",
        "E_0511",
        "E_0513",
        "E_0514",
        "E_0607",
        "E_0608",
        "E_0615",
        "E_0622",
    }
    assert _search_codes(real_store, "Zählers") == {"E_0523", "E_0594"}


def test_shorter_ending_fallback_on_real_data(real_store: EbdStore) -> None:
    """'Kunden' -> 'kund' (-en) is too short, 'kunde' (-n) is used; 'Werten' likewise finds 'Werte'."""
    kunden = _search_codes(real_store, "Kunden")
    assert "E_0286" in kunden  # only contains "Kunde"
    werten = _search_codes(real_store, "Werten")
    assert {"E_0406", "E_0407", "E_0456", "E_0526", "E_0527", "E_0533"} <= werten  # only contain "Werte"
    assert len(werten) == 23


def test_inflected_search_words_negatives_on_real_data(real_store: EbdStore) -> None:
    """Issue #806: no 'er' ending, so 'Zähler(s/n)' finds no EBD that only has 'Zählpunkt'; 'Status' is unchanged."""
    zaehlpunkt = _search_codes(real_store, "Zählpunkt")
    assert zaehlpunkt
    for query in ("Zähler", "Zählers", "Zählern"):
        assert not (_search_codes(real_store, query) & zaehlpunkt - {"E_0523", "E_0594"}), query
    assert _search_codes(real_store, "Status") == {"E_0053", "E_0059", "E_0075", "E_0218"}


def test_feeder_example_on_real_data(real_store: EbdStore) -> None:
    """The example of the tool descriptions: a feeder (step 10 = Nein), additionally an EEG plant (405/605/805)."""
    feeder = get_ebd(real_store, _TODAY, "E_0622", _FV, assume={"10": False})
    assert isinstance(feeder, GetEbdResponse)
    assert feeder.remaining_result_codes == [
        "A21", "A24", "A25", "A27", "A28", "A29", "A30", "A31", "A32", "A34", "A35", "A44", "A45"
    ]  # fmt: skip
    assert feeder.removed_result_codes == ["A02", "A04", "A05", "A06", "A07", "A08", "A09", "A37", "A46", "A47"]
    eeg = get_ebd(real_store, _TODAY, "E_0622", _FV, assume={"10": False, "405": False, "605": False, "805": False})
    assert isinstance(eeg, GetEbdResponse)
    assert eeg.remaining_result_codes is not None
    assert set(feeder.remaining_result_codes) - set(eeg.remaining_result_codes) == {"A30", "A34", "A35"}


def _largest_code(real_store: EbdStore, ebd_code: str) -> str:
    """The result code with the largest explain answer (most certain steps)."""
    outcomes = explain(real_store, _FV, ebd_code)
    coded = [o for o in outcomes.outcomes if o.result_code]
    return str(max(coded, key=lambda o: len(o.certain_steps)).result_code)


def test_explain_one_code_is_small_on_real_data(real_store: EbdStore, real_data_dir: Path) -> None:
    size = (real_data_dir / _FV / "E_0406.json").stat().st_size
    result = explain_ebd_outcomes(
        real_store, _TODAY, "E_0406", [_largest_code(real_store, "E_0406")], format_version=_FV
    )
    assert isinstance(result, ExplainResponse)
    assert len(result.model_dump_json().encode("utf-8")) < 0.1 * size


def test_questions_view_is_small_on_real_data(real_store: EbdStore, real_data_dir: Path) -> None:
    size = (real_data_dir / _FV / "E_0406.json").stat().st_size
    result = get_ebd(real_store, _TODAY, "E_0406", _FV, view="questions")
    assert isinstance(result, GetEbdResponse)
    assert len(result.model_dump_json().encode("utf-8")) < 0.5 * size


def test_real_list_ebds_role_that_is_no_abbreviation_names_the_roles(real_store: EbdStore) -> None:
    resp = list_ebds(real_store, _TODAY, role="Netzbetreiber")
    assert isinstance(resp, EbdListResponse)
    assert resp.total == 0
    assert "No EBD of FV2610 has role 'Netzbetreiber'; roles: BIKO, BKV, BTR, ESA, LF, MGV, MSB, N/A, NB, ÜNB." in (
        resp.hints
    )
    matching = list_ebds(real_store, _TODAY, role="NB")
    assert isinstance(matching, EbdListResponse)
    assert matching.total > 0
    assert not any(h.startswith("No EBD of") for h in matching.hints)


def test_real_list_ebds_unknown_chapter_names_the_chapters(real_store: EbdStore) -> None:
    resp = list_ebds(real_store, _TODAY, chapter="Foo")
    assert isinstance(resp, EbdListResponse)
    assert resp.total == 0
    hint = next(h for h in resp.hints if h.startswith("No EBD of FV2610 has a chapter containing 'Foo'; chapters: "))
    assert "GPKE" in hint
    assert "MaBiS" in hint


def test_real_search_with_role_that_excludes_everything_hints_at_the_roles(real_store: EbdStore) -> None:
    resp = search_ebds(real_store, _TODAY, "Anmeldung", role="Lieferant")
    assert isinstance(resp, SearchResponse)
    assert resp.total == 0
    assert any(h.startswith("No EBD of FV2610 has role 'Lieferant'; roles: BIKO, BKV") for h in resp.hints)
    assert not any("fewer or shorter words" in h for h in resp.hints)
    nothing_found = search_ebds(real_store, _TODAY, "xyzzyunknown", role="NB")
    assert isinstance(nothing_found, SearchResponse)
    assert any("fewer or shorter words" in h for h in nothing_found.hints)


def test_real_get_ebd_step_without_step_number(real_store: EbdStore) -> None:
    resp = get_ebd(real_store, _TODAY, "E_0622", view="step")
    assert isinstance(resp, ToolError)
    assert resp.hints == ["Use view='questions' (compact) or view='full' to see the step numbers."]


@pytest.mark.parametrize("view", ["summary", "questions", "full"])
def test_real_get_ebd_without_table_says_so_once(
    real_store: EbdStore, view: Literal["summary", "questions", "full"]
) -> None:
    resp = get_ebd(real_store, _TODAY, "E_3005", view=view)
    assert isinstance(resp, GetEbdResponse)
    assert resp.hints.count("This EBD has no decision table, see remark.") == 1
