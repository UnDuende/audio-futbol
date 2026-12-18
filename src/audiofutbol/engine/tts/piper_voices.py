"""Offline neural voices (Piper) for the broadcast booth: relator and analista.

Piper is optional. When the `voces` folder or the `piper` package is missing, or a
voice fails repeatedly, `synthesize` returns None and the caller falls back to the
screen reader voice, so the booth never goes silent because of a missing file.
"""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
import io
import json
import logging
import os
from pathlib import Path
import queue
import subprocess
import sys
import threading
import time
from struct import error as struct_error
from typing import Any, Callable
import wave

logger = logging.getLogger("audiofutbol")

MAX_CONSECUTIVE_FAILURES = 3
CACHE_SIZE = 96
# Seconds to wait for one line; the first one also pays for loading the models.
SYNTH_TIMEOUT = 90.0


@dataclass(frozen=True)
class VoiceSpec:
    """Which Piper model and speaker a booth role uses."""

    model: str
    speaker_label: str | None = None  # key of `speaker_id_map` in the model config


# The relator uses the single-speaker davefx model. The analista uses the male
# speaker ("M") of the two-speaker sharvard model.
ROLE_VOICES: dict[str, VoiceSpec] = {
    "Relator": VoiceSpec("es_ES-davefx-medium"),
    "Analista": VoiceSpec("es_ES-sharvard-medium", speaker_label="M"),
}


@dataclass
class _Job:
    """One request for the Piper worker: warm up all voices (role None) or render a line."""

    role: str | None
    text: str = ""
    done: threading.Event = None  # type: ignore[assignment]
    wav: bytes | None = None
    error: str = ""

    def __post_init__(self) -> None:
        self.done = threading.Event()


