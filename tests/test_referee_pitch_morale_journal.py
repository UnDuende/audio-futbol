"""Referee personality, pitch condition, desperation/confidence and the match journal."""

from __future__ import annotations

from pathlib import Path
import random
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from audiofutbol.data.csv_loader import create_generic_team
from audiofutbol.data.match_journal import MatchJournal
from audiofutbol.domain.match.engine import MatchEngine
from audiofutbol.domain.match.journal import (
    JournalEntry,
    build_entry,
    compute_player_values,
    leader_lines,
    match_mvp_line,
)
from audiofutbol.domain.match.morale import MoodAnnouncer, desperation, play_edge
from audiofutbol.domain.match.officiating import (
    SEVERITIES,
    TEMPERAMENTS,
    RefereeProfile,
    pick_referee,
)
from audiofutbol.domain.match.pitch import PITCH_BY_KEY, pick_pitch
from audiofutbol.domain.match.ports import HeadlessMatchIO, MatchSettings
from audiofutbol.engine.paths import AppPaths


def _engine(seed: int = 1, *, auto: bool = True, **kwargs) -> MatchEngine:
    rng = random.Random(seed)
    return MatchEngine(
        create_generic_team("Brasil", 84),
        create_generic_team("Alemania", 83),
        io=HeadlessMatchIO(rng=random.Random(seed + 1)),
        settings=MatchSettings(turn_seconds=60),
        auto=auto,
        rng=rng,
        **kwargs,
    )


def _set_clock(engine: MatchEngine, progress: float) -> None:
    engine.state.turn = int(engine.state.total_turns * progress)


# ------------------------------------------------------------------ referee
def test_every_referee_profile_describes_itself() -> None:
    for severity in SEVERITIES:
        for temperament in TEMPERAMENTS:
            ref = RefereeProfile(severity, temperament)
            text = ref.announcement()
            assert text.startswith("El árbitro de hoy.")
            assert len(text) > 60 and ref.short_label()


def test_referee_wording_matches_what_the_player_asked_for() -> None:
    assert "tarjetero" in RefereeProfile("tarjetero", "normal").announcement()
    assert "permisivo" in RefereeProfile("permisivo", "normal").announcement()
    assert "no permite reclamos" in RefereeProfile("normal", "autoritario").announcement()
    assert "diálogo" in RefereeProfile("normal", "dialogante").announcement()


def test_strict_referee_cards_more_and_permissive_less() -> None:
    strict_y, strict_r = RefereeProfile("tarjetero").adjust_card_odds(0.30, 0.01)
    normal_y, normal_r = RefereeProfile("normal").adjust_card_odds(0.30, 0.01)
    loose_y, loose_r = RefereeProfile("permisivo").adjust_card_odds(0.30, 0.01)
    assert strict_y > normal_y > loose_y
    assert strict_r > normal_r > loose_r


def test_referee_is_drawn_from_both_axes_and_reproducible() -> None:
    draws = {pick_referee(random.Random(n)).key for n in range(200)}
    assert len(draws) == len(SEVERITIES) * len(TEMPERAMENTS)
    assert pick_referee(random.Random(5)) == pick_referee(random.Random(5))


def test_unknown_referee_trait_is_rejected() -> None:
    with pytest.raises(ValueError):
        RefereeProfile("loco", "normal")


def test_match_announces_referee_and_pitch_at_kickoff() -> None:
    engine = _engine(auto=False, prematch_menu=False)
    engine.state.referee = RefereeProfile("tarjetero", "autoritario")
    engine.state.pitch = PITCH_BY_KEY["malo"]
    engine.play()
    spoken = " ".join(engine.io.messages)
    assert "El árbitro de hoy. Es un árbitro tarjetero" in spoken
    assert "no permite reclamos" in spoken
    assert "muy malas condiciones" in spoken
    assert "Advertencia de lesiones" in spoken


