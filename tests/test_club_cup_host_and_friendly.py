"""Custom club cup: host country, 3-match groups; and the club friendly."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

from audiofutbol.data.club_pool import build_club_pool, fresh_copy
from audiofutbol.data.hosts import build_host_catalog
from audiofutbol.domain.competitions.club_tournaments import CopaLibertadores, CopaPersonalizada
from audiofutbol.engine.config import GameConfig
from audiofutbol.engine.paths import AppPaths
from audiofutbol.scenes import customize, friendly, league_hub, main_menu
from audiofutbol.scenes.customize import choose_cup_host, choose_neutral_venue

PATHS = AppPaths.detect()
LEAGUE_COUNTRIES = {"México", "Argentina", "España", "Bolivia", "Brasil", "Perú", "Inglaterra"}


def _teams(n: int):
    pool = build_club_pool(PATHS)
    chosen = [fresh_copy(t) for t in pool[:n]]
    by_id = {}
    for k, team in enumerate(chosen):
        team.team_id = f"custom_{k}"
        team.group = None
        by_id[team.team_id] = team
    return chosen, by_id


def _host(country: str = "México") -> dict:
    stadiums = build_host_catalog(PATHS)[country]
    return {"pais": country, "estadios": [list(s) for s in stadiums], "final": list(stadiums[0])}


# --------------------------------------------------------------- host catalogue
def test_hosts_are_exactly_the_countries_where_the_game_has_leagues() -> None:
    catalog = build_host_catalog(PATHS)
    assert LEAGUE_COUNTRIES <= set(catalog)
    assert "Italia" not in catalog and "Estados Unidos" not in catalog  # no league to play there
    for country, stadiums in catalog.items():
        assert stadiums, country
        assert all(name and city for name, city in stadiums)
        assert len({name for name, _ in stadiums}) == len(stadiums)


# ------------------------------------------------------------ 3-match group stage
def test_custom_cup_group_stage_is_one_round_robin_of_three_matches() -> None:
    chosen, by_id = _teams(16)
    cup = CopaPersonalizada(None, by_id, chosen[0])
    assert cup.rounds_count == 3 and len(cup.schedule) == 3
    assert [s for s in cup.steps[:3]] == [("liga", 0), ("liga", 1), ("liga", 2)]
    assert cup.steps[3][0] == "ida"  # knockouts follow right after
    assert cup.phase_name() == "Fase de grupos, jornada 1 de 3"
    met: dict[str, set[str]] = {t.name: set() for t in cup.teams}
    for rnd in cup.schedule:
        assert len(rnd) == 8
        for a, b in rnd:
            assert a.group == b.group and b.name not in met[a.name]
            met[a.name].add(b.name)
            met[b.name].add(a.name)
    assert all(len(rivals) == 3 for rivals in met.values())  # everyone meets the other three once


def test_custom_cup_plays_through_to_a_champion_with_three_group_matches_each() -> None:
    chosen, by_id = _teams(8)
    cup = CopaPersonalizada(None, by_id, chosen[0])
    guard = 0
    while cup.champion is None and guard < 60:
        cup.simulate_remaining()
        cup.close_step()
        guard += 1
    assert cup.champion is not None
    played = {t.name: 0 for t in cup.teams}
    for phase, a, b, *_ in cup.history:
        if phase.startswith("Fase de grupos"):
            played[a.name] += 1
            played[b.name] += 1
    assert set(played.values()) == {3}


def test_other_group_cups_keep_home_and_away_groups() -> None:
    _, by_id = _teams(8)
    cup = CopaLibertadores(None, by_id, list(by_id.values())[0])
    assert cup.rounds_count == 6 and len(cup.schedule) == 6


# ------------------------------------------------------------------ hosted events
def test_hosted_cup_plays_every_group_match_in_host_stadiums_and_the_final_in_the_chosen_one() -> None:
    chosen, by_id = _teams(8)
    host = _host("México")
    names = {s[0] for s in host["estadios"]}
    host["final"] = list(host["estadios"][3])

    def forbidden(team):  # the clubs' own stadiums must not be used at all
        raise AssertionError("hosted events never use the club's own stadium")

    cup = CopaPersonalizada(None, by_id, chosen[0], host=host)
    assert cup.final_venue == tuple(host["final"])
    for step in range(3):
        cup.step_idx = step
        cup._prepare_step()
        venues = [cup.venue(i, forbidden) for i in range(len(cup.pairs))]
        assert all(v[0] in names for v in venues)
        assert len({v for v in venues}) == len(venues)  # different stadiums in the same round
    lines = cup.calendar_lines(forbidden)
    assert lines and all("ciudad de" in line for line in lines if "Descansas" not in line)
    cup.step_idx = len(cup.steps) - 1
    cup._prepare_step() if cup.ties else None
    assert cup.step_type() == "unico"
    assert cup.venue(0, forbidden) == tuple(host["final"])
    assert "campo neutral" in cup.venue_text(0, forbidden)


def test_cup_without_host_keeps_using_the_first_clubs_stadium() -> None:
    chosen, by_id = _teams(8)
    cup = CopaPersonalizada(None, by_id, chosen[0])
    assert cup.host is None
    first = cup.pairs[0][0]
    assert cup.venue(0, lambda t: (t.stadium, t.city)) == (first.stadium, first.city)


def test_host_survives_save_and_old_saves_without_host_still_load() -> None:
    chosen, by_id = _teams(8)
    host = _host("Argentina")
    cup = CopaPersonalizada(None, by_id, chosen[0], host=host)
    cup.simulate_remaining()
    cup.close_step()
    data = cup.to_dict()
    loaded = CopaPersonalizada.from_dict(data)
    assert loaded.host == cup.host and loaded.rounds_count == 3
    assert loaded.final_venue == cup.final_venue and loaded.step_idx == cup.step_idx
    data.pop("sede")
    data["final_venue"] = list(CopaPersonalizada.FINAL_VENUE)
    legacy = CopaPersonalizada.from_dict(data)
    assert legacy.host is None and legacy.final_venue == CopaPersonalizada.FINAL_VENUE
    six = dict(data)  # an older cup saved with double round-robin groups keeps its 6 rounds
    six["rounds_count"] = 6
    assert CopaPersonalizada.from_dict(six).rounds_count == 6


# ----------------------------------------------------------------- scene helpers
class _UI:
    def __init__(self, answers):
        self.answers = list(answers)
        self.menus: list[tuple[str, list[str]]] = []
        self.said: list[str] = []

    def menu(self, title, labels, *args, **kwargs):
        self.menus.append((title, list(labels)))
        return self.answers.pop(0) if self.answers else None

    def speak(self, text, interrupt=False):
        self.said.append(text)

    def choose_team(self, title, teams, exclude=None):
        pool = [t for t in teams if t is not exclude]
        self.menus.append((title, [t.name for t in pool]))
        answer = self.answers.pop(0) if self.answers else None
        return None if answer is None else pool[answer]


def _ctx(answers):
    return SimpleNamespace(
        ui=_UI(answers), paths=PATHS, audio=MagicMock(), config=GameConfig(),
        stadiums=SimpleNamespace(venue_for=lambda t: (t.stadium, t.city) if t.stadium else None),
    )


def test_host_menu_lists_countries_with_stadium_counts_then_only_stadium_names() -> None:
    ctx = _ctx([0, 1])
    host = choose_cup_host(ctx)
    country_menu, stadium_menu = ctx.ui.menus
    assert country_menu[0].startswith("Sede del evento")
    assert any(label.startswith("México, ") and "estadios" in label for label in country_menu[1])
    assert country_menu[1][-1].startswith("Sin sede")
    catalog = build_host_catalog(PATHS)
    first_country = list(catalog)[0]
    assert stadium_menu[1][:-1] == [name for name, _ in catalog[first_country]]  # names only
    assert stadium_menu[1][-1] == "Elegir uno al azar"
    assert host["pais"] == first_country and host["final"] == list(catalog[first_country][1])


def test_host_menu_can_be_skipped_or_cancelled() -> None:
    count = len(build_host_catalog(PATHS))
    assert choose_cup_host(_ctx([count])) == {}  # "Sin sede"
    assert choose_cup_host(_ctx([None])) is False  # Escape cancels the whole creation


def test_choosing_the_host_comes_before_adding_any_club(monkeypatch=None) -> None:
    captured = {}
    original = (league_hub.run_league_hub, league_hub._announce_first_match)
    league_hub.run_league_hub = lambda ctx, tournament: captured.setdefault("t", tournament)
    league_hub._announce_first_match = lambda ctx, tournament: None
    try:
        # country 0, stadium 0, 8 clubs, "Completar con los mejores", "Empezar el torneo", my club
        ctx = _ctx([0, 0, 0, 2, 5, 0])
        league_hub.start_custom_cup(ctx)
    finally:
        league_hub.run_league_hub, league_hub._announce_first_match = original
    titles = [t for t, _ in ctx.ui.menus]
    assert titles[0].startswith("Sede del evento")
    assert titles.index(next(t for t in titles if t.startswith("Participantes"))) > 1
    cup = captured["t"]
    assert isinstance(cup, CopaPersonalizada) and cup.host and cup.rounds_count == 3
    assert any("3 partidos" in line for line in ctx.ui.said)


# --------------------------------------------------------------- club friendly
def test_club_friendly_is_in_the_new_game_menu() -> None:
    ctx = SimpleNamespace(
        ui=_UI([0, None, 5]), audio=MagicMock(), config=GameConfig(),
        national_teams=[], loaded_from_csv=True, window=MagicMock(),
    )
    original = main_menu.check_updates_on_startup_if_ready
    main_menu.check_updates_on_startup_if_ready = lambda c: None
    try:
        main_menu.MainMenuScene().run(ctx)  # "Nuevo juego", back, "Salir"
    finally:
        main_menu.check_updates_on_startup_if_ready = original
    new_game = next(labels for title, labels in ctx.ui.menus if title.startswith("Nuevo juego"))
    assert "Partido amistoso" in new_game
    assert new_game[new_game.index("Partido amistoso") + 1] == "Amistoso de clubes"


def _run_club_friendly(where: int, extra=()):
    calls = {}
    original = friendly.play_friendly
    friendly.play_friendly = lambda ctx, a, b, **kw: calls.update(a=a, b=b, **kw)
    try:
        # country menu, my club, country menu, rival club, "amistoso", venue choice
        ctx = _ctx([1, 0, 1, 0, 0, where, *extra])
        friendly.run_club_friendly_match(ctx)
    finally:
        friendly.play_friendly = original
    return ctx, calls


def test_club_friendly_in_your_stadium_or_the_rivals() -> None:
    ctx, calls = _run_club_friendly(0)
    assert calls["a"] is not calls["b"] and calls["knockout"] is False
    assert calls["home_index"] == 0 and calls["club_match"] is True
    assert calls["venue"] == (calls["a"].stadium, calls["a"].city)
    assert calls["title"] == "Amistoso de clubes"
    where_menu = next(labels for title, labels in ctx.ui.menus if title == "Dónde se juega")
    assert where_menu[0].endswith(calls["a"].name) and where_menu[1].endswith(calls["b"].name)
    _, calls = _run_club_friendly(1)
    assert calls["home_index"] == 1 and calls["venue"] == (calls["b"].stadium, calls["b"].city)


def test_club_friendly_on_neutral_ground_asks_country_then_stadium() -> None:
    catalog = build_host_catalog(PATHS)
    first = list(catalog)[0]
    ctx, calls = _run_club_friendly(2, extra=(0, 2))
    assert calls["home_index"] is None and calls["venue"] == catalog[first][2]
    neutral = [t for t, _ in ctx.ui.menus if t.startswith("Estadio neutral") or t.startswith(f"Estadio en {first}")]
    assert len(neutral) == 2


def test_club_friendly_can_be_cancelled_at_any_step() -> None:
    for answers in ([None], [1, None], [1, 0, 1, 0, None], [1, 0, 1, 0, 0, None]):
        calls = {}
        original = friendly.play_friendly
        friendly.play_friendly = lambda *a, **k: calls.update(played=True)
        try:
            friendly.run_club_friendly_match(_ctx(answers))
        finally:
            friendly.play_friendly = original
        assert not calls


def test_play_friendly_keeps_national_friendlies_unchanged_and_uses_club_venue() -> None:
    from audiofutbol.domain.match import engine as engine_module

    seen = {}

    class FakeEngine:
        def __init__(self, **kw):
            seen.update(kw)
            self.state = SimpleNamespace(abandoned=True, recap_lines=lambda: [])

        def play(self):
            return SimpleNamespace(goals=(1, 0), penalties=None)

    original = friendly.MatchEngine
    friendly.MatchEngine = FakeEngine
    try:
        chosen, _ = _teams(2)
        ctx = _ctx([])
        ctx.audio = MagicMock()
        ctx.window = MagicMock()
        ctx.match_settings = lambda: None
        friendly.play_friendly(
            ctx, chosen[0], chosen[1], venue=("Estadio Prueba", "Villa"), home_index=None,
            title="Amistoso de clubes", club_match=True,
        )
        assert seen["stadium"] == "Estadio Prueba, ciudad de Villa"
        assert seen["title"] == "Amistoso de clubes"
        assert seen["commentary_context"].home_index is None
        friendly.play_friendly(ctx, chosen[0], chosen[1])  # national path: old behaviour
        assert seen["title"] == "Amistoso" and seen["commentary_context"].home_index == 0
    finally:
        friendly.MatchEngine = original
