"""
Tool functions of the EBD MCP server (plain functions; MCP registration happens elsewhere).

``reference_date`` is the day that 'current' (and the hints about format versions not yet in force) refer to. The
server passes today in Europe/Berlin; tests pass a fixed day.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from typing import Literal

from efoli import EdifactFormatVersion
from rebdhuhn.models import EbdOutcomes, EbdTable, EbdTableRow, MultiStepInstruction, OutcomeExplanation

from ebd_mcp.family import reference
from ebd_mcp.format_versions import UnknownFormatVersionError
from ebd_mcp.links import DEFAULT_APP_ORIGIN, ahb_link, ebd_link
from ebd_mcp.outcomes import BusyError, GraphUnavailableError, explain, filter_table
from ebd_mcp.responses import (
    AssumedAnswer,
    AssumedAnswerWithQuestion,
    CertainStep,
    EbdBrief,
    EbdListResponse,
    ExplainOutcome,
    ExplainResponse,
    FormatVersionEntry,
    FormatVersionsResponse,
    GetEbdResponse,
    Links,
    PidResponse,
    ResultCodeOccurrence,
    ResultCodeResponse,
    SearchHit,
    SearchResponse,
    Source,
    StepAnswer,
    StepQuestion,
    StepSubRow,
    ToolError,
)
from ebd_mcp.search import tokenize
from ebd_mcp.store import EbdStore, UnknownEbdError

_LEADING_NUMBER = re.compile(r"^\d+")
_MAX_ROUTES = 20  # rebdhuhn enumerates routes of an outcome only up to this count (explain's default)
_WILDCARD = "A**"
_MAX_SNIPPETS = 3
_MAX_QUERY_CHARS = 500
_MAX_QUERY_WORDS = 20
_MULTI_STEP_HINT = "The check does not stop at the first result here"
_MAX_LIMIT = 100  # list_ebds / search_ebds
_MAX_RESULT_CODES = 10  # explain_ebd_outcomes
_AROUND_DASH_OR_SLASH = re.compile(r"\s*([-/])\s*")
_AROUND_QUOTE = re.compile(r"\s*([„“”\"])\s*")
_PUNCTUATION = re.compile(r"[,.;:!?]")
_SAME_QUESTION_SUFFIX = " – if you assume an answer for it, assume it for all of them."  # noqa: RUF001


def _busy() -> ToolError:
    return ToolError(
        error="busy",
        message="The server is busy computing other EBD analyses; no computation slot became free in time.",
        hints=["retry later"],
    )


def _cap_limit(limit: int) -> tuple[int, list[str]]:
    """The limit clamped to 0..100, and a hint if it was lowered."""
    if limit > _MAX_LIMIT:
        return _MAX_LIMIT, [f"limit {limit} was capped at the maximum of {_MAX_LIMIT}."]
    return max(limit, 0), []


def _resolve_fv(store: EbdStore, reference_date: date, format_version: str | None) -> EdifactFormatVersion | ToolError:
    """Resolve the format version input, or a ToolError listing the valid values."""
    try:
        return store.format_versions.resolve(format_version, reference_date)
    except UnknownFormatVersionError as exc:
        return ToolError(
            error="unknown_format_version",
            message=str(exc),
            hints=["Use list_format_versions to see all known format versions."],
            candidates=exc.valid_values,
        )


def _get_table(store: EbdStore, fv: EdifactFormatVersion, ebd_code: str) -> EbdTable | ToolError:
    """The table, or a ToolError for invalid codes and codes unknown in the format version."""
    try:
        return store.get(fv, ebd_code)
    except ValueError as exc:
        return ToolError(
            error="invalid_ebd_code",
            message=str(exc),
            hints=["Use list_ebds or search_ebds to find valid EBD codes."],
            format_version=fv,
        )
    except UnknownEbdError as exc:
        hints = ["Use list_ebds or search_ebds to find EBD codes."]
        if exc.available_in:
            hints.insert(0, f"{exc.ebd_code} exists in: {', '.join(exc.available_in)}. Retry with one of these.")
        return ToolError(
            error="unknown_ebd",
            message=str(exc),
            hints=hints,
            candidates=exc.similar,
            format_version=fv,
        )


def _future_hints(store: EbdStore, reference_date: date, fv: EdifactFormatVersion) -> list[str]:
    """Hint if the resolved format version is the latest one but not yet in force."""
    versions = store.format_versions
    if fv != versions.latest:
        return []
    for info in versions.versions:
        if info.format_version == fv and info.valid_from > reference_date:
            return [f"{fv} is not in force yet (valid from {info.valid_from.isoformat()})."]
    return []


def _source(
    store: EbdStore,
    fv: EdifactFormatVersion,
    table: EbdTable | None = None,
    step_numbers: tuple[str, ...] | list[str] = (),
) -> Source:
    metadata = table.metadata if table is not None else None
    return Source(
        format_version=fv,
        ebd_code=metadata.ebd_code if metadata else None,
        step_numbers=list(step_numbers),
        release_information=metadata.release_information if metadata else None,
        link=metadata.link if metadata else None,
        data_commit=store.data_info.commit,
        data_date=store.data_info.date,
    )


def _app_links(origin: str, fv: EdifactFormatVersion, table: EbdTable) -> Links:
    return Links(app=ebd_link(origin, fv, table.metadata.ebd_code))


def _brief(table: EbdTable) -> EbdBrief:
    meta = table.metadata
    return EbdBrief(
        ebd_code=meta.ebd_code,
        ebd_name=meta.ebd_name,
        chapter=meta.chapter,
        section=meta.section,
        role=meta.role,
        step_count=len(table.rows),
        has_table=bool(table.rows),
    )


def _step_key(step_number: object) -> str:
    return str(step_number).strip()


def _numeric(step_number: object) -> int:
    match = _LEADING_NUMBER.search(_step_key(step_number))
    return int(match.group()) if match else 0


def _ja_nein(answer: bool | None) -> Literal["ja", "nein"] | None:
    return None if answer is None else ("ja" if answer else "nein")


def _filter_tables(tables: list[EbdTable], chapter: str | None, role: str | None) -> list[EbdTable]:
    """Tables whose chapter contains `chapter` (substring) and whose role equals `role`, both case-insensitive."""
    if chapter:
        needle = chapter.strip().lower()
        tables = [t for t in tables if needle in t.metadata.chapter.lower()]
    if role:
        wanted = role.strip().lower()
        tables = [t for t in tables if t.metadata.role.lower() == wanted]
    return tables


def _filter_hints(tables: list[EbdTable], fv: EdifactFormatVersion, chapter: str | None, role: str | None) -> list[str]:
    """
    Hints for filters that exclude every EBD of the format version: the existing values of the offending filter.
    If each filter alone matches something but the combination matches nothing, one short hint says so.
    """
    if not tables or not (chapter or role) or _filter_tables(tables, chapter, role):
        return []
    hints: list[str] = []
    chapter_shown, role_shown = (chapter or "").strip(), (role or "").strip()
    if chapter and not _filter_tables(tables, chapter, None):
        chapters = sorted({t.metadata.chapter for t in tables})
        hints.append(f"No EBD of {fv} has a chapter containing '{chapter_shown}'; chapters: {', '.join(chapters)}.")
    if role and not _filter_tables(tables, None, role):
        roles = sorted({t.metadata.role for t in tables})
        hints.append(f"No EBD of {fv} has role '{role_shown}'; roles: {', '.join(roles)}.")
    if not hints:
        hints.append(
            f"No EBD of {fv} has both a chapter containing '{chapter_shown}' and role '{role_shown}'; "
            "each filter alone matches some EBDs."
        )
    return hints


def list_format_versions(store: EbdStore, reference_date: date) -> FormatVersionsResponse:
    """All known format versions with validity start; flags the current and the latest one."""
    versions = store.format_versions
    current = versions.in_force(reference_date)
    hints = _future_hints(store, reference_date, versions.latest)
    if not versions.has_data(current):
        # must not be an error: every unknown_format_version error sends the caller to this tool
        hints.append(
            f"{current} is in force today, but no EBD data is loaded for it; "
            f"pass format_version explicitly, e.g. 'latest' ({versions.latest})."
        )
    entries = [
        FormatVersionEntry(
            format_version=v.format_version,
            valid_from=v.valid_from,
            is_current=v.format_version == current,
            is_latest=v.format_version == versions.latest,
        )
        for v in versions.versions
    ]
    return FormatVersionsResponse(
        format_version=current,
        format_versions=entries,
        hints=hints,
        source=_source(store, current),
    )


def list_ebds(  # noqa: PLR0913, PLR0917 -- one argument per MCP tool parameter
    store: EbdStore,
    reference_date: date,
    format_version: str | None = None,
    chapter: str | None = None,
    role: str | None = None,
    limit: int = 20,
    offset: int = 0,
) -> EbdListResponse | ToolError:
    """List EBDs of a format version, optionally filtered by chapter (substring) and role (case-insensitive)."""
    fv = _resolve_fv(store, reference_date, format_version)
    if isinstance(fv, ToolError):
        return fv
    limit, limit_hints = _cap_limit(limit)
    offset = max(offset, 0)
    tables = _filter_tables(store.ebds(fv), chapter, role)
    page = tables[offset : offset + limit]
    hints = _future_hints(store, reference_date, fv) + limit_hints + _filter_hints(store.ebds(fv), fv, chapter, role)
    if not store.ebds(fv):
        hints.append(f"No EBD data loaded for {fv}.")
    return EbdListResponse(
        format_version=fv,
        total=len(tables),
        truncated=offset + len(page) < len(tables),
        offset=offset,
        limit=limit,
        ebds=[_brief(t) for t in page],
        hints=hints,
        source=_source(store, fv),
    )


def _first_pid_mapping_hints(store: EbdStore) -> list[str]:
    first = store.first_format_version_with_pid_mapping()
    return [f"The first format version with a Prüfidentifikator mapping is {first}."] if first is not None else []


def find_ebds_by_pruefidentifikator(
    store: EbdStore, reference_date: date, pruefidentifikator: str, format_version: str | None = None
) -> PidResponse | ToolError:
    """EBDs that reference the given Prüfidentifikator in the format version."""
    fv = _resolve_fv(store, reference_date, format_version)
    if isinstance(fv, ToolError):
        return fv
    pid = pruefidentifikator.strip()
    hints = [
        "Use search_ebds to find EBDs by free text instead.",
        "Which messages and fields a Prüfidentifikator contains: " + reference("ahb-tabellen") + ".",
    ]
    if not store.has_pid_mapping(fv):
        hints = [*_first_pid_mapping_hints(store), *hints]
        return ToolError(
            error="no_pid_mapping",
            message=f"The EBD data of {fv} has no Prüfidentifikator mapping.",
            hints=hints,
            format_version=fv,
        )
    tables = store.ebds_by_pid(fv, pid)
    if not tables:
        return ToolError(
            error="no_pid_mapping",
            message=f"No EBD is mapped to Prüfidentifikator {pid} in {fv}.",
            hints=hints,
            format_version=fv,
        )
    return PidResponse(
        format_version=fv,
        pruefidentifikator=pid,
        ebds=[_brief(t) for t in tables],
        hints=[
            *_future_hints(store, reference_date, fv),
            "Contents of a Prüfidentifikator: " + reference("ahb-tabellen") + ".",
        ],
        source=_source(store, fv),
        links=Links(ahb={pid: ahb_link(fv, pid)}),
    )


def _summary_hints(table: EbdTable) -> list[str]:
    hints: list[str] = []
    if table.multi_step_instructions:
        hints.append(
            "This EBD has multi-step instructions (e.g. checks repeated per position); see multi_step_instructions."
        )
    if table.metadata.pruefidentifikatoren:
        hints.append("Contents of a Prüfidentifikator: " + reference("ahb-tabellen") + ".")
    return hints


def _result_codes(table: EbdTable) -> list[str]:
    codes = {str(s.result_code) for r in table.rows for s in r.sub_rows if s.result_code is not None}
    return sorted(codes)


def _relevant_instructions(table: EbdTable, step: str) -> list[MultiStepInstruction] | None:
    instructions = [
        m for m in table.multi_step_instructions or [] if _numeric(m.first_step_number_affected) <= _numeric(step)
    ]
    return instructions or None


@dataclass(frozen=True)
class _WhatIf:
    """get_ebd under assumed answers: the normalized assumptions, rebdhuhn's outcomes and the remaining rows."""

    assume: dict[str, bool]
    outcomes: EbdOutcomes
    rows: list[EbdTableRow]

    @property
    def removed_codes(self) -> list[str]:
        return sorted({o.result_code for o in self.outcomes.outcomes if o.result_code and o.route_count == 0})

    @property
    def remaining_codes(self) -> list[str]:
        return sorted({o.result_code for o in self.outcomes.outcomes if o.result_code and o.route_count != 0})

    def hint(self, step_count: int) -> str:
        assumed = ", ".join(f"{a.step_number}={_ja_nein(a.answer)}" for a in self.outcomes.assumed_answers)
        return (
            f"Assumed {assumed}: {len(self.outcomes.unreachable_steps)} of {step_count} steps and "
            f"{len(self.removed_codes)} result codes drop out (unreachable under these assumptions)."
        )

    def excluded(self, step: str, answer: bool | None) -> bool:
        """True for a sub-row of an assumed step whose answer is not the assumed one."""
        assumed = self.assume.get(step)
        return assumed is not None and answer is not None and answer is not assumed

    def unreachable_assumption_hints(self) -> list[str]:
        """One hint per assumed step that the other assumptions make unreachable: its assumption has no effect."""
        unreachable = set(self.outcomes.unreachable_steps)
        return [
            f"Step {a.step_number} is assumed but unreachable under the other assumptions; the assumption has no "
            "effect."
            for a in self.outcomes.assumed_answers
            if a.step_number in unreachable
        ]

    def excluded_sub_row_hints(self) -> list[str]:
        """One hint per reachable assumed step: its other sub-row stays in the rows but is not taken."""
        unreachable = set(self.outcomes.unreachable_steps)
        return [
            f"Step {a.step_number} is assumed '{_ja_nein(a.answer)}'; its '{_ja_nein(not a.answer)}' sub-row is "
            "kept for completeness but not taken under the assumptions (its targets may be removed)."
            for a in self.outcomes.assumed_answers
            if a.step_number not in unreachable
        ] + self.unreachable_assumption_hints()

    def instructions(self, table: EbdTable) -> list[MultiStepInstruction] | None:
        """The multi-step instructions whose first affected step is still reachable."""
        reachable = {_step_key(r.step_number) for r in self.rows}
        kept = [m for m in table.multi_step_instructions or [] if _step_key(m.first_step_number_affected) in reachable]
        return kept or None


