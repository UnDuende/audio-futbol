"""Copa América host country (Mexico, Brazil or Argentina) and its stadiums."""

from __future__ import annotations

import random

from audiofutbol.data.csv_loader import create_generic_team
from audiofutbol.domain.competitions.copa_america import (
    HOST_COUNTRIES,
    OFFICIAL_FIELD,
    CopaAmerica,
)
from audiofutbol.domain.competitions.factory import deserialize_competition
from audiofutbol.domain.match.ports import MatchSettings

HOST = {
    "pais": "Argentina",
    "estadios": [["La Bombonera", "Buenos Aires"], ["Estadio Monumental", "Buenos Aires"]],
    "final": ["Estadio Monumental", "Buenos Aires"],
}


def _cup(host: dict | None) -> CopaAmerica:
    random.seed(7)
    teams = [create_generic_team(n, 65 + i) for i, n in enumerate(OFFICIAL_FIELD)]
    return CopaAmerica(teams, teams[0], host=host)


def test_host_options_are_mexico_brazil_and_argentina() -> None:
    assert HOST_COUNTRIES == ("México", "Brasil", "Argentina")


def test_no_host_means_no_stadium() -> None:
    cup = _cup(None)
    assert cup.venue_text(0, lambda t: None) is None


def test_hosted_matches_name_stadium_and_final_uses_chosen_one() -> None:
    cup = _cup(HOST)
    text = cup.venue_text(0, lambda t: None)
    assert text is not None and "Argentina" in text and "Buenos Aires" in text
    while cup.phases[cup.phase_idx][1] != "kf":
        cup.simulate_remaining(MatchSettings())
        cup.close_phase()
    assert cup.is_final_match()
    assert cup.venue(0, lambda t: None) == ("Estadio Monumental", "Buenos Aires")


def test_host_survives_save_and_load() -> None:
    cup = _cup(HOST)
    cup.simulate_remaining(MatchSettings())
    cup.close_phase()
    clone = deserialize_competition(cup.to_dict())
    assert isinstance(clone, CopaAmerica)
    assert clone.host == cup.host
    assert clone.venue_text(0, lambda t: None) == cup.venue_text(0, lambda t: None)
    assert _cup(None).to_dict().get("sede") is None
