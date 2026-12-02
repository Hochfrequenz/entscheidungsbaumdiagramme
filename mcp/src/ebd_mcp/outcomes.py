"""Graphs and outcome explanations (rebdhuhn) of the EBD tables, cached per store, format version and EBD code."""

import functools
from collections.abc import Mapping

from efoli import EdifactFormatVersion
from rebdhuhn import convert_table_to_graph
from rebdhuhn.models import EbdGraph, EbdOutcomes
from rebdhuhn.outcomes import explain_outcomes

from ebd_mcp.store import EbdStore, normalize_ebd_code


class GraphUnavailableError(Exception):
    """Raised if no graph can be built for an EBD (conversion error or EBD without table)."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


_MAX_REASON_LENGTH = 200


def _reason(exc: Exception) -> str:
    """Short reason: exception class and the first line of its message, at most 200 characters of message."""
    lines = str(exc).strip().splitlines()
    short = lines[0] if lines else ""
    if len(short) > _MAX_REASON_LENGTH:
        short = short[: _MAX_REASON_LENGTH - 3] + "..."
    return f"{type(exc).__name__}: {short}"


# The caches are unbounded on purpose: the store is immutable and the real data has only ~2.4k EBDs across all format
# versions, so the cache cannot outgrow the data itself.
# The caches are keyed by the store object itself (EbdStore hashes by identity). They hold a strong reference to the
# store, which is fine: a server process has exactly one store, tests only a few.
@functools.cache
def _graph(store: EbdStore, fv: EdifactFormatVersion, ebd_code: str) -> EbdGraph | GraphUnavailableError:
    """The graph, or the error why there is none. Errors are returned (not raised) so that lru_cache caches them."""
    table = store.get(fv, ebd_code)
    if not table.rows:
        return GraphUnavailableError("EBD has no decision table")
    try:
        return convert_table_to_graph(table)
    except Exception as exc:  # rebdhuhn raises various error classes; all mean "no graph"
        return GraphUnavailableError(_reason(exc))


@functools.cache
def _explain_cached(
    store: EbdStore, fv: EdifactFormatVersion, ebd_code: str, max_routes: int
) -> EbdOutcomes | GraphUnavailableError:
    """The outcomes, or the error why there are none. Errors are returned (not raised) so that lru_cache caches them."""
    try:
        return explain_outcomes(_graph_or_raise(store, fv, ebd_code), max_routes=max_routes)
    except GraphUnavailableError as exc:
        return exc
    except Exception as exc:  # whatever rebdhuhn raises on a graph means "no outcomes"
        return GraphUnavailableError(_reason(exc))


def _graph_or_raise(store: EbdStore, fv: EdifactFormatVersion, ebd_code: str) -> EbdGraph:
    graph = _graph(store, fv, ebd_code)
    if isinstance(graph, GraphUnavailableError):
        raise GraphUnavailableError(graph.reason)
    return graph


def explain(
    store: EbdStore,
    fv: EdifactFormatVersion,
    ebd_code: str,
    assume: Mapping[str, bool] | None = None,
    max_routes: int = 20,
) -> EbdOutcomes:
    """
    The outcomes of the EBD as explained by rebdhuhn. Raises GraphUnavailableError if no graph can be built, and the
    errors of EbdStore.get (ValueError, UnknownEbdError) for invalid or unknown codes. Results without `assume` are
    cached; with `assume` they are computed on every call (the graph is cached either way). Without `assume` any
    failure of rebdhuhn becomes GraphUnavailableError; with `assume` a ValueError (unknown step or not a decision step)
    propagates and other failures become GraphUnavailableError.

    The result may be shared with the cache: callers must not mutate it.
    """
    code = normalize_ebd_code(ebd_code)
    if assume:
        graph = _graph_or_raise(store, fv, code)
        try:
            return explain_outcomes(graph, max_routes=max_routes, assume=assume)
        except ValueError:
            raise
        except Exception as exc:
            raise GraphUnavailableError(_reason(exc)) from exc
    result = _explain_cached(store, fv, code, max_routes)
    if isinstance(result, GraphUnavailableError):
        raise GraphUnavailableError(result.reason)
    return result
