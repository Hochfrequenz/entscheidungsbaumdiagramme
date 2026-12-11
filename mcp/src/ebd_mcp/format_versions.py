"""
Format versions (FVxxxx) of the server.

Which format versions exist and from when each is in force comes from efoli (``EdifactFormatVersion``); a new format
version reaches the server with an efoli bump. This module only adds what efoli cannot know: for which format versions
EBD data is loaded, and how the ``format_version`` input of the tools ('current', 'latest', 'FVxxxx', ISO date) is
resolved against them.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime
from zoneinfo import ZoneInfo

from efoli import EdifactFormatVersion, get_edifact_format_version, get_edifact_format_version_valid_from


@dataclass(frozen=True)
class FormatVersionInfo:
    """A format version and the date from which it is valid."""

    format_version: EdifactFormatVersion
    valid_from: date


class UnknownFormatVersionError(ValueError):
    """Raised if a format version input cannot be resolved to a format version with EBD data."""

    def __init__(self, value: str, valid_values: list[str], reason: str | None = None):
        self.value = value
        self.valid_values = valid_values
        super().__init__(
            f"{reason or f'Unknown format version {value!r}.'} Valid values: {', '.join(valid_values)}, "
            "'current', 'latest', or an ISO date (YYYY-MM-DD) within the known range."
        )


def today_berlin() -> date:
    """Today's date in Europe/Berlin."""
    return datetime.now(ZoneInfo("Europe/Berlin")).date()


class FormatVersions:
    """The format versions for which EBD data is available, in chronological order."""

    def __init__(self, available: Iterable[EdifactFormatVersion]):
        with_data = set(available)
        # the members of EdifactFormatVersion are declared in chronological order
        self.versions = [
            FormatVersionInfo(fv, get_edifact_format_version_valid_from(fv))
            for fv in EdifactFormatVersion
            if fv in with_data
        ]
        if not self.versions:
            raise ValueError("No format version with EBD data.")
        self.latest: EdifactFormatVersion = self.versions[-1].format_version

    def _valid_values(self) -> list[str]:
        return [v.format_version.value for v in self.versions]

    @staticmethod
    def in_force(day: date) -> EdifactFormatVersion:
        """The format version in force on that day (efoli), whether there is EBD data for it or not."""
        return get_edifact_format_version(day)

    def has_data(self, format_version: EdifactFormatVersion) -> bool:
        """True if EBD data is loaded for the format version."""
        return any(v.format_version == format_version for v in self.versions)

    def _at(self, day: date, original: str) -> EdifactFormatVersion:
        """The format version in force on that day; it is an error if there is no EBD data for it."""
        format_version = self.in_force(day)
        if not self.has_data(format_version):
            first = self.versions[0]
            if day < first.valid_from:
                # Before the data starts, name where the data starts rather than a format version: for days before
                # the range efoli knows (before 2021-04-01) efoli gives its first format version, which was not in
                # force then; and where the data starts is what the caller can use.
                reason = (
                    f"No EBD data for {day.isoformat()}; the data starts with {first.format_version.value} "
                    f"(valid from {first.valid_from.isoformat()})."
                )
            else:
                # from the first format version with data on, efoli's answer is in force (a gap in the data, or a
                # newer format version without data)
                reason = f"{format_version.value} is in force on {day.isoformat()}, but no EBD data is loaded for it."
            raise UnknownFormatVersionError(original, self._valid_values(), reason)
        return format_version

    def current(self, reference_date: date) -> EdifactFormatVersion:
        """The format version in force on reference_date (never simply `latest`)."""
        return self._at(reference_date, "current")

    def resolve(self, value: str | None, reference_date: date) -> EdifactFormatVersion:
        """Resolve None/''/'current'/'latest'/FVxxxx/ISO date to a format version with data (empty means current)."""
        text = (value or "").strip()
        if text == "" or text.lower() == "current":
            return self.current(reference_date)
        if text.lower() == "latest":
            return self.latest
        known = {v.format_version.value: v.format_version for v in self.versions}
        if text.upper() in known:
            return known[text.upper()]
        try:
            day = date.fromisoformat(text)
        except ValueError:
            raise UnknownFormatVersionError(text, self._valid_values()) from None
        return self._at(day, text)
