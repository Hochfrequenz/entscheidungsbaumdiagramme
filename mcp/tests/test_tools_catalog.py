from datetime import date
from pathlib import Path
from typing import Any, Literal

import pytest
from efoli import EdifactFormatVersion

from ebd_mcp import tools
from ebd_mcp.responses import EbdListResponse, GetEbdResponse, PidResponse, SearchResponse, ToolError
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
    assert "first format version with a Prüfidentifikator mapping is FV2610" in " ".join(resp.hints)


def test_get_ebd_summary_pids_of_ebd(store: EbdStore) -> None:
    resp = tools.get_ebd(store, TODAY, "E_0622", "FV2610")
    assert isinstance(resp, GetEbdResponse)
    assert resp.pruefidentifikatoren == ["55003", "55080"]


def test_get_ebd_summary_fv_with_mapping_but_ebd_without_pids_is_empty_list(store: EbdStore) -> None:
    """The FV has a mapping, this EBD is just not referenced: [] (not null)."""
    resp = tools.get_ebd(store, TODAY, "E_2000", "FV2610")
    assert isinstance(resp, GetEbdResponse)
    assert resp.pruefidentifikatoren == []
    assert not any("mapping" in h for h in resp.hints)


def test_get_ebd_summary_fv_without_mapping_is_null_with_hint(store: EbdStore) -> None:
    """The FV has no mapping at all: unknown (null), not 'no PID' ([])."""
    resp = tools.get_ebd(store, TODAY, "E_0305", "FV2304")
    assert isinstance(resp, GetEbdResponse)
    assert resp.pruefidentifikatoren is None
    assert "The first format version with a Prüfidentifikator mapping is FV2610." in resp.hints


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


# --- what-if: get_ebd with assume, view=questions, list limits ----------------------------------------------------

_BRANCH_10_YES = {"15", "16", "18", "19", "20", "22", "25", "26", "27", "28", "30", "50", "60", "70"}
_FEEDER_CODES = {"A21", "A24", "A25", "A27", "A28", "A29", "A30", "A31", "A32", "A34", "A35", "A44", "A45"}
_FEEDER = {"10": False}
_EEG_FEEDER = {"10": False, "405": False, "605": False, "805": False}
_SAME_QUESTION = " – if you assume an answer for it, assume it for all of them."  # noqa: RUF001


def _get(store: EbdStore, **kwargs: Any) -> GetEbdResponse:
    resp = tools.get_ebd(store, TODAY, "E_0622", "FV2610", **kwargs)
    assert isinstance(resp, GetEbdResponse), resp
    return resp


def test_get_ebd_questions(store: EbdStore) -> None:
    resp = _get(store, view="questions")
    assert resp.view == "questions"
    assert resp.steps is not None
    assert len(resp.steps) == 38
    assert resp.steps[0].step_number == "10"
    assert "verbrauchende" in resp.steps[0].question
    assert all(s.is_decision for s in resp.steps)  # every step of E_0622 has a Ja and a Nein answer
    assert resp.rows is None
    assert resp.result_codes is None
    dumped = resp.model_dump_json()
    assert "A04" not in dumped
    assert "subsequent_step_number" not in dumped


def test_get_ebd_questions_same_question_hint(store: EbdStore) -> None:
    """405 says 'Nicht-EEG-/- KWKG', 605/805 'Nicht-EEG-/-KWKG': still the same question."""
    hints = _get(store, view="questions").hints
    assert f"Same question at steps 405, 605, 805{_SAME_QUESTION}" in hints
    assert f"Same question at steps 406, 610, 806{_SAME_QUESTION}" in hints
    # 410 says 'Kalendermonats, 00:00 Uhr', 620/800 'Kalendermonats 00:00 Uhr'
    assert f"Same question at steps 410, 620, 800{_SAME_QUESTION}" in hints
    assert f"Same question at steps 22, 28{_SAME_QUESTION}" in hints


