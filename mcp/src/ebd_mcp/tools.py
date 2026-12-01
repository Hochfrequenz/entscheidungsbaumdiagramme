"""Tool functions of the EBD MCP server (plain functions; MCP registration happens elsewhere)."""

import re
from datetime import date
from typing import Literal

from efoli import EdifactFormatVersion
from rebdhuhn.models import EbdTable, MultiStepInstruction
from rebdhuhn.outcomes import EbdOutcomes, OutcomeExplanation

from ebd_mcp.format_versions import UnknownFormatVersionError
from ebd_mcp.outcomes import GraphUnavailableError, explain
from ebd_mcp.responses import (
    AssumedAnswer,
    CertainStep,
    EbdBrief,
    EbdListResponse,
    ExplainOutcome,
    ExplainResponse,
    FormatVersionEntry,
    FormatVersionsResponse,
    GetEbdResponse,
    PidResponse,
    ResultCodeOccurrence,
    ResultCodeResponse,
    SearchHit,
    SearchResponse,
    Source,
    StepAnswer,
    StepSubRow,
    ToolError,
    UnreachableStep,
)
from ebd_mcp.search import tokenize
from ebd_mcp.store import EbdStore, UnknownEbdError

_CONDITION_PATTERN = re.compile(r"\[\d+\]")
_LEADING_NUMBER = re.compile(r"^\d+")
_MAX_ROUTES = 20  # rebdhuhn enumerates routes of an outcome only up to this count (explain's default)
_WILDCARD = "A**"
_MAX_SNIPPETS = 3
_MAX_QUERY_CHARS = 500
_MAX_QUERY_WORDS = 20
_MULTI_STEP_HINT = "The check does not stop at the first result here"


def _resolve_fv(store: EbdStore, today: date, format_version: str | None) -> EdifactFormatVersion | ToolError:
    """Resolve the format version input, or a ToolError listing the valid values."""
    try:
        return store.format_versions.resolve(format_version, today)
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


def _future_hints(store: EbdStore, today: date, fv: EdifactFormatVersion) -> list[str]:
    """Hint if the resolved format version is the latest one but not yet in force."""
    versions = store.format_versions
    if fv != versions.latest:
        return []
    for info in versions.versions:
        if info.format_version == fv and info.valid_from > today:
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


def list_format_versions(store: EbdStore, today: date) -> FormatVersionsResponse:
    """All known format versions with validity start; flags the current and the latest one."""
    versions = store.format_versions
    current = versions.in_force(today)
    hints = _future_hints(store, today, versions.latest)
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


def list_ebds(
    store: EbdStore,
    today: date,
    format_version: str | None = None,
    chapter: str | None = None,
    role: str | None = None,
    limit: int = 20,
    offset: int = 0,
) -> EbdListResponse | ToolError:
    """List EBDs of a format version, optionally filtered by chapter (substring) and role (case-insensitive)."""
    fv = _resolve_fv(store, today, format_version)
    if isinstance(fv, ToolError):
        return fv
    limit = max(limit, 0)
    offset = max(offset, 0)
    tables = _filter_tables(store.ebds(fv), chapter, role)
    page = tables[offset : offset + limit]
    hints = _future_hints(store, today, fv)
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


def find_ebds_by_pruefidentifikator(
    store: EbdStore, today: date, pruefidentifikator: str, format_version: str | None = None
) -> PidResponse | ToolError:
    """EBDs that reference the given Prüfidentifikator in the format version."""
    fv = _resolve_fv(store, today, format_version)
    if isinstance(fv, ToolError):
        return fv
    pid = pruefidentifikator.strip()
    hints = [
        "Use search_ebds to find EBDs by free text instead.",
        "Which messages and fields a Prüfidentifikator contains: ahb-tabellen MCP (get_ahb).",
    ]
    if not store.has_pid_mapping(fv):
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
        hints=[*_future_hints(store, today, fv), "Contents of a Prüfidentifikator: ahb-tabellen MCP (get_ahb)."],
        source=_source(store, fv),
    )


def _summary_hints(table: EbdTable) -> list[str]:
    hints: list[str] = []
    if table.multi_step_instructions:
        hints.append(
            "This EBD has multi-step instructions (e.g. checks repeated per position); see multi_step_instructions."
        )
    texts = [r.description for r in table.rows] + [s.note or "" for r in table.rows for s in r.sub_rows]
    if any(_CONDITION_PATTERN.search(text) for text in texts):
        hints.append("Conditions like [NNN] can be evaluated with the ahbicht-functions MCP.")
    if table.metadata.pruefidentifikatoren:
        hints.append("Contents of a Prüfidentifikator: ahb-tabellen MCP (get_ahb).")
    return hints


