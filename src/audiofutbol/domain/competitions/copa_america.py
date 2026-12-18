"""Copa América: 16 national teams, four groups of four, knockout rounds and a third-place match.

The tournament reuses the World Cup engine (draw, groups, knockout, saves). It only changes
the identity of the competition (title, save slot, spoken texts) and the official field.
"""

from __future__ import annotations

from typing import Any, Callable

from audiofutbol.domain.competitions.world_cup import WorldCup
from audiofutbol.domain.models import Team
from audiofutbol.domain.text import normalize_text

# Ten CONMEBOL members followed by the six guests of the 2024 edition (CONCACAF).
CONMEBOL_TEAMS: tuple[str, ...] = (
    "Argentina", "Brasil", "Uruguay", "Colombia", "Ecuador",
    "Paraguay", "Chile", "Perú", "Venezuela", "Bolivia",
)
GUEST_TEAMS: tuple[str, ...] = (
    "México", "Estados Unidos", "Canadá", "Panamá", "Costa Rica", "Jamaica",
)
OFFICIAL_FIELD: tuple[str, ...] = CONMEBOL_TEAMS + GUEST_TEAMS
FIELD_SIZE = 16
# Countries that can host the tournament (each has a league with its stadiums in the game).
HOST_COUNTRIES: tuple[str, ...] = ("México", "Brasil", "Argentina")


def _norm(name: str) -> str:
    return normalize_text(name).strip()


def official_field(pool: list[Team]) -> tuple[list[Team], list[str]]:
    """Pick the official 16 teams from `pool`.

    Returns `(teams, missing_names)`. Official teams that are not in the pool are replaced
    by the strongest remaining teams so the tournament can always be played with 16 teams.
    """
    by_name = {_norm(t.name): t for t in pool}
    chosen: list[Team] = []
    missing: list[str] = []
    for name in OFFICIAL_FIELD:
        team = by_name.get(_norm(name))
        if team is None:
            missing.append(name)
        else:
            chosen.append(team)
    if missing:
        taken = {_norm(t.name) for t in chosen}
        extras = sorted(
            (t for t in pool if _norm(t.name) not in taken), key=lambda t: -t.strength()
        )
        chosen.extend(extras[: FIELD_SIZE - len(chosen)])
    return chosen, missing


class CopaAmerica(WorldCup):
    """Copa América with its own save slot; plays exactly like the 16-team World Cup."""

    KEY = "copa_america"
    TITLE = "Copa América"
    NAME_DE = "de la Copa América"
    NAME_EL = "la Copa América"
    CHAMPION_OF = "de la Copa América"

    def __init__(
        self,
        teams: list[Team],
        user_team: Team,
        _skip_init: bool = False,
        host: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(teams, user_team, _skip_init=_skip_init)
        self.host: dict[str, Any] | None = self._clean_host(host)

    @staticmethod
    def _clean_host(host: dict[str, Any] | None) -> dict[str, Any] | None:
        """Host as {"pais", "estadios": [[name, city], ...], "final": [name, city]}."""
        if not host or not host.get("estadios"):
            return None
        stadiums = [[str(n), str(c)] for n, c in host["estadios"]]
        final = host.get("final") or stadiums[0]
        return {
            "pais": str(host.get("pais", "")),
            "estadios": stadiums,
            "final": [str(final[0]), str(final[1])],
        }

    def is_final_match(self) -> bool:
        return self.phases[self.phase_idx][1] == "kf"

    def venue(
        self, idx: int, venue_lookup: Callable[[Team], tuple[str, str] | None]
    ) -> tuple[str, str] | None:
        """Stadium of match `idx` in the current phase; the final uses the chosen stadium."""
        if not self.host:
            return None
        if self.is_final_match():
            return self.host["final"][0], self.host["final"][1]
        stadiums = self.host["estadios"]
        name, city = stadiums[(idx + self.phase_idx * 3) % len(stadiums)]
        return name, city

    def venue_text(
        self, idx: int, venue_lookup: Callable[[Team], tuple[str, str] | None]
    ) -> str | None:
        v = self.venue(idx, venue_lookup)
        if not v:
            return None
        return f"{v[0]}, ciudad de {v[1]}, {self.host['pais']}" if self.host else None

    def to_dict(self) -> dict[str, Any]:
        data = super().to_dict()
        if self.host:
            data["sede"] = self.host
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CopaAmerica:
        base = WorldCup.from_dict.__func__(cls, data)  # type: ignore[attr-defined]
        base.host = cls._clean_host(data.get("sede"))
        return base