@pytest.mark.parametrize(
    ("first", "second"),
    [
        pytest.param(
            "Ist das Datum der 1. eines Kalendermonats, 00:00 Uhr?",
            "Ist das Datum der 1. eines Kalendermonats 00:00 Uhr?",
            id="comma",
        ),
        pytest.param(
            "Wurde ein, für die Rechnung gültiges, Preisblatt versendet?",
            "Wurde ein für die Rechnung gültiges Preisblatt versendet?",
            id="commas-inside",
        ),
        pytest.param(
            "… abgerechnet werden?\nHinweis:", "… abgerechnet werden:\nHinweis: ", id="question-mark-vs-colon"
        ),
        pytest.param(
            "Liegt eine Anmeldung vor; ist sie gültig!", "Liegt eine Anmeldung vor ist sie gültig.", id="others"
        ),
        pytest.param(
            'dem " Modell 2 zur Zuordnung " zugeordnet', 'dem "Modell 2 zur Zuordnung" zugeordnet', id="ascii"
        ),
        pytest.param("die „ ruhende Marktlokation “ (SG5)", "die „ruhende Marktlokation“ (SG5)", id="german-quotes"),
        pytest.param("die ” ruhende ” Lokation", "die ”ruhende” Lokation", id="right-quotes"),
        pytest.param("Nicht-EEG-/- KWKG", "nicht-eeg-/-KWKG", id="dash-slash-and-case"),
    ],
)
def test_same_question_key_ignores_punctuation_and_spaces_at_quotes(first: str, second: str) -> None:
    assert tools._same_question_key(first) == tools._same_question_key(second)


@pytest.mark.parametrize(
    ("first", "second"),
    [
        pytest.param("Ist die angegebene Leistung < 0?", "Ist die angegebene Leistung = 0?", id="less-than-vs-equals"),
        pytest.param(
            "Benutzungsstundendauer ≥ 2.500 Stunden pro Jahr?",
            "Benutzungsstundendauer < 2.500 Stunden pro Jahr?",
            id="at-least-vs-less-than",
        ),
        pytest.param("Ist die Leistung > 0?", "Ist die Leistung ≤ 0?", id="greater-vs-at-most"),
        pytest.param("Ist die Marktlokation ruhend?", "Ist die Messlokation ruhend?", id="other-word"),
        pytest.param("Ist der Wert 1,5 kW?", "Ist der Wert 15 kW?", id="decimal-comma"),
        pytest.param(
            "Ist Marktlokation,Messlokation gesetzt?",
            "Ist MarktlokationMesslokation gesetzt?",
            id="comma-between-words",
        ),
        pytest.param("Ist das Wort „Zitat“ gesetzt?", "Ist das Wort Zitat gesetzt?", id="quotes-kept"),
    ],
)
def test_same_question_key_keeps_comparison_signs_and_words(first: str, second: str) -> None:
    assert tools._same_question_key(first) != tools._same_question_key(second)


_CONTRADICTION = "Contradicting assumptions: steps 22, 28 ask the same question but are assumed differently"


def test_contradiction_hint_in_step_unreachable_error(store: EbdStore) -> None:
    resp = tools.get_ebd(
        store, TODAY, "E_0622", "FV2610", view="step", step_number="50", assume={"10": False, "22": True, "28": False}
    )
    assert isinstance(resp, ToolError)
    assert resp.error == "step_unreachable"
    assert f"{_CONTRADICTION} (22=ja, 28=nein)." in resp.hints


@pytest.mark.parametrize(
    ("view", "step_number"), [("summary", None), ("questions", None), ("full", None), ("step", "10")]
)
def test_contradicting_assumptions_for_the_same_question_get_a_hint(
    store: EbdStore, view: str, step_number: str | None
) -> None:
    """22 and 28 ask the same question: assuming them differently is a contradiction, but no error."""
    resp = _get(store, view=view, step_number=step_number, assume={"22": True, "28": False})
    assert f"{_CONTRADICTION} (22=ja, 28=nein)." in resp.hints
    alike = _get(store, view=view, step_number=step_number, assume={"22": True, "28": True})
    assert not any(h.startswith("Contradicting assumptions") for h in alike.hints)


def test_contradiction_hint_names_only_the_assumed_steps_of_a_group(store: EbdStore) -> None:
    resp = _get(store, assume={"10": False, "405": True, "805": False})
    assert (
        "Contradicting assumptions: steps 405, 605, 805 ask the same question but are assumed differently "
        "(405=ja, 805=nein)."
    ) in resp.hints


def test_same_question_hint_stays_unless_all_steps_are_assumed_alike(store: EbdStore) -> None:
    eeg_hint = f"Same question at steps 405, 605, 805{_SAME_QUESTION}"
    partly = _get(store, view="questions", assume={"10": False, "405": False, "605": False})
    assert eeg_hint in partly.hints
    differently = _get(store, view="questions", assume={"10": False, "405": False, "605": True, "805": False})
    assert eeg_hint in differently.hints
    assert any(h.startswith("Contradicting assumptions: steps 405, 605, 805") for h in differently.hints)
    alike = _get(store, view="questions", assume=_EEG_FEEDER)
    assert eeg_hint not in alike.hints