def _what_if(
    store: EbdStore, fv: EdifactFormatVersion, table: EbdTable, assume: dict[str, bool]
) -> _WhatIf | ToolError | None:
    """The what-if data for get_ebd, None without (effective) assumptions, or the ToolError."""
    if not assume:
        return None
    if not table.rows:
        return _no_table(fv, table, "steps to assume")
    normalized = _normalize_assume(fv, table, assume)
    if isinstance(normalized, ToolError):
        return normalized
    if not normalized:
        return None
    outcomes = _explain_or_error(store, fv, table, normalized)
    if isinstance(outcomes, ToolError):
        return outcomes
    return _WhatIf(normalized, outcomes, filter_table(table, outcomes))


def _sorted_steps(steps: list[str]) -> list[str]:
    return sorted(steps, key=lambda s: (_numeric(s), s))


def _same_question_key(question: str) -> str:
    """
    Questions that differ only in punctuation (, . ; : ! ?), whitespace (also around '-', '/' and quotation marks)
    and case count as the same question. Comparison signs (<, =, ≥, ...) are kept: 'Leistung < 0?' and
    'Leistung = 0?' stay different questions.
    """
    # a space, not nothing: "1,5" and "15" or "A,B" and "AB" must stay apart
    text = " ".join(_PUNCTUATION.sub(" ", question).split())
    return _AROUND_QUOTE.sub(r"\1", _AROUND_DASH_OR_SLASH.sub(r"\1", text)).casefold()