def _result_codes(table: EbdTable) -> list[str]:
    codes = {str(s.result_code) for r in table.rows for s in r.sub_rows if s.result_code is not None}
    return sorted(codes)


def _relevant_instructions(table: EbdTable, step: str) -> list[MultiStepInstruction] | None:
    instructions = [
        m for m in table.multi_step_instructions or [] if _numeric(m.first_step_number_affected) <= _numeric(step)
    ]
    return instructions or None


def _step_view(
    store: EbdStore, fv: EdifactFormatVersion, table: EbdTable, step_number: str | int | None, hints: list[str]
) -> GetEbdResponse | ToolError:
    if step_number is None or _step_key(step_number) == "":
        return ToolError(
            error="missing_step_number",
            message="view='step' requires step_number.",
            hints=["Use view='summary' or view='full' to see the step numbers."],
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


def get_ebd(
    store: EbdStore,
    today: date,
    ebd_code: str,
    format_version: str | None = None,
    view: Literal["summary", "step", "full"] = "summary",
    step_number: str | int | None = None,
) -> GetEbdResponse | ToolError:
    """An EBD as compact summary, as a single step, or in full."""
    fv = _resolve_fv(store, today, format_version)
    if isinstance(fv, ToolError):
        return fv
    table = _get_table(store, fv, ebd_code)
    if isinstance(table, ToolError):
        return table
    meta = table.metadata
    hints = _future_hints(store, today, fv)
    brief = _brief(table)
    if view == "full":
        return GetEbdResponse(
            format_version=fv,
            view=view,
            ebd=brief,
            source=_source(store, fv, table),
            hints=hints,
            remark=meta.remark,
            multi_step_instructions=table.multi_step_instructions,
            rows=table.rows,
        )
    if view == "step":
        return _step_view(store, fv, table, step_number, hints)
    return GetEbdResponse(
        format_version=fv,
        view="summary",
        ebd=brief,
        source=_source(store, fv, table),
        hints=hints + _summary_hints(table),
        remark=meta.remark,
        pruefidentifikatoren=[str(p.pruefidentifikator) for p in meta.pruefidentifikatoren or []],
        result_codes=_result_codes(table),
        multi_step_instructions=table.multi_step_instructions,
    )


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


def get_result_code(
    store: EbdStore,
    today: date,
    ebd_code: str,
    result_code: str,
    format_version: str | None = None,
    max_routes: int = 5,
) -> ResultCodeResponse | ToolError:
    """Where a result code occurs in an EBD and which answers lead there (routes from rebdhuhn outcomes)."""
    fv = _resolve_fv(store, today, format_version)
    if isinstance(fv, ToolError):
        return fv
    table = _get_table(store, fv, ebd_code)
    if isinstance(table, ToolError):
        return table
    meta = table.metadata
    if not table.rows:
        remark = f" Remark: {meta.remark}" if meta.remark else ""
        return ToolError(
            error="no_table",
            message=f"{meta.ebd_code} ({fv}) has no decision table and therefore no result codes.{remark}",
            hints=["Use get_ebd to see the EBD and its remark."],
            format_version=fv,
        )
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
        hints=_future_hints(store, today, fv),
        source=_source(store, fv, table, list(dict.fromkeys(o.step_number for o in occurrences))),
    )
    try:
        outcomes = explain(store, fv, meta.ebd_code)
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
    if any(_CONDITION_PATTERN.search(f"{o.question} {o.note or ''}") for o in occurrences):
        response.hints.append("Conditions like [NNN] can be evaluated with the ahbicht-functions MCP.")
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
    """Assumed answers keyed by normalized step number, or invalid_assume for non-bool values and non-decision steps."""
    candidates = _decision_steps(table)
    normalized: dict[str, bool] = {}
    for key, value in (assume or {}).items():
        step = _step_key(key)
        if not isinstance(value, bool):
            return _invalid_assume(fv, f"assume[{step!r}] must be true or false, got {value!r}.", candidates)
        normalized[step] = value
    unknown = [k for k in normalized if k not in candidates]
    if unknown:
        message = f"Not a decision step of {table.metadata.ebd_code} ({fv}): {', '.join(unknown)}."
        return _invalid_assume(fv, message, candidates)
    return normalized


def _resolve_table(
    store: EbdStore, today: date, ebd_code: str, format_version: str | None, what: str
) -> tuple[EdifactFormatVersion, EbdTable] | ToolError:
    """Format version and table with rows, or the ToolError (unknown version/EBD, no table)."""
    fv = _resolve_fv(store, today, format_version)
    if isinstance(fv, ToolError):
        return fv
    table = _get_table(store, fv, ebd_code)
    if isinstance(table, ToolError):
        return table
    meta = table.metadata
    if not table.rows:
        remark = f" Remark: {meta.remark}" if meta.remark else ""
        return ToolError(
            error="no_table",
            message=f"{meta.ebd_code} ({fv}) has no decision table and therefore no {what}.{remark}",
            hints=["Use get_ebd to see the EBD and its remark."],
            format_version=fv,
        )
    return fv, table


