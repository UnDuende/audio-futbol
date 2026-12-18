"""Player roles on top of the tactical slots: stopper, libero, pivot, false nine...

A role is an instruction the user gives to one player of the XI. It does not change who
plays where: it tilts the team's attack, midfield and defence ratings by a small amount
(always with a price), so choosing roles is a real tactical decision. Roles belong to a
line (DEF, MED, DEL); a role whose player moves to another line or leaves the pitch
simply stops counting.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PlayerRole:
    key: str
    name: str
    line: str  # DEF, MED or DEL
    summary: str  # what the user hears when choosing it
    att: float = 0.0
    mid: float = 0.0
    dfn: float = 0.0
    min_defenders: int = 0  # the role needs this many defenders in the XI to work fully


PLAYER_ROLES: dict[str, PlayerRole] = {
    role.key: role
    for role in (
        PlayerRole(
            "stopper", "Stopper", "DEF",
            "Central que sale a cortar a los delanteros rivales antes de que reciban. "
            "Gana más duelos, pero deja espacio a su espalda.",
            att=0.0, mid=-0.4, dfn=1.8, min_defenders=2,
        ),
        PlayerRole(
            "libero", "Líbero", "DEF",
            "Defensa libre que barre detrás de la línea y cubre los errores de sus compañeros. "
            "Da mucha seguridad atrás, pero no ayuda en la salida. Necesita al menos tres defensas.",
            att=-0.6, mid=0.0, dfn=2.1, min_defenders=3,
        ),
        PlayerRole(
            "lateral_ofensivo", "Lateral ofensivo", "DEF",
            "Se suma al ataque por la banda. Aporta ofensiva, pero queda a menudo fuera de posición.",
            att=1.0, mid=0.3, dfn=-1.0,
        ),
        PlayerRole(
            "lateral_defensivo", "Lateral defensivo", "DEF",
            "Se queda atrás y cierra su banda. Muy seguro, casi no ayuda en ataque.",
            att=-0.4, mid=0.0, dfn=0.9,
        ),
        PlayerRole(
            "pivote", "Pivote", "MED",
            "Mediocentro que protege la defensa y corta los ataques rivales. Casi no llega al área.",
            att=-0.4, mid=0.4, dfn=1.5,
        ),
        PlayerRole(
            "organizador", "Organizador", "MED",
            "Pide la pelota y reparte el juego. Manda en el medio campo, pero defiende menos.",
            att=0.3, mid=1.7, dfn=-0.6,
        ),
        PlayerRole(
            "enganche", "Enganche", "MED",
            "Juega entre líneas y busca el último pase. Mucho peligro arriba, poco trabajo atrás.",
            att=1.3, mid=0.4, dfn=-0.9,
        ),
        PlayerRole(
            "llegador", "Llegador", "MED",
            "Va y viene de área a área. Aporta en todo, pero se cansa más rápido.",
            att=0.5, mid=1.0, dfn=-0.3,
        ),
        PlayerRole(
            "rematador", "Rematador", "DEL",
            "Delantero de área: vive del gol y casi no baja a ayudar. Mucha definición, poca asociación.",
            att=1.7, mid=-0.8, dfn=0.0,
        ),
        PlayerRole(
            "falso_nueve", "Falso nueve", "DEL",
            "Baja al medio campo a asociarse y arrastra a los centrales. Más juego, menos gol.",
            att=-0.4, mid=1.4, dfn=0.0,
        ),
        PlayerRole(
            "referencia", "Delantero de referencia", "DEL",
            "Boya al frente: recibe de espaldas y baja los balones largos para sus compañeros.",
            att=0.9, mid=0.5, dfn=-0.2,
        ),
    )
}

# Many roles stacked must not break the balance of the match.
ROLE_CAP = 3.0

ROLE_LINE_NAMES = {"DEF": "defensas", "MED": "medios", "DEL": "delanteros"}


def roles_for_line(line: str) -> list[PlayerRole]:
    """Roles that a player of `line` can take, in menu order."""
    return [role for role in PLAYER_ROLES.values() if role.line == line]


def role_name(key: str | None) -> str:
    role = PLAYER_ROLES.get(key or "")
    return role.name if role else "sin rol especial"


def role_effect(role: PlayerRole, defenders: int) -> float:
    """Share of the role that works: roles that need defenders count half without them."""
    if role.min_defenders and defenders < role.min_defenders:
        return 0.5
    return 1.0


def role_profile(assignments: list[tuple[str, str]], defenders: int) -> dict[str, float]:
    """Rating tilt for a team from its (current line, role key) pairs, capped per rating."""
    totals = {"att": 0.0, "mid": 0.0, "dfn": 0.0}
    for line, key in assignments:
        role = PLAYER_ROLES.get(key)
        if role is None or role.line != line:
            continue
        factor = role_effect(role, defenders)
        totals["att"] += role.att * factor
        totals["mid"] += role.mid * factor
        totals["dfn"] += role.dfn * factor
    return {k: max(-ROLE_CAP, min(ROLE_CAP, v)) for k, v in totals.items()}
