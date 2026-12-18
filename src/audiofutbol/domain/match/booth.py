"""Broadcast booth: relator and analista talk at fixed moments of the match.

It only speaks; it never touches match state, and it uses its own random generator,
so the booth can never change how a match plays out.
"""

from __future__ import annotations

import random
import re
from string import Formatter
from typing import Callable

from audiofutbol.domain.formations import scheme_counts
from audiofutbol.domain.match.booth_lines import BOOTH_LINES, Scene
from audiofutbol.domain.match.ceremonies import is_final_phase
from audiofutbol.domain.match.commentary import MatchCommentary
from audiofutbol.domain.match.state import MatchState

ROLE_LABELS = {"R": "Relator", "A": "Analista"}
_FORMATTER = Formatter()
_SHAPE_RE = re.compile(r"^\d(-\d)+$")
# Minutes that must pass between two live comments about substitutions.
CHANGE_GAP_MINUTES = 4


def classify_scheme(label: str) -> str:
    """Return ofensivo, defensivo or equilibrado for a scheme such as 4-3-3."""
    counts = scheme_counts(label)
    if counts["DEF"] >= 5:
        return "defensivo"
    if counts["DEL"] >= 3:
        return "ofensivo"
    return "equilibrado"


def _shape(label: str) -> list[int] | None:
    """Digits of a DEF-MED-DEL label when it describes a full eleven, else None."""
    if not _SHAPE_RE.match(label):
        return None
    digits = [int(part) for part in label.split("-")]
    return digits if sum(digits) == 10 else None


def change_direction(before: str, after: str) -> str | None:
    """Tell how a team's shape moved: ataque, defensa, medio, mismo (None if unreliable)."""
    old, new = _shape(before), _shape(after)
    if old is None or new is None:
        return None
    if old == new:
        return "mismo"
    if new[-1] > old[-1] or new[0] < old[0]:
        return "ataque"
    if new[-1] < old[-1] or new[0] > old[0]:
        return "defensa"
    return "medio"


class MatchBooth:
    """Select nonrepeating conversation scenes from the booth catalogue."""

    def __init__(
        self,
        state: MatchState,
        speak_as: Callable[[str, str], None],
        commentary: MatchCommentary,
        enabled: bool = True,
        rng: random.Random | None = None,
    ) -> None:
        self.state = state
        self.speak_as = speak_as
        self.commentary = commentary
        self.enabled = enabled
        self.rng = rng if rng is not None else random.Random()
        self.used: set[tuple[str, int]] = set()
        self._armed = False
        self._seen: list[tuple[str, int]] = [("", 0), ("", 0)]
        self._last_change_minute = -CHANGE_GAP_MINUTES

    # ------------------------------------------------------------------ helpers
    def _active(self) -> bool:
        st = self.state
        return (
            self.enabled
            and self.commentary.context is not None
            and not (st.muted or st.abandoned or st.suspended_match)
        )

    def situation(self, team: int = 0) -> str:
        """Score situation from `team` point of view."""
        st = self.state
        margin = st.goals[team] - st.goals[1 - team]
        if st.goals == [0, 0]:
            return "cero"
        if margin == 0:
            return "empate"
        if margin >= 3:
            return "goleada_favor"
        if margin > 0:
            return "gana"
        if margin <= -3:
            return "goleada_contra"
        return "pierde"

    def _values(self, **extra: str) -> dict[str, str]:
        st, ctx = self.state, self.commentary.context
        values = {
            "equipo": st.team_name(0),
            "rival": st.team_name(1),
            "estadio": (ctx.stadium if ctx else "") or st.stadium or "",
            "ciudad": ctx.city if ctx else "",
            "esquema": st.scheme_label(0),
            "esquema_rival": st.scheme_label(1),
            "marcador": f"{st.goals[0]} a {st.goals[1]}",
        }
        values.update(extra)
        return values

    def _candidates(
        self, keys: tuple[str, ...], values: dict[str, str]
    ) -> list[tuple[tuple[str, int], Scene]]:
        choices: list[tuple[tuple[str, int], Scene]] = []
        for key in keys:
            for idx, scene in enumerate(BOOTH_LINES.get(key, ())):
                if (key, idx) in self.used:
                    continue
                fields = (
                    name
                    for _, text in scene
                    for _, name, _, _ in _FORMATTER.parse(text)
                    if name
                )
                if all(values.get(name) for name in fields):
                    choices.append(((key, idx), scene))
        return choices

    def _say(self, *keys: str, **extra: str) -> bool:
        """Play one unused scene from the given catalogue keys; False if none fits."""
        if not self._active():
            return False
        values = self._values(**extra)
        choices = self._candidates(keys, values)
        if not choices:
            # Every fitting scene of these keys was already heard: start them over.
            self.used -= {(k, i) for k in keys for i in range(len(BOOTH_LINES.get(k, ())))}
            choices = self._candidates(keys, values)
        if not choices:
            return False
        identity, scene = self.rng.choice(choices)
        self.used.add(identity)
        for role, text in scene:
            self.speak_as(ROLE_LABELS[role], text.format_map(values))
        return True

    # ------------------------------------------------------------------ moments
    def greeting(self) -> None:
        """Opening hello of relator and analista (a gala version in finals)."""
        if is_final_phase(self.state.title):
            if self._say("saludo_final"):
                return
        self._say("saludo")

    def pregame(self) -> None:
        """After the lineups are final: tactical read of both teams, then the weather."""
        if not self._active():
            return
        st = self.state
        self._say("alineacion.intro")
        self._say(f"alineacion.equipo.{classify_scheme(st.scheme[0])}")
        self._say(f"alineacion.rival.{classify_scheme(st.scheme[1])}")
        self._say(f"clima.{st.weather.key}")
        self._arm()

    def _arm(self) -> None:
        st = self.state
        self._seen = [(st.scheme_label(i), st.substitutions_used[i]) for i in (0, 1)]
        self._last_change_minute = st.minute() - CHANGE_GAP_MINUTES
        self._armed = True

    def halftime_analysis(self) -> None:
        """After the first-half summary was read: analysis by score."""
        self._say(f"descanso.{self.situation()}")

    def after_changes(self, force: bool = False) -> None:
        """Comment on substitutions or shape changes made since the last check."""
        if not self._armed or not self._active():
            return
        st = self.state
        minute = st.minute()
        for team in (0, 1):
            label, used = st.scheme_label(team), st.substitutions_used[team]
            before_label, before_used = self._seen[team]
            if (label, used) == (before_label, before_used):
                continue
            self._seen[team] = (label, used)
            if not force and minute - self._last_change_minute < CHANGE_GAP_MINUTES:
                continue
            direction = change_direction(before_label, label)
            if direction == "mismo" and used == before_used:
                continue
            if direction is None:
                continue
            sit = self.situation(team)
            kind = {"gana": "gana", "goleada_favor": "gana", "pierde": "pierde",
                    "goleada_contra": "pierde"}.get(sit, "empata")
            names = {
                "equipo_cambia": st.team_name(team),
                "antes": before_label,
                "despues": label,
            }
            if self._say("cambio.intro", **names):
                self._say(f"cambio.{direction}.{kind}", **names)
                self._last_change_minute = minute

    def second_half(self) -> None:
        """Short return from the break."""
        self._say("segundo_tiempo")

    def full_time(self) -> None:
        """Closing conversation by final result, then goodbye."""
        st = self.state
        if st.penalties:
            key = "final.penales_gana" if st.penalties[0] > st.penalties[1] else "final.penales_pierde"
        else:
            key = f"final.{self.situation()}"
        self._say(key)
        self._say("despedida")
