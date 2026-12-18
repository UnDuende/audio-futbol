"""Friendly / single knockout match flow."""

from __future__ import annotations

from audiofutbol.domain.match.commentary import CommentaryContext
from audiofutbol.domain.match.engine import MatchEngine
from audiofutbol.domain.models import Team, format_result_text
from audiofutbol.scenes.base import GameContext
from audiofutbol.scenes.customize import choose_neutral_venue, get_club_pool, pick_from
from audiofutbol.scenes.journal_scene import record_match
from audiofutbol.scenes.match_scene import PygameMatchIO


def run_friendly_match(ctx: GameContext) -> None:
    pool = sorted(
        ctx.national_teams + ctx.extra_national_teams, key=lambda t: -t.strength()
    )
    user_team = ctx.ui.choose_team("Elige tu selección", pool)
    if user_team is None:
        return
    rival = ctx.ui.choose_team(
        "Elige a tu rival", pool, exclude=user_team
    )
    if rival is None:
        return
    mode = ctx.ui.menu(
        "Tipo de partido",
        [
            "Amistoso, puede terminar en empate",
            "Eliminatoria, con tiempo extra y penales",
        ],
    )
    if mode is None:
        return

    play_friendly(ctx, user_team, rival, knockout=(mode == 1))


def run_club_friendly_match(ctx: GameContext) -> None:
    """Friendly between any two clubs of the game, at either stadium or on neutral ground."""
    pool = get_club_pool(ctx)
    user_team = pick_from(ctx, "Elige tu club", pool)
    if user_team is None:
        return
    rival = pick_from(ctx, "Elige al club rival", [t for t in pool if t is not user_team])
    if rival is None:
        return
    mode = ctx.ui.menu(
        "Tipo de partido",
        [
            "Amistoso, puede terminar en empate",
            "Eliminatoria, con tiempo extra y penales",
        ],
    )
    if mode is None:
        return
    where = ctx.ui.menu(
        "Dónde se juega",
        [
            f"En el estadio de {user_team.name}",
            f"En el estadio de {rival.name}",
            "En un estadio neutral, eliges el país y el estadio",
        ],
    )
    if where is None:
        return
    venue: tuple[str, str] | None
    home_index: int | None
    if where == 2:
        venue = choose_neutral_venue(ctx)
        if venue is None:
            return
        home_index = None
    else:
        owner = user_team if where == 0 else rival
        venue = ctx.stadiums.venue_for(owner)
        home_index = where
    play_friendly(
        ctx, user_team, rival, knockout=(mode == 1),
        venue=venue, home_index=home_index, title="Amistoso de clubes", club_match=True,
    )


def play_friendly(
    ctx: GameContext,
    user_team: Team,
    rival: Team,
    *,
    knockout: bool = False,
    venue: tuple[str, str] | None = None,
    home_index: int | None = 0,
    title: str = "Amistoso",
    club_match: bool = False,
) -> None:
    """Run a match on independent copies, including when previewing a draft.

    Club friendlies pass their own `venue` (stadium, city) and `home_index` (0 your ground,
    1 the rival's, None neutral); national friendlies keep using the user team's stadium.
    """
    user_team, rival = (Team.from_dict(team.to_dict()) for team in (user_team, rival))
    venue_pair = venue if club_match else ctx.stadiums.venue_for(user_team)
    venue = f"{venue_pair[0]}, ciudad de {venue_pair[1]}" if venue_pair else None
    stadium, city = venue_pair or ("", "")

    ctx.audio.stop_music()
    engine = MatchEngine(
        user_team=user_team,
        rival_team=rival,
        io=PygameMatchIO(ctx),
        settings=ctx.match_settings(),
        knockout=knockout,
        title=title,
        stadium=venue,
        commentary_context=CommentaryContext(
            home_index=home_index if club_match else 0, stadium=stadium, city=city
        ),
    )
    result = engine.play()
    record_match(ctx, engine.state, title)
    ctx.window.update_status("")
    ctx.audio.play_menu_music()

    g0, g1 = result.goals
    if not engine.state.abandoned:
        ctx.ui.recap(engine.state.recap_lines())
    ctx.ui.speak(
        "Resultado final: "
        + format_result_text(user_team, rival, g0, g1, result.penalties)
    )
