"""Persistent match journal: every match the player plays, across all tournaments."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from audiofutbol.domain.match.journal import JournalEntry
from audiofutbol.engine.paths import AppPaths

LOGGER = logging.getLogger(__name__)

JOURNAL_FILE = "bitacora_partidos.json"
SCHEMA_VERSION = 1
# Oldest entries are dropped beyond this size so the file never grows without bound.
MAX_ENTRIES = 600


class MatchJournal:
    """Reads and appends `JournalEntry` records in `saves/bitacora_partidos.json`."""

    def __init__(self, paths: AppPaths) -> None:
        self.path: Path = paths.saves_dir / JOURNAL_FILE

    def entries(self) -> list[JournalEntry]:
        """All stored entries, oldest first. A missing or corrupted file yields an empty journal."""
        if not self.path.is_file():
            return []
        try:
            with self.path.open("r", encoding="utf-8") as fh:
                payload: Any = json.load(fh)
            raw = payload.get("entries", []) if isinstance(payload, dict) else []
            return [JournalEntry.from_dict(item) for item in raw if isinstance(item, dict)]
        except (OSError, ValueError, TypeError, AttributeError):
            LOGGER.warning("Match journal could not be read; starting from an empty one.", exc_info=True)
            return []

    def add(self, entry: JournalEntry) -> bool:
        """Append `entry` atomically. Returns False (and logs) when the file cannot be written."""
        items = self.entries()
        items.append(entry)
        items = items[-MAX_ENTRIES:]
        payload = {"schema_version": SCHEMA_VERSION, "entries": [e.to_dict() for e in items]}
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            with tmp.open("w", encoding="utf-8") as fh:
                json.dump(payload, fh, ensure_ascii=False, indent=1)
            tmp.replace(self.path)
            return True
        except OSError:
            LOGGER.warning("Match journal could not be saved.", exc_info=True)
            return False

    def clear(self) -> None:
        """Delete the journal file (used only when the player asks for it)."""
        try:
            self.path.unlink(missing_ok=True)
        except OSError:
            LOGGER.warning("Match journal could not be deleted.", exc_info=True)
