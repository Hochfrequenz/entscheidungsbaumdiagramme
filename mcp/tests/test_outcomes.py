import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest
from rebdhuhn.outcomes import EbdOutcomes

from ebd_mcp import outcomes as outcomes_module
from ebd_mcp.outcomes import BusyError, GraphUnavailableError, explain, filter_table
from ebd_mcp.store import EbdStore


@pytest.fixture(scope="module")
def store(fixture_data_dir: Path) -> EbdStore:
    return EbdStore.load(fixture_data_dir)


def test_explain_matches_oracle(store: EbdStore, fixture_data_dir: Path) -> None:
    oracle_path = fixture_data_dir / "FV2610" / "E_0622.outcomes.json"
    oracle = EbdOutcomes.model_validate_json(oracle_path.read_text(encoding="utf-8"))
    result = explain(store, "FV2610", "E_0622")
    assert result.outcomes == oracle.outcomes
    assert result.decisions == oracle.decisions
    assert result.unreachable_steps == oracle.unreachable_steps


def test_explain_is_cached_without_assume(store: EbdStore) -> None:
    assert explain(store, "FV2610", "E_0622") is explain(store, "FV2610", "e622")


def test_explain_with_assume_is_not_the_cached_result(store: EbdStore) -> None:
    plain = explain(store, "FV2610", "E_0622")
    assumed = explain(store, "FV2610", "E_0622", assume={"10": True})
    assert assumed is not plain
    assert [a.step_number for a in assumed.assumed_answers] == ["10"]


def test_explain_graph_error(store: EbdStore) -> None:
    with pytest.raises(GraphUnavailableError) as info:
        explain(store, "FV2304", "E_0404")
    assert info.value.reason.startswith("EndeInWrongColumnError: ")
    assert "\n" not in info.value.reason
    assert len(info.value.reason) <= len("EndeInWrongColumnError: ") + 200
    # the error is cached too: a second call raises the same reason
    with pytest.raises(GraphUnavailableError) as again:
        explain(store, "FV2304", "E_0404")
    assert again.value.reason == info.value.reason


def test_explain_tableless(store: EbdStore) -> None:
    with pytest.raises(GraphUnavailableError) as info:
        explain(store, "FV2610", "E_2000")
    assert info.value.reason == "EBD has no decision table"


# --- what-if: filter_table, cache with assume, bounded computations -----------------------------------------------

_BRANCH_10_YES = {"15", "16", "18", "19", "20", "22", "25", "26", "27", "28", "30", "50", "60", "70"}


def _rows(store: EbdStore, assume: dict[str, bool]) -> dict[str, list[tuple[bool | None, str | None, str | None]]]:
    table = store.get("FV2610", "E_0622")
    result = filter_table(table, explain(store, "FV2610", "E_0622", assume=assume), assume)
    return {
        str(row.step_number): [
            (s.check_result.result, s.check_result.subsequent_step_number, s.result_code) for s in row.sub_rows
        ]
        for row in result
    }


def test_filter_table_feeder(store: EbdStore) -> None:
    rows = _rows(store, {"10": False})
    assert not set(rows) & _BRANCH_10_YES
    assert len(rows) == 38 - len(_BRANCH_10_YES)
    assert rows["10"] == [(False, "220", None)]
    assert rows["405"] == [(True, "406", None), (False, "410", None)]  # not assumed: both answers stay


def test_filter_table_assumed_branch_ends_in_a_result(store: EbdStore) -> None:
    """{"15": false} leads straight to A07: nothing after 15 on that branch stays, 15 keeps only its Nein sub-row."""
    rows = _rows(store, {"15": False})
    assert rows["15"] == [(False, None, "A07")]
    assert not set(rows) & (_BRANCH_10_YES - {"15"})
    assert rows["10"] == [(True, "15", None), (False, "220", None)]
    assert "220" in rows


def test_filter_table_eeg_feeder(store: EbdStore) -> None:
    rows = _rows(store, {"10": False, "405": False, "605": False, "805": False})
    assert not {"406", "610", "806"} & set(rows)
    assert rows["405"] == [(False, "410", None)]
    assert rows["605"] == [(False, "620", None)]
    assert rows["805"] == [(False, "810", None)]


def test_filter_table_keeps_sub_rows_without_answer_and_copies(store: EbdStore) -> None:
    table = store.get("FV2610", "E_0622")
    row10 = table.rows[0]
    no_answer = row10.sub_rows[0].model_copy(
        update={"check_result": row10.sub_rows[0].check_result.model_copy(update={"result": None})}
    )
    patched = table.model_copy(
        update={"rows": [row10.model_copy(update={"sub_rows": [*row10.sub_rows, no_answer]}), *table.rows[1:]]}
    )
    assume = {"10": False}
    result = filter_table(patched, explain(store, "FV2610", "E_0622", assume=assume), assume)
    assert [s.check_result.result for s in result[0].sub_rows] == [False, None]
    result[0].sub_rows.clear()
    assert len(table.rows[0].sub_rows) == 2  # the store's table is untouched


def test_explain_with_assume_is_cached(store: EbdStore) -> None:
    first = explain(store, "FV2610", "E_0622", assume={"10": False, "405": False})
    hits = outcomes_module._explain_assumed.cache_info().hits
    second = explain(store, "FV2610", "e 622", assume={"405": False, "10": False})
    assert outcomes_module._explain_assumed.cache_info().hits == hits + 1
    assert second is first


def test_value_error_with_assume_is_not_cached(store: EbdStore) -> None:
    size = outcomes_module._explain_assumed.cache_info().currsize
    for _ in range(2):
        with pytest.raises(ValueError, match="999"):
            explain(store, "FV2610", "E_0622", assume={"999": True})
    assert outcomes_module._explain_assumed.cache_info().currsize == size


def test_computations_are_bounded(fixture_data_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """At most two computations run at once; a third one waits for the timeout and then raises BusyError."""
    fresh = EbdStore.load(fixture_data_dir)
    outcomes_module._graph(fresh, "FV2610", "E_0622")  # build the graph before explain_outcomes is slowed down
    real = outcomes_module.explain_outcomes
    inside = threading.Semaphore(0)
    release = threading.Event()

    def slow(*args: Any, **kwargs: Any) -> EbdOutcomes:
        inside.release()
        release.wait(10)
        return real(*args, **kwargs)

    monkeypatch.setattr(outcomes_module, "explain_outcomes", slow)
    monkeypatch.setattr(outcomes_module, "_ACQUIRE_TIMEOUT_SECONDS", 0.05)
    with ThreadPoolExecutor(max_workers=2) as pool:
        running = [pool.submit(explain, fresh, "FV2610", "E_0622", {step: False}) for step in ("10", "15")]
        try:
            assert inside.acquire(timeout=10)
            assert inside.acquire(timeout=10)
            with pytest.raises(BusyError):
                explain(fresh, "FV2610", "E_0622", assume={"50": False})
        finally:
            release.set()
        assert all(f.result(timeout=10).assumed_answers for f in running)
    # slots are free again
    assert explain(fresh, "FV2610", "E_0622", assume={"50": False}).assumed_answers
