from datetime import date
from pathlib import Path

import pytest
from efoli import EdifactFormatVersion

from ebd_mcp import outcomes, tools
from ebd_mcp.responses import ExplainResponse, ToolError
from ebd_mcp.store import EbdStore

TODAY = date(2026, 12, 1)


@pytest.fixture(scope="module")
def store(fixture_data_dir: Path) -> EbdStore:
    return EbdStore.load(fixture_data_dir)


def _ok(resp: ExplainResponse | ToolError) -> ExplainResponse:
    assert isinstance(resp, ExplainResponse), resp
    return resp


def _by_code(resp: ExplainResponse) -> dict[str, bool]:
    return {o.result_code: o.reachable for o in resp.outcomes if o.result_code}


def test_without_assume(store: EbdStore) -> None:
    resp = _ok(tools.explain_ebd_outcomes(store, TODAY, "E_0622", ["A04"], format_version="FV2610"))
    [a04] = resp.outcomes
    assert a04.result_code == "A04"
    assert a04.route_count == 5
    assert a04.reachable is True
    assert resp.assumed_answers == []
    assert resp.unreachable_steps == []
    assert any("get_result_code" in h for h in resp.hints)
    assert resp.source.step_numbers == []


def test_assume_50_false(store: EbdStore) -> None:
    resp = _ok(tools.explain_ebd_outcomes(store, TODAY, "E_0622", ["A04"], {"50": False}, "FV2610"))
    assert _by_code(resp)["A04"] is False
    assert [(a.step_number, a.answer) for a in resp.assumed_answers] == [("50", "nein")]
    assert resp.questions["50"]
    assert resp.source.step_numbers == ["50"]


def test_assume_15_false(store: EbdStore) -> None:
    resp = _ok(tools.explain_ebd_outcomes(store, TODAY, "E_0622", ["A07", "A04"], {"15": False}, "FV2610"))
    codes = _by_code(resp)
    assert codes["A07"] is True
    assert codes["A04"] is False
    assert "16" in resp.unreachable_steps
    assert "16" not in resp.questions  # unreachable steps: numbers only


def _referenced_steps(resp: ExplainResponse) -> set[str]:
    return {a.step_number for a in resp.assumed_answers} | {
        c.step_number for o in resp.outcomes for c in o.certain_steps
    }


@pytest.mark.parametrize("assume", [None, {"15": False}])
def test_questions_map_holds_exactly_the_referenced_steps(store: EbdStore, assume: dict[str, bool] | None) -> None:
    resp = _ok(tools.explain_ebd_outcomes(store, TODAY, "E_0622", ["A04", "A07", "A21"], assume, "FV2610"))
    assert set(resp.questions) == _referenced_steps(resp)
    assert all(resp.questions.values())
    assert list(resp.questions) == sorted(resp.questions, key=int)


def test_question_texts_are_not_repeated_per_outcome(store: EbdStore) -> None:
    resp = _ok(tools.explain_ebd_outcomes(store, TODAY, "E_0622", ["A07", "A21"], {"15": False}, "FV2610"))
    dumped = resp.model_dump()
    assert all(set(o) == {"result_code", "reachable", "route_count", "certain_steps"} for o in dumped["outcomes"])
    steps = [c for o in dumped["outcomes"] for c in o["certain_steps"]]
    assert steps
    assert all(set(c) == {"step_number", "answers"} for c in steps)
    assert all(set(a) == {"step_number", "answer"} for a in dumped["assumed_answers"])
    assert all(isinstance(u, str) for u in dumped["unreachable_steps"])


def test_explain_response_is_small(store: EbdStore, fixture_data_dir: Path) -> None:
    resp = _ok(tools.explain_ebd_outcomes(store, TODAY, "E_0622", ["A04"], format_version="FV2610"))
    size = (fixture_data_dir / "FV2610" / "E_0622.json").stat().st_size
    assert len(resp.model_dump_json().encode("utf-8")) < 0.1 * size