def _same_question_groups(questions: Iterable[tuple[str, str]]) -> list[list[str]]:
    """The step numbers of each question that several of the given (step number, question) pairs ask."""
    groups: dict[str, list[str]] = {}
    for number, question in questions:
        groups.setdefault(_same_question_key(question), []).append(number)
    return [numbers for numbers in groups.values() if len(numbers) > 1]


def _same_question_hints(steps: list[StepQuestion], assume: dict[str, bool]) -> list[str]:
    """
    One hint per question asked at several decision steps, unless all of these steps are assumed with the same answer.
    """
    groups = _same_question_groups((s.step_number, s.question) for s in steps if s.is_decision)
    return [
        f"Same question at steps {', '.join(numbers)}{_SAME_QUESTION_SUFFIX}"
        for numbers in groups
        if not (set(numbers) <= assume.keys() and len({assume[n] for n in numbers}) == 1)
    ]


def _contradiction_hints(table: EbdTable, assume: dict[str, bool]) -> list[str]:
    """
    One hint per question asked at several decision steps of the table whose assumed answers differ. No error: the
    groups rest on the question text only, and the same text may stand in different branches.
    """
    if len(assume) <= 1:  # a contradiction needs two assumed steps
        return []
    decisions = set(_decision_steps(table))
    rows = [(_step_key(r.step_number), r.description) for r in table.rows]
    hints = []
    for numbers in _same_question_groups((n, q) for n, q in rows if n in decisions):
        assumed = [n for n in numbers if n in assume]
        if len({assume[n] for n in assumed}) > 1:
            answers = ", ".join(f"{n}={_ja_nein(assume[n])}" for n in assumed)
            hints.append(
                f"Contradicting assumptions: steps {', '.join(numbers)} ask the same question but are assumed "
                f"differently ({answers})."
            )
    return hints