def test_permissive_referee_waves_play_on() -> None:
    engine = _engine()
    engine.state.referee = RefereeProfile("permisivo", "normal")
    waved = 0
    for _ in range(60):
        waved += engine.set_pieces._referee_waves_on("normal", 1, False, 0)
    assert waved >= 8
    assert engine.state.referee_log.advantages == waved
    # Deliberate fouls, edge-of-the-box fouls and penalties are never waved away.
    assert not engine.set_pieces._referee_waves_on("barrida", 1, False, 0)
    assert not engine.set_pieces._referee_waves_on("normal", 3, False, 0)
    assert not engine.set_pieces._referee_waves_on("normal", 2, True, 0)


def test_strict_referee_hands_out_more_cards_than_permissive_over_many_matches() -> None:
    def total_cards(ref: RefereeProfile) -> int:
        total = 0
        for seed in range(12):
            engine = _engine(seed)
            engine.state.referee = ref
            engine.play()
            total += sum(engine.state.yellow_cards) + sum(engine.state.red_cards)
        return total

    assert total_cards(RefereeProfile("tarjetero", "normal")) > total_cards(
        RefereeProfile("permisivo", "normal")
    )


def test_authoritarian_referee_punishes_protests_and_dialoguing_one_calms_them() -> None:
    engine = _engine()
    player = engine.state.xi[0][5]

    engine.state.referee = RefereeProfile("normal", "autoritario")
    engine.state.roll = lambda p: True  # type: ignore[method-assign]
    engine.set_pieces._maybe_protest(0, player, carded=False, aggr=0.0)
    assert engine.state.referee_log.protest_cards == 1
    assert engine.state.cards_log and "protestar" in engine.state.cards_log[-1][2]

    engine = _engine()
    engine.state.referee = RefereeProfile("normal", "dialogante")
    calls = iter([True, False])  # protest happens, but no card
    engine.state.roll = lambda p: next(calls)  # type: ignore[method-assign]
    engine.state.tension = 40.0
    engine.set_pieces._maybe_protest(0, engine.state.xi[0][5], carded=False, aggr=0.0)
    assert engine.state.referee_log.calmed == 1
    assert engine.state.tension < 40.0
    assert not engine.state.cards_log


def test_referee_shortcut_reads_the_profile_and_decisions() -> None:
    engine = _engine()
    engine.state.referee = RefereeProfile("permisivo", "dialogante")
    engine.build_shortcuts()["i"]()
    spoken = engine.io.messages[-1]
    assert spoken.startswith("El árbitro.")
    assert "permisivo" in spoken and "diálogo" in spoken and "amarillas" in spoken


# -------------------------------------------------------------------- pitch
def test_pitch_is_bad_more_often_when_it_rains() -> None:
    def bad_share(weather: str) -> float:
        rng = random.Random(3)
        draws = [pick_pitch(rng, weather).key for _ in range(2000)]
        return draws.count("malo") / len(draws)

    assert bad_share("lluvia") > bad_share("despejado") * 2


def test_bad_pitch_raises_injury_risk_and_has_a_warning() -> None:
    good, ugly = PITCH_BY_KEY["bueno"], PITCH_BY_KEY["malo"]
    assert good.injury_mod == 1.0 and not good.warning and not good.is_risky
    assert ugly.injury_mod > PITCH_BY_KEY["irregular"].injury_mod > 1.0
    assert "lesiones" in ugly.warning and ugly.is_risky


def test_bad_pitch_causes_more_injuries_than_a_good_one() -> None:
    def injuries(key: str) -> int:
        total = 0
        for seed in range(15):
            engine = _engine(seed)
            engine.state.pitch = PITCH_BY_KEY[key]
            result = engine.play()
            total += sum(len(side) for side in result.injuries)
        return total

    assert injuries("malo") > injuries("bueno")


