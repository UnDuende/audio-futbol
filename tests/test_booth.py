"""Booth (relator and analista): catalogue, score variants, shape changes, integration."""

from __future__ import annotations

import random
from string import Formatter
from types import SimpleNamespace

from audiofutbol.data.csv_loader import create_generic_team
from audiofutbol.domain.match.booth import (
    ROLE_LABELS,
    MatchBooth,
    change_direction,
    classify_scheme,
)
from audiofutbol.domain.match.booth_lines import BOOTH_LINES
from audiofutbol.domain.match.commentary import CommentaryContext
from audiofutbol.domain.match.engine import MatchEngine
from audiofutbol.domain.match.ports import HeadlessMatchIO, MatchSettings

ALLOWED = {
    "equipo", "rival", "estadio", "ciudad", "esquema", "esquema_rival",
    "marcador", "equipo_cambia", "antes", "despues",
}
SITUATIONS = ("gana", "pierde", "empate", "cero", "goleada_favor", "goleada_contra")
DIRECTIONS = ("ataque", "defensa", "medio", "mismo")


class FirstScene(random.Random):
    def choice(self, seq):
        return seq[0]


def _engine(*, booth: bool = True, context=CommentaryContext(stadium="Estadio Azteca", city="Ciudad de México"), seed: int = 21):
    io = HeadlessMatchIO(rng=random.Random(seed + 1))
    engine = MatchEngine(
        create_generic_team("Santos", 75),
        create_generic_team("Vasco da Gama", 75),
        io=io,
        rng=random.Random(seed),
        auto=False,
        prematch_menu=False,
        settings=MatchSettings(turn_seconds=120, booth_enabled=booth),
        commentary_context=context,
    )
    engine.booth.rng = FirstScene()
    return engine, io


def test_catalogue_has_every_moment_and_clean_text() -> None:
    needed = ["saludo", "saludo_final", "segundo_tiempo", "despedida", "alineacion.intro", "cambio.intro"]
    needed += [f"descanso.{s}" for s in SITUATIONS]
    needed += [f"final.{s}" for s in SITUATIONS] + ["final.penales_gana", "final.penales_pierde"]
    needed += [f"alineacion.{who}.{k}" for who in ("equipo", "rival") for k in ("ofensivo", "equilibrado", "defensivo")]
    needed += [f"clima.{k}" for k in ("despejado", "nublado", "lluvia", "viento")]
    needed += [f"cambio.{d}.{k}" for d in DIRECTIONS for k in ("gana", "pierde", "empata")]
    assert set(needed) <= set(BOOTH_LINES)
    for key, scenes in BOOTH_LINES.items():
        assert scenes, key
        for scene in scenes:
            for role, text in scene:
                assert role in ROLE_LABELS
                assert text == text.strip() and text
                assert text.count("¿") == text.count("?")
                assert text.count("¡") == text.count("!")
                for _, field, _, _ in Formatter().parse(text):
                    assert field is None or field in ALLOWED, (key, field)


def test_each_dialogue_alternates_voices_and_final_has_four_turns() -> None:
    for key, scenes in BOOTH_LINES.items():
        for scene in scenes:
            roles = [role for role, _ in scene]
            assert all(a != b for a, b in zip(roles, roles[1:])), key
            if key.startswith("final."):
                assert roles == ["R", "A", "R", "A"], key


def test_classify_scheme_and_change_direction() -> None:
    assert classify_scheme("4-3-3") == "ofensivo"
    assert classify_scheme("5-3-2") == "defensivo"
    assert classify_scheme("4-4-2") == "equilibrado"
    assert change_direction("4-4-2", "4-3-3") == "ataque"
    assert change_direction("4-3-3", "5-3-2") == "defensa"
    assert change_direction("4-3-3", "4-3-3") == "mismo"
    assert change_direction("4-4-2", "4-5-1") == "defensa"
    assert change_direction("4-3-3", "3-4-3") == "ataque"
    assert change_direction("4-3-3", "3-3-3") is None  # ten men: not a tactical choice