def _questions_view(
    store: EbdStore, fv: EdifactFormatVersion, table: EbdTable, what_if: _WhatIf | None, hints: list[str]
) -> GetEbdResponse:
    decisions = set(_decision_steps(table))
    rows = table.rows if what_if is None else what_if.rows
    steps = [
        StepQuestion(
            step_number=_step_key(r.step_number),
            question=r.description,
            is_decision=_step_key(r.step_number) in decisions,
        )
        for r in rows
    ]
    hints = hints + _same_question_hints(steps, what_if.assume if what_if else {})
    if what_if is None and steps:
        hints.append(
            "assume (decision step -> true/false) filters the tree (get_ebd) or the result codes "
            "(explain_ebd_outcomes); only for fixed conditions, never for message-dependent checks."
        )
    return GetEbdResponse(
        format_version=fv,
        view="questions",
        ebd=_brief(table),
        source=_source(store, fv, table, _sorted_steps(list(what_if.assume)) if what_if else ()),
        hints=hints,
        remark=table.metadata.remark,
        steps=steps,
    )


def _step_view(  # noqa: PLR0913, PLR0917 -- the context of get_ebd that the step view needs
    store: EbdStore,
    fv: EdifactFormatVersion,
    table: EbdTable,
    step_number: str | int | None,
    hints: list[str],
    what_if: _WhatIf | None = None,
) -> GetEbdResponse | ToolError:
    if not table.rows:
        return _no_table(fv, table, "steps")
    if step_number is None or _step_key(step_number) == "":
        return ToolError(
            error="missing_step_number",
            message="view='step' requires step_number.",
            hints=["Use view='questions' (compact) or view='full' to see the step numbers."],
            candidates=[_step_key(r.step_number) for r in table.rows],
            format_version=fv,
        )
    wanted = _step_key(step_number)
    row = next((r for r in table.rows if _step_key(r.step_number) == wanted), None)
    if row is None:
        return ToolError(
            error="unknown_step",
            message=f"Step {wanted} does not exist in {table.metadata.ebd_code} ({fv}).",
            hints=["candidates lists all step numbers of this EBD."],
            candidates=[_step_key(r.step_number) for r in table.rows],
            format_version=fv,
        )
    if what_if is not None:
        remaining = next((r for r in what_if.rows if _step_key(r.step_number) == wanted), None)
        if remaining is None:
            return ToolError(
                error="step_unreachable",
                message=f"Step {wanted} of {table.metadata.ebd_code} ({fv}) cannot be reached under the assumed "
                "answers.",
                hints=[
                    what_if.hint(len(table.rows)),
                    *_contradiction_hints(table, what_if.assume),
                    "candidates lists the steps reachable under these assumptions.",
                ],
                candidates=[_step_key(r.step_number) for r in what_if.rows],
                format_version=fv,
            )
        row = remaining
    sub_rows = [
        StepSubRow(
            answer=_ja_nein(s.check_result.result),
            subsequent_step_number=(
                None
                if s.check_result.subsequent_step_number is None
                else _step_key(s.check_result.subsequent_step_number)
            ),
            result_code=None if s.result_code is None else str(s.result_code),
            note=s.note,
            ebd_references=[str(c) for c in s.ebd_references],
            excluded_by_assumption=what_if is not None and what_if.excluded(wanted, s.check_result.result),
        )
        for s in row.sub_rows
    ]
    return GetEbdResponse(
        format_version=fv,
        view="step",
        ebd=_brief(table),
        source=_source(store, fv, table, [wanted]),
        hints=hints,
        step_number=wanted,
        description=row.description,
        sub_rows=sub_rows,
        multi_step_instructions=_relevant_instructions(table, wanted),
    )


