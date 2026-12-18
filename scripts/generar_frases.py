"""Generate the pre-recorded narrator phrases with the game's own Piper voices.

Reads `datos/frases_relator.txt` (one `categoria | voz | texto` line per phrase) and
writes one WAV per phrase to `audios_generados/<categoria>/`, plus `indice.json` and
`indice.txt` for reference. Only missing files are created unless `--rehacer` is given.

Usage:
    python scripts/generar_frases.py
    python scripts/generar_frases.py --rehacer
    python scripts/generar_frases.py --solo gol
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import wave

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from audiofutbol.engine.tts.piper_voices import ROLE_VOICES  # noqa: E402

PHRASES_FILE = ROOT / "datos" / "frases_relator.txt"
VOICES_DIR = ROOT / "voces"
OUTPUT_DIR = ROOT / "audios_generados"

ROLE_BY_VOICE = {"relator": "Relator", "analista": "Analista"}

# Longer, livelier delivery for goals and trophies (Piper cannot truly shout).
SETTINGS: dict[str, dict[str, float]] = {
    "gol": {"length_scale": 1.35, "noise_scale": 0.9, "noise_w_scale": 0.9},
    "golazo": {"length_scale": 1.30, "noise_scale": 0.9, "noise_w_scale": 0.9},
    "gol_olimpico": {"length_scale": 1.25, "noise_scale": 0.9, "noise_w_scale": 0.9},
    "gol_cabeza": {"length_scale": 1.25, "noise_scale": 0.9, "noise_w_scale": 0.9},
    "gol_chilena": {"length_scale": 1.25, "noise_scale": 0.9, "noise_w_scale": 0.9},
    "gol_penal": {"length_scale": 1.20, "noise_scale": 0.85, "noise_w_scale": 0.9},
    "gol_tiro_libre": {"length_scale": 1.20, "noise_scale": 0.85, "noise_w_scale": 0.9},
    "trofeo": {"length_scale": 1.15, "noise_scale": 0.85, "noise_w_scale": 0.9},
}


def read_phrases() -> list[tuple[str, str, str]]:
    if not PHRASES_FILE.is_file():
        sys.exit(f"No encuentro {PHRASES_FILE}")
    phrases: list[tuple[str, str, str]] = []
    for number, raw in enumerate(PHRASES_FILE.read_text(encoding="utf-8-sig").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = [part.strip() for part in line.split("|", 2)]
        if len(parts) != 3 or not all(parts):
            print(f"Línea {number} mal escrita, la salto: {line}")
            continue
        category, voice, text = parts[0].lower(), parts[1].lower(), parts[2]
        if voice not in ROLE_BY_VOICE:
            print(f"Línea {number}: la voz debe ser relator o analista. La salto.")
            continue
        phrases.append((category, voice, text))
    return phrases


def load_voices() -> dict[str, tuple[object, int | None]]:
    from piper import PiperVoice

    loaded: dict[str, tuple[object, int | None]] = {}
    for voice, role in ROLE_BY_VOICE.items():
        spec = ROLE_VOICES[role]
        model = VOICES_DIR / f"{spec.model}.onnx"
        config = model.with_suffix(".onnx.json")
        if not model.is_file() or not config.is_file():
            sys.exit(f"Falta la voz {model.name} en la carpeta voces.")
        speaker = None
        if spec.speaker_label is not None:
            mapping = json.loads(config.read_text(encoding="utf-8")).get("speaker_id_map") or {}
            speaker = int(mapping.get(spec.speaker_label, 0))
        loaded[voice] = (PiperVoice.load(str(model)), speaker)
    return loaded


def render(voice: object, speaker: int | None, text: str, target: Path, extra: dict[str, float]) -> bool:
    from piper import SynthesisConfig

    options = dict(extra)
    if speaker is not None:
        options["speaker_id"] = speaker
    target.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(target), "wb") as wav_file:
        voice.synthesize_wav(text, wav_file, syn_config=SynthesisConfig(**options))  # type: ignore[attr-defined]
    return target.is_file() and target.stat().st_size > 1000


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--rehacer", action="store_true", help="vuelve a crear todos los audios")
    parser.add_argument("--solo", default="", help="solo esta categoría, por ejemplo gol")
    args = parser.parse_args()

    phrases = read_phrases()
    if args.solo:
        phrases = [item for item in phrases if item[0] == args.solo.lower()]
    if not phrases:
        print("No hay frases para generar.")
        return 0
    print(f"Frases a procesar: {len(phrases)}")

    voices = None
    counters: dict[str, int] = {}
    index: dict[str, list[dict[str, str]]] = {}
    created = skipped = 0
    errors: list[str] = []

    for position, (category, voice, text) in enumerate(phrases, 1):
        counters[category] = counters.get(category, 0) + 1
        name = f"{category}_{counters[category]:02d}.wav"
        target = OUTPUT_DIR / category / name
        index.setdefault(category, []).append(
            {"archivo": f"{category}/{name}", "voz": voice, "texto": text}
        )
        if target.is_file() and not args.rehacer:
            skipped += 1
            continue
        if voices is None:
            print("Cargando las voces del juego...")
            voices = load_voices()
        print(f"Generando {position} de {len(phrases)}: {name}, voz {voice}")
        model, speaker = voices[voice]
        try:
            if render(model, speaker, text, target, SETTINGS.get(category, {})):
                created += 1
            else:
                errors.append(name)
        except Exception as exc:  # keep going: one bad phrase must not stop the rest
            errors.append(f"{name}: {type(exc).__name__}: {exc}")
            target.unlink(missing_ok=True)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUTPUT_DIR / "indice.json").write_text(
        json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    lines: list[str] = []
    for category, items in index.items():
        lines.append(f"[{category}]")
        lines.extend(f"{item['archivo']} ({item['voz']}): {item['texto']}" for item in items)
        lines.append("")
    (OUTPUT_DIR / "indice.txt").write_text("\n".join(lines), encoding="utf-8")

    print(f"Listo. Audios nuevos: {created}. Ya existían: {skipped}. Con error: {len(errors)}.")
    for error in errors[:5]:
        print(f"Error: {error}")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