def test_get_ebd_questions_with_assume(store: EbdStore) -> None:
    resp = _get(store, view="questions", assume=_FEEDER)
    assert resp.steps is not None
    numbers = [s.step_number for s in resp.steps]
    assert numbers[0] == "10"
    assert not set(numbers) & _BRANCH_10_YES
    assert len(numbers) == 38 - len(_BRANCH_10_YES)
    # a group whose steps are all assumed needs no hint
    hints = _get(store, view="questions", assume=_EEG_FEEDER).hints
    assert not any("405, 605, 805" in h for h in hints)


def test_get_ebd_full_with_assume(store: EbdStore) -> None:
    resp = _get(store, view="full", assume=_FEEDER)
    assert resp.rows is not None
    steps = {str(r.step_number) for r in resp.rows}
    assert not steps & _BRANCH_10_YES
    row10 = next(r for r in resp.rows if str(r.step_number) == "10")
    # the assumed step keeps both sub-rows (valid rebdhuhn row); a hint names the one that is not taken
    assert [(s.check_result.result, s.check_result.subsequent_step_number) for s in row10.sub_rows] == [
        (True, "15"),
        (False, "220"),
    ]
    assert any(h.startswith("Step 10 is assumed 'nein'; its 'ja' sub-row") for h in resp.hints)
    codes = {
        str(s.result_code)
        for r in resp.rows
        for s in r.sub_rows
        if s.result_code is not None and not _excluded(r.step_number, s.check_result.result, _FEEDER)
    }
    assert codes <= _FEEDER_CODES
    assert any("10=nein" in h for h in resp.hints)
    assert len(store.get(EdifactFormatVersion.FV2610, "E_0622").rows) == 38  # the store is untouched


def _excluded(step: object, answer: bool | None, assume: dict[str, bool]) -> bool:
    assumed = assume.get(str(step))
    return assumed is not None and answer is not None and answer is not assumed


def test_get_ebd_full_with_assume_eeg_feeder(store: EbdStore) -> None:
    resp = _get(store, view="full", assume=_EEG_FEEDER)
    assert resp.rows is not None
    codes = {
        str(s.result_code)
        for r in resp.rows
        for s in r.sub_rows
        if s.result_code is not None and not _excluded(r.step_number, s.check_result.result, _EEG_FEEDER)
    }
    assert codes <= _FEEDER_CODES - {"A30", "A34", "A35"}
    assert sum("sub-row" in h for h in resp.hints) == 4


def test_get_ebd_full_with_assume_keeps_only_reachable_multi_step_instructions(store: EbdStore) -> None:
    plain = tools.get_ebd(store, TODAY, "E_0210", "FV2610", view="full")
    assert isinstance(plain, GetEbdResponse)
    assert plain.multi_step_instructions is not None
    assert [m.first_step_number_affected for m in plain.multi_step_instructions] == ["300", "500", "510"]
    # 390 = Ja ends the check: 500 and 510 cannot be reached any more
    resp = tools.get_ebd(store, TODAY, "E_0210", "FV2610", view="full", assume={"390": True})
    assert isinstance(resp, GetEbdResponse)
    assert resp.multi_step_instructions is not None
    assert [m.first_step_number_affected for m in resp.multi_step_instructions] == ["300"]
    gone = tools.get_ebd(store, TODAY, "E_0210", "FV2610", view="full", assume={"140": True})
    assert isinstance(gone, GetEbdResponse)
    assert gone.multi_step_instructions is None


def test_get_ebd_summary_with_assume(store: EbdStore) -> None:
    resp = _get(store, assume=_FEEDER)
    assert resp.removed_result_codes is not None
    assert resp.remaining_result_codes is not None
    assert set(resp.removed_result_codes) >= {"A02", "A04", "A05", "A06", "A07", "A08", "A09", "A37", "A46", "A47"}
    assert set(resp.remaining_result_codes) == _FEEDER_CODES
    assert resp.unreachable_step_count == len(_BRANCH_10_YES)
    assert resp.assumed_answers is not None
    [assumed] = resp.assumed_answers
    assert (assumed.step_number, assumed.answer) == ("10", "nein")
    assert "verbrauchende" in assumed.question
    hint = next(h for h in resp.hints if "10=nein" in h)
    assert "14 of 38 steps" in hint
    assert "10 result codes" in hint
    assert resp.source.step_numbers == ["10"]


