"""Pre-recorded narrator phrases: which category to request for each match moment.

The domain only names a category (for example ``gol`` or ``por_encima``). The
presentation layer decides whether a recording exists and plays it. Nothing here
touches the match random generator, so phrases can never change how a match plays.
"""

from __future__ import annotations

from typing import Any

# Goal type (as passed to ``score_goal``) -> phrase category.
GOAL_PHRASES: dict[str, str] = {
    "de penal": "gol_penal",
    "de tiro libre": "gol_tiro_libre",
    "gol olímpico": "gol_olimpico",
    "de cabeza": "gol_cabeza",
    "de chilena": "gol_chilena",
}


def goal_phrase(goal_type: str | None, wonder_goal: bool = False) -> str:
    """Return the phrase category for a goal of the given type."""
    if goal_type in GOAL_PHRASES:
        return GOAL_PHRASES[goal_type]
    return "golazo" if wonder_goal else "gol"


def request_phrase(io: Any, muted: bool, category: str) -> None:
    """Ask the IO adapter to play a phrase; adapters without phrases ignore it."""
    if muted:
        return
    play = getattr(io, "play_phrase", None)
    if play is not None:
        play(category)