def test_situation_by_score() -> None:
    engine, _ = _engine()
    booth = engine.booth
    for goals, team, expected in (
        ([0, 0], 0, "cero"), ([1, 1], 0, "empate"), ([2, 0], 0, "gana"),
        ([4, 1], 0, "goleada_favor"), ([0, 1], 0, "pierde"), ([0, 3], 0, "goleada_contra"),
        ([0, 1], 1, "gana"),
    ):
        engine.state.goals = goals
        assert booth.situation(team) == expected


def test_booth_is_off_by_default_and_without_context() -> None:
    engine, io = _engine(booth=False)
    engine.play()
    assert not any(m.startswith(("Relator:", "Analista:")) for m in io.messages)
    engine, io = _engine(context=None)
    engine.play()
    assert not any(m.startswith(("Relator:", "Analista:")) for m in io.messages)


def test_full_match_has_greeting_pregame_halftime_and_closing() -> None:
    engine, io = _engine()
    engine.play()
    msgs = io.messages
    booth_idx = [i for i, m in enumerate(msgs) if m.startswith(("Relator:", "Analista:"))]
    assert booth_idx
    # The greeting opens the broadcast: relator first, analyst answers right after.
    first = booth_idx[0]
    assert msgs[first].startswith("Relator:") and msgs[first + 1].startswith("Analista:")
    # Pre-game talk comes after the game's own lineup announcement and before kickoff.
    lineup = next(i for i, m in enumerate(msgs) if m.startswith("Tu equipo sale con"))
    assert any(i > lineup for i in booth_idx)
    # Halftime analysis sits between the final-of-first-half and the second-half start.
    half = next(i for i, m in enumerate(msgs) if m == "Final del primer tiempo.")
    second = next(i for i, m in enumerate(msgs) if m == "Comienza el segundo tiempo.")
    assert any(half < i < second for i in booth_idx)
    # Closing conversation and goodbye come after the final whistle line.
    end = next(i for i, m in enumerate(msgs) if m == "¡Final del partido!")
    tail = [i for i in booth_idx if i > end]
    assert len(tail) >= 6  # four-turn dialogue + two-turn goodbye
    assert msgs[tail[-1]].startswith("Analista:")


def test_booth_never_changes_the_match() -> None:
    with_booth, _ = _engine(booth=True)
    without, _ = _engine(booth=False)
    with_booth.play()
    without.play()
    assert with_booth.state.goals == without.state.goals
    assert with_booth.state.fouls == without.state.fouls
    assert with_booth.state.shots == without.state.shots


def test_shape_change_triggers_comment_with_before_and_after() -> None:
    engine, io = _engine()
    st, booth = engine.state, engine.booth
    booth.pregame()
    io.messages.clear()
    st.scheme[0] = "4-3-3" if st.scheme_label(0) != "4-3-3" else "5-3-2"
    st.substitutions_used[0] += 1
    booth.after_changes()
    spoken = [m for m in io.messages if m.startswith(("Relator:", "Analista:"))]
    assert spoken, "a visible tactical change should be commented"
    assert any(st.team_name(0) in m for m in spoken)
    # Same shape and nothing new: silent.
    io.messages.clear()
    booth.after_changes()
    assert not io.messages


def test_scenes_do_not_repeat_until_exhausted() -> None:
    engine, io = _engine()
    booth = MatchBooth(engine.state, engine._speak_as, engine.commentary, rng=random.Random(3))
    heard = []
    total = len(BOOTH_LINES["clima.lluvia"])
    for _ in range(total):
        io.messages.clear()
        assert booth._say("clima.lluvia")
        heard.append(tuple(io.messages))
    assert len(set(heard)) == total
    io.messages.clear()
    assert booth._say("clima.lluvia")  # exhausted: it starts over instead of going silent


def test_scene_with_unknown_stadium_is_skipped_not_invented() -> None:
    engine, io = _engine(context=CommentaryContext(stadium="", city=""))
    engine.state.stadium = ""
    for _ in range(40):
        engine.booth._say("saludo")
    assert not any("{" in m or "}" in m for m in io.messages)
    assert not any(" en , " in m for m in io.messages)