def test_get_ebd_summary_with_assume_lists_only_remaining_result_codes_and_instructions(store: EbdStore) -> None:
    resp = _get(store, assume=_FEEDER)
    assert resp.result_codes == resp.remaining_result_codes
    plain = tools.get_ebd(store, TODAY, "E_0210", "FV2610")
    assert isinstance(plain, GetEbdResponse)
    assert plain.multi_step_instructions is not None
    assumed = tools.get_ebd(store, TODAY, "E_0210", "FV2610", assume={"390": True})
    assert isinstance(assumed, GetEbdResponse)
    assert assumed.multi_step_instructions is not None
    assert [m.first_step_number_affected for m in assumed.multi_step_instructions] == ["300"]


def test_assumed_but_unreachable_step_gets_no_effect_hint(store: EbdStore) -> None:
    assume = {"10": False, "50": True}
    notice = "Step 50 is assumed but unreachable under the other assumptions; the assumption has no effect."
    for view in ("full", "summary"):
        resp = _get(store, view=view, assume=assume)
        assert notice in resp.hints
        assert not any(h.startswith("Step 50 is assumed 'ja'") for h in resp.hints)
    full = _get(store, view="full", assume=assume)
    assert any(h.startswith("Step 10 is assumed 'nein'; its 'ja' sub-row") for h in full.hints)


def test_get_ebd_summary_eeg_feeder(store: EbdStore) -> None:
    feeder = _get(store, assume=_FEEDER)
    eeg = _get(store, assume=_EEG_FEEDER)
    assert feeder.removed_result_codes is not None
    assert eeg.removed_result_codes is not None
    assert set(eeg.removed_result_codes) - set(feeder.removed_result_codes) == {"A30", "A34", "A35"}


def test_get_ebd_without_assume_has_no_what_if_fields(store: EbdStore) -> None:
    resp = _get(store)
    assert resp.assumed_answers is None
    assert resp.removed_result_codes is None
    assert _get(store, assume={}) == resp


def test_get_ebd_step_with_assume(store: EbdStore) -> None:
    err = tools.get_ebd(store, TODAY, "E_0622", "FV2610", view="step", step_number="50", assume=_FEEDER)
    assert isinstance(err, ToolError)
    assert err.error == "step_unreachable"
    assert "50" in err.message
    assumed = _get(store, view="step", step_number="10", assume=_FEEDER)
    assert assumed.sub_rows is not None
    assert [(s.answer, s.subsequent_step_number, s.excluded_by_assumption) for s in assumed.sub_rows] == [
        ("ja", "15", True),
        ("nein", "220", False),
    ]
    other = _get(store, view="step", step_number="220", assume=_FEEDER)
    assert other.sub_rows is not None
    assert not any(s.excluded_by_assumption for s in other.sub_rows)
    plain = _get(store, view="step", step_number="10")
    assert plain.sub_rows is not None
    assert not any(s.excluded_by_assumption for s in plain.sub_rows)
    assert any("10=nein" in h for h in assumed.hints)
    unknown = tools.get_ebd(store, TODAY, "E_0622", "FV2610", view="step", step_number="999", assume=_FEEDER)
    assert isinstance(unknown, ToolError)
    assert unknown.error == "unknown_step"


def test_get_ebd_assume_errors(store: EbdStore) -> None:
    invalid = tools.get_ebd(store, TODAY, "E_0622", "FV2610", assume={"999": True})
    assert isinstance(invalid, ToolError)
    assert invalid.error == "invalid_assume"
    no_table = tools.get_ebd(store, TODAY, "E_2000", "FV2610", assume={"10": True})
    assert isinstance(no_table, ToolError)
    assert no_table.error == "no_table"
    no_graph = tools.get_ebd(store, TODAY, "E_0404", "FV2304", assume={"1": True})
    assert isinstance(no_graph, ToolError)
    assert no_graph.error == "graph_unavailable"


def test_list_ebds_limit_is_capped(store: EbdStore) -> None:
    resp = tools.list_ebds(store, TODAY, format_version="FV2610", limit=1000)
    assert isinstance(resp, EbdListResponse)
    assert resp.limit == 100
    assert len(resp.ebds) <= 100
    assert any("limit" in h and "100" in h for h in resp.hints)


def test_search_ebds_limit_is_capped(store: EbdStore) -> None:
    resp = tools.search_ebds(store, TODAY, "Anmeldung", "FV2610", limit=1000)
    assert isinstance(resp, SearchResponse)
    assert any("limit" in h and "100" in h for h in resp.hints)


_NO_TABLE_HINT = "This EBD has no decision table, see remark."


def test_list_ebds_unknown_role_names_the_existing_roles(store: EbdStore) -> None:
    resp = tools.list_ebds(store, TODAY, format_version="FV2610", role="Netzbetreiber")
    assert isinstance(resp, EbdListResponse)
    assert resp.total == 0
    assert "No EBD of FV2610 has role 'Netzbetreiber'; roles: BIKO, LF, N/A, NB." in resp.hints


