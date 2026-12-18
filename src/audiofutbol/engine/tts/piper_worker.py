"""Child process that owns Piper, so a native crash there cannot close the game.

The game starts this module in a separate process and talks to it over pipes:
one JSON line per request on stdin; one binary frame per answer on a private copy of
stdout (1 byte kind, 4 bytes big-endian length, payload). Anything Piper or its native
libraries print to stdout is redirected to stderr, which the game writes to
`logs/piper_worker.log`, together with the Python stack if the process crashes.
"""

from __future__ import annotations

import faulthandler
import json
import logging
import os
from pathlib import Path
import struct
import sys

KIND_READY = 0
KIND_OK = 1
KIND_ERROR = 2
HEADER = struct.Struct(">BI")


def _send(out, kind: int, payload: bytes = b"") -> None:
    out.write(HEADER.pack(kind, len(payload)))
    out.write(payload)
    out.flush()


def main(argv: list[str]) -> int:
    if not argv:
        return 2
    voices_dir = Path(argv[0])
    if sys.stderr is not None:
        faulthandler.enable(file=sys.stderr)
        logging.basicConfig(
            stream=sys.stderr,
            level=logging.INFO,
            format="%(asctime)s [%(levelname)s] piper-worker: %(message)s",
        )
    # Keep a private copy of the pipes; stray prints must never corrupt the protocol.
    inp = os.fdopen(os.dup(0), "rb")
    out = os.fdopen(os.dup(1), "wb")
    if sys.stderr is not None:
        os.dup2(2, 1)
        sys.stdout = sys.stderr

    from audiofutbol.engine.tts.piper_voices import PiperVoiceBank

    bank = PiperVoiceBank(voices_dir)
    try:
        for role in bank.roles:
            bank._load(role)
    except Exception as exc:
        _send(out, KIND_ERROR, f"{type(exc).__name__}: {exc}".encode("utf-8"))
        return 1
    _send(out, KIND_READY)

    while True:
        line = inp.readline()
        if not line:
            return 0  # the game closed the pipe: it is shutting down
        try:
            request = json.loads(line.decode("utf-8"))
            role, text = request["role"], request["text"]
            voice, speaker = bank._load(role)
            wav = bank._render(voice, speaker, text)
            _send(out, KIND_OK, wav)
        except Exception as exc:
            _send(out, KIND_ERROR, f"{type(exc).__name__}: {exc}".encode("utf-8"))


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
