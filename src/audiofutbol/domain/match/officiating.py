"""Referee personality: how many cards and fouls he allows and how he reacts to protests.

Two independent traits combine into one profile:

* severity: ``tarjetero`` (quick with cards), ``normal`` or ``permisivo`` (lets contact go).
* temperament: ``autoritario`` (curt, no protests tolerated), ``normal`` or ``dialogante``
  (flexible, willing to talk to the players).

The profile is pure data plus small helpers so the match engine stays readable.
"""

from __future__ import annotations

from dataclasses import dataclass
import random

SEVERITIES: tuple[str, ...] = ("tarjetero", "normal", "permisivo")
TEMPERAMENTS: tuple[str, ...] = ("autoritario", "normal", "dialogante")

_SEVERITY_WEIGHTS: tuple[int, ...] = (26, 44, 30)
_TEMPERAMENT_WEIGHTS: tuple[int, ...] = (28, 40, 32)

# severity -> (yellow multiplier, red multiplier, advantage/"deja seguir" chance, heat multiplier)
_SEVERITY_EFFECTS: dict[str, tuple[float, float, float, float]] = {
    "tarjetero": (1.45, 1.35, 0.0, 0.90),
    "normal": (1.0, 1.0, 0.05, 1.0),
    "permisivo": (0.62, 0.60, 0.30, 1.18),
}

# temperament -> (chance a protest is punished with a yellow card, tension released by talking)
_TEMPERAMENT_EFFECTS: dict[str, tuple[float, float]] = {
    "autoritario": (0.65, 0.0),
    "normal": (0.20, 1.5),
    "dialogante": (0.05, 6.0),
}

_SEVERITY_TEXT: dict[str, str] = {
    "tarjetero": "Es un árbitro tarjetero: saca la tarjeta con mucha facilidad, así que cuidado con las entradas fuertes.",
    "normal": "Tiene un criterio equilibrado con las faltas y las tarjetas.",
    "permisivo": (
        "Es un árbitro permisivo: deja seguir muchas jugadas y no pita todas las faltas, "
        "así que el partido puede ponerse físico."
    ),
}

_TEMPERAMENT_TEXT: dict[str, str] = {
    "autoritario": (
        "Es poco cordial con los jugadores y no permite reclamos: "
        "quien proteste se arriesga a ver la tarjeta."
    ),
    "normal": "Atiende a los jugadores con normalidad, pero no tolera protestas exageradas.",
    "dialogante": (
        "Es flexible y se presta al diálogo: escucha a los jugadores y suele calmar los ánimos hablando."
    ),
}

_SEVERITY_SHORT: dict[str, str] = {
    "tarjetero": "tarjetero",
    "normal": "de criterio equilibrado",
    "permisivo": "permisivo con las faltas",
}

_TEMPERAMENT_SHORT: dict[str, str] = {
    "autoritario": "poco cordial y no permite reclamos",
    "normal": "de trato normal",
    "dialogante": "flexible y dispuesto al diálogo",
}


@dataclass(frozen=True)
class RefereeProfile:
    """Immutable referee personality (severity + temperament)."""

    severity: str = "normal"
    temperament: str = "normal"

    def __post_init__(self) -> None:
        if self.severity not in SEVERITIES:
            raise ValueError(f"Unknown referee severity: {self.severity!r}")
        if self.temperament not in TEMPERAMENTS:
            raise ValueError(f"Unknown referee temperament: {self.temperament!r}")

    @property
    def key(self) -> str:
        return f"{self.severity}-{self.temperament}"

    @property
    def yellow_mod(self) -> float:
        return _SEVERITY_EFFECTS[self.severity][0]

    @property
    def red_mod(self) -> float:
        return _SEVERITY_EFFECTS[self.severity][1]

    @property
    def advantage_chance(self) -> float:
        """Chance that a contact is waved on instead of whistled."""
        return _SEVERITY_EFFECTS[self.severity][2]

    @property
    def heat_mod(self) -> float:
        """Multiplier on the friction every foul adds to the match."""
        return _SEVERITY_EFFECTS[self.severity][3]

    @property
    def protest_card_chance(self) -> float:
        return _TEMPERAMENT_EFFECTS[self.temperament][0]

    @property
    def calming_effect(self) -> float:
        """Match tension released when the referee talks a protest down."""
        return _TEMPERAMENT_EFFECTS[self.temperament][1]

    def adjust_card_odds(self, yellow: float, red: float) -> tuple[float, float]:
        """Scale base yellow/red probabilities by this referee's severity."""
        return min(0.90, yellow * self.yellow_mod), min(0.16, red * self.red_mod)

    def announcement(self) -> str:
        """Pre-match description of the referee, spoken once at kick-off."""
        return (
            "El árbitro de hoy. "
            f"{_SEVERITY_TEXT[self.severity]} {_TEMPERAMENT_TEXT[self.temperament]}"
        )

    def short_label(self) -> str:
        return f"{_SEVERITY_SHORT[self.severity]}, {_TEMPERAMENT_SHORT[self.temperament]}"


NEUTRAL_REFEREE = RefereeProfile("normal", "normal")


def pick_referee(rng: random.Random) -> RefereeProfile:
    """Draw a referee profile; severity and temperament are chosen independently."""
    severity = rng.choices(SEVERITIES, weights=_SEVERITY_WEIGHTS)[0]
    temperament = rng.choices(TEMPERAMENTS, weights=_TEMPERAMENT_WEIGHTS)[0]
    return RefereeProfile(severity, temperament)


@dataclass
class RefereeLog:
    """Running tally of the referee's decisions, read back with the referee shortcut."""

    advantages: int = 0
    protests: int = 0
    protest_cards: int = 0
    calmed: int = 0

    def summary(self, profile: RefereeProfile, yellows: int, reds: int) -> str:
        parts = [profile.announcement().replace("El árbitro de hoy. ", "")]
        parts.append(
            f"Hasta ahora sacó {yellows} amarillas y {reds} rojas"
            + (f", dejó seguir {self.advantages} jugadas" if self.advantages else "")
            + (f" y sancionó {self.protest_cards} protestas con tarjeta" if self.protest_cards else "")
            + "."
        )
        if self.calmed:
            parts.append(f"Calmó los ánimos hablando con los jugadores {self.calmed} veces.")
        return "El árbitro. " + " ".join(parts)