def get_ebd(  # noqa: PLR0913, PLR0917 -- one argument per MCP tool parameter
    store: EbdStore,
    reference_date: date,
    ebd_code: str,
    format_version: str | None = None,
    view: Literal["summary", "questions", "step", "full"] = "summary",
    step_number: str | int | None = None,
    assume: dict[str, bool] | None = None,
    app_origin: str = DEFAULT_APP_ORIGIN,
) -> GetEbdResponse | ToolError:
    """
    An EBD as compact summary, as list of its questions, as a single step, or in full; with `assume` (decision step ->
    answer) every view shows only what remains reachable under these answers.
    """
    found = _lookup(store, reference_date, ebd_code, format_version)
    if isinstance(found, ToolError):
        return found
    fv, table = found
    response = _get_ebd(store, reference_date, fv, table, view, step_number, assume)
    if isinstance(response, GetEbdResponse):
        response.links = _app_links(app_origin, fv, table)
        if view == "summary":
            response.links.ahb = {pid: ahb_link(fv, pid) for pid in response.pruefidentifikatoren or []}
    return response


def _get_ebd(  # noqa: PLR0913, PLR0917 -- the context of get_ebd
    store: EbdStore,
    reference_date: date,
    fv: EdifactFormatVersion,
    table: EbdTable,
    view: Literal["summary", "questions", "step", "full"],
    step_number: str | int | None,
    assume: dict[str, bool] | None,
) -> GetEbdResponse | ToolError:
    what_if = _what_if(store, fv, table, assume or {})
    if isinstance(what_if, ToolError):
        return what_if
    meta = table.metadata
    hints = _future_hints(store, reference_date, fv)
    if what_if is not None:
        hints.append(what_if.hint(len(table.rows)))
        hints += _contradiction_hints(table, what_if.assume)
    if not table.rows:  # the step view returns the no_table error instead
        hints.append("This EBD has no decision table, see remark.")
    assumed_steps = _sorted_steps(list(what_if.assume)) if what_if else []
    brief = _brief(table)
    if view == "questions":
        return _questions_view(store, fv, table, what_if, hints)
    if view == "full":
        return GetEbdResponse(
            format_version=fv,
            view=view,
            ebd=brief,
            source=_source(store, fv, table, assumed_steps),
            hints=hints if what_if is None else hints + what_if.excluded_sub_row_hints(),
            remark=meta.remark,
            multi_step_instructions=table.multi_step_instructions if what_if is None else what_if.instructions(table),
            rows=table.rows if what_if is None else what_if.rows,
        )
    if view == "step":
        return _step_view(store, fv, table, step_number, hints, what_if)
    # The data has null both for "no mapping" and for "no PID" (ebd_toolchain main.py, ebd_to_pruefis.get(ebd_key));
    # whether the format version has a mapping at all tells them apart until the toolchain writes [] itself.
    has_mapping = store.has_pid_mapping(fv)
    pids = [str(p.pruefidentifikator) for p in meta.pruefidentifikatoren or []] if has_mapping else None
    response = GetEbdResponse(
        format_version=fv,
        view="summary",
        ebd=brief,
        source=_source(store, fv, table, assumed_steps),
        hints=hints + _summary_hints(table) + ([] if has_mapping else _first_pid_mapping_hints(store)),
        remark=meta.remark,
        pruefidentifikatoren=pids,
        result_codes=_result_codes(table),
        multi_step_instructions=table.multi_step_instructions,
    )
    if what_if is not None:
        response.hints += what_if.unreachable_assumption_hints()
        response.result_codes = what_if.remaining_codes
        response.multi_step_instructions = what_if.instructions(table)
        questions = _questions(what_if.outcomes, set(what_if.assume))
        response.assumed_answers = [
            AssumedAnswerWithQuestion(
                step_number=a.step_number, question=questions[a.step_number], answer="ja" if a.answer else "nein"
            )
            for a in what_if.outcomes.assumed_answers
        ]
        response.removed_result_codes = what_if.removed_codes
        response.remaining_result_codes = what_if.remaining_codes
        response.unreachable_step_count = len(what_if.outcomes.unreachable_steps)
    return response


def _occurrences(table: EbdTable, code: str) -> list[ResultCodeOccurrence]:
    """Every sub-row that yields the code, in table order."""
    return [
        ResultCodeOccurrence(
            step_number=_step_key(row.step_number),
            question=row.description,
            answer=_ja_nein(sub_row.check_result.result),
            note=sub_row.note,
            ebd_references=[str(c) for c in sub_row.ebd_references],
            multi_step_instructions=_relevant_instructions(table, _step_key(row.step_number)),
        )
        for row in table.rows
        for sub_row in row.sub_rows
        if sub_row.result_code is not None and str(sub_row.result_code).strip().upper() == code
    ]


