"""Host catalogue for club events: the countries where the game has leagues, with stadium names.

Only stadiums of clubs in the league competition files count, so a host is always a country
whose league the player can actually play. Names are what the menus read; the city travels
along because match narration says it.
"""

from __future__ import annotations

import json
from typing import Any

from audiofutbol.domain.competitions.factory import CLUB_COMPETITIONS
from audiofutbol.domain.text import normalize_text
from audiofutbol.engine.paths import AppPaths

HOST_LEAGUE_KEYS = (
    "ligamx",
    "premier",
    "laliga",
    "liga1",
    "liga_argentina",
    "liga_bolivia",
    "brasileirao_a",
    "brasileirao_b",
)


def build_host_catalog(paths: AppPaths) -> dict[str, list[tuple[str, str]]]:
    """Return {country: [(stadium, city), ...]} sorted by country and stadium name."""
    found: dict[str, dict[str, tuple[str, str]]] = {}
    for key in HOST_LEAGUE_KEYS:
        spec = CLUB_COMPETITIONS.get(key)
        if spec is None:
            continue
        path = paths.competitions_dir / spec.json_filename
        try:
            with path.open("r", encoding="utf-8") as fh:
                data: dict[str, Any] = json.load(fh)
        except Exception:
            continue
        for entry in data.get("equipos", []) if isinstance(data, dict) else []:
            if not isinstance(entry, dict):
                continue
            country = str(entry.get("pais") or "").strip()
            stadium = str(entry.get("estadio") or "").strip()
            if not country or not stadium:
                continue
            by_name = found.setdefault(country, {})
            by_name.setdefault(normalize_text(stadium).strip(), (stadium, str(entry.get("ciudad") or "")))
    return {
        country: sorted(stadiums.values(), key=lambda s: normalize_text(s[0]))
        for country, stadiums in sorted(found.items(), key=lambda kv: normalize_text(kv[0]))
    }
