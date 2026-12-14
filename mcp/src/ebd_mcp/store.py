"""In-memory store of EBD tables, loaded from the data directory."""

import difflib
import logging
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from efoli import EdifactFormatVersion, get_edifact_format_version_valid_from
from pydantic import ValidationError
from rebdhuhn.models import EbdTable

from ebd_mcp.format_versions import FormatVersions
from ebd_mcp.search import SearchIndex

_LOGGER = logging.getLogger(__name__)

_EXCLUDED_NAMES = {"index.json", "pruefi_to_key.json", "ebd.schema.json"}
_FORMAT_VERSION_PATTERN = re.compile(r"FV\d{4}")
_CODE_PATTERN = re.compile(r"^([ESG])_?\s?(\d{1,4})$", re.IGNORECASE)


@dataclass(frozen=True)
class DataInfo:
    """Provenance of the loaded data (commit and date of the data repo)."""

    commit: str | None
    date: str | None


class UnknownEbdError(KeyError):
    """Raised if an EBD code does not exist in the requested format version."""

    def __init__(
        self, ebd_code: str, format_version: EdifactFormatVersion, available_in: list[str], similar: list[str]
    ):
        super().__init__(ebd_code)
        self.ebd_code = ebd_code
        self.format_version = format_version
        self.available_in = available_in
        self.similar = similar

    def __str__(self) -> str:
        text = f"EBD {self.ebd_code} not found in {self.format_version}."
        if self.available_in:
            text += f" Available in: {', '.join(self.available_in)}."
        if self.similar:
            text += f" Similar: {', '.join(self.similar)}."
        return text


def normalize_ebd_code(raw: str) -> str:
    """Normalize e.g. 'e622' or 'E 0622' to 'E_0622'. Raises ValueError for invalid input."""
    match = _CODE_PATTERN.match(raw.strip())
    if match is None:
        raise ValueError(f"Invalid EBD code {raw!r}. Expected a code like 'E_0622' (prefix E, S or G, up to 4 digits).")
    return f"{match.group(1).upper()}_{int(match.group(2)):04d}"


