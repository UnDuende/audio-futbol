#!/usr/bin/env python3
"""Mezcla dos ambientes de estadio en un solo OGG largo y repetible para el juego.

Requiere ffmpeg y ffprobe. Si tienes numpy instalado, busca solo la zona más estable de
cada audio (sin silencios ni rugidos repentinos que parezcan un gol); si no, usa el
minuto indicado con --inicio-a e --inicio-b.

Uso:
    python mezclar_ambientes.py estadio.mp3 hinchada.mp3 --salida tribuna_ambiente_larga.ogg

Opciones útiles:
    --minutos 12          duración del resultado (el juego lo carga entero en memoria:
                          unos 10 MB de RAM por cada minuto)
    --nivel-b -3          cuántos dB por debajo del primero va el segundo
    --volumen -18         sonoridad final en LUFS
    --fundido 5           segundos de fundido para que el bucle no tenga corte
    --inicio-a 2550       segundo donde empieza el primer audio (anula la búsqueda)
    --inicio-b 2040       segundo donde empieza el segundo audio (anula la búsqueda)
    --calidad 5           calidad Vorbis de 0 a 10
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from mezclar_canticos import duracion, ejecutar, hacer_bucle

MARGEN_INICIAL = 120  # segundos que se evitan al principio y al final (introducciones, cortes)

# Un ambiente no debe tapar la voz del narrador ni del lector de pantalla, que viven entre
# 1 y 4 kHz: se rebaja un poco esa zona y se quitan los graves que solo enturbian.
FILTROS_MEZCLA = (
    "highpass=f=60,"
    "equalizer=f=2500:t=q:w=0.8:g=-2.5,"
    "acompressor=threshold=-24dB:ratio=2.5:attack=300:release=1500:makeup=1"
)


def sonoridad(ruta: Path) -> float:
    """Sonoridad integrada en LUFS."""
    texto = ejecutar(["ffmpeg", "-hide_banner", "-i", str(ruta), "-af", "ebur128", "-f", "null", "-"])
    valores = re.findall(r"I:\s+(-?\d+(?:\.\d+)?) LUFS", texto)
    if not valores:
        sys.exit("No pude medir la sonoridad de un audio.")
    return float(valores[-1])


def buscar_inicio(ruta: Path, segundos: float) -> float | None:
    """Segundo donde empieza la ventana más pareja de `segundos`, o None si no hay numpy."""
    try:
        import numpy as np
    except ImportError:
        return None
    crudo = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(ruta), "-ac", "1", "-ar", "8000", "-f", "s16le", "-"],
        capture_output=True,
    ).stdout
    muestras = np.frombuffer(crudo, dtype=np.int16).astype(np.float32) / 32768
    total = len(muestras) // 8000
    ventana = int(segundos)
    if total < ventana + 2 * MARGEN_INICIAL:
        return None
    por_segundo = np.sqrt((muestras[: total * 8000].reshape(total, 8000) ** 2).mean(axis=1)) + 1e-9
    db = 20 * np.log10(por_segundo)
    mediana = float(np.median(db))
    mejor: tuple[float, int] | None = None
    for inicio in range(MARGEN_INICIAL, total - ventana - MARGEN_INICIAL, 30):
        trozo = db[inicio : inicio + ventana]
        suave = np.convolve(trozo, np.ones(5) / 5, mode="valid")
        oscilacion = np.percentile(suave, 95) - np.percentile(suave, 5)
        silencios = int((trozo < mediana - 12).sum())
        rugidos = int((trozo > mediana + 9).sum())
        puntos = oscilacion + 0.3 * silencios + 0.5 * rugidos - 0.15 * (float(np.median(trozo)) - mediana)
        if mejor is None or puntos < mejor[0]:
            mejor = (puntos, inicio)
    return float(mejor[1]) if mejor else None


def extraer(ruta: Path, inicio: float | None, segundos: float, destino: Path, carpeta: Path) -> None:
    """Corta `segundos` desde `inicio` en WAV estéreo. Si el audio es más corto, lo repite."""
    total = duracion(ruta)
    if total >= segundos + 1 and inicio is not None:
        ejecutar([
            "ffmpeg", "-y", "-v", "error", "-ss", f"{inicio:.2f}", "-i", str(ruta),
            "-t", f"{segundos:.2f}", "-ar", "44100", "-ac", "2", str(destino),
        ])
        return
    unidad = carpeta / (destino.stem + "_unidad.wav")
    hacer_bucle(ruta, unidad, min(2.0, total / 4))
    ejecutar([
        "ffmpeg", "-y", "-v", "error", "-stream_loop", "-1", "-i", str(unidad),
        "-t", f"{segundos:.2f}", "-ar", "44100", "-ac", "2", str(destino),
    ])


def main() -> None:
    parser = argparse.ArgumentParser(description="Mezcla dos ambientes en un OGG largo y repetible.")
    parser.add_argument("entrada_a", type=Path, help="primer ambiente (la base, por ejemplo el estadio)")
    parser.add_argument("entrada_b", type=Path, help="segundo ambiente (por ejemplo la hinchada)")
    parser.add_argument("--salida", type=Path, default=Path("tribuna_ambiente_larga.ogg"))
    parser.add_argument("--minutos", type=float, default=12.0)
    parser.add_argument("--nivel-b", type=float, default=-3.0, help="dB del segundo respecto al primero")
    parser.add_argument("--volumen", type=float, default=-18.0, help="sonoridad final en LUFS")
    parser.add_argument("--fundido", type=float, default=5.0, help="segundos de fundido del bucle")
    parser.add_argument("--inicio-a", type=float, help="segundo de inicio del primer audio")
    parser.add_argument("--inicio-b", type=float, help="segundo de inicio del segundo audio")
    parser.add_argument("--calidad", type=int, default=5)
    args = parser.parse_args()

    if shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None:
        sys.exit("No encuentro ffmpeg. Instálalo y vuelve a intentarlo.")
    for ruta in (args.entrada_a, args.entrada_b):
        if not ruta.is_file():
            sys.exit(f"No existe el archivo: {ruta}")

    segundos = args.minutos * 60
    largo = segundos + args.fundido  # el bucle consume `fundido` segundos al unir final y principio

    with tempfile.TemporaryDirectory() as tmp:
        carpeta = Path(tmp)
        partes: list[Path] = []
        for nombre, ruta, inicio in (
            ("a", args.entrada_a, args.inicio_a),
            ("b", args.entrada_b, args.inicio_b),
        ):
            if inicio is None:
                print(f"Buscando la zona más estable de {ruta.name}...")
                inicio = buscar_inicio(ruta, largo)
            print(f"  {ruta.name}: desde el segundo {inicio if inicio is not None else 0:.0f}")
            parte = carpeta / f"{nombre}.wav"
            extraer(ruta, inicio, largo, parte, carpeta)
            partes.append(parte)

        sonoridad_a, sonoridad_b = sonoridad(partes[0]), sonoridad(partes[1])
        # Los dos se igualan en sonoridad; después el segundo se rebaja `nivel_b` dB.
        peso_b = 10 ** ((sonoridad_a - sonoridad_b + args.nivel_b) / 20)
        print(f"Mezclando (el segundo con peso {peso_b:.2f})...")
        mezcla = carpeta / "mezcla.wav"
        ejecutar([
            "ffmpeg", "-y", "-v", "error", "-i", str(partes[0]), "-i", str(partes[1]),
            "-filter_complex",
            f"[0][1]amix=inputs=2:weights=1 {peso_b:.4f}:normalize=0:duration=shortest,"
            f"{FILTROS_MEZCLA},loudnorm=I={args.volumen}:TP=-2:LRA=7",
            "-ar", "44100", str(mezcla),
        ])
        print("Preparando el bucle sin corte...")
        bucle = carpeta / "bucle.wav"
        hacer_bucle(mezcla, bucle, args.fundido)
        ejecutar([
            "ffmpeg", "-y", "-v", "error", "-i", str(bucle),
            "-af", "alimiter=limit=0.89:level=disabled",
            "-ar", "44100", "-c:a", "libvorbis", "-q:a", str(args.calidad), str(args.salida),
        ])
    print(f"Listo: {args.salida}")


if __name__ == "__main__":
    main()
