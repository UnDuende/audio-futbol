"""Shared pytest fixtures."""

from __future__ import annotations

import pytest

from audiofutbol.data.match_journal import MatchJournal
from audiofutbol.engine.paths import AppPaths


@pytest.fixture(autouse=True)
def _isolated_match_journal(tmp_path_factory, monkeypatch):
    """Matches played by tests must never write into the real `saves/` folder."""
    real_saves = AppPaths.detect().saves_dir
    redirect = tmp_path_factory.mktemp("journal")
    original_init = MatchJournal.__init__

    def init(self, paths):
        original_init(self, paths)
        if self.path.parent == real_saves:
            self.path = redirect / self.path.name

    monkeypatch.setattr(MatchJournal, "__init__", init)
