from datetime import date
from pathlib import Path

import pytest
from efoli import EdifactFormatVersion

from ebd_mcp import search, tools
from ebd_mcp.responses import SearchResponse, ToolError
from ebd_mcp.search import SearchIndex
from ebd_mcp.store import EbdStore

TODAY = date(2026, 12, 1)


@pytest.fixture(scope="module")
def store(fixture_data_dir: Path) -> EbdStore:
    return EbdStore.load(fixture_data_dir)


def _search(store: EbdStore, query: str, **kwargs: object) -> SearchResponse:
    resp = tools.search_ebds(store, TODAY, query, format_version="FV2610", **kwargs)  # type: ignore[arg-type]
    assert isinstance(resp, SearchResponse)
    return resp


def _codes(resp: SearchResponse) -> list[str]:
    return [h.brief.ebd_code for h in resp.hits]


def test_name_match_ranks_first(store: EbdStore) -> None:
    resp = _search(store, "Anmeldung ablehnbar")
    assert _codes(resp)[0] == "E_0622"
    assert resp.format_version == "FV2610"
    assert resp.source.ebd_code is None
    assert resp.hits[0].snippets[0].field == "ebd_name"


def test_question_hit_with_step_number(store: EbdStore) -> None:
    resp = _search(store, "Neuanlage")
    hit = next(h for h in resp.hits if h.brief.ebd_code == "E_0622")
    assert len(hit.snippets) <= 3
    step_50 = next(s for s in hit.snippets if s.field == "question" and s.step_number == "50")
    assert "Neuanlage" in step_50.snippet


def test_case_and_umlaut_insensitive(store: EbdStore) -> None:
    assert _codes(_search(store, "ANMELDUNG")) == _codes(_search(store, "anmeldung"))
    assert _codes(_search(store, "Prüfen")) == _codes(_search(store, "pruefen"))
    assert _codes(_search(store, "pruefen"))


def test_prefix_only_for_long_tokens(store: EbdStore) -> None:
    assert "E_0622" in _codes(_search(store, "Anmeld"))
    assert "E_0622" not in _codes(_search(store, "Anm"))


@pytest.mark.parametrize(
    ("query_token", "text_token"),
    [
        pytest.param("kuendigungen", "kuendigung", id="plural-en"),
        pytest.param("marktlokationen", "marktlokation", id="plural-en-2"),
        pytest.param("anmeldungen", "anmeldungs", id="stem-plus-s"),
        pytest.param("zaehlers", "zaehler", id="genitive-s"),
        pytest.param("zaehlern", "zaehler", id="dative-n"),
        pytest.param("pruefschritte", "pruefschritt", id="plural-e"),
        pytest.param("pruefschritte", "pruefschritten", id="stem-plus-en"),
        pytest.param("kunden", "kunde", id="fallback-to-shorter-ending"),
        pytest.param("kunden", "kundes", id="fallback-stem-plus-ending"),
        pytest.param("werten", "werte", id="fallback-to-shorter-ending-2"),
    ],
)
def test_inflected_query_token_matches_its_stem(query_token: str, text_token: str) -> None:
    """Issue #806: a query word longer than the form in the text (plural, genitive) still matches."""
    assert search._token_matches(query_token, text_token)


@pytest.mark.parametrize(
    ("query_token", "text_token"),
    [
        pytest.param("kuendigungen", "kuendigungstermin", id="stem-is-no-prefix"),
        pytest.param("zaehlers", "zaehlpunkt", id="stem-is-no-prefix-2"),
        pytest.param("zaehler", "zaehlpunkt", id="no-er-ending"),
        pytest.param("zaehler", "zaehl", id="no-er-ending-2"),
        pytest.param("mabis", "mabi", id="stem-shorter-than-5"),
        pytest.param("daten", "dat", id="short-word"),
        pytest.param("anmeldungenen", "anmeldung", id="only-one-ending-cut"),
        pytest.param("kuendigungen", "kuendigun", id="text-shorter-than-stem"),
        pytest.param("kunden", "kund", id="stem-under-5-unused-even-with-fallback"),
        pytest.param("kunden", "kundin", id="fallback-stem-is-no-prefix"),
        pytest.param("werten", "wertung", id="fallback-stem-is-no-prefix-2"),
        pytest.param("sonstigen", "sonstiges", id="fallback-only-if-longest-ending-is-too-short"),
    ],
)
def test_inflected_query_token_negatives(query_token: str, text_token: str) -> None:
    """Issue #806: the stem must match the whole text word (plus at most one ending), it is no new prefix."""
    assert not search._token_matches(query_token, text_token)


def test_existing_rules_unchanged() -> None:
    assert search._token_matches("anmeld", "anmeldung")
    assert search._token_matches("status", "status")
    assert not search._token_matches("anm", "anmeldung")


