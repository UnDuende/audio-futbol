"""Latin American World Cup qualifier.

Sixteen teams from the Americas play a double round-robin (30 matchdays). The top eight
qualify for the World Cup, and the ninth plays a two-legged intercontinental playoff
against Jordan. Jordan is not part of the table: it only appears in that playoff.
"""

from __future__ import annotations

from typing import Any

from audiofutbol.domain.competitions.club_tournaments import DoubleRoundRobin
from audiofutbol.domain.competitions.copa_america import OFFICIAL_FIELD
from audiofutbol.domain.models import Team
from audiofutbol.domain.text import normalize_text

FIELD_SIZE = 16
DIRECT_SPOTS = 8
PLAYOFF_RANK = 9
PLAYOFF_RIVAL_NAME = "Jordania"
QUALIFIER_FIELD: tuple[str, ...] = OFFICIAL_FIELD


def find_playoff_rival(pool: list[Team]) -> Team | None:
    """Return the intercontinental playoff rival from `pool`, if it is loaded."""
    wanted = normalize_text(PLAYOFF_RIVAL_NAME).strip()
    for team in pool:
        if normalize_text(team.name).strip() == wanted:
            return team
    return None


class EliminatoriaAmerica(DoubleRoundRobin):
    """16 teams, home and away; 1st-8th qualify, 9th plays Jordan home and away."""

    KEY = "eliminatoria"
    TITLE = "Eliminatoria Latinoamericana"
    UNIT_LABEL = "selección"
    LEAGUE_PHASE_LABEL = "la eliminatoria"
    ROUND_NAMES: dict[Any, str] = {2: "Repechaje intercontinental"}
    # No trophy ceremony: nobody lifts a cup in a qualifier.
    HAS_TROPHY = False

    def __init__(
        self,
        data: dict[str, Any] | None,
        teams_by_id: dict[str, Team],
        user_team: Team,
        _skip_init: bool = False,
        playoff_rival: Team | None = None,
    ) -> None:
        super().__init__(data, teams_by_id, user_team, _skip_init=_skip_init)
        self.playoff_rival: Team | None = playoff_rival
        self.playoff_winner: Team | None = None
        self._leader_pair: tuple[Team, Team] | None = None
        if not _skip_init:
            self.steps += [("ida", 2), ("vuelta", 2)]

    # ------------------------------------------------------------- Texts
    def phase_name(self) -> str:
        kind, data = self.steps[self.step_idx]
        if kind == "liga":
            return f"Eliminatoria, jornada {data + 1} de {self.rounds_count}"
        return super().phase_name()

    def zone_label(self, rank: int, finished: bool) -> str:
        if rank <= DIRECT_SPOTS:
            return "Clasificado al Mundial" if finished else "Zona de clasificación directa al Mundial"
        if rank == PLAYOFF_RANK:
            return (
                "Juega el repechaje contra Jordania"
                if finished
                else "Zona de repechaje intercontinental contra Jordania"
            )
        return "Eliminado del Mundial" if finished else "Fuera de zona de clasificación"

    def _playoff_team(self) -> Team | None:
        for name, rank in self.ranking.items():
            if rank == PLAYOFF_RANK:
                return next((t for t in self.teams if t.name == name), None)
        return None

    def world_cup_qualified(self) -> list[Team]:
        """Eight direct qualifiers plus the playoff winner once it is known."""
        direct = list(self.qualified)
        if self.playoff_winner is not None and self.playoff_winner is not self.playoff_rival:
            direct.append(self.playoff_winner)
        return direct

    def final_summary_lines(self) -> list[str]:
        if self.champion is None or not self.qualified:
            return []
        out = [
            "Clasificados directos al Mundial: "
            + ", ".join(t.name for t in self.qualified)
            + "."
        ]
        ninth = self._playoff_team()
        rival = self.playoff_rival
        if ninth is not None and rival is not None and self.playoff_winner is not None:
            out.append(
                f"Repechaje intercontinental entre {ninth.name} y {rival.name}: "
                f"clasifica {self.playoff_winner.name}."
            )
        out_of = [
            t.name
            for t in self.standings()[PLAYOFF_RANK:]
        ]
        if ninth is not None and self.playoff_winner is rival:
            out_of.insert(0, ninth.name)
        if out_of:
            out.append("Se quedan fuera del Mundial: " + ", ".join(out_of) + ".")
        return out

    def user_outcome_text(self) -> str:
        """One spoken sentence about whether the user's team is going to the World Cup."""
        name = self.user_team.name
        if self.user_team in self.qualified:
            return f"¡{name} clasifica al Mundial!"
        if self.playoff_winner is self.user_team:
            return f"¡{name} gana el repechaje y clasifica al Mundial!"
        return f"{name} se queda fuera del Mundial."

    # ---------------------------------------------------------- Progress
    def close_step(self) -> str:
        kind, data = self.steps[self.step_idx]
        notice = ""
        if kind == "liga":
            if data != self.rounds_count - 1:
                self.step_idx += 1
                self._prepare_step()
                return ""
            order = self.standings()
            self.ranking = {t.name: k + 1 for k, t in enumerate(order)}
            self.qualified = order[:DIRECT_SPOTS]
            ninth = order[PLAYOFF_RANK - 1]
            assert self.playoff_rival is not None
            tie = self._make_tie(self.playoff_rival, ninth)
            tie["fin"] = True  # no table advantage; the global decides, then penalties
            self.ties = [tie]
            self.champion, self.runner_up = order[0], order[1]
            pos = self.ranking[self.user_team.name]
            if self.user_team in self.qualified:
                notice = (
                    f"Terminó la eliminatoria. {self.user_team.name} termina en el puesto {pos} "
                    f"y clasifica directo al Mundial."
                )
            elif self.user_team is ninth:
                notice = (
                    f"Terminó la eliminatoria. {self.user_team.name} termina en el puesto {pos} "
                    f"y jugará el repechaje intercontinental contra {self.playoff_rival.name}, "
                    "a ida y vuelta."
                )
            else:
                self.user_eliminated = True
                notice = (
                    f"Terminó la eliminatoria. {self.user_team.name} termina en el puesto {pos} "
                    "y se queda fuera del Mundial."
                )
            notice += f" El noveno lugar es {ninth.name}."
            # The competition is only over after the playoff; hold the champion until then.
            self.champion = None
            self.runner_up = None
            self._leader_pair = (order[0], order[1])
        elif kind == "vuelta":
            tie = self.ties[0]
            winner, loser = self.tie_winner(tie), self.tie_loser(tie)
            self.playoff_winner = winner
            order = self.standings()
            leader, second = self._leader_pair or (order[0], order[1])
            self.champion, self.runner_up = leader, second
            reason = self.tie_reason(tie)
            if winner is self.playoff_rival:
                notice = (
                    f"{winner.name} gana el repechaje {reason} y se queda con el último boleto "
                    f"al Mundial. {loser.name} queda fuera."
                )
            else:
                notice = (
                    f"{winner.name} gana el repechaje {reason} y clasifica al Mundial. "
                    f"{loser.name} queda fuera."
                )
            if loser is self.user_team:
                self.user_eliminated = True
            return notice
        self.step_idx += 1
        self._prepare_step()
        return notice

    # ------------------------------------------------------- Persistence
    def to_dict(self) -> dict[str, Any]:
        out = super().to_dict()
        out["playoff_rival"] = self.playoff_rival.to_dict() if self.playoff_rival else None
        out["playoff_winner"] = self.playoff_winner.name if self.playoff_winner else None
        out["leader_pair"] = [t.name for t in self._leader_pair] if self._leader_pair else None
        return out

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> EliminatoriaAmerica:
        teams = [Team.from_dict(t) for t in data["teams"]]
        by_name = {t.name: t for t in teams}
        rival = Team.from_dict(data["playoff_rival"]) if data.get("playoff_rival") else None
        if rival is not None:
            by_name[rival.name] = rival
        inst = cls(
            None,
            {t.team_id or t.name: t for t in teams},
            by_name[data["user_team"]],
            _skip_init=True,
            playoff_rival=rival,
        )
        inst._restore_common(data, by_name)
        winner = data.get("playoff_winner")
        inst.playoff_winner = by_name[winner] if winner else None
        pair = data.get("leader_pair")
        if pair:
            inst._leader_pair = (by_name[pair[0]], by_name[pair[1]])
        return inst
