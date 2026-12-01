"""Graphs and outcome explanations (rebdhuhn) of the EBD tables, cached per store, format version and EBD code."""

import functools
from collections.abc import Mapping

from rebdhuhn import convert_table_to_graph
from rebdhuhn.models import EbdGraph
from rebdhuhn.outcomes import EbdOutcomes, explain_outcomes

from ebd_mcp.store import EbdStore, normalize_ebd_code

_CACHE_SIZE = 512


class GraphUnavailableError(Exception):
    """Raised if no graph can be built for an EBD (conversion error or EBD without table)."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


# The caches are keyed by the store object itself (EbdStore hashes by identity). They hold a strong reference to the
# store, which is fine: a server process has exactly one store, tests only a few.
@functools.lru_cache(maxsize=_CACHE_SIZE)
def _graph(store: EbdStore, fv: str, ebd_code: str) -> EbdGraph | GraphUnavailableError:
    """The graph, or the error why there is none. Errors are returned (not raised) so that lru_cache caches them."""
    table = store.get(fv, ebd_code)
    if not table.rows:
        return GraphUnavailableError("EBD hat keine Tabelle")
    try:
        return convert_table_to_graph(table)
    except Exception as exc:  # rebdhuhn raises various error classes; all mean "no graph"
        return GraphUnavailableError(f"{type(exc).__name__}: {exc}")


@functools.lru_cache(maxsize=_CACHE_SIZE)
def _explain_cached(store: EbdStore, fv: str, ebd_code: str, max_routes: int) -> EbdOutcomes:
    return explain_outcomes(_graph_or_raise(store, fv, ebd_code), max_routes=max_routes)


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
    The outcomes of the EBD as explained by rebdhuhn. Raises GraphUnavailableError if no graph can be built, and the
    errors of EbdStore.get (ValueError, UnknownEbdError) for invalid or unknown codes. Results without `assume` are
    cached; with `assume` they are computed on every call (the graph is cached either way).
    """
    code = normalize_ebd_code(ebd_code)
    if assume:
        return explain_outcomes(_graph_or_raise(store, fv, code), max_routes=max_routes, assume=assume)
    return _explain_cached(store, fv, code, max_routes)