def test_pitch_shortcut_and_tired_player_warning() -> None:
    engine = _engine(auto=False)
    engine.state.pitch = PITCH_BY_KEY["malo"]
    engine.build_shortcuts()["o"]()
    assert "malas condiciones" in engine.io.messages[-1]
    assert "Advertencia de lesiones" in engine.io.messages[-1]

    tired = engine.state.xi[0][4]
    engine.state.fatigue[id(tired)] = 80.0
    engine.state.turn = 12 * engine.state.factor
    engine._warn_tired_on_bad_pitch()
    assert tired.name in engine.io.messages[-1] and "riesgo de lesionarse" in engine.io.messages[-1]


def test_good_pitch_never_warns_about_tired_players() -> None:
    engine = _engine(auto=False)
    engine.state.pitch = PITCH_BY_KEY["bueno"]
    engine.state.fatigue[id(engine.state.xi[0][4])] = 99.0
    engine.state.turn = 12 * engine.state.factor
    before = len(engine.io.messages)
    engine._warn_tired_on_bad_pitch()
    assert len(engine.io.messages) == before


def test_weather_text_no_longer_claims_a_perfect_pitch() -> None:
    from audiofutbol.domain.match.state import WEATHER_PROFILES

    assert not any("césped" in w.announcement for w in WEATHER_PROFILES)


# -------------------------------------------------------------------- morale
def test_trailing_team_grows_desperate_as_the_clock_runs() -> None:
    engine = _engine()
    engine.state.goals = [0, 1]
    levels = []
    for progress in (0.1, 0.4, 0.7, 0.95):
        _set_clock(engine, progress)
        levels.append(desperation(engine.state, 0))
    assert levels[0] == 0.0
    assert levels == sorted(levels) and levels[-1] > 0.6
    assert desperation(engine.state, 1) == 0.0  # the leader is not desperate


def test_bigger_deficit_means_more_desperation() -> None:
    engine = _engine()
    _set_clock(engine, 0.8)
    engine.state.goals = [0, 1]
    one = desperation(engine.state, 0)
    engine.state.goals = [0, 3]
    assert desperation(engine.state, 0) > one


def test_late_deficit_makes_the_side_desperate_and_its_plays_fail_more() -> None:
    engine = _engine()
    engine.state.goals = [0, 1]
    _set_clock(engine, 0.92)
    engine.state.update_moods()
    assert engine.state.mood_state[0] == "desesperado"
    assert play_edge(engine.state, 0) < -0.06
    assert "desesperado" in engine.state.mood_label(0)


def test_leading_team_becomes_confident_and_its_plays_succeed_more() -> None:
    engine = _engine()
    engine.state.goals = [1, 0]
    _set_clock(engine, 0.5)
    engine.state.update_moods()
    assert engine.state.mood_state[0] in ("confiado", "euforico")
    assert play_edge(engine.state, 0) > 0.0
    engine.state.goals = [3, 0]
    engine.state.update_moods()
    assert engine.state.mood_state[0] == "euforico"


def test_level_match_early_stays_calm() -> None:
    engine = _engine()
    _set_clock(engine, 0.1)
    engine.state.update_moods()
    assert engine.state.mood_state == ["sereno", "sereno"]
    assert play_edge(engine.state, 0) == 0.0


def test_desperate_side_commits_more_cards() -> None:
    def cards_for(desperate: bool) -> float:
        total = 0
        for seed in range(40):
            engine = _engine(seed)
            engine.state.referee = RefereeProfile("normal", "normal")
            engine.state.goals = [0, 2] if desperate else [0, 0]
            _set_clock(engine, 0.9 if desperate else 0.1)
            engine.state.update_moods()
            for _ in range(8):
                engine.set_pieces.foul(0, 1, "normal")
            total += engine.state.yellow_cards[0] + engine.state.red_cards[0]
        return total

    assert cards_for(True) > cards_for(False)


def test_mood_announcer_speaks_once_per_change_and_respects_the_cooldown() -> None:
    engine = _engine()
    announcer = MoodAnnouncer()
    engine.state.goals = [0, 1]
    _set_clock(engine, 0.92)
    engine.state.update_moods()
    first = announcer.lines(engine.state)
    assert any("se desespera" in line for line in first)
    assert announcer.lines(engine.state) == []  # nothing new
    assert any("confiado" in line or "eufórico" in line for line in first)  # the rival leads


