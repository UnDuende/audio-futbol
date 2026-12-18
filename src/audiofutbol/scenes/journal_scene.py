"""Match journal screens: record every match played and read it back from the main menu."""

from __future__ import annotations

from datetime import date
import logging
from typing import Any

from audiofutbol.data.match_journal import MatchJournal
from audiofutbol.domain.match.journal import JournalEntry, build_entry, leader_lines
from audiofutbol.domain.match.state import MatchState
from audiofutbol.domain.models import format_result_text
from audiofutbol.scenes.base import GameContext

LOGGER = logging.getLogger(__name__)

_MONTHS_ES = (
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
)
_COMPETITION_BY_CLASS = {
    "WorldCup": "Mundial",
    "CopaAmerica": "Copa América",
    "NationsLeague": "Liga de Naciones",
    "EliminatoriaAmerica": "Eliminatoria Latinoamericana",
}
LIST_LIMIT = 30


def spoken_date(today: date | None = None) -> str:
    """Date in plain Spanish, e.g. "13 de diciembre de 2026"."""
    day = today or date.today()
    return f"{day.day} de {_MONTHS_ES[day.month - 1]} de {day.year}"


def competition_label(tournament: Any) -> str:
    """Display name of a competition object (TITLE when it has one, else a known class name)."""
    for attr in ("TITLE", "title"):
        value = getattr(tournament, attr, None)
        if isinstance(value, str) and value:
            return value
    return _COMPETITION_BY_CLASS.get(type(tournament).__name__, "Partido")


def record_match(ctx: GameContext, state: MatchState, competition: str) -> None:
    """Append the finished match to the journal; never lets a disk problem interrupt the game."""
    if state.abandoned:
        return
    try:
        score = format_result_text(
            state.teams[0], state.teams[1], state.goals[0], state.goals[1], state.penalties
        )
        entry = build_entry(state, competition=competition, date=spoken_date(), score=score)
        MatchJournal(ctx.paths).add(entry)
    except Exception:  # pragma: no cover - the journal is a nicety, not part of the match
        LOGGER.warning("Could not record the match in the journal.", exc_info=True)


def _read_entry(ctx: GameContext, entry: JournalEntry) -> None:
    ctx.ui.reader(f"Partido: {entry.home} contra {entry.away}", entry.lines())


def run_match_journal(ctx: GameContext) -> None:
    """Main-menu screen: most valuable players overall and the list of recorded matches."""
    journal = MatchJournal(ctx.paths)
    while True:
        entries = journal.entries()
        if not entries:
            ctx.ui.speak(
                "Todavía no hay partidos en la bitácora. Se anotan solos cuando juegas o simulas "
                "un partido de cualquier torneo o amistoso."
            )
            return
        choice = ctx.ui.menu(
            f"Bitácora de partidos. Hay {len(entries)} partidos anotados",
            [
                "Jugadores más valiosos de todos los torneos",
                "Últimos partidos, del más reciente al más antiguo",
                "Volver",
            ],
        )
        if choice is None or choice == 2:
            return
        if choice == 0:
            lines = leader_lines(entries)
            if lines:
                ctx.ui.reader("Jugadores más valiosos", lines)
            else:
                ctx.ui.speak("Todavía no hay jugadores con aportes registrados.")
            continue
        recent = list(reversed(entries))[:LIST_LIMIT]
        while True:
            pick = ctx.ui.menu(
                "Últimos partidos. Elige uno para leer el detalle",
                [e.headline() for e in recent] + ["Volver"],
            )
            if pick is None or pick >= len(recent):
                break
            _read_entry(ctx, recent[pick])
