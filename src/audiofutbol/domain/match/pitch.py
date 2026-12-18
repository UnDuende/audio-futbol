"""Pitch condition: how good the grass is, how it raises injury risk and the warnings it triggers."""

from __future__ import annotations

from dataclasses import dataclass
import random

# A pitch is "perfect" only in good weather: rain makes bad grass far more likely.
_DRY_WEIGHTS: tuple[int, int, int] = (62, 28, 10)
_RAIN_WEIGHTS: tuple[int, int, int] = (25, 40, 35)


@dataclass(frozen=True)
class PitchProfile:
    """Grass condition with tangible effects on injuries, slips, ball control and tiredness."""

    key: str
    name_es: str
    announcement: str
    injury_mod: float = 1.0
    slip_mod: float = 1.0
    ball_edge: float = 0.0  # subtracted from pass/dribble quality; also helps defenders
    fatigue_mod: float = 1.0
    warning: str = ""

    @property
    def is_risky(self) -> bool:
        return self.injury_mod > 1.0


PITCH_PROFILES: tuple[PitchProfile, ...] = (
    PitchProfile(
        key="bueno",
        name_es="en buenas condiciones",
        announcement="El césped está en buenas condiciones: parejo, bien cuidado y rápido.",
    ),
    PitchProfile(
        key="irregular",
        name_es="irregular",
        announcement=(
            "El césped está irregular, con zonas secas y desparejas. "
            "El balón puede dar botes extraños y cuesta más controlarlo."
        ),
        injury_mod=1.6,
        slip_mod=1.6,
        ball_edge=0.025,
        fatigue_mod=1.06,
        warning="Ojo: con este césped irregular el riesgo de lesiones es mayor de lo normal.",
    ),
    PitchProfile(
        key="malo",
        name_es="en malas condiciones",
        announcement=(
            "El césped está en muy malas condiciones: tiene hoyos y zonas peladas, "
            "y el balón bota de forma impredecible."
        ),
        injury_mod=2.6,
        slip_mod=2.4,
        ball_edge=0.05,
        fatigue_mod=1.15,
        warning=(
            "Advertencia de lesiones: con el campo en mal estado, los jugadores corren un riesgo alto "
            "de lesionarse, sobre todo los más cansados. Conviene cambiar a quienes lleguen fatigados."
        ),
    ),
)

PITCH_BY_KEY: dict[str, PitchProfile] = {p.key: p for p in PITCH_PROFILES}
GOOD_PITCH: PitchProfile = PITCH_BY_KEY["bueno"]

# Fatigue (0..100) above which a tired player is called out on a risky pitch.
TIRED_ON_BAD_PITCH = 55.0


def pick_pitch(rng: random.Random, weather_key: str) -> PitchProfile:
    """Draw the grass condition; heavy rain makes poor pitches much more likely."""
    weights = _RAIN_WEIGHTS if weather_key == "lluvia" else _DRY_WEIGHTS
    return rng.choices(PITCH_PROFILES, weights=weights)[0]


def injury_remark(pitch: PitchProfile) -> str:
    """Extra sentence after an injury when the grass probably contributed."""
    if pitch.key == "malo":
        return " El mal estado del césped no ayuda."
    if pitch.key == "irregular":
        return " El césped irregular pudo influir."
    return ""


def tired_player_warning(pitch: PitchProfile, player_name: str) -> str:
    """Spoken warning about a tired player on a risky pitch."""
    level = "mucho más" if pitch.key == "malo" else "más"
    return (
        f"Cuidado: {player_name} está cansado y, con este césped, tiene {level} riesgo de lesionarse. "
        "Piensa en cambiarlo con la tecla C."
    )
