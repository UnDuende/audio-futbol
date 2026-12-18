"""Library of pre-recorded narrator phrases (relator and analista audio files).

The folder `audios_generados` holds one subfolder per category (`gol`, `por_encima`,
`atajada`...) with WAV, OGG or MP3 files. The folder is scanned directly, so you can
add or replace recordings by dropping files in; `indice.json` is only a reference.
A missing folder or an empty category simply means no phrase is played.
"""

from __future__ import annotations

import logging
from pathlib import Path
import random
import time
from typing import Callable

from audiofutbol.engine.audio import AudioEngine
from audiofutbol.engine.config import GameConfig
from audiofutbol.engine.paths import AppPaths

logger = logging.getLogger("audiofutbol")

PHRASE_EXTENSIONS = frozenset({".wav", ".ogg", ".mp3"})

# These cut whatever phrase is playing: they are the moments that matter most.
HIGH_PRIORITY = frozenset(
    {
        "gol", "golazo", "gol_olimpico", "gol_cabeza", "gol_chilena",
        "gol_penal", "gol_tiro_libre", "autogol", "penal", "tarjeta_roja",
    }
)
# Seconds that must pass before the same category can sound again.
CATEGORY_COOLDOWN = 12.0
# Seconds that must pass after any ordinary phrase before another ordinary one.
GENERAL_GAP = 4.0
# Chance that a phrase is played at all (funny lines should not appear every time).
PLAY_CHANCE: dict[str, float] = {
    "arbitro_no_ve": 0.35,
    "local_pierde": 0.60,
    "atajada": 0.70,
    "desviado": 0.60,
    "palo": 0.80,
    "tarjeta_amarilla": 0.60,
}
# A missed shot sometimes becomes a joke about the player instead.
JOKE_SWAPS: dict[str, tuple[str, float]] = {
    "por_encima": ("broma_jugador", 0.20),
    "desviado": ("broma_jugador", 0.15),
}


class PhraseLibrary:
    """Pick and play pre-recorded phrases without ever touching the match itself."""

    def __init__(
        self,
        paths: AppPaths,
        audio: AudioEngine,
        config: GameConfig,
        rng: random.Random | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.folder = paths.phrases_dir
        self.audio = audio
        self.config = config
        self.rng = rng if rng is not None else random.Random()
        self.clock = clock
        self.categories: dict[str, list[Path]] = {}
        self._last_file: dict[str, Path] = {}
        self._last_played: dict[str, float] = {}
        self._last_any = -1e9
        self.reload()

    def reload(self) -> int:
        """Scan the phrases folder; return how many audio files were found."""
        self.categories = {}
        if not self.folder.is_dir():
            return 0
        try:
            for sub in sorted(self.folder.iterdir()):
                if not sub.is_dir():
                    continue
                files = sorted(
                    f for f in sub.iterdir()
                    if f.is_file() and f.suffix.lower() in PHRASE_EXTENSIONS
                )
                if files:
                    self.categories[sub.name.lower()] = files
        except OSError as exc:
            logger.warning("Could not read phrases folder: %s", exc)
            self.categories = {}
        return sum(len(files) for files in self.categories.values())

    def available(self) -> bool:
        return bool(self.categories)

    def stop(self) -> None:
        self.audio.stop_phrase()

    def play(self, category: str) -> bool:
        """Play one phrase of `category` when allowed; True if it started."""
        if not getattr(self.config, "frases", True) or not self.categories:
            return False
        category = category.lower()
        swap = JOKE_SWAPS.get(category)
        if swap is not None and swap[0] in self.categories and self.rng.random() < swap[1]:
            category = swap[0]
        files = self.categories.get(category)
        if not files:
            return False
        chance = PLAY_CHANCE.get(category, 1.0)
        if chance < 1.0 and self.rng.random() >= chance:
            return False
        now = self.clock()
        high = category in HIGH_PRIORITY
        if not high:
            if now - self._last_any < GENERAL_GAP or self.audio.voice_busy():
                return False
            if now - self._last_played.get(category, -1e9) < CATEGORY_COOLDOWN:
                return False
        last = self._last_file.get(category)
        options = [f for f in files if f != last] or files
        chosen = self.rng.choice(options)
        if not self.audio.play_phrase_file(chosen, interrupt=high):
            return False
        self._last_file[category] = chosen
        self._last_played[category] = now
        if not high:
            self._last_any = now
        return True