def _questions(outcomes: EbdOutcomes, referenced: set[str]) -> dict[str, str]:
    """Question text of every referenced step, in step order; responses list each question once."""
    return {step.step_number: step.question for step in outcomes.steps if step.step_number in referenced}


def _certain_steps(explanation: OutcomeExplanation) -> list[CertainStep]:
    return [
        CertainStep(step_number=p.step_number, answers=["ja" if a else "nein" for a in p.answers])
        for p in explanation.certain_steps
    ]


def _routes(explanation: OutcomeExplanation, max_routes: int) -> tuple[list[list[StepAnswer]], bool, list[str]]:
    """Up to max_routes routes, whether routes were left out, and hints explaining why."""
    routes = [
        [StepAnswer(step_number=s.step_number, answer=_ja_nein(s.answer)) for s in route.steps]
        for route in (explanation.routes or [])[:max_routes]
    ]
    count = explanation.route_count
    if count is None:
        return routes, True, ["Routes to this result can loop (e.g. checks repeated per position); none are listed."]
    if count > 0 and explanation.routes is None:
        return routes, True, [f"There are {count} routes to this result; more than {_MAX_ROUTES} are not listed."]
    if count > len(routes):
        return routes, True, [f"{len(routes)} of {count} routes listed; raise max_routes (up to {_MAX_ROUTES})."]
    return routes, False, []


def _wildcard_hints(outcomes: EbdOutcomes, code: str) -> list[str]:
    if code == _WILDCARD:
        hint = (
            f"{_WILDCARD} is the wildcard outcome (has_wildcard_outcome): it stands for a concrete code named in "
            "the notes; also check ebd_references of the occurrences and the referenced/other EBDs."
        )
        return [hint]
    if outcomes.has_wildcard_outcome:
        hint = (
            f"This EBD also has the wildcard outcome {_WILDCARD}: a received {code} may stem from it as well "
            f"(get_result_code with result_code='{_WILDCARD}')."
        )
        return [hint]
    return []


def get_result_code(  # noqa: PLR0913, PLR0917 -- one argument per MCP tool parameter
    store: EbdStore,
    reference_date: date,
    ebd_code: str,
    result_code: str,
    format_version: str | None = None,
    max_routes: int = 5,
    app_origin: str = DEFAULT_APP_ORIGIN,
) -> ResultCodeResponse | ToolError:
    """Where a result code occurs in an EBD and which answers lead there (routes from rebdhuhn outcomes)."""
    fv = _resolve_fv(store, reference_date, format_version)
    if isinstance(fv, ToolError):
        return fv
    table = _get_table(store, fv, ebd_code)
    if isinstance(table, ToolError):
        return table
    meta = table.metadata
    if not table.rows:
        return _no_table(fv, table, "result codes")
    code = result_code.strip().upper()
    occurrences = _occurrences(table, code)
    if not occurrences:
        return ToolError(
            error="unknown_result_code",
            message=f"Result code {code!r} does not occur in {meta.ebd_code} ({fv}).",
            hints=["candidates lists all result codes of this EBD."],
            candidates=_result_codes(table),
            format_version=fv,
        )
    response = ResultCodeResponse(
        format_version=fv,
        ebd=_brief(table),
        result_code=code,
        occurrences=occurrences,
        hints=_future_hints(store, reference_date, fv),
        source=_source(store, fv, table, list(dict.fromkeys(o.step_number for o in occurrences))),
        links=_app_links(app_origin, fv, table),
    )
    try:
        outcomes = explain(store, fv, meta.ebd_code)
    except BusyError:
        return _busy()
    except GraphUnavailableError as exc:
        response.paths_unavailable_reason = exc.reason
    else:
        response.has_wildcard_outcome = outcomes.has_wildcard_outcome
        explanation = next((o for o in outcomes.outcomes if o.result_code == code), None)
        if explanation is None:
            response.paths_unavailable_reason = f"rebdhuhn found no outcome {code} in the graph of {meta.ebd_code}."
        else:
            routes, truncated, route_hints = _routes(explanation, min(max(max_routes, 0), _MAX_ROUTES))
            response.notes = list(explanation.notes)
            response.has_subsequent_steps = explanation.has_subsequent_steps
            response.certain_steps = _certain_steps(explanation)
            referenced = {s.step_number for route in routes for s in route}
            response.questions = _questions(outcomes, referenced | {c.step_number for c in response.certain_steps})
            response.route_count = explanation.route_count
            response.routes = routes
            response.routes_truncated = truncated
            response.hints += route_hints
        response.hints += _wildcard_hints(outcomes, code)
    if response.paths_unavailable_reason is not None:
        response.hints.append("Routes are unavailable, see paths_unavailable_reason.")
    if any(o.multi_step_instructions for o in occurrences):
        response.hints.append(f"{_MULTI_STEP_HINT}: multi-step instructions apply, see multi_step_instructions.")
    return response


