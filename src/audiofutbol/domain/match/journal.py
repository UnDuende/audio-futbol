"""Match journal: who was the most valuable player and a durable record of every match played.

The value of a player combines goals, assists, saves, the engine's own performance notes and
discipline. Entries are plain JSON-friendly data, so persistence stays outside the domain.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:  # pragma: no cover - typing only
    from audiofutbol.domain.match.state import MatchState

GOAL_VALUE = 3.0
ASSIST_VALUE = 2.0
SAVE_VALUE = 0.55
NOTE_VALUE = 0.35
YELLOW_PENALTY = 0.8
RED_PENALTY = 3.0
CLEAN_SHEET_BONUS = {"POR": 1.5, "DEF": 0.8}


@dataclass
class PlayerValue:
    """Aggregated contribution of one player in one match."""

    name: str
    team: str
    goals: int = 0
    assists: int = 0
    saves: int = 0
    yellows: int = 0
    reds: int = 0
    notes: int = 0
    clean_sheet_bonus: float = 0.0

    @property
    def value(self) -> float:
        return (
            self.goals * GOAL_VALUE
            + self.assists * ASSIST_VALUE
            + self.saves * SAVE_VALUE
            + self.notes * NOTE_VALUE
            + self.clean_sheet_bonus
            - self.yellows * YELLOW_PENALTY
            - self.reds * RED_PENALTY
        )

    def describe(self) -> str:
        """Spanish list of what the player did, e.g. "2 goles, 1 asistencia"."""
        parts: list[str] = []
        if self.goals:
            parts.append(f"{self.goals} {'gol' if self.goals == 1 else 'goles'}")
        if self.assists:
            parts.append(f"{self.assists} {'asistencia' if self.assists == 1 else 'asistencias'}")
        if self.saves:
            parts.append(f"{self.saves} {'atajada' if self.saves == 1 else 'atajadas'}")
        if self.reds:
            parts.append("expulsado")
        elif self.yellows:
            parts.append("amonestado")
        if not parts:
            parts.append("destacó por su trabajo general" if self.notes > 0 else "partido discreto")
        return ", ".join(parts)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "team": self.team,
            "goals": self.goals,
            "assists": self.assists,
            "saves": self.saves,
            "yellows": self.yellows,
            "reds": self.reds,
            "value": round(self.value, 2),
        }


def compute_player_values(state: "MatchState") -> list[PlayerValue]:
    """Value of every player who did something relevant, sorted from most to least valuable."""
    table: dict[tuple[int, str], PlayerValue] = {}

    def entry(team_idx: int, name: str) -> PlayerValue:
        key = (team_idx, name)
        if key not in table:
            table[key] = PlayerValue(name=name, team=state.team_name(team_idx))
        return table[key]

    for team_idx, player, _minute in state.scorers:
        entry(team_idx, player.name).goals += 1
    for team_idx, player, _minute in state.assist_log:
        entry(team_idx, player.name).assists += 1
    for team_idx, team in enumerate(state.teams):
        for player in team.players:
            saves = state.player_saves.get(id(player), 0)
            notes = state.perf.get(id(player), 0)
            if saves or notes:
                item = entry(team_idx, player.name)
                item.saves += saves
                item.notes += notes
    for team_idx, name, kind, _minute in state.cards_log:
        item = entry(team_idx, name)
        if kind == "roja":
            item.reds += 1
        elif kind == "segunda amarilla":
            item.reds += 1
        elif kind.startswith("amarilla"):
            item.yellows += 1
    for team_idx in (0, 1):
        if state.goals[1 - team_idx] == 0 and state.turn > 0:
            for player in state.xi[team_idx]:
                bonus = CLEAN_SHEET_BONUS.get(player.position)
                if bonus:
                    entry(team_idx, player.name).clean_sheet_bonus = bonus
    return sorted(table.values(), key=lambda v: (-v.value, v.name))


@dataclass
class JournalEntry:
    """One finished match as stored in the journal."""

    date: str
    competition: str
    phase: str
    home: str
    away: str
    score: str
    stadium: str = ""
    referee: str = ""
    pitch: str = ""
    weather: str = ""
    mvp: dict[str, Any] = field(default_factory=dict)
    scorers: list[str] = field(default_factory=list)
    assisters: list[str] = field(default_factory=list)
    best_keeper: str = ""
    players: list[dict[str, Any]] = field(default_factory=list)
    moods: str = ""
    highlights: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "date": self.date,
            "competition": self.competition,
            "phase": self.phase,
            "home": self.home,
            "away": self.away,
            "score": self.score,
            "stadium": self.stadium,
            "referee": self.referee,
            "pitch": self.pitch,
            "weather": self.weather,
            "mvp": dict(self.mvp),
            "scorers": list(self.scorers),
            "assisters": list(self.assisters),
            "best_keeper": self.best_keeper,
            "players": list(self.players),
            "moods": self.moods,
            "highlights": list(self.highlights),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "JournalEntry":
        return cls(
            date=str(data.get("date", "")),
            competition=str(data.get("competition", "")),
            phase=str(data.get("phase", "")),
            home=str(data.get("home", "")),
            away=str(data.get("away", "")),
            score=str(data.get("score", "")),
            stadium=str(data.get("stadium", "")),
            referee=str(data.get("referee", "")),
            pitch=str(data.get("pitch", "")),
            weather=str(data.get("weather", "")),
            mvp=dict(data.get("mvp") or {}),
            scorers=[str(x) for x in data.get("scorers") or []],
            assisters=[str(x) for x in data.get("assisters") or []],
            best_keeper=str(data.get("best_keeper", "")),
            players=[dict(x) for x in data.get("players") or [] if isinstance(x, dict)],
            moods=str(data.get("moods", "")),
            highlights=[str(x) for x in data.get("highlights") or []],
        )

    def headline(self) -> str:
        """One spoken line to pick the entry from a list."""
        stage = f"{self.competition}, {self.phase}" if self.phase else self.competition
        when = f"{self.date}. " if self.date else ""
        return f"{when}{stage}: {self.score}."

    def lines(self) -> list[str]:
        """Full spoken detail of the match."""
        out = [self.headline()]
        if self.stadium:
            out.append(f"Estadio: {self.stadium}.")
        if self.mvp:
            out.append(
                f"Figura del partido: {self.mvp.get('name', '')}, de {self.mvp.get('team', '')}: "
                f"{self.mvp.get('detail', '')}."
            )
        if self.scorers:
            out.append("Goles: " + "; ".join(self.scorers) + ".")
        if self.assisters:
            out.append("Asistencias: " + "; ".join(self.assisters) + ".")
        if self.best_keeper:
            out.append(self.best_keeper)
        if self.referee:
            out.append(f"Árbitro: {self.referee}.")
        if self.pitch or self.weather:
            parts = [p for p in (f"césped {self.pitch}" if self.pitch else "", self.weather) if p]
            out.append("Condiciones: " + ", ".join(parts) + ".")
        if self.moods:
            out.append(self.moods)
        out.extend(self.highlights)
        return out


def match_mvp_line(values: list[PlayerValue], *, live: bool = False) -> str:
    """Spoken sentence naming the most valuable player so far, or a neutral fallback."""
    if not values or values[0].value <= 0:
        return "Todavía no hay ninguna figura destacada." if live else "No hubo una figura destacada."
    top = values[0]
    label = "La figura hasta ahora es" if live else "Figura del partido:"
    return f"{label} {top.name}, de {top.team}: {top.describe()}."


def _scorer_lines(state: "MatchState") -> list[str]:
    return [f"{p.name}, de {state.team_name(i)}, minuto {m}" for i, p, m in state.scorers]


def _assist_lines(state: "MatchState") -> list[str]:
    return [f"{p.name}, de {state.team_name(i)}, minuto {m}" for i, p, m in state.assist_log]


def _keeper_line(values: list[PlayerValue]) -> str:
    keepers = [v for v in values if v.saves >= 3]
    if not keepers:
        return ""
    best = max(keepers, key=lambda v: (v.saves, v.value))
    return f"Mejor portero: {best.name}, de {best.team}, con {best.saves} atajadas."


def _mood_line(state: "MatchState") -> str:
    return (
        f"Ánimo al final: {state.team_name(0)}, {state.mood_label(0)}; "
        f"{state.team_name(1)}, {state.mood_label(1)}."
    )


def build_entry(
    state: "MatchState",
    *,
    competition: str,
    date: str,
    score: str,
    highlights_limit: int = 8,
) -> JournalEntry:
    """Summarise a finished match from its state."""
    values = compute_player_values(state)
    mvp: dict[str, Any] = {}
    if values and values[0].value > 0:
        top = values[0]
        mvp = {"name": top.name, "team": top.team, "detail": top.describe(), "value": round(top.value, 2)}
    ref = getattr(state, "referee", None)
    pitch = getattr(state, "pitch", None)
    return JournalEntry(
        date=date,
        competition=competition,
        phase=state.title,
        home=state.team_name(0),
        away=state.team_name(1),
        score=score,
        stadium=state.stadium or "",
        referee=ref.short_label() if ref is not None else "",
        pitch=pitch.name_es if pitch is not None else "",
        weather=state.weather.name_es,
        mvp=mvp,
        scorers=_scorer_lines(state),
        assisters=_assist_lines(state),
        best_keeper=_keeper_line(values),
        players=[v.to_dict() for v in values[:8]],
        moods=_mood_line(state),
        highlights=[f"Minuto {m}. {t}" for m, t in state.highlights[:highlights_limit]],
    )


def leaders(entries: list[JournalEntry], limit: int = 5) -> list[dict[str, Any]]:
    """Most valuable players over all logged matches (sum of their per-match values)."""
    totals: dict[tuple[str, str], dict[str, Any]] = {}
    for item in entries:
        for p in item.players:
            key = (str(p.get("name", "")), str(p.get("team", "")))
            row = totals.setdefault(
                key,
                {"name": key[0], "team": key[1], "value": 0.0, "goals": 0, "assists": 0, "saves": 0, "matches": 0},
            )
            row["value"] += float(p.get("value", 0.0))
            row["goals"] += int(p.get("goals", 0))
            row["assists"] += int(p.get("assists", 0))
            row["saves"] += int(p.get("saves", 0))
            row["matches"] += 1
    ranked = sorted(totals.values(), key=lambda r: (-r["value"], r["name"]))
    return [r for r in ranked if r["value"] > 0][:limit]


def leader_lines(entries: list[JournalEntry], limit: int = 5) -> list[str]:
    """Spoken ranking of the most valuable players across all tournaments."""
    rows = leaders(entries, limit)
    if not rows:
        return []
    out = ["Jugadores más valiosos en todos tus torneos:"]
    for pos, r in enumerate(rows, start=1):
        out.append(
            f"Puesto {pos}: {r['name']}, de {r['team']}, "
            f"{r['goals']} goles, {r['assists']} asistencias y {r['saves']} atajadas "
            f"en {r['matches']} partidos."
        )
    return out