def test_engine_announces_the_mood_turn_and_highlights_desperation() -> None:
    engine = _engine(auto=False)
    engine.state.goals = [0, 1]
    _set_clock(engine, 0.92)
    engine.state.update_moods()
    engine._announce_moods()
    spoken = " ".join(engine.io.messages)
    assert "se desespera" in spoken
    assert any("se desespera" in text for _m, text in engine.state.highlights)


def test_mood_shortcut_reads_both_teams() -> None:
    engine = _engine()
    engine.state.goals = [0, 2]
    _set_clock(engine, 0.9)
    engine.build_shortcuts()["u"]()
    assert "desesperado" in engine.io.messages[-1]


def test_two_leg_tie_uses_the_aggregate_for_morale() -> None:
    engine = _engine(first_leg=(0, 2), knockout=True)
    engine.state.goals = [0, 0]
    _set_clock(engine, 0.9)
    engine.state.update_moods()
    assert engine.state.mood_state[0] == "desesperado"


# ------------------------------------------------------------------- journal
def _finished_match(seed: int = 4) -> MatchEngine:
    engine = _engine(seed)
    engine.play()
    return engine


def test_player_value_rewards_goals_assists_and_saves_and_punishes_cards() -> None:
    engine = _engine()
    scorer = engine.state.xi[0][-1]
    helper = engine.state.xi[0][-2]
    keeper = engine.state.goalkeeper(1)
    engine.state.scorers.append((0, scorer, 10))
    engine.state.scorers.append((0, scorer, 50))
    engine.state.assist_log.append((0, helper, 10))
    engine.state.record_save(1)
    engine.state.record_save(1)
    engine.state.record_save(1)
    values = {v.name: v for v in compute_player_values(engine.state)}
    assert values[scorer.name].goals == 2 and values[scorer.name].value > values[helper.name].value
    assert values[helper.name].assists == 1
    assert values[keeper.name].saves == 3
    assert engine.state.saves[1] == 3
    ranked = compute_player_values(engine.state)
    assert ranked[0].name == scorer.name
    assert "2 goles" in ranked[0].describe()


def test_red_card_costs_value() -> None:
    engine = _engine()
    player = engine.state.xi[0][-1]
    engine.state.scorers.append((0, player, 5))
    clean = compute_player_values(engine.state)[0].value
    engine.state.cards_log.append((0, player.name, "roja", 60))
    assert compute_player_values(engine.state)[0].value < clean - 2.5


def test_mvp_line_live_and_final() -> None:
    engine = _engine()
    assert "Todavía no" in match_mvp_line([], live=True)
    assert match_mvp_line([]).startswith("No hubo")
    player = engine.state.xi[0][-1]
    engine.state.scorers.append((0, player, 5))
    values = compute_player_values(engine.state)
    assert match_mvp_line(values).startswith(f"Figura del partido: {player.name}")
    assert match_mvp_line(values, live=True).startswith("La figura hasta ahora es")
    engine.build_shortcuts()["j"]()
    assert player.name in engine.io.messages[-1]


def test_full_match_names_a_star_in_recap_and_at_full_time() -> None:
    engine = _engine(auto=False)
    engine.play()
    assert any("Figura del partido" in m or "No hubo una figura" in m for m in engine.io.messages)
    assert any(line.startswith(("Figura del partido", "No hubo una figura")) for line in engine.state.recap_lines())
    assert any(line.startswith("Árbitro:") for line in engine.state.recap_lines())