def _explain_or_error(
    store: EbdStore, fv: EdifactFormatVersion, table: EbdTable, assume: dict[str, bool]
) -> EbdOutcomes | ToolError:
    code = table.metadata.ebd_code
    try:
        return explain(store, fv, code, assume=assume or None)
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
        key=outcome.key,
        result_code=outcome.result_code,
        route_count=outcome.route_count,
        reachable=outcome.route_count != 0,
        certain_steps=_certain_steps(outcome),
    )


def explain_ebd_outcomes(
    store: EbdStore,
    today: date,
    ebd_code: str,
    assume: dict[str, bool] | None = None,
    format_version: str | None = None,
    result_codes: list[str] | None = None,
) -> ExplainResponse | ToolError:
    """What-if: which outcomes of an EBD remain reachable if the answers of some decision steps are assumed."""
    resolved = _resolve_table(store, today, ebd_code, format_version, "outcomes")
    if isinstance(resolved, ToolError):
        return resolved
    fv, table = resolved
    normalized = _normalize_assume(fv, table, assume)
    if isinstance(normalized, ToolError):
        return normalized
    outcomes = _explain_or_error(store, fv, table, normalized)
    if isinstance(outcomes, ToolError):
        return outcomes
    selected = list(outcomes.outcomes)
    ignored: list[str] = []
    if result_codes:
        wanted = {c.strip().upper() for c in result_codes}
        present = {o.result_code.upper() for o in outcomes.outcomes if o.result_code}
        selected = [o for o in selected if o.result_code is not None and o.result_code.upper() in wanted]
        ignored = sorted(wanted - present)
        if not selected:
            return ToolError(
                error="unknown_result_code",
                message=f"None of {', '.join(sorted(wanted))} occurs in {table.metadata.ebd_code} ({fv}).",
                hints=["candidates lists all result codes of this EBD."],
                candidates=_result_codes(table),
                format_version=fv,
            )
    hints = _future_hints(store, today, fv)
    hints.append("Routes to an outcome (full paths): get_result_code.")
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
    referenced = (
        {a.step_number for a in outcomes.assumed_answers}
        | set(outcomes.unreachable_steps)
        | {c.step_number for o in explained for c in o.certain_steps}
    )
    return ExplainResponse(
        format_version=fv,
        ebd=_brief(table),
        assumed_answers=[
            AssumedAnswer(step_number=a.step_number, answer="ja" if a.answer else "nein")
            for a in outcomes.assumed_answers
        ],
        unreachable_steps=[UnreachableStep(step_number=s) for s in outcomes.unreachable_steps],
        outcomes=explained,
        has_wildcard_outcome=outcomes.has_wildcard_outcome,
        questions=_questions(outcomes, referenced),
        hints=hints,
        source=_source(store, fv, table, list(normalized)),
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


def search_ebds(
    store: EbdStore,
    today: date,
    query: str,
    format_version: str | None = None,
    chapter: str | None = None,
    role: str | None = None,
    limit: int = 20,
) -> SearchResponse | ToolError:
    """Full-text search over names, questions, notes, result codes etc.; all query words must occur in one EBD."""
    fv = _resolve_fv(store, today, format_version)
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
    limit = max(limit, 0)
    tables = _filter_tables(store.ebds(fv), chapter, role)
    by_code = {t.metadata.ebd_code: t for t in tables}
    matches = store.search_index(fv).search_grouped(query, set(by_code))
    hits = [
        SearchHit(brief=_brief(by_code[m.ebd_code]), score=m.score, snippets=m.hits[:_MAX_SNIPPETS])
        for m in matches[:limit]
    ]
    hints = _future_hints(store, today, fv)
    if not matches:
        hints.append(
            "No EBD matches. Use list_ebds to browse (filter by chapter/role) or "
            "find_ebds_by_pruefidentifikator if you know a Prüfidentifikator; fewer or shorter words help."
        )
    if any(_CONDITION_PATTERN.search(s.snippet) for h in hits for s in h.snippets):
        hints.append("Conditions like [NNN] can be evaluated with the ahbicht-functions MCP.")
    return SearchResponse(
        format_version=fv,
        total=len(matches),
        truncated=len(matches) > len(hits),
        hits=hits,
        hints=hints,
        source=_source(store, fv),
    )
