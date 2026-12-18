"""No-console Windows launcher for AudioFútbol (run with pythonw.exe or double-click)."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

if len(sys.argv) > 1 and sys.argv[1] == "--piper-worker":
    # The game starts itself this way to keep Piper in a separate process.
    from audiofutbol.engine.tts.piper_worker import main as piper_worker_main  # noqa: E402

    raise SystemExit(piper_worker_main(sys.argv[2:]))

from audiofutbol.app import run  # noqa: E402

if __name__ == "__main__":
    run()