def test_int_key_equals_str_key(store: EbdStore) -> None:
    a = tools.explain_ebd_outcomes(store, TODAY, "E_0622", ["A04"], {50: False}, "FV2610")  # type: ignore[dict-item]
    b = tools.explain_ebd_outcomes(store, TODAY, "E_0622", ["A04"], {"50": False}, "FV2610")
    assert a == b


def test_invalid_step(store: EbdStore) -> None:
    err = tools.explain_ebd_outcomes(store, TODAY, "E_0622", ["A04"], {"999": True}, "FV2610")
    assert isinstance(err, ToolError)
    assert err.error == "invalid_assume"
    assert "999" in err.message
    assert "50" in err.candidates
    assert err.candidates == sorted(err.candidates, key=int)


def test_result_codes_filter(store: EbdStore) -> None:
    resp = _ok(tools.explain_ebd_outcomes(store, TODAY, "E_0622", ["a04", "Z98", "A04"], format_version="FV2610"))
    assert [o.result_code for o in resp.outcomes] == ["A04"]
    assert any("Z98" in h for h in resp.hints)
    err = tools.explain_ebd_outcomes(store, TODAY, "E_0622", ["Z99"], format_version="FV2610")
    assert isinstance(err, ToolError)
    assert err.error == "unknown_result_code"


def test_no_table(store: EbdStore) -> None:
    err = tools.explain_ebd_outcomes(store, TODAY, "E_2000", ["A01"], format_version="FV2610")
    assert isinstance(err, ToolError)
    assert err.error == "no_table"


def test_graph_unavailable(store: EbdStore) -> None:
    err = tools.explain_ebd_outcomes(store, TODAY, "E_0404", ["A01"], format_version="FV2304")
    assert isinstance(err, ToolError)
    assert err.error == "graph_unavailable"


def test_wildcard_hint(store: EbdStore) -> None:
    resp = _ok(tools.explain_ebd_outcomes(store, TODAY, "E_0061", ["A01"], format_version="FV2610"))
    assert resp.has_wildcard_outcome
    assert any("A**" in h for h in resp.hints)


def test_unknown_ebd_and_fv(store: EbdStore) -> None:
    err = tools.explain_ebd_outcomes(store, TODAY, "E_9999", ["A01"], format_version="FV2610")
    assert isinstance(err, ToolError)
    assert err.error == "unknown_ebd"
    err = tools.explain_ebd_outcomes(store, TODAY, "E_0622", ["A01"], format_version="FV0000")
    assert isinstance(err, ToolError)
    assert err.error == "unknown_format_version"


