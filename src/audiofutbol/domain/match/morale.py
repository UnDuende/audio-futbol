"""Team morale driven by the scoreline and the clock.

A side that trails gets more desperate as the clock runs: it throws itself forward, fails more
plays, commits more fouls and loses its head sooner. A side that leads grows confident and its
plays come off more often. All numbers are small nudges so ratings still decide most duels.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:  # pragma: no cover - typing only, keeps the domain import graph acyclic
    from audiofutbol.domain.match.state import MatchState

# The clock starts to weigh on a trailing side after this share of the match.
DESPERATION_START = 0.30
# Mood label reached once desperation crosses this level.
DESPERATE_THRESHOLD = 0.42
# Share of the match after which a leader is considered to be "managing" the result.
CONFIDENCE_START = 0.20

# Mood -> additive edge on pass/dribble/duel quality (before the desperation term).
_MOOD_EDGE: dict[str, float] = {
    "euforico": 0.045,
    "confiado": 0.025,
    "sereno": 0.0,
    "ansioso": -0.03,
    "frustrado": -0.04,
    "caliente": -0.035,
    "desesperado": -0.04,
}

# Moods worth announcing aloud when a team enters them.
_ANNOUNCED = ("desesperado", "frustrado", "confiado", "euforico")
# Minimum number of turns between two announcements about the same team.
_COOLDOWN_TURNS = 6


def _progress(state: "MatchState") -> float:
    if state.total_turns <= 0:
        return 0.0
    return max(0.0, min(1.0, state.turn / float(state.total_turns)))


def _score(state: "MatchState") -> list[int] | tuple[int, int]:
    return state.aggregate() if state.first_leg is not None else state.goals


def goal_diff(state: "MatchState", idx: int) -> int:
    """Goals (or aggregate goals) of team `idx` minus its rival's."""
    score = _score(state)
    return score[idx] - score[1 - idx]


def desperation(state: "MatchState", idx: int) -> float:
    """0.0 .. 1.0 urgency of team `idx`: zero when level or ahead, growing with deficit and clock."""
    deficit = -goal_diff(state, idx)
    if deficit <= 0:
        return 0.0
    clock = max(0.0, (_progress(state) - DESPERATION_START) / (1.0 - DESPERATION_START))
    need = min(1.0, 0.55 + 0.20 * deficit)
    knockout_push = 0.06 if state.knockout else 0.0
    return max(0.0, min(1.0, clock * need + (knockout_push if clock > 0.4 else 0.0)))


def play_edge(state: "MatchState", idx: int) -> float:
    """Additive quality edge for team `idx` from its mood (negative when rushed, positive when sure)."""
    mood = state.mood_state[idx]
    edge = _MOOD_EDGE.get(mood, 0.0)
    if mood == "desesperado":
        edge -= 0.07 * desperation(state, idx)
    return edge


def reckless_boost(state: "MatchState", idx: int) -> float:
    """Extra tendency to lose one's head (fouls and cards), 0.0 .. 1.0."""
    boost = desperation(state, idx)
    if state.mood_state[idx] == "frustrado":
        boost = max(boost, 0.25)
    return boost


def lead_is_comfortable(state: "MatchState", idx: int) -> bool:
    """True when `idx` leads and the clock has moved enough for the lead to feel safe."""
    return goal_diff(state, idx) >= 1 and _progress(state) >= CONFIDENCE_START


def mood_for(state: "MatchState", idx: int, tension_hot: bool) -> str | None:
    """Mood forced by the scoreline and the clock, or None to fall through to the generic rules."""
    if tension_hot:
        return None
    if desperation(state, idx) >= DESPERATE_THRESHOLD:
        return "desesperado"
    diff = goal_diff(state, idx)
    if diff >= 2 and _progress(state) >= CONFIDENCE_START:
        return "euforico"
    if lead_is_comfortable(state, idx):
        return "confiado"
    return None


class MoodAnnouncer:
    """Says aloud when a side turns desperate, frustrated or confident."""

    def __init__(self) -> None:
        self._last_mood: list[str] = ["sereno", "sereno"]
        self._last_turn: list[int] = [-99, -99]

    def lines(self, state: "MatchState") -> list[str]:
        """Return the announcements due this turn (possibly none)."""
        out: list[str] = []
        for idx in (0, 1):
            mood = state.mood_state[idx]
            if mood == self._last_mood[idx]:
                continue
            self._last_mood[idx] = mood
            if mood not in _ANNOUNCED:
                continue
            if state.turn - self._last_turn[idx] < _COOLDOWN_TURNS:
                continue
            self._last_turn[idx] = state.turn
            out.append(_mood_line(state, idx, mood))
        return out


def _mood_line(state: "MatchState", idx: int, mood: str) -> str:
    team = state.team_name(idx)
    own = idx == 0
    if mood == "desesperado":
        if own:
            return (
                f"{team} se desespera: el reloj corre en contra y tus jugadores quieren irse al frente "
                "sin orden. Habrá más pases fallados, más faltas y riesgo de perder la cabeza."
            )
        return (
            f"{team} se desespera con el marcador en contra y se vuelca al ataque sin pensar. "
            "Puede cometer errores y faltas."
        )
    if mood == "frustrado":
        if own:
            return f"{team} se frustra: las jugadas no salen y los jugadores se ven impacientes."
        return f"{team} se frustra y se ve impaciente en el campo."
    if mood == "euforico":
        if own:
            return f"{team} está eufórico con la ventaja: los jugadores se atreven con todo y las jugadas les salen."
        return f"{team} está eufórico con la ventaja y juega con muchísima confianza."
    if own:
        return f"{team} se siente confiado con el marcador a favor y juega con más seguridad."
    return f"{team} se siente confiado con el marcador a favor."
