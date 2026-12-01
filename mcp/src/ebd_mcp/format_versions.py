"""Format versions (FVxxxx) and their validity dates."""

import json
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo


@dataclass(frozen=True)
class FormatVersionInfo:
    """A format version and the date from which it is valid."""

    format_version: str
    valid_from: date


class UnknownFormatVersionError(ValueError):
    """Raised if a format version input cannot be resolved."""

    def __init__(self, value: str, valid_values: list[str]):
        self.value = value
        self.valid_values = valid_values
        super().__init__(
            f"Unknown format version {value!r}. Valid values: {', '.join(valid_values)}, "
            "'current', 'latest', or an ISO date (YYYY-MM-DD) within the known range."
        )


def today_berlin() -> date:
    """Today's date in Europe/Berlin."""
    return datetime.now(ZoneInfo("Europe/Berlin")).date()


class FormatVersions:
    """All known format versions, sorted by valid_from."""

    def __init__(self, latest: str, versions: list[FormatVersionInfo]):
        self.latest = latest
        self.versions = sorted(versions, key=lambda v: v.valid_from)

    @classmethod
    def load(cls, path: Path) -> "FormatVersions":
        """Load from format_versions.json."""
        raw = json.loads(path.read_text(encoding="utf-8"))
        versions = [
            FormatVersionInfo(e["format_version"], date.fromisoformat(e["valid_from"])) for e in raw["format_versions"]
        ]
        return cls(raw["latest"], versions)

    def _valid_values(self) -> list[str]:
        return [v.format_version for v in self.versions]

    def _at(self, day: date, original: str) -> str:
        found = [v for v in self.versions if v.valid_from <= day]
        if not found:
            raise UnknownFormatVersionError(original, self._valid_values())
        return found[-1].format_version

    def current(self, today: date) -> str:
        """The FV with the greatest valid_from <= today (never simply `latest`)."""
        return self._at(today, "current")

    def resolve(self, value: str | None, today: date) -> str:
        """Resolve None/''/'current'/'latest'/FVxxxx/ISO date to a known format version (empty means current)."""
        text = (value or "").strip()
        if text == "" or text.lower() == "current":
            return self.current(today)
        if text.lower() == "latest":
            return self.latest
        known = {v.format_version.upper(): v.format_version for v in self.versions}
        if text.upper() in known:
            return known[text.upper()]
        try:
            day = date.fromisoformat(text)
        except ValueError:
            raise UnknownFormatVersionError(text, self._valid_values()) from None
        return self._at(day, text)