def test_explain_failure_without_assume_becomes_graph_unavailable(
    fixture_data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fresh = EbdStore.load(fixture_data_dir)  # fresh store = empty caches

    def boom(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("kaputt")

    monkeypatch.setattr(outcomes, "explain_outcomes", boom)
    monkeypatch.setattr(outcomes, "_read_precomputed", lambda *_args: None)  # as for a format version without files
    with pytest.raises(outcomes.GraphUnavailableError, match="RuntimeError: kaputt"):
        outcomes.explain(fresh, EdifactFormatVersion.FV2610, "E_0622")
    # get_result_code falls back to occurrences without paths
    resp = tools.get_result_code(fresh, TODAY, "E_0622", "A04", "FV2610")
    assert not isinstance(resp, ToolError)
    assert resp.occurrences
    assert resp.paths_unavailable_reason == "RuntimeError: kaputt"
    # with assume: other exceptions -> GraphUnavailableError
    with pytest.raises(outcomes.GraphUnavailableError):
        outcomes.explain(fresh, EdifactFormatVersion.FV2610, "E_0622", assume={"50": False})
    err = tools.explain_ebd_outcomes(fresh, TODAY, "E_0622", ["A04"], {"50": False}, "FV2610")
    assert isinstance(err, ToolError)
    assert err.error == "graph_unavailable"


def test_value_error_with_assume_propagates(fixture_data_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fresh = EbdStore.load(fixture_data_dir)

    def bad(*_args: object, **_kwargs: object) -> None:
        raise ValueError("kein Entscheidungsschritt")

    monkeypatch.setattr(outcomes, "explain_outcomes", bad)
    with pytest.raises(ValueError, match="Entscheidungsschritt"):
        outcomes.explain(fresh, EdifactFormatVersion.FV2610, "E_0622", assume={"50": False})
    err = tools.explain_ebd_outcomes(fresh, TODAY, "E_0622", ["A04"], {"50": False}, "FV2610")
    assert isinstance(err, ToolError)
    assert err.error == "invalid_assume"


def test_result_code_response_does_not_alias_cache(store: EbdStore) -> None:
    resp = tools.get_result_code(store, TODAY, "E_0622", "A04", "FV2610")
    assert not isinstance(resp, ToolError)
    resp.notes.append("mutated")
    cached = outcomes.explain(store, EdifactFormatVersion.FV2610, "E_0622")
    a04 = next(o for o in cached.outcomes if o.result_code == "A04")
    assert "mutated" not in a04.notes


def test_result_codes_are_required(store: EbdStore) -> None:
    err = tools.explain_ebd_outcomes(store, TODAY, "E_0622", [], format_version="FV2610")
    assert isinstance(err, ToolError)
    assert err.error == "missing_result_codes"
    joined = " ".join(err.hints)
    assert "get_ebd" in joined
    assert "get_result_code" in joined
    blank = tools.explain_ebd_outcomes(store, TODAY, "E_0622", ["  "], format_version="FV2610")
    assert isinstance(blank, ToolError)
    assert blank.error == "missing_result_codes"


def test_too_many_result_codes(store: EbdStore) -> None:
    codes = [f"A{n:02d}" for n in range(1, 12)]
    err = tools.explain_ebd_outcomes(store, TODAY, "E_0622", codes, format_version="FV2610")
    assert isinstance(err, ToolError)
    assert err.error == "too_many_result_codes"
    assert _ok(tools.explain_ebd_outcomes(store, TODAY, "E_0622", codes[:10], format_version="FV2610"))


def test_feeder_cannot_get_a04(store: EbdStore) -> None:
    resp = _ok(tools.explain_ebd_outcomes(store, TODAY, "E_0622", ["A04", "A21"], {"10": False}, "FV2610"))
    assert _by_code(resp) == {"A04": False, "A21": True}
    assert resp.unreachable_steps == [
        "15", "16", "18", "19", "20", "22", "25", "26", "27", "28", "30", "50", "60", "70"
    ]  # fmt: skip
    assert [(a.step_number, a.answer) for a in resp.assumed_answers] == [("10", "nein")]


def test_contradicting_assumptions_for_the_same_question_get_a_hint(store: EbdStore) -> None:
    """22 and 28 ask the same question: answering them differently is reported, but still computed."""
    resp = _ok(tools.explain_ebd_outcomes(store, TODAY, "E_0622", ["A04"], {"22": True, "28": False}, "FV2610"))
    assert (
        "Contradicting assumptions: steps 22, 28 ask the same question but are assumed differently (22=ja, 28=nein)."
    ) in resp.hints
    assert [(a.step_number, a.answer) for a in resp.assumed_answers] == [("22", "ja"), ("28", "nein")]
    alike = _ok(tools.explain_ebd_outcomes(store, TODAY, "E_0622", ["A04"], {"22": True, "28": True}, "FV2610"))
    assert not any(h.startswith("Contradicting assumptions") for h in alike.hints)


def test_busy_becomes_tool_error(store: EbdStore, monkeypatch: pytest.MonkeyPatch) -> None:
    def busy(*_args: object, **_kwargs: object) -> None:
        raise outcomes.BusyError

    monkeypatch.setattr(tools, "explain", busy)
    err = tools.explain_ebd_outcomes(store, TODAY, "E_0622", ["A04"], {"10": False}, "FV2610")
    assert isinstance(err, ToolError)
    assert err.error == "busy"
    assert err.hints == ["retry later"]
    for resp in (
        tools.get_ebd(store, TODAY, "E_0622", "FV2610", assume={"10": False}),
        tools.get_result_code(store, TODAY, "E_0622", "A04", "FV2610"),
    ):
        assert isinstance(resp, ToolError)
        assert resp.error == "busy"