def _decision_steps(table: EbdTable) -> list[str]:
    """Step numbers with a real Ja/Nein decision, sorted numerically."""
    steps = [
        _step_key(row.step_number)
        for row in table.rows
        if {s.check_result.result for s in row.sub_rows} >= {True, False}
    ]
    return sorted(dict.fromkeys(steps), key=lambda s: (_numeric(s), s))


def _invalid_assume(fv: EdifactFormatVersion, message: str, candidates: list[str]) -> ToolError:
    return ToolError(
        error="invalid_assume",
        message=message,
        hints=["candidates lists the decision steps (Ja/Nein) of this EBD; assume maps a step number to true/false."],
        candidates=candidates,
        format_version=fv,
    )


def _normalize_assume(
    fv: EdifactFormatVersion, table: EbdTable, assume: dict[str, bool] | None
) -> dict[str, bool] | ToolError:
    """Assumed answers keyed by normalized step number, or invalid_assume for steps that are no decision steps."""
    candidates = _decision_steps(table)
    normalized: dict[str, bool] = {}
    for key, value in (assume or {}).items():
        normalized[_step_key(key)] = value
    unknown = [k for k in normalized if k not in candidates]
    if unknown:
        message = f"Not a decision step of {table.metadata.ebd_code} ({fv}): {', '.join(unknown)}."
        return _invalid_assume(fv, message, candidates)
    return normalized


def _no_table(fv: EdifactFormatVersion, table: EbdTable, what: str) -> ToolError:
    meta = table.metadata
    remark = f" Remark: {meta.remark}" if meta.remark else ""
    return ToolError(
        error="no_table",
        message=f"{meta.ebd_code} ({fv}) has no decision table and therefore no {what}.{remark}",
        hints=["Use get_ebd to see the EBD and its remark."],
        format_version=fv,
    )


def _lookup(
    store: EbdStore, reference_date: date, ebd_code: str, format_version: str | None
) -> tuple[EdifactFormatVersion, EbdTable] | ToolError:
    """Format version and table, or the ToolError (unknown version or EBD)."""
    fv = _resolve_fv(store, reference_date, format_version)
    if isinstance(fv, ToolError):
        return fv
    table = _get_table(store, fv, ebd_code)
    if isinstance(table, ToolError):
        return table
    return fv, table


def _resolve_table(
    store: EbdStore, reference_date: date, ebd_code: str, format_version: str | None, what: str
) -> tuple[EdifactFormatVersion, EbdTable] | ToolError:
    """Format version and table with rows, or the ToolError (unknown version/EBD, no table)."""
    found = _lookup(store, reference_date, ebd_code, format_version)
    if isinstance(found, ToolError):
        return found
    fv, table = found
    if not table.rows:
        return _no_table(fv, table, what)
    return fv, table


def _explain_or_error(
    store: EbdStore, fv: EdifactFormatVersion, table: EbdTable, assume: dict[str, bool]
) -> EbdOutcomes | ToolError:
    code = table.metadata.ebd_code
    try:
        return explain(store, fv, code, assume=assume or None)
    except BusyError:
        return _busy()
    except GraphUnavailableError as exc:
        return ToolError(
            error="graph_unavailable",
            message=f"Outcomes of {code} ({fv}) cannot be computed: {exc.reason}",
            hints=["Use get_ebd to read the table itself."],
            format_version=fv,
        )
    except ValueError as exc:
        return _invalid_assume(fv, str(exc), _decision_steps(table))


def _explain_outcome(outcome: OutcomeExplanation) -> ExplainOutcome:
    return ExplainOutcome(
        result_code=str(outcome.result_code),
        route_count=outcome.route_count,
        reachable=outcome.route_count != 0,
        certain_steps=_certain_steps(outcome),
    )


def _check_result_codes(
    fv: EdifactFormatVersion, table: EbdTable, result_codes: list[str] | None
) -> list[str] | ToolError:
    """The requested codes (normalized, deduplicated), or missing_result_codes / too_many_result_codes."""
    wanted = list(dict.fromkeys(c.strip().upper() for c in result_codes or [] if c.strip()))
    if not wanted:
        return ToolError(
            error="missing_result_codes",
            message="explain_ebd_outcomes requires result_codes (1 to 10 result codes, e.g. ['A04']).",
            hints=[
                "All result codes of the EBD: get_ebd (view='summary'), with assume it shows which codes remain.",
                "The questions to derive assume from: get_ebd (view='questions').",
                "All routes to one result code: get_result_code.",
            ],
            candidates=_result_codes(table),
            format_version=fv,
        )
    if len(wanted) > _MAX_RESULT_CODES:
        return ToolError(
            error="too_many_result_codes",
            message=f"{len(wanted)} result codes requested; at most {_MAX_RESULT_CODES} are allowed per call.",
            hints=["Split the codes into several calls, or use get_ebd with assume for an overview of all codes."],
            format_version=fv,
        )
    return wanted


