"""Pydantic response models of the MCP tools (EBD models themselves come from rebdhuhn)."""

from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field
from rebdhuhn.models import EbdDocumentReleaseInformation, EbdTableRow, MultiStepInstruction

from ebd_mcp.search import Hit


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Source(_Model):
    """Provenance of a tool answer."""

    format_version: str
    ebd_code: str | None = None
    step_numbers: list[str] = []
    release_information: EbdDocumentReleaseInformation | None = None
    link: str | None = None
    data_commit: str | None = None
    data_date: str | None = None


class Links(_Model):
    """Ready-made URLs for the human: this EBD in the web app, the AHB per Prüfidentifikator in AHB-Tabellen."""

    app: str | None = None
    ahb: dict[str, str] = {}


class EbdBrief(_Model):
    """Catalog entry of an EBD."""

    ebd_code: str
    ebd_name: str
    chapter: str
    section: str
    role: str
    step_count: int
    has_table: bool


class ToolError(_Model):
    """Expected error, returned by the tool functions; the server turns it into an MCP error result with the hints."""

    error: str
    message: str
    hints: list[str] = []
    candidates: list[str] = []
    format_version: str | None = None


class FormatVersionEntry(_Model):
    """A format version and its validity."""

    format_version: str
    valid_from: date
    is_current: bool
    is_latest: bool


class FormatVersionsResponse(_Model):
    """Answer of list_format_versions."""

    format_version: str
    format_versions: list[FormatVersionEntry]
    hints: list[str] = []
    source: Source


class EbdListResponse(_Model):
    """Answer of list_ebds."""

    format_version: str
    total: int
    truncated: bool
    offset: int
    limit: int
    ebds: list[EbdBrief]
    hints: list[str] = []
    source: Source


# five digits; the input may have surrounding whitespace, which the tool strips
PRUEFIDENTIFIKATOR_INPUT = r"^\s*\d{5}\s*$"
Pruefidentifikator = Annotated[str, Field(pattern=r"^\d{5}$")]


class PidResponse(_Model):
    """Answer of find_ebds_by_pruefidentifikator."""

    format_version: str
    pruefidentifikator: Pruefidentifikator
    ebds: list[EbdBrief]
    hints: list[str] = []
    source: Source
    links: Links = Links()


class StepSubRow(_Model):
    """One answer option of a step."""

    answer: Literal["ja", "nein"] | None
    subsequent_step_number: str | None
    result_code: str | None
    note: str | None
    ebd_references: list[str]
    excluded_by_assumption: bool = False
    """True for the sub-row of an assumed step whose answer is not the assumed one (not taken under assume)."""


class StepQuestion(_Model):
    """A step of the EBD with its question, without branches or result codes (view=questions)."""

    step_number: str
    question: str
    is_decision: bool
    """True if the step has a Ja and a Nein answer, i.e. it can be used in assume."""


class AssumedAnswerWithQuestion(_Model):
    """An answer assumed by the caller for a decision step, with the question (get_ebd summary)."""

    step_number: str
    question: str
    answer: Literal["ja", "nein"]


class GetEbdResponse(_Model):
    """Answer of get_ebd; which fields are filled depends on the view (and on assume)."""

    format_version: str
    view: Literal["summary", "questions", "step", "full"]
    ebd: EbdBrief
    source: Source
    hints: list[str] = []
    # summary
    remark: str | None = None
    # summary: null = the format version has no Prüfidentifikator mapping (unknown), [] = mapping exists but no PID
    # refers to this EBD; always null in the other views
    pruefidentifikatoren: list[Pruefidentifikator] | None = None
    result_codes: list[str] | None = None
    # summary, step (relevant ones) and full
    multi_step_instructions: list[MultiStepInstruction] | None = None
    # step
    step_number: str | None = None
    description: str | None = None
    sub_rows: list[StepSubRow] | None = None
    # full (with assume: only the rows that remain)
    rows: list[EbdTableRow] | None = None
    # questions (with assume: only the reachable steps)
    steps: list[StepQuestion] | None = None
    # summary with assume
    assumed_answers: list[AssumedAnswerWithQuestion] | None = None
    removed_result_codes: list[str] | None = None
    remaining_result_codes: list[str] | None = None
    unreachable_step_count: int | None = None
    links: Links = Links()


class StepAnswer(_Model):
    """A step on a route and the answer given there (question text: see the response's questions map)."""

    step_number: str
    answer: Literal["ja", "nein"] | None


class CertainStep(_Model):
    """A step that lies on every route to the outcome (question: questions map).

    ``answers`` are the answers that can lead to the outcome from there: one answer = it is fixed, both = either
    answer is possible, ``[]`` = a step without a yes/no decision.
    """

    step_number: str
    answers: list[Literal["ja", "nein"]]


class ResultCodeOccurrence(_Model):
    """A sub-row of the EBD table that yields the result code."""

    step_number: str
    question: str
    answer: Literal["ja", "nein"] | None
    note: str | None
    ebd_references: list[str]
    multi_step_instructions: list[MultiStepInstruction] | None = None


class ResultCodeResponse(_Model):
    """Answer of get_result_code: where the code occurs and how the check gets there."""

    format_version: str
    ebd: EbdBrief
    result_code: str
    occurrences: list[ResultCodeOccurrence]
    notes: list[str] = []
    has_subsequent_steps: bool | None = None
    certain_steps: list[CertainStep] = []
    route_count: int | None = None
    routes: list[list[StepAnswer]] = []
    routes_truncated: bool = False
    has_wildcard_outcome: bool | None = None
    paths_unavailable_reason: str | None = None
    questions: dict[str, str] = {}
    """Question text per step number, for every step referenced by routes and certain_steps (listed once)."""
    hints: list[str] = []
    source: Source
    links: Links = Links()


class AssumedAnswer(_Model):
    """An answer assumed by the caller for a decision step (what-if; question: questions map)."""

    step_number: str
    answer: Literal["ja", "nein"]


class ExplainOutcome(_Model):
    """A requested result code under the assumed answers; no routes (see get_result_code)."""

    result_code: str
    route_count: int | None
    reachable: bool
    certain_steps: list[CertainStep] = []


class ExplainResponse(_Model):
    """Answer of explain_ebd_outcomes."""

    format_version: str
    ebd: EbdBrief
    assumed_answers: list[AssumedAnswer]
    unreachable_steps: list[str]
    """Numbers of the steps that cannot be reached under the assumed answers (questions: get_ebd view=questions)."""
    outcomes: list[ExplainOutcome]
    has_wildcard_outcome: bool | None = None
    questions: dict[str, str] = {}
    """Question text per step number of the assumed steps and the certain steps (listed once, not per outcome)."""
    hints: list[str] = []
    source: Source
    links: Links = Links()


class SearchHit(_Model):
    """An EBD matching a search, with its best snippets."""

    brief: EbdBrief
    score: float
    snippets: list[Hit]


class SearchResponse(_Model):
    """Answer of search_ebds."""

    format_version: str
    total: int
    truncated: bool
    hits: list[SearchHit]
    hints: list[str] = []
    source: Source
