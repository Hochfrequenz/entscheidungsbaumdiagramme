"""Full-text search over EBD tables (in-memory, per format version).

Matching rules:
- Texts and queries are case-folded and umlauts are folded to ae/oe/ue/ss, so "Prüfen" and "pruefen" are the same.
- Both are split into tokens with ``\\w+``.
- A query token matches a text token if both are equal, or - for query tokens of at least 4 characters - if the query
  token is a prefix of the text token ("Anmeld" finds "Anmeldung"). Shorter tokens must match exactly.
- Inflected query tokens: the longest of the endings "en", "n", "e", "s" that the query token ends in and that leaves
  at least 5 characters is cut off, once, giving its stem ("Kunden" -> "kunde": "kund" from "en" is too short, so "n"
  is cut; "Sonstigen" -> only "sonstig"). The query token also matches a text token that is exactly the stem or the
  stem plus one of these endings ("Kündigungen" finds "Kündigung", "Kunden" finds "Kunde", "Zählers" finds "Zähler").
  A stem is no prefix:
  "Zählers" does not find "Zählpunkt", "Kündigungen" not "Kündigungstermin", "Kunden" not "Kundin". There is no "er"
  ending, so "Zähler" stays "Zähler"; stems under 5 characters are not used, so "MaBiS" does not become "mabi".
  Umlaut plurals ("Verträge") and suspended hyphens ("Mehr-/Mindermengen" for "Mehrmengen") are not covered.
- All query tokens must occur somewhere in the same EBD (in any field).
- EBD score: sum of field weights over (query token, field) pairs; a token counts once per field.
  Weights: ebd_name 3, question 2, result_code 3 (exact match), all other fields 1.
- Ties are broken by EBD code, so results are deterministic.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

from rebdhuhn.models import EbdTable

Field = Literal["ebd_name", "chapter", "section", "remark", "question", "result_code", "note", "multi_step_instruction"]

_WEIGHTS: dict[str, float] = {"ebd_name": 3, "question": 2, "result_code": 3}
_DEFAULT_WEIGHT = 1.0
_PREFIX_MIN_LENGTH = 4
_ENDINGS = ("en", "n", "e", "s")  # longest first; deliberately no "er" (Zähler -> Zähl would find Zählpunkt)
_STEM_MIN_LENGTH = 5
_SNIPPET_RADIUS = 60
_UMLAUTS = {"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"}
_TOKEN = re.compile(r"\w+")


@dataclass(frozen=True)
class Hit:
    """A place in an EBD where query tokens occur."""

    ebd_code: str
    field: Field
    step_number: str | None
    snippet: str
    score: float


@dataclass(frozen=True)
class EbdMatch:
    """An EBD containing all query tokens, with its score and its hits (best first)."""

    ebd_code: str
    score: float
    hits: list[Hit]


@dataclass(frozen=True)
class _Entry:
    ebd_code: str
    field: Field
    step_number: str | None
    text: str
    offsets: list[int]  # folded index -> index in text
    tokens: list[tuple[str, int, int]]  # token, start, end (indexes in the folded text)


@dataclass(frozen=True)
class _Found:
    order: int
    entry: _Entry
    matched: list[str]
    start: int
    end: int

    @property
    def score(self) -> float:
        return sum(_WEIGHTS.get(self.entry.field, _DEFAULT_WEIGHT) for _ in self.matched)


def _fold(text: str) -> tuple[str, list[int]]:
    """Case- and umlaut-folded text and, per folded character, the index of its source character."""
    chars: list[str] = []
    offsets: list[int] = []
    for index, char in enumerate(text):
        folded = char.casefold()
        for umlaut, replacement in _UMLAUTS.items():
            folded = folded.replace(umlaut, replacement)
        chars.append(folded)
        offsets.extend([index] * len(folded))
    return "".join(chars), offsets


def tokenize(text: str) -> list[str]:
    """Folded tokens of a text."""
    return _TOKEN.findall(_fold(text)[0])


def _stem(query_token: str) -> str | None:
    """The query token without the longest inflection ending (cut once) that leaves at least 5 characters, or None."""
    for ending in _ENDINGS:
        if query_token.endswith(ending) and len(query_token) - len(ending) >= _STEM_MIN_LENGTH:
            return query_token[: -len(ending)]
    return None


def _matches(query_token: str, stem: str | None, text_token: str) -> bool:
    """Whether the query token (with its precomputed stem, see _stem) matches the text token."""
    if query_token == text_token:
        return True
    if len(query_token) >= _PREFIX_MIN_LENGTH and text_token.startswith(query_token):
        return True
    if stem is None or not text_token.startswith(stem):
        return False
    return text_token == stem or text_token[len(stem) :] in _ENDINGS


def _token_matches(query_token: str, text_token: str) -> bool:
    return _matches(query_token, _stem(query_token), text_token)


def _make_entry(ebd_code: str, field: Field, step_number: str | None, text: str | None) -> _Entry | None:
    if not text or not text.strip():
        return None
    folded, offsets = _fold(text)
    tokens = [(m.group(), m.start(), m.end()) for m in _TOKEN.finditer(folded)]
    return _Entry(ebd_code, field, step_number, text, offsets, tokens)


def _entries(table: EbdTable) -> list[_Entry]:
    meta = table.metadata
    candidates: list[tuple[Field, str | None, str | None]] = [
        ("ebd_name", None, meta.ebd_name),
        ("chapter", None, meta.chapter),
        ("section", None, meta.section),
        ("remark", None, meta.remark),
        ("note", None, meta.note),
    ]
    for instruction in table.multi_step_instructions or []:
        step = str(instruction.first_step_number_affected).strip()
        candidates.append(("multi_step_instruction", step, instruction.instruction_text))
    for row in table.rows:
        step = str(row.step_number).strip()
        candidates.append(("question", step, row.description))
        for sub_row in row.sub_rows:
            if sub_row.result_code is not None:
                candidates.append(("result_code", step, str(sub_row.result_code)))
            candidates.append(("note", step, sub_row.note))
    entries = (_make_entry(meta.ebd_code, field, step, text) for field, step, text in candidates)
    return [entry for entry in entries if entry is not None]


def _snippet(entry: _Entry, start: int, end: int) -> str:
    """Text around the match (folded positions start..end), at most 60 characters to each side."""
    first = entry.offsets[start]
    last = entry.offsets[end - 1] + 1
    begin = max(first - _SNIPPET_RADIUS, 0)
    stop = min(last + _SNIPPET_RADIUS, len(entry.text))
    text = " ".join(entry.text[begin:stop].split())
    return f"{'…' if begin > 0 else ''}{text}{'…' if stop < len(entry.text) else ''}"


def _match(code: str, found: list[_Found], query_tokens: list[str]) -> EbdMatch | None:
    if {token for f in found for token in f.matched} != set(query_tokens):
        return None
    per_field: dict[str, set[str]] = {}
    for f in found:
        per_field.setdefault(f.entry.field, set()).update(f.matched)
    score = sum(_WEIGHTS.get(field, _DEFAULT_WEIGHT) * len(tokens) for field, tokens in per_field.items())
    best_first = sorted(found, key=lambda f: (-f.score, f.order))
    hits = [
        Hit(code, f.entry.field, f.entry.step_number, _snippet(f.entry, f.start, f.end), float(f.score))
        for f in best_first
    ]
    return EbdMatch(code, float(score), hits)


class SearchIndex:
    """Searchable entries of the EBDs of one format version."""

    def __init__(self, entries: list[_Entry]):
        self._entries = entries

    @classmethod
    def build(cls, tables: Iterable[EbdTable]) -> "SearchIndex":
        """Index all searchable texts of the tables."""
        return cls([entry for table in tables for entry in _entries(table)])

    def search(self, query: str) -> list[Hit]:
        """All hits of matching EBDs: best EBD first, within an EBD best hit first."""
        return [hit for match in self.search_grouped(query) for hit in match.hits]

    def search_grouped(self, query: str, ebd_codes: set[str] | None = None) -> list[EbdMatch]:
        """Matching EBDs (all query tokens present), best score first; ties by EBD code.

        Restricted to ebd_codes if given.
        """
        query_tokens = list(dict.fromkeys(tokenize(query)))
        if not query_tokens:
            return []
        stems = [(query_token, _stem(query_token)) for query_token in query_tokens]
        per_ebd: dict[str, list[_Found]] = {}
        for order, entry in enumerate(self._entries):
            if ebd_codes is not None and entry.ebd_code not in ebd_codes:
                continue
            matched: list[str] = []
            first: tuple[int, int] | None = None
            for query_token, stem in stems:
                for token, start, end in entry.tokens:
                    if _matches(query_token, stem, token):
                        matched.append(query_token)
                        first = (start, end) if first is None or start < first[0] else first
                        break
            if first is not None:
                per_ebd.setdefault(entry.ebd_code, []).append(_Found(order, entry, matched, first[0], first[1]))
        matches = [m for code, found in per_ebd.items() if (m := _match(code, found, query_tokens)) is not None]
        return sorted(matches, key=lambda m: (-m.score, m.ebd_code))