def test_status_is_the_boundary_case() -> None:
    """'status' -> stem 'statu' (exactly 5 characters) is used; it finds no other real word, see the real-data test."""
    assert search._token_matches("status", "statu")
    assert not search._token_matches("status", "statut")
    assert not search._token_matches("status", "staturen")


def test_inflected_query_on_fixture(store: EbdStore) -> None:
    assert "E_0622" in _codes(_search(store, "Marktlokationen Anmeldungen ablehnbaren"))


def test_all_tokens_must_match(store: EbdStore) -> None:
    assert _search(store, "Anmeldung xyzzy").hits == []


def test_no_hits_hints(store: EbdStore) -> None:
    resp = _search(store, "xyzzy")
    assert resp.hits == []
    assert resp.total == 0
    assert any("list_ebds" in h and "find_ebds_by_pruefidentifikator" in h for h in resp.hints)


def test_limit_truncates(store: EbdStore) -> None:
    full = _search(store, "pruefen")
    assert full.total > 1
    assert full.truncated is False
    resp = _search(store, "pruefen", limit=1)
    assert resp.truncated is True
    assert len(resp.hits) == 1
    assert resp.total == full.total


def test_filters(store: EbdStore) -> None:
    resp = _search(store, "pruefen", role="nb")
    assert resp.hits
    assert all(h.brief.role.lower() == "nb" for h in resp.hits)
    assert _search(store, "pruefen", role="gibtsnicht").hits == []
    assert _search(store, "pruefen", chapter="gibtsnicht").hits == []


@pytest.mark.parametrize("query", ["", "   ", "!!"])
def test_empty_query(store: EbdStore, query: str) -> None:
    resp = tools.search_ebds(store, TODAY, query)
    assert isinstance(resp, ToolError)
    assert resp.error == "empty_query"


def test_too_long_query_is_rejected_before_it_is_tokenized(store: EbdStore, monkeypatch: pytest.MonkeyPatch) -> None:
    def _must_not_be_called(_text: str) -> list[str]:
        raise AssertionError("a query above the character limit must not be tokenized")

    monkeypatch.setattr(tools, "tokenize", _must_not_be_called)
    resp = tools.search_ebds(store, TODAY, "a" * 501, format_version="FV2610")
    assert isinstance(resp, ToolError)
    assert resp.error == "query_too_long"


@pytest.mark.parametrize(
    ("query", "detail"),
    [
        pytest.param("a" * 501, "501 characters", id="too-many-characters"),
        pytest.param(" ".join(["wort"] * 21), "21 words", id="too-many-words"),
    ],
)
def test_query_too_long(store: EbdStore, query: str, detail: str) -> None:
    resp = tools.search_ebds(store, TODAY, query, format_version="FV2610")
    assert isinstance(resp, ToolError)
    assert resp.error == "query_too_long"
    assert detail in resp.message
    assert "500 characters" in resp.message
    assert "20 words" in resp.message


def test_query_at_the_limits_is_accepted(store: EbdStore) -> None:
    assert isinstance(tools.search_ebds(store, TODAY, "a" * 500, format_version="FV2610"), SearchResponse)
    assert isinstance(tools.search_ebds(store, TODAY, " ".join(["wort"] * 20), format_version="FV2610"), SearchResponse)


def test_unknown_format_version(store: EbdStore) -> None:
    resp = tools.search_ebds(store, TODAY, "x", format_version="FV0000")
    assert isinstance(resp, ToolError)
    assert resp.error == "unknown_format_version"


def test_deterministic(store: EbdStore) -> None:
    assert _search(store, "pruefen").model_dump() == _search(store, "pruefen").model_dump()


def test_result_code_exact_match(store: EbdStore) -> None:
    table = store.get(EdifactFormatVersion.FV2610, "E_0622")
    code = next(str(s.result_code) for r in table.rows for s in r.sub_rows if s.result_code)
    resp = _search(store, code)
    hit = next(h for h in resp.hits if h.brief.ebd_code == "E_0622")
    assert any(s.field == "result_code" for s in hit.snippets)


def test_index_is_cached(store: EbdStore) -> None:
    assert store.search_index(EdifactFormatVersion.FV2610) is store.search_index(EdifactFormatVersion.FV2610)
    assert isinstance(store.search_index(EdifactFormatVersion.FV2610), SearchIndex)
    # a format version without data (the fixtures have FV2304 and FV2610) has an empty index
    assert store.search_index(EdifactFormatVersion.FV2504).search("anmeldung") == []


def test_real_data_smoke(real_data_dir: Path) -> None:
    real = EbdStore.load(real_data_dir)
    resp = tools.search_ebds(real, TODAY, "Anmeldung ablehnbar")
    assert isinstance(resp, SearchResponse)
    assert resp.hits
