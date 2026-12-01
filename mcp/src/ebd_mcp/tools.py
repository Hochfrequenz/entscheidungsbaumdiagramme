"""Tool functions of the EBD MCP server (plain functions; MCP registration happens elsewhere)."""

import re
from datetime import date
from typing import Literal

from rebdhuhn.models import EbdTable, MultiStepInstruction

from ebd_mcp.format_versions import UnknownFormatVersionError
from ebd_mcp.responses import (
    EbdBrief,
    EbdListResponse,
    FormatVersionEntry,
    FormatVersionsResponse,
    GetEbdResponse,
    PidResponse,
    Source,
    StepSubRow,
    ToolError,
)
from ebd_mcp.store import EbdStore, UnknownEbdError

_CONDITION_PATTERN = re.compile(r"\[\d+\]")
_LEADING_NUMBER = re.compile(r"\d+")


def _resolve_fv(store: EbdStore, today: date, format_version: str | None) -> str | ToolError:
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


def _get_table(store: EbdStore, fv: str, ebd_code: str) -> EbdTable | ToolError:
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


def _future_hints(store: EbdStore, today: date, fv: str) -> list[str]:
    """Hint if the resolved format version is the latest one but not yet in force."""
    versions = store.format_versions
    if fv != versions.latest:
        return []
    for info in versions.versions:
        if info.format_version == fv and info.valid_from > today:
            return [f"{fv} ist noch nicht in Kraft (gültig ab {info.valid_from.isoformat()})."]
    return []


def _source(
    store: EbdStore,
    fv: str,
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


def list_format_versions(store: EbdStore, today: date) -> FormatVersionsResponse:
    """All known format versions with validity start; flags the current and the latest one."""
    versions = store.format_versions
    current = versions.current(today)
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
        hints=_future_hints(store, today, versions.latest),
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
    tables = store.ebds(fv)
    if chapter:
        needle = chapter.strip().lower()
        tables = [t for t in tables if needle in t.metadata.chapter.lower()]
    if role:
        wanted = role.strip().lower()
        tables = [t for t in tables if t.metadata.role.lower() == wanted]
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
            message=f"Für {fv} gibt es keine PID-Zuordnung in den EBD-Daten.",
            hints=hints,
            format_version=fv,
        )
    tables = store.ebds_by_pid(fv, pid)
    if not tables:
        return ToolError(
            error="no_pid_mapping",
            message=f"Für Prüfidentifikator {pid} gibt es in {fv} keine PID-Zuordnung zu einem EBD.",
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
    store: EbdStore, fv: str, table: EbdTable, step_number: str | int | None, hints: list[str]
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
            answer=None if s.check_result.result is None else ("ja" if s.check_result.result else "nein"),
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