def explain_ebd_outcomes(  # noqa: PLR0913, PLR0917 -- one argument per MCP tool parameter
    store: EbdStore,
    reference_date: date,
    ebd_code: str,
    result_codes: list[str] | None,
    assume: dict[str, bool] | None = None,
    format_version: str | None = None,
    app_origin: str = DEFAULT_APP_ORIGIN,
) -> ExplainResponse | ToolError:
    """What-if for given result codes: are they still reachable if the answers of some decision steps are assumed?"""
    resolved = _resolve_table(store, reference_date, ebd_code, format_version, "outcomes")
    if isinstance(resolved, ToolError):
        return resolved
    fv, table = resolved
    wanted = _check_result_codes(fv, table, result_codes)
    if isinstance(wanted, ToolError):
        return wanted
    normalized = _normalize_assume(fv, table, assume)
    if isinstance(normalized, ToolError):
        return normalized
    outcomes = _explain_or_error(store, fv, table, normalized)
    if isinstance(outcomes, ToolError):
        return outcomes
    present = {o.result_code.upper() for o in outcomes.outcomes if o.result_code}
    selected = [o for o in outcomes.outcomes if o.result_code is not None and o.result_code.upper() in wanted]
    ignored = [c for c in wanted if c not in present]
    if not selected:
        return ToolError(
            error="unknown_result_code",
            message=f"None of {', '.join(wanted)} occurs in {table.metadata.ebd_code} ({fv}).",
            hints=["candidates lists all result codes of this EBD."],
            candidates=_result_codes(table),
            format_version=fv,
        )
    hints = _future_hints(store, reference_date, fv) + _contradiction_hints(table, normalized)
    hints.append("Routes to an outcome (full paths): get_result_code.")
    if outcomes.unreachable_steps:
        hints.append("Questions of the unreachable steps: get_ebd (view='questions'), the tree under assume: get_ebd.")
    if any(o.route_count is None for o in selected):
        hints.append("route_count null: routes can loop (e.g. repeated checks); such outcomes count as reachable.")
    if outcomes.has_wildcard_outcome:
        hints.append(
            f"This EBD has the wildcard outcome {_WILDCARD}: it stands for a concrete code named in the notes "
            f"(get_result_code with result_code='{_WILDCARD}')."
        )
    if ignored:
        hints.append(f"Not in this EBD (ignored): {', '.join(ignored)}.")
    explained = [_explain_outcome(o) for o in selected]
    referenced = {a.step_number for a in outcomes.assumed_answers} | {
        c.step_number for o in explained for c in o.certain_steps
    }
    return ExplainResponse(
        format_version=fv,
        ebd=_brief(table),
        assumed_answers=[
            AssumedAnswer(step_number=a.step_number, answer="ja" if a.answer else "nein")
            for a in outcomes.assumed_answers
        ],
        unreachable_steps=list(outcomes.unreachable_steps),
        outcomes=explained,
        has_wildcard_outcome=outcomes.has_wildcard_outcome,
        questions=_questions(outcomes, referenced),
        hints=hints,
        source=_source(store, fv, table, list(normalized)),
        links=_app_links(app_origin, fv, table),
    )


def _query_too_long(fv: EdifactFormatVersion, size: str) -> ToolError:
    return ToolError(
        error="query_too_long",
        message=(
            f"The search query has {size}; at most "
            f"{_MAX_QUERY_CHARS} characters and {_MAX_QUERY_WORDS} words are allowed."
        ),
        hints=["Search for a few characteristic words, e.g. 'Anmeldung ablehnbar'."],
        format_version=fv,
    )


def search_ebds(  # noqa: PLR0913, PLR0917 -- one argument per MCP tool parameter
    store: EbdStore,
    reference_date: date,
    query: str,
    format_version: str | None = None,
    chapter: str | None = None,
    role: str | None = None,
    limit: int = 20,
) -> SearchResponse | ToolError:
    """Full-text search over names, questions, notes, result codes etc.; all query words must occur in one EBD."""
    fv = _resolve_fv(store, reference_date, format_version)
    if isinstance(fv, ToolError):
        return fv
    # the character limit is checked first: tokenizing folds the text character by character, which is not free for
    # a query of several megabytes
    if len(query) > _MAX_QUERY_CHARS:
        return _query_too_long(fv, f"{len(query)} characters")
    words = tokenize(query)
    if len(words) > _MAX_QUERY_WORDS:
        return _query_too_long(fv, f"{len(words)} words")
    if not words:
        return ToolError(
            error="empty_query",
            message="The search query contains no searchable words.",
            hints=["Pass one or more words, e.g. 'Anmeldung ablehnbar'. Use list_ebds to browse without a query."],
            format_version=fv,
        )
    limit, limit_hints = _cap_limit(limit)
    tables = _filter_tables(store.ebds(fv), chapter, role)
    by_code = {t.metadata.ebd_code: t for t in tables}
    matches = store.search_index(fv).search_grouped(query, set(by_code))
    hits = [
        SearchHit(brief=_brief(by_code[m.ebd_code]), score=m.score, snippets=m.hits[:_MAX_SNIPPETS])
        for m in matches[:limit]
    ]
    hints = _future_hints(store, reference_date, fv) + limit_hints
    filter_hints = _filter_hints(store.ebds(fv), fv, chapter, role)
    hints += filter_hints
    if not matches and not filter_hints:
        hints.append(
            "No EBD matches. Use list_ebds to browse (filter by chapter/role) or "
            "find_ebds_by_pruefidentifikator if you know a Prüfidentifikator; fewer or shorter words help."
        )
    return SearchResponse(
        format_version=fv,
        total=len(matches),
        truncated=len(matches) > len(hits),
        hits=hits,
        hints=hints,
        source=_source(store, fv),
    )
