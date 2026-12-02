from pathlib import Path

import pytest
from efoli import EdifactFormatVersion
from rebdhuhn.models import EbdOutcomes

from ebd_mcp.outcomes import GraphUnavailableError, explain
from ebd_mcp.store import EbdStore


@pytest.fixture(scope="module")
def store(fixture_data_dir: Path) -> EbdStore:
    return EbdStore.load(fixture_data_dir)


def test_explain_matches_oracle(store: EbdStore, fixture_data_dir: Path) -> None:
    oracle_path = fixture_data_dir / "FV2610" / "E_0622.outcomes.json"
    oracle = EbdOutcomes.model_validate_json(oracle_path.read_text(encoding="utf-8"))
    result = explain(store, EdifactFormatVersion.FV2610, "E_0622")
    assert result.outcomes == oracle.outcomes
    assert result.decisions == oracle.decisions
    assert result.unreachable_steps == oracle.unreachable_steps


def test_explain_is_cached_without_assume(store: EbdStore) -> None:
    assert explain(store, EdifactFormatVersion.FV2610, "E_0622") is explain(store, EdifactFormatVersion.FV2610, "e622")


def test_explain_with_assume_is_not_the_cached_result(store: EbdStore) -> None:
    plain = explain(store, EdifactFormatVersion.FV2610, "E_0622")
    assumed = explain(store, EdifactFormatVersion.FV2610, "E_0622", assume={"10": True})
    assert assumed is not plain
    assert [a.step_number for a in assumed.assumed_answers] == ["10"]


def test_explain_graph_error(store: EbdStore) -> None:
    with pytest.raises(GraphUnavailableError) as info:
        explain(store, EdifactFormatVersion.FV2304, "E_0404")
    assert info.value.reason.startswith("EndeInWrongColumnError: ")
    assert "\n" not in info.value.reason
    assert len(info.value.reason) <= len("EndeInWrongColumnError: ") + 200
    # the error is cached too: a second call raises the same reason
    with pytest.raises(GraphUnavailableError) as again:
        explain(store, EdifactFormatVersion.FV2304, "E_0404")
    assert again.value.reason == info.value.reason


def test_explain_tableless(store: EbdStore) -> None:
    with pytest.raises(GraphUnavailableError) as info:
        explain(store, EdifactFormatVersion.FV2610, "E_2000")
    assert info.value.reason == "EBD has no decision table"