def test_journal_entry_round_trips_and_reads_aloud() -> None:
    engine = _finished_match()
    entry = build_entry(engine.state, competition="Mundial", date="13 de diciembre de 2026", score="Brasil 1, Alemania 0")
    restored = JournalEntry.from_dict(entry.to_dict())
    assert restored == entry
    lines = entry.lines()
    assert lines[0].startswith("13 de diciembre de 2026. Mundial")
    assert any(line.startswith("Árbitro:") for line in lines)
    assert any(line.startswith("Condiciones: césped") for line in lines)
    assert any(line.startswith("Ánimo al final:") for line in lines)


def test_journal_store_appends_survives_corruption_and_caps_size(tmp_path: Path) -> None:
    journal = MatchJournal(AppPaths.detect(tmp_path))
    assert journal.entries() == []
    engine = _finished_match()
    entry = build_entry(engine.state, competition="Liga MX", date="1 de enero de 2027", score="a")
    assert journal.add(entry) and journal.add(entry)
    assert len(journal.entries()) == 2
    assert not list(journal.path.parent.glob("*.tmp"))

    journal.path.write_text("{no es json", encoding="utf-8")
    assert journal.entries() == []
    assert journal.add(entry) and len(journal.entries()) == 1

    from audiofutbol.data import match_journal

    original = match_journal.MAX_ENTRIES
    match_journal.MAX_ENTRIES = 3
    try:
        for _ in range(6):
            journal.add(entry)
        assert len(journal.entries()) == 3
    finally:
        match_journal.MAX_ENTRIES = original


def test_leaders_add_up_value_over_all_tournaments() -> None:
    def entry(name: str, goals: int, value: float) -> JournalEntry:
        return JournalEntry(
            date="", competition="x", phase="", home="A", away="B", score="",
            players=[{"name": name, "team": "A", "goals": goals, "assists": 0, "saves": 0, "value": value}],
        )

    lines = leader_lines([entry("Messi", 2, 6.0), entry("Messi", 1, 3.0), entry("Pedri", 1, 4.0)])
    assert lines[1].startswith("Puesto 1: Messi") and "3 goles" in lines[1] and "2 partidos" in lines[1]
    assert lines[2].startswith("Puesto 2: Pedri")
    assert leader_lines([]) == []


def test_scene_records_matches_and_reads_them_back(tmp_path: Path) -> None:
    from audiofutbol.scenes import journal_scene

    ctx = SimpleNamespace(paths=AppPaths.detect(tmp_path), ui=MagicMock())
    engine = _finished_match()
    journal_scene.record_match(ctx, engine.state, "Copa América")
    stored = MatchJournal(ctx.paths).entries()
    assert len(stored) == 1 and stored[0].competition == "Copa América"
    assert stored[0].home == "Brasil" and stored[0].score.startswith("Brasil ")

    engine.state.abandoned = True
    journal_scene.record_match(ctx, engine.state, "Copa América")
    assert len(MatchJournal(ctx.paths).entries()) == 1  # abandoned matches are not recorded

    ctx.ui.menu.side_effect = [1, 0, None, 2]  # recent list, first match, back, leave
    journal_scene.run_match_journal(ctx)
    assert ctx.ui.reader.call_args.args[1][0].startswith(stored[0].date)


def test_empty_journal_explains_itself(tmp_path: Path) -> None:
    from audiofutbol.scenes import journal_scene

    ctx = SimpleNamespace(paths=AppPaths.detect(tmp_path), ui=MagicMock())
    journal_scene.run_match_journal(ctx)
    assert "Todavía no hay partidos" in ctx.ui.speak.call_args.args[0]
    ctx.ui.menu.assert_not_called()


def test_competition_labels_and_spoken_date() -> None:
    from datetime import date

    from audiofutbol.domain.competitions.world_cup import WorldCup
    from audiofutbol.scenes.journal_scene import competition_label, spoken_date

    assert spoken_date(date(2026, 12, 13)) == "13 de diciembre de 2026"
    assert competition_label(SimpleNamespace(TITLE="Liga MX")) == "Liga MX"
    assert competition_label(object.__new__(WorldCup)) == "Mundial"
    assert competition_label(object()) == "Partido"