def test_list_ebds_unknown_chapter_names_the_existing_chapters(store: EbdStore) -> None:
    resp = tools.list_ebds(store, TODAY, format_version="FV2610", chapter="Foo")
    assert isinstance(resp, EbdListResponse)
    assert resp.total == 0
    hint = next(h for h in resp.hints if "chapter" in h)
    assert hint.startswith("No EBD of FV2610 has a chapter containing 'Foo'; chapters: ")
    assert "GPKE" in hint
    assert hint.endswith(".")


def test_filter_hint_shows_the_compared_value(store: EbdStore) -> None:
    resp = tools.list_ebds(store, TODAY, format_version="FV2610", role=" Netzbetreiber ")
    assert isinstance(resp, EbdListResponse)
    assert "No EBD of FV2610 has role 'Netzbetreiber'; roles: BIKO, LF, N/A, NB." in resp.hints


def test_list_ebds_matching_filters_get_no_filter_hint(store: EbdStore) -> None:
    resp = tools.list_ebds(store, TODAY, format_version="FV2610", role="nb", chapter="gpke")
    assert isinstance(resp, EbdListResponse)
    assert resp.total > 0
    assert not any(h.startswith("No EBD") for h in resp.hints)


def test_list_ebds_combination_of_filters_without_match_gets_a_short_hint(store: EbdStore) -> None:
    resp = tools.list_ebds(store, TODAY, format_version="FV2610", role="N/A", chapter="gpke")
    assert isinstance(resp, EbdListResponse)
    assert resp.total == 0
    assert resp.hints == [
        "No EBD of FV2610 has both a chapter containing 'gpke' and role 'N/A'; each filter alone matches some EBDs."
    ]


def test_search_ebds_role_excluding_everything_shows_the_filter_hint_only(store: EbdStore) -> None:
    resp = tools.search_ebds(store, TODAY, "Anmeldung", format_version="FV2610", role="Lieferant")
    assert isinstance(resp, SearchResponse)
    assert resp.total == 0
    assert "No EBD of FV2610 has role 'Lieferant'; roles: BIKO, LF, N/A, NB." in resp.hints
    assert not any("fewer or shorter words" in h for h in resp.hints)


def test_search_ebds_matching_filter_without_word_match_keeps_the_word_hint(store: EbdStore) -> None:
    resp = tools.search_ebds(store, TODAY, "xyzzyunknown", format_version="FV2610", role="NB")
    assert isinstance(resp, SearchResponse)
    assert resp.total == 0
    assert any("fewer or shorter words" in h for h in resp.hints)
    assert not any("has role" in h for h in resp.hints)


def test_get_ebd_step_without_step_number_points_to_views_that_show_the_numbers(store: EbdStore) -> None:
    resp = tools.get_ebd(store, TODAY, "E_0622", view="step")
    assert isinstance(resp, ToolError)
    assert resp.hints == ["Use view='questions' (compact) or view='full' to see the step numbers."]


@pytest.mark.parametrize("view", ["summary", "questions", "full"])
def test_get_ebd_without_table_says_so_once_in_every_view(
    store: EbdStore, view: Literal["summary", "questions", "full"]
) -> None:
    resp = tools.get_ebd(store, TODAY, "E_2000", view=view)
    assert isinstance(resp, GetEbdResponse)
    assert resp.hints.count(_NO_TABLE_HINT) == 1


@pytest.mark.parametrize("step_number", [None, "", "10"])
def test_get_ebd_without_table_step_view_is_no_table_error(store: EbdStore, step_number: str | None) -> None:
    """Without a table there are no step numbers: no missing_step_number/unknown_step with empty candidates."""
    resp = tools.get_ebd(store, TODAY, "E_2000", view="step", step_number=step_number)
    assert isinstance(resp, ToolError)
    assert resp.error == "no_table"
    assert resp.message.startswith("E_2000 (FV2610) has no decision table and therefore no steps.")
    assert resp.candidates == []
    assert _NO_TABLE_HINT not in resp.hints


@pytest.mark.parametrize("view", ["summary", "questions", "full"])
def test_get_ebd_with_table_has_no_table_hint(store: EbdStore, view: Literal["summary", "questions", "full"]) -> None:
    resp = tools.get_ebd(store, TODAY, "E_0622", view=view)
    assert isinstance(resp, GetEbdResponse)
    assert _NO_TABLE_HINT not in resp.hints