def _git_log(data_dir: Path) -> str | None:
    """Output of `git log -1 --format=%h|%cs` in data_dir, or None on any failure."""
    try:
        result = subprocess.run(  # noqa: S603
            ["git", "-C", str(data_dir), "log", "-1", "--format=%h|%cs"],  # noqa: S607
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    return result.stdout.strip() or None


def _read_data_info(data_dir: Path) -> DataInfo:
    commit = os.environ.get("EBD_DATA_COMMIT") or None
    date_ = os.environ.get("EBD_DATA_DATE") or None
    if commit is not None or date_ is not None:
        return DataInfo(commit, date_)
    output = _git_log(data_dir)
    if output and "|" in output:
        git_commit, git_date = output.split("|", 1)
        return DataInfo(git_commit or None, git_date or None)
    return DataInfo(None, None)


def _is_table_file(path: Path) -> bool:
    name = path.name
    if name in _EXCLUDED_NAMES or name.endswith(".outcomes.json"):
        return False
    return name[:2] in ("E_", "S_", "G_") and name.endswith(".json")


class EbdStore:
    """All EBD tables, indexed by format version, code and Prüfidentifikator."""

    def __init__(
        self,
        format_versions: FormatVersions,
        data_info: DataInfo,
        tables: dict[EdifactFormatVersion, dict[str, EbdTable]],
        outcomes_files: dict[EdifactFormatVersion, dict[str, Path]] | None = None,
    ):
        self.format_versions = format_versions
        self.data_info = data_info
        self._tables = tables
        self._outcomes_files = outcomes_files or {}
        self._search_indexes: dict[EdifactFormatVersion, SearchIndex] = {}
        self._pid_index: dict[EdifactFormatVersion, dict[str, list[EbdTable]]] = {}
        for fv, by_code in tables.items():
            index: dict[str, list[EbdTable]] = {}
            for code in sorted(by_code):
                table = by_code[code]
                for entry in table.metadata.pruefidentifikatoren or []:
                    pid = str(entry.pruefidentifikator).strip()
                    if not any(t is table for t in index.setdefault(pid, [])):
                        index[pid].append(table)
            self._pid_index[fv] = index

    @classmethod
    def load(cls, data_dir: Path) -> "EbdStore":
        """Load all tables of every format version (as known to efoli) that has a directory in data_dir."""
        known = {fv.value for fv in EdifactFormatVersion}
        for folder in sorted(data_dir.glob("FV*")):
            if folder.is_dir() and _FORMAT_VERSION_PATTERN.fullmatch(folder.name) and folder.name not in known:
                _LOGGER.warning(
                    "Skipping %s: the installed efoli does not know the format version %s (bump efoli)",
                    folder,
                    folder.name,
                )
        tables: dict[EdifactFormatVersion, dict[str, EbdTable]] = {}
        outcomes_files: dict[EdifactFormatVersion, dict[str, Path]] = {}
        for fv in EdifactFormatVersion:
            folder = data_dir / fv.value
            if not folder.is_dir():
                continue
            try:
                get_edifact_format_version_valid_from(fv)
            except KeyError:
                _LOGGER.warning("Skipping %s: efoli does not know from when %s is in force", folder, fv)
                continue
            by_code: dict[str, EbdTable] = {}
            sources: dict[str, Path] = {}
            for path in sorted(folder.glob("*.json")):
                if not _is_table_file(path):
                    continue
                try:
                    table = EbdTable.model_validate_json(path.read_text(encoding="utf-8"))
                except (ValidationError, ValueError, OSError) as exc:
                    _LOGGER.warning("Skipping %s: %s", path, exc)
                    continue
                code = table.metadata.ebd_code
                if code in by_code:
                    # files are read in sorted order, so the later file replaces the earlier one
                    _LOGGER.warning(
                        "Duplicate EBD code %s in %s: %s replaces %s", code, fv, path.name, sources[code].name
                    )
                by_code[code] = table
                sources[code] = path
            tables[fv] = by_code
            outcomes_files[fv] = {
                code: outcomes
                for code, path in sources.items()
                if (outcomes := path.with_name(path.name.removesuffix(".json") + ".outcomes.json")).is_file()
            }
        return cls(FormatVersions(tables), _read_data_info(data_dir), tables, outcomes_files)

    def get(self, fv: EdifactFormatVersion, ebd_code: str) -> EbdTable:
        """The table with the given code in the format version."""
        code = normalize_ebd_code(ebd_code)
        table = self._tables.get(fv, {}).get(code)
        if table is not None:
            return table
        available_in = [
            v.format_version.value
            for v in self.format_versions.versions
            if code in self._tables.get(v.format_version, {})
        ]
        similar = difflib.get_close_matches(code, list(self._tables.get(fv, {})), n=5)
        raise UnknownEbdError(code, fv, available_in, similar)

    def outcomes_file(self, fv: EdifactFormatVersion, ebd_code: str) -> Path | None:
        """The precomputed ``*.outcomes.json`` next to the table file, if the data has one (FV2510 and later)."""
        return self._outcomes_files.get(fv, {}).get(normalize_ebd_code(ebd_code))

    def ebds(self, fv: EdifactFormatVersion) -> list[EbdTable]:
        """All tables of the format version, sorted by code."""
        by_code = self._tables.get(fv, {})
        return [by_code[code] for code in sorted(by_code)]

    def ebds_by_pid(self, fv: EdifactFormatVersion, pid: str) -> list[EbdTable]:
        """Tables referencing the Prüfidentifikator in the format version, sorted by code."""
        return list(self._pid_index.get(fv, {}).get(pid.strip(), []))

    def has_pid_mapping(self, fv: EdifactFormatVersion) -> bool:
        """True if at least one EBD of the format version has Prüfidentifikatoren."""
        return bool(self._pid_index.get(fv))

    def first_format_version_with_pid_mapping(self) -> EdifactFormatVersion | None:
        """The earliest format version (by valid_from) whose EBDs have Prüfidentifikatoren, if any."""
        for info in self.format_versions.versions:
            if self.has_pid_mapping(info.format_version):
                return info.format_version
        return None

    def search_index(self, fv: EdifactFormatVersion) -> SearchIndex:
        """Full-text index over the tables of the format version (built on first use, then cached)."""
        index = self._search_indexes.get(fv)
        if index is None:
            index = self._search_indexes[fv] = SearchIndex.build(self.ebds(fv))
        return index
