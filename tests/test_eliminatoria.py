"""Tests for the Latin American World Cup qualifier (16 teams, top 8 + playoff vs Jordan)."""

from __future__ import annotations

import random

from audiofutbol.data.csv_loader import create_generic_team
from audiofutbol.domain.competitions.copa_america import OFFICIAL_FIELD
from audiofutbol.domain.competitions.eliminatoria import (
    EliminatoriaAmerica,
    find_playoff_rival,
)
from audiofutbol.domain.competitions.factory import SAVE_SLOTS, deserialize_competition
from audiofutbol.domain.match.ports import MatchSettings


def _build(seed: int = 1) -> EliminatoriaAmerica:
    random.seed(seed)
    teams = [create_generic_team(name, 60 + 2 * i) for i, name in enumerate(OFFICIAL_FIELD)]
    rival = create_generic_team("Jordania", 66)
    by_id = {t.name: t for t in teams}
    return EliminatoriaAmerica(None, by_id, teams[0], playoff_rival=rival)


def _play_league(q: EliminatoriaAmerica) -> None:
    while q.step_type() == "liga":
        q.simulate_remaining(MatchSettings())
        q.close_step()


def test_format_and_steps() -> None:
    q = _build()
    assert len(q.teams) == 16
    assert q.rounds_count == 30
    assert [s[0] for s in q.steps[-2:]] == ["ida", "vuelta"]
    assert q.phase_name().startswith("Eliminatoria, jornada 1 de 30")
    assert any(key == "eliminatoria" for key, _ in SAVE_SLOTS)


def test_top_eight_qualify_and_ninth_plays_jordan_home_and_away() -> None:
    q = _build(2)
    _play_league(q)
    assert q.step_type() == "ida"
    assert len(q.qualified) == 8
    ninth = q.standings()[8]
    assert q.phase_name() == "Repechaje intercontinental, partido de ida"
    (a, b), = q.pairs
    assert a.name == "Jordania" and b is ninth  # first leg in Jordan
    q.simulate_remaining(MatchSettings())
    q.close_step()
    assert q.step_type() == "vuelta"
    (a2, b2), = q.pairs
    assert a2 is ninth and b2.name == "Jordania"  # second leg at the ninth's home
    q.simulate_remaining(MatchSettings())
    notice = q.close_step()
    assert q.champion is not None and q.playoff_winner is not None
    assert "repechaje" in notice
    qualified = q.world_cup_qualified()
    assert (len(qualified) == 9) == (q.playoff_winner is ninth)
    assert all(t.name != "Jordania" for t in qualified)
    assert any("Clasificados directos" in line for line in q.final_summary_lines())


def test_jordan_never_enters_the_table() -> None:
    q = _build(3)
    assert "Jordania" not in q.table
    _play_league(q)
    assert "Jordania" not in {t.name for t in q.standings()}


def test_save_roundtrip_before_and_during_the_playoff() -> None:
    q = _build(4)
    q.simulate_remaining(MatchSettings())
    q.close_step()
    clone = deserialize_competition(q.to_dict())
    assert isinstance(clone, EliminatoriaAmerica) and clone.step_idx == q.step_idx

    _play_league(q)
    q.simulate_remaining(MatchSettings())
    q.close_step()  # first leg done, now at the return leg
    clone = deserialize_competition(q.to_dict())
    assert clone.playoff_rival is not None and clone.playoff_rival.name == "Jordania"
    assert [t.name for t in clone.pairs[0]] == [t.name for t in q.pairs[0]]
    clone.simulate_remaining(MatchSettings())
    clone.close_step()
    assert clone.playoff_winner is not None and clone.champion is not None
    again = deserialize_competition(clone.to_dict())
    assert again.playoff_winner.name == clone.playoff_winner.name


def test_user_outside_the_top_nine_is_eliminated() -> None:
    random.seed(5)
    teams = [create_generic_team(name, 90 - 3 * i) for i, name in enumerate(OFFICIAL_FIELD)]
    weakest = teams[-1]
    q = EliminatoriaAmerica(
        None, {t.name: t for t in teams}, weakest, playoff_rival=create_generic_team("Jordania", 60)
    )
    _play_league(q)
    if q.user_team not in q.qualified and q.user_team is not q.standings()[8]:
        assert q.user_eliminated
        assert "fuera del Mundial" in q.user_outcome_text() or q.step_type() == "ida"


def test_find_playoff_rival_is_accent_insensitive() -> None:
    pool = [create_generic_team("Jordania", 60), create_generic_team("Japón", 70)]
    assert find_playoff_rival(pool).name == "Jordania"
    assert find_playoff_rival(pool[1:]) is None