class PiperVoiceBank:
    """Lazy loader and synthesizer for the booth voices."""

    def __init__(
        self,
        voices_dir: Path,
        roles: dict[str, VoiceSpec] | None = None,
        state_dir: Path | None = None,
        isolated: bool = False,
    ) -> None:
        self.voices_dir = Path(voices_dir)
        # isolated=True runs Piper in a child process: if it crashes, only the child dies.
        self.isolated = isolated
        self._state_dir = Path(state_dir) if state_dir else None
        self._proc: subprocess.Popen[bytes] | None = None
        self._deaths = 0
        self.roles = dict(ROLE_VOICES if roles is None else roles)
        self.disabled_reason: str = ""
        self._lock = threading.Lock()
        self._lock_marker = threading.Lock()
        self._models: dict[str, tuple[Any, int | None]] = {}
        self._failures = 0
        self._cache: OrderedDict[tuple[str, str], bytes] = OrderedDict()
        # Piper (and the espeak phonemizer inside it) is only ever touched by this one
        # worker thread, so it is never used from two threads and the game window
        # keeps answering while a line is being prepared.
        self._jobs: queue.Queue[_Job] = queue.Queue()
        self._worker_thread: threading.Thread | None = None
        self._marker = Path(state_dir) / "voz_en_curso.flag" if state_dir else None
        self._off_file = Path(state_dir) / "voces_desactivadas.txt" if state_dir else None
        self._native_depth = 0
        self.crash_recovered = False
        self._warmed = False
        self._check_previous_session()

    # ------------------------------------------------- crash protection
    def _check_previous_session(self) -> None:
        """Turn the voices off when the last session died inside Piper.

        Piper runs native code; if it kills the process there is no Python error to catch.
        A marker file exists only while native work is running, so finding it at startup
        means the previous run ended there. The game then uses the screen reader voice.
        """
        try:
            if self._marker is not None and self._marker.exists():
                detail = self._marker.read_text(encoding="utf-8", errors="replace").strip()
                self._marker.unlink()
                if self._off_file is not None:
                    self._off_file.write_text(
                        f"El juego se cerro mientras trabajaba la voz: {detail}\n"
                        "Borra este archivo, o apaga y enciende la cabina en Opciones, para volver a intentarlo.\n",
                        encoding="utf-8",
                    )
                self.crash_recovered = True
                logger.error("Previous session ended inside Piper (%s); voices disabled.", detail)
            if self._off_file is not None and self._off_file.exists():
                self.disabled_reason = "desactivadas tras un cierre inesperado"
        except OSError:
            pass

    def reset(self) -> None:
        """Allow the voices again (used when the user turns the booth back on)."""
        self.disabled_reason = ""
        self._failures = 0
        self.crash_recovered = False
        try:
            if self._off_file is not None:
                self._off_file.unlink(missing_ok=True)
        except OSError:
            pass

    @contextmanager
    def _native(self, what: str) -> Iterator[None]:
        """Mark that native Piper code is running so a hard crash can be detected."""
        with self._lock_marker:
            self._native_depth += 1
            if self._native_depth == 1 and self._marker is not None:
                try:
                    self._marker.parent.mkdir(parents=True, exist_ok=True)
                    self._marker.write_text(what, encoding="utf-8")
                except OSError:
                    pass
        try:
            yield
        finally:
            with self._lock_marker:
                self._native_depth -= 1
                if self._native_depth == 0 and self._marker is not None:
                    try:
                        self._marker.unlink(missing_ok=True)
                    except OSError:
                        pass

    # ----------------------------------------------------------------- status
    def _model_path(self, role: str) -> Path:
        return self.voices_dir / f"{self.roles[role].model}.onnx"

    def files_present(self) -> bool:
        """True when every role has its .onnx model and its .json config on disk."""
        return all(
            self._model_path(role).is_file()
            and self._model_path(role).with_suffix(".onnx.json").is_file()
            for role in self.roles
        )

    def available(self) -> bool:
        return not self.disabled_reason and self.files_present()

    # ---------------------------------------------------------------- loading
    @staticmethod
    def _speaker_id(config_path: Path, spec: VoiceSpec) -> int | None:
        if spec.speaker_label is None:
            return None
        try:
            mapping = json.loads(config_path.read_text(encoding="utf-8")).get("speaker_id_map") or {}
        except (OSError, ValueError):
            return 0
        return int(mapping.get(spec.speaker_label, 0))

    def _load(self, role: str) -> tuple[Any, int | None]:
        with self._lock:
            if role in self._models:
                return self._models[role]
            path = self._model_path(role)
            logger.info("Booth voice: loading %s", path.name)
            with self._native(f"cargando {path.name}"):
                from piper import PiperVoice  # imported late: heavy and optional

                voice = PiperVoice.load(str(path))
            speaker = self._speaker_id(path.with_suffix(".onnx.json"), self.roles[role])
            self._models[role] = (voice, speaker)
            logger.info("Booth voice loaded: %s (speaker %s)", path.name, speaker)
            return self._models[role]

    def _ensure_worker(self) -> None:
        with self._lock_marker:
            if self._worker_thread is None or not self._worker_thread.is_alive():
                self._worker_thread = threading.Thread(
                    target=self._work, name="piper-worker", daemon=True
                )
                self._worker_thread.start()

    def warm_up(self) -> None:
        """Ask the worker to load every voice now, so the first line has no delay."""
        if self._warmed or not self.available():
            return
        self._warmed = True
        self._ensure_worker()
        self._jobs.put(_Job(role=None))

    def _work(self) -> None:
        while True:
            job = self._jobs.get()
            try:
                if self.isolated:
                    self._run_isolated(job)
                else:
                    self._run_in_process(job)
            except Exception as exc:
                job.error = f"{type(exc).__name__}: {exc}"
                if job.role is None:
                    self._register_failure(f"No se pudo cargar las voces: {job.error}")
            finally:
                job.done.set()

    def _run_in_process(self, job: _Job) -> None:
        if job.role is None:
            for role in self.roles:
                self._load(role)
            return
        voice, speaker = self._load(job.role)
        logger.info("Booth voice: synthesizing %d characters as %s", len(job.text), job.role)
        with self._native(f"sintetizando como {job.role}"):
            job.wav = self._render(voice, speaker, job.text)
        logger.info("Booth voice: %d bytes of audio ready", len(job.wav))

    # ------------------------------------------------- isolated (child process)
    def _child_command(self) -> list[str]:
        if getattr(sys, "frozen", False):
            return [sys.executable, "--piper-worker", str(self.voices_dir)]
        exe = Path(sys.executable)
        windowless = exe.with_name("python.exe")
        if exe.name.lower() == "pythonw.exe" and windowless.exists():
            exe = windowless  # pythonw has no standard streams of its own
        return [str(exe), "-m", "audiofutbol.engine.tts.piper_worker", str(self.voices_dir)]

    @staticmethod
    def _read_exact(stream: Any, size: int) -> bytes:
        data = b""
        while len(data) < size:
            chunk = stream.read(size - len(data))
            if not chunk:
                raise EOFError("el proceso de voz cerró la conexión")
            data += chunk
        return data

    def _read_frame(self, proc: subprocess.Popen[bytes]) -> tuple[int, bytes]:
        from audiofutbol.engine.tts.piper_worker import HEADER

        kind, size = HEADER.unpack(self._read_exact(proc.stdout, HEADER.size))
        return kind, self._read_exact(proc.stdout, size) if size else b""

    def _spawn_child(self) -> subprocess.Popen[bytes]:
        from audiofutbol.engine.tts.piper_worker import KIND_READY

        stderr: Any = subprocess.DEVNULL
        if self._state_dir is not None:
            try:
                self._state_dir.mkdir(parents=True, exist_ok=True)
                stderr = open(self._state_dir / "piper_worker.log", "ab")
            except OSError:
                stderr = subprocess.DEVNULL
        env = dict(os.environ)
        env["PYTHONPATH"] = os.pathsep.join(p for p in sys.path if p)
        env["PYTHONIOENCODING"] = "utf-8"
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        command = self._child_command()
        logger.info("Booth voice: starting voice process %s", command)
        proc = subprocess.Popen(
            command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=stderr,
            env=env,
            creationflags=flags,
        )
        try:
            kind, data = self._read_frame(proc)
        except (EOFError, OSError, struct_error):
            code = self._reap(proc)
            raise RuntimeError(f"el proceso de voz no arrancó (código {code})") from None
        if kind != KIND_READY:
            self._reap(proc)
            raise RuntimeError(data.decode("utf-8", errors="replace") or "el proceso de voz falló")
        logger.info("Booth voice: voice process ready (pid %s)", proc.pid)
        return proc

    @staticmethod
    def _reap(proc: subprocess.Popen[bytes]) -> int | None:
        try:
            proc.kill()
        except OSError:
            pass
        try:
            return proc.wait(timeout=3)
        except Exception:
            return proc.poll()

    def _child_died(self, proc: subprocess.Popen[bytes]) -> RuntimeError:
        code = self._reap(proc)
        self._proc = None
        self._deaths += 1
        logger.error("Booth voice process died (exit code %s), death %d.", code, self._deaths)
        if self._deaths >= 2:
            self.disabled_reason = "el proceso de voz se cerró dos veces"
        return RuntimeError(f"el proceso de voz se cerró (código {code})")

    def _run_isolated(self, job: _Job) -> None:
        from audiofutbol.engine.tts.piper_worker import KIND_OK

        if self._proc is None or self._proc.poll() is not None:
            try:
                self._proc = self._spawn_child()
            except RuntimeError:
                self._deaths += 1
                if self._deaths >= 2:
                    self.disabled_reason = "el proceso de voz no pudo arrancar"
                raise
        if job.role is None:
            return
        proc = self._proc
        logger.info("Booth voice: synthesizing %d characters as %s", len(job.text), job.role)
        request = json.dumps({"role": job.role, "text": job.text}, ensure_ascii=True)
        try:
            proc.stdin.write(request.encode("ascii") + b"\n")
            proc.stdin.flush()
            kind, data = self._read_frame(proc)
        except (EOFError, OSError, struct_error):
            raise self._child_died(proc) from None
        if kind != KIND_OK:
            raise RuntimeError(data.decode("utf-8", errors="replace"))
        job.wav = data
        logger.info("Booth voice: %d bytes of audio ready", len(data))

    def close(self) -> None:
        """Stop the voice process, if one is running."""
        proc, self._proc = self._proc, None
        if proc is not None:
            self._reap(proc)

    # -------------------------------------------------------------- synthesis
    def _register_failure(self, message: str) -> None:
        self._failures += 1
        logger.warning("Booth voice failure %d: %s", self._failures, message)
        if self._failures >= MAX_CONSECUTIVE_FAILURES:
            self.disabled_reason = message
            logger.error("Booth voices disabled for this session: %s", message)

    def _render(self, voice: Any, speaker: int | None, text: str) -> bytes:
        buffer = io.BytesIO()
        wav_file = wave.open(buffer, "wb")
        try:
            if speaker is None:
                voice.synthesize_wav(text, wav_file)
            else:
                try:
                    from piper import SynthesisConfig
                except ImportError:
                    voice.synthesize_wav(text, wav_file, speaker_id=speaker)
                else:
                    voice.synthesize_wav(
                        text, wav_file, syn_config=SynthesisConfig(speaker_id=speaker)
                    )
        finally:
            try:
                wav_file.close()
            except wave.Error:
                pass  # nothing was written; the caller treats a header-only file as a failure
        return buffer.getvalue()

    def synthesize(
        self,
        role: str,
        text: str,
        pump: Callable[[], bool] | None = None,
    ) -> bytes | None:
        """Return WAV bytes for `text` in the voice of `role`, or None to fall back.

        `pump` is called while waiting (about every 40 ms) so the caller can keep its
        window alive; if it returns True the wait is abandoned and None is returned.
        """
        text = (text or "").strip()
        if not text or role not in self.roles or not self.available():
            return None
        key = (role, text)
        cached = self._cache.get(key)
        if cached is not None:
            self._cache.move_to_end(key)
            return cached
        job = _Job(role=role, text=text)
        self._ensure_worker()
        self._jobs.put(job)
        deadline = time.monotonic() + SYNTH_TIMEOUT
        while not job.done.wait(0.04):
            if pump is not None and pump():
                return None
            if time.monotonic() > deadline:
                self.disabled_reason = "la voz tardo demasiado en responder"
                logger.error("Booth voice timed out after %.0f s; voices disabled.", SYNTH_TIMEOUT)
                return None
        if job.error:
            self._register_failure(job.error)
            return None
        wav = job.wav or b""
        if len(wav) <= 44:  # header only: nothing was synthesized
            self._register_failure("La voz no generó audio.")
            return None
        self._failures = 0
        self._cache[key] = wav
        while len(self._cache) > CACHE_SIZE:
            self._cache.popitem(last=False)
        return wav
