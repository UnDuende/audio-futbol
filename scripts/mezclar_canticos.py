#!/usr/bin/env python3
"""Mezcla unos cánticos con ambiente de tribuna, los ecualiza y exporta a OGG.

Requiere ffmpeg y ffprobe instalados y accesibles desde la terminal.

Uso básico (genera un murmullo de estadio sintético):
    python mezclar_canticos.py canticos.mp3

Con tu propio ambiente de tribuna (por ejemplo tribuna_ambiente.ogg del juego):
    python mezclar_canticos.py canticos.mp3 --ambiente tribuna_ambiente.ogg

Opciones útiles:
    --salida nombre.ogg       archivo de salida (por defecto <entrada>_tribuna.ogg)
    --nivel-ambiente -11      cuántos dB por debajo de los cánticos va el ambiente
    --volumen -16             sonoridad final en LUFS (más bajo = más suave)
    --calidad 5               calidad Vorbis de 0 a 10
    --sin-eco                 quita el eco de estadio de los cánticos
    --sin-bucle               no prepara el final para repetirse sin corte (por defecto sí)

El resultado queda listo para usarse como ambiente del juego: el final se mezcla con el
principio para que, al repetirse en bucle, no se oiga ningún salto.
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

# Ecualización de los cánticos: limpia graves, quita lo opaco y da presencia a las voces.
EQ_CANTICOS = (
    "highpass=f=110,"
    "equalizer=f=250:t=q:w=1:g=-3,"
    "equalizer=f=1000:t=q:w=1:g=1,"
    "equalizer=f=3000:t=q:w=1:g=3,"
    "equalizer=f=8000:t=h:w=4000:g=1.5,"
    "acompressor=threshold=-20dB:ratio=3:attack=15:release=250:makeup=2"
)
ECO_ESTADIO = "aecho=0.8:0.6:70|140:0.22|0.12"

# Banda del murmullo de multitud, aplicada tanto al ruido sintético como a un ambiente real.
BANDA_MURMULLO = (
    "highpass=f=220,lowpass=f=3400,"
    "equalizer=f=700:t=q:w=1:g=4,"
    "equalizer=f=1800:t=q:w=1:g=2"
)
VAIVEN = "tremolo=f=0.12:d=0.35"
ECO_AMBIENTE = "aecho=0.8:0.5:90|180:0.3|0.2"


def ejecutar(cmd: list[str]) -> str:
    resultado = subprocess.run(cmd, capture_output=True, text=True)
    if resultado.returncode != 0:
        sys.exit(f"Error de ffmpeg:\n{resultado.stderr.strip()}")
    return resultado.stderr


def duracion(ruta: Path) -> float:
    salida = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", str(ruta)],
        capture_output=True, text=True,
    )
    try:
        return float(salida.stdout.strip())
    except ValueError:
        sys.exit(f"No pude leer la duración de {ruta}")


def nivel_medio(ruta: Path) -> float:
    """Volumen medio en dB, medido con volumedetect."""
    texto = ejecutar(["ffmpeg", "-hide_banner", "-i", str(ruta), "-af", "volumedetect", "-f", "null", "-"])
    encontrado = re.search(r"mean_volume:\s*(-?\d+(?:\.\d+)?) dB", texto)
    if not encontrado:
        sys.exit("No pude medir el volumen de un audio.")
    return float(encontrado.group(1))


def canales(ruta: Path) -> int:
    salida = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=channels",
         "-of", "default=nw=1:nk=1", str(ruta)],
        capture_output=True, text=True,
    )
    try:
        return int(salida.stdout.strip())
    except ValueError:
        return 2


def hacer_bucle(entrada: Path, destino: Path, fundido: float) -> None:
    """Deja `entrada` lista para repetirse sin corte: mezcla su final con su principio."""
    total = duracion(entrada)
    fundido = min(fundido, total / 4)
    cola, cabeza = total - fundido, fundido
    # Fundido de potencia constante hecho a mano: el final baja mientras el principio sube.
    grafo = (
        "[0]asplit=3[a][b][c];"
        f"[a]atrim=start={cabeza:.3f}:end={cola:.3f},asetpts=PTS-STARTPTS[medio];"
        f"[b]atrim=start={cola:.3f}:end={total:.3f},asetpts=PTS-STARTPTS,"
        f"afade=t=out:st=0:d={fundido:.3f}:curve=qsin[baja];"
        f"[c]atrim=start=0:end={cabeza:.3f},asetpts=PTS-STARTPTS,"
        f"afade=t=in:st=0:d={fundido:.3f}:curve=qsin[sube];"
        "[baja][sube]amix=inputs=2:normalize=0:duration=longest[union];"
        "[medio][union]concat=n=2:v=0:a=1"
    )
    ejecutar(["ffmpeg", "-y", "-v", "error", "-i", str(entrada), "-filter_complex", grafo, str(destino)])


def preparar_canticos(entrada: Path, destino: Path, eco: bool, limite: float | None) -> None:
    filtros = EQ_CANTICOS + ("," + ECO_ESTADIO if eco else "")
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(entrada)]
    if limite:
        cmd += ["-t", str(limite)]
    ejecutar(cmd + ["-af", filtros, str(destino)])


def preparar_ambiente(ambiente: Path | None, destino: Path, segundos: float) -> None:
    if ambiente is None:
        # Dos canales de ruido rosa independientes dan un murmullo estéreo sin patrón repetido.
        grafo = f"[0][1]amerge=inputs=2,{BANDA_MURMULLO},{VAIVEN},{ECO_AMBIENTE}"
        ejecutar([
            "ffmpeg", "-y", "-v", "error",
            "-f", "lavfi", "-i", f"anoisesrc=d={segundos:.2f}:c=pink:r=44100:a=0.5:seed=11",
            "-f", "lavfi", "-i", f"anoisesrc=d={segundos:.2f}:c=pink:r=44100:a=0.5:seed=22",
            "-filter_complex", grafo, str(destino),
        ])
        return
    # Ambiente real: se vuelve repetible sin corte, se alarga hasta cubrir la duración y,
    # si es mono, se ensancha a estéreo con un retardo mínimo entre canales.
    with tempfile.TemporaryDirectory() as tmp:
        unidad = Path(tmp) / "unidad.wav"
        hacer_bucle(ambiente, unidad, 2.0)
        ensanche = (
            "asplit[a][b];[b]adelay=19[c];[a][c]amerge=inputs=2" if canales(ambiente) == 1 else "anull"
        )
        ejecutar([
            "ffmpeg", "-y", "-v", "error", "-stream_loop", "-1", "-i", str(unidad),
            "-t", f"{segundos:.2f}", "-af", f"highpass=f=80,{ensanche}",
            "-ar", "44100", "-ac", "2", str(destino),
        ])


def main() -> None:
    parser = argparse.ArgumentParser(description="Mezcla cánticos con ambiente de tribuna y exporta a OGG.")
    parser.add_argument("entrada", type=Path, help="audio de cánticos (mp3, wav, ogg...)")
    parser.add_argument("--ambiente", type=Path, help="audio real de ambiente de tribuna (opcional)")
    parser.add_argument("--salida", type=Path, help="archivo OGG de salida")
    parser.add_argument("--nivel-ambiente", type=float, default=-11.0,
                        help="dB por debajo de los cánticos (por defecto -11)")
    parser.add_argument("--volumen", type=float, default=-16.0, help="sonoridad final en LUFS (por defecto -16)")
    parser.add_argument("--calidad", type=int, default=5, help="calidad Vorbis de 0 a 10 (por defecto 5)")
    parser.add_argument("--sin-eco", action="store_true", help="no añadir eco de estadio a los cánticos")
    parser.add_argument("--sin-bucle", action="store_true",
                        help="no preparar el final para repetirse sin corte")
    parser.add_argument("--probar", type=float, metavar="SEGUNDOS",
                        help="procesa solo los primeros segundos, para probar rápido")
    args = parser.parse_args()

    if shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None:
        sys.exit("No encuentro ffmpeg. Instálalo y vuelve a intentarlo.")
    if not args.entrada.is_file():
        sys.exit(f"No existe el archivo: {args.entrada}")
    if args.ambiente is not None and not args.ambiente.is_file():
        sys.exit(f"No existe el archivo de ambiente: {args.ambiente}")

    salida = args.salida or args.entrada.with_name(args.entrada.stem + "_tribuna.ogg")
    segundos = duracion(args.entrada)
    if args.probar:
        segundos = min(segundos, args.probar)

    with tempfile.TemporaryDirectory() as tmp:
        cant, amb = Path(tmp) / "canticos.wav", Path(tmp) / "ambiente.wav"
        print("Ecualizando los cánticos...")
        preparar_canticos(args.entrada, cant, not args.sin_eco, args.probar)
        print("Preparando el ambiente de tribuna...")
        preparar_ambiente(args.ambiente, amb, segundos + 0.2)

        # Peso del ambiente para que quede `nivel_ambiente` dB por debajo de los cánticos.
        diferencia = nivel_medio(cant) - nivel_medio(amb) + args.nivel_ambiente
        peso = 10 ** (diferencia / 20)
        print(f"Mezclando (peso del ambiente {peso:.2f})...")
        mezcla = Path(tmp) / "mezcla.wav"
        ejecutar([
            "ffmpeg", "-y", "-v", "error", "-i", str(cant), "-i", str(amb),
            "-filter_complex",
            f"[0][1]amix=inputs=2:weights=1 {peso:.4f}:normalize=0:duration=first,"
            f"loudnorm=I={args.volumen}:TP=-1.5:LRA=11",
            "-ar", "44100", str(mezcla),
        ])
        final = mezcla
        if not args.sin_bucle:
            print("Preparando el bucle sin corte...")
            final = Path(tmp) / "bucle.wav"
            hacer_bucle(mezcla, final, 4.0)
        ejecutar([
            "ffmpeg", "-y", "-v", "error", "-i", str(final), "-af", "alimiter=limit=0.89:level=disabled",
            "-ar", "44100", "-c:a", "libvorbis", "-q:a", str(args.calidad), str(salida),
        ])
    print(f"Listo: {salida}")


if __name__ == "__main__":
    main()
