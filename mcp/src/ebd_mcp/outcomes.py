"""
Graphs and outcome explanations (rebdhuhn) of the EBD tables, cached per store, format version and EBD code (and the
assumed answers), and the EBD table filtered by assumed answers.

Every actual computation (cache miss of a graph or an explanation) runs under a process-wide semaphore with two slots,
so that a burst of what-if calls cannot occupy all worker threads with CPU-heavy graph work.
"""

import functools
import threading
from collections.abc import Iterator, Mapping
from contextlib import contextmanager

from rebdhuhn import convert_table_to_graph
from rebdhuhn.models import EbdGraph, EbdTable, EbdTableRow
from rebdhuhn.outcomes import EbdOutcomes, explain_outcomes

from ebd_mcp.store import EbdStore, normalize_ebd_code


class GraphUnavailableError(Exception):
    """Raised if no graph can be built for an EBD (conversion error or EBD without table)."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


class BusyError(Exception):
    """Raised if no computation slot becomes free within the timeout (the server is busy)."""


_MAX_REASON_LENGTH = 200
_COMPUTE_SLOTS = threading.BoundedSemaphore(2)
_ACQUIRE_TIMEOUT_SECONDS = 30.0
_ASSUMED_CACHE_SIZE = 256


@contextmanager
def _compute_slot() -> Iterator[None]:
    """Hold one of the two computation slots; BusyError if none becomes free within the timeout."""
    if not _COMPUTE_SLOTS.acquire(timeout=_ACQUIRE_TIMEOUT_SECONDS):
        raise BusyError(f"no computation slot free within {_ACQUIRE_TIMEOUT_SECONDS:g} s")
    try:
        yield
    finally:
        _COMPUTE_SLOTS.release()


def _reason(exc: Exception) -> str:
    """Short reason: exception class and the first line of its message, at most 200 characters of message."""
    lines = str(exc).strip().splitlines()
    short = lines[0] if lines else ""
    if len(short) > _MAX_REASON_LENGTH:
        short = short[: _MAX_REASON_LENGTH - 3] + "..."
    return f"{type(exc).__name__}: {short}"


# The caches without assumptions are unbounded on purpose: the store is immutable and the real data has only ~2.4k
# EBDs across all format versions, so the cache cannot outgrow the data itself. Results with assumptions are bounded
# (LRU) because the number of assumption combinations is not.
# The caches are keyed by the store object itself (EbdStore hashes by identity). They hold a strong reference to the
# store, which is fine: a server process has exactly one store, tests only a few.
# No cache is single-flight: concurrent misses of the same key may compute twice (bounded by the semaphore).
# BusyError is raised, never returned, so it is never cached.
@functools.cache
def _graph(store: EbdStore, fv: str, ebd_code: str) -> EbdGraph | GraphUnavailableError:
    """The graph, or the error why there is none. Errors are returned (not raised) so that the cache keeps them."""
    table = store.get(fv, ebd_code)
    if not table.rows:
        return GraphUnavailableError("EBD has no decision table")
    try:
        with _compute_slot():
            return convert_table_to_graph(table)
    except BusyError:
        raise
    except Exception as exc:  # rebdhuhn raises various error classes; all mean "no graph"
        return GraphUnavailableError(_reason(exc))


@functools.cache
def _explain_cached(store: EbdStore, fv: str, ebd_code: str, max_routes: int) -> EbdOutcomes | GraphUnavailableError:
    """The outcomes, or the error why there are none. Errors are returned (not raised) so that the cache keeps them."""
    try:
        graph = _graph_or_raise(store, fv, ebd_code)
    except GraphUnavailableError as exc:
        return exc
    try:
        with _compute_slot():
            return explain_outcomes(graph, max_routes=max_routes)
    except BusyError:
        raise
    except Exception as exc:  # whatever rebdhuhn raises on a graph means "no outcomes"
        return GraphUnavailableError(_reason(exc))


@functools.lru_cache(maxsize=_ASSUMED_CACHE_SIZE)
def _explain_assumed(
    store: EbdStore, fv: str, ebd_code: str, assume: frozenset[tuple[str, bool]], max_routes: int
) -> EbdOutcomes | GraphUnavailableError:
    """
    The outcomes under the assumed answers, or the error why there are none (returned, so cached). A ValueError of
    rebdhuhn (unknown step, not a decision step) and BusyError are raised and therefore not cached.
    """
    try:
        graph = _graph_or_raise(store, fv, ebd_code)
    except GraphUnavailableError as exc:
        return exc
    try:
        with _compute_slot():
            return explain_outcomes(graph, max_routes=max_routes, assume=dict(assume))
    except (ValueError, BusyError):
        raise
    except Exception as exc:
        return GraphUnavailableError(_reason(exc))


def _graph_or_raise(store: EbdStore, fv: str, ebd_code: str) -> EbdGraph:
    graph = _graph(store, fv, ebd_code)
    if isinstance(graph, GraphUnavailableError):
        raise GraphUnavailableError(graph.reason)
    return graph


def explain(
    store: EbdStore,
    fv: str,
    ebd_code: str,
    assume: Mapping[str, bool] | None = None,
    max_routes: int = 20,
) -> EbdOutcomes:
    """
    The outcomes of the EBD as explained by rebdhuhn. Raises GraphUnavailableError if no graph can be built, the
    errors of EbdStore.get (ValueError, UnknownEbdError) for invalid or unknown codes, and BusyError if no computation
    slot becomes free in time. Results are cached: without `assume` per EBD, with `assume` in an LRU cache keyed by the
    assumed answers. Without `assume` any failure of rebdhuhn becomes GraphUnavailableError; with `assume` a ValueError
    (unknown step or not a decision step) propagates (not cached) and other failures become GraphUnavailableError.

    The result is shared with the cache: callers must not mutate it.
    """
    code = normalize_ebd_code(ebd_code)
    if assume:
        result = _explain_assumed(store, fv, code, frozenset(assume.items()), max_routes)
    else:
        result = _explain_cached(store, fv, code, max_routes)
    if isinstance(result, GraphUnavailableError):
        raise GraphUnavailableError(result.reason)
    return result


def filter_table(table: EbdTable, outcomes: EbdOutcomes, assume: Mapping[str, bool]) -> list[EbdTableRow]:
    """
    The rows of the table that remain under the assumed answers (`outcomes` explained with the same `assume`): rows of
    unreachable steps are left out; in an assumed step only the sub-rows with the assumed answer remain (sub-rows
    without an answer stay). Returns copies; the table itself is not changed.
    """
    unreachable = set(outcomes.unreachable_steps)
    assumed = {str(step).strip(): answer for step, answer in assume.items()}
    rows: list[EbdTableRow] = []
    for row in table.rows:
        step = str(row.step_number).strip()
        if step in unreachable:
            continue
        answer = assumed.get(step)
        sub_rows = [
            sub_row.model_copy(deep=True)
            for sub_row in row.sub_rows
            if answer is None or sub_row.check_result.result is None or sub_row.check_result.result is answer
        ]
        rows.append(row.model_copy(update={"sub_rows": sub_rows}))
    return rows
