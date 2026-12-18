"""Booth voices: Piper bank, playback on the audio engine, speech history and fallbacks."""

from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
from types import ModuleType, SimpleNamespace
from unittest.mock import MagicMock
import wave

from audiofutbol.domain.match.ports import HeadlessMatchIO
from audiofutbol.engine.audio import AudioEngine
from audiofutbol.engine.config import GameConfig
from audiofutbol.engine.paths import AppPaths
from audiofutbol.engine.tts.piper_voices import (
    MAX_CONSECUTIVE_FAILURES,
    ROLE_VOICES,
    PiperVoiceBank,
)
from audiofutbol.engine.tts.service import SpeechService
from audiofutbol.engine.tts.base import SpeechBackend

REPO = Path(__file__).resolve().parents[1]


def _fake_voices(root: Path, speaker_map: dict[str, int] | None = None) -> None:
    for spec in ROLE_VOICES.values():
        (root / f"{spec.model}.onnx").write_bytes(b"x")
        config = {"speaker_id_map": speaker_map or {}}
        (root / f"{spec.model}.onnx.json").write_text(json.dumps(config), encoding="utf-8")


class _FakePiper:
    """Stands in for the `piper` package: records calls, writes a tiny WAV."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, int | None]] = []
        self.fail = False
        self.loads = 0
        self.probe = None

    def install(self) -> ModuleType:
        outer = self
        module = ModuleType("piper")

        class SynthesisConfig:
            def __init__(self, speaker_id: int | None = None) -> None:
                self.speaker_id = speaker_id

        class PiperVoice:
            @staticmethod
            def load(path: str) -> "PiperVoice":
                outer.loads += 1
                if outer.probe:
                    outer.probe()
                return PiperVoice()

            def synthesize_wav(self, text: str, wav_file: wave.Wave_write, syn_config=None) -> None:
                if outer.probe:
                    outer.probe()
                if outer.fail:
                    raise RuntimeError("boom")
                outer.calls.append((text, getattr(syn_config, "speaker_id", None)))
                wav_file.setnchannels(1)
                wav_file.setsampwidth(2)
                wav_file.setframerate(22050)
                wav_file.writeframes(b"\x01\x00" * 2205)

        module.PiperVoice = PiperVoice  # type: ignore[attr-defined]
        module.SynthesisConfig = SynthesisConfig  # type: ignore[attr-defined]
        sys.modules["piper"] = module
        return module

    def uninstall(self) -> None:
        sys.modules.pop("piper", None)


def test_bank_needs_every_model_file() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        bank = PiperVoiceBank(Path(tmp))
        assert not bank.files_present() and not bank.available()
        assert bank.synthesize("Relator", "Hola") is None
        _fake_voices(Path(tmp))
        assert bank.files_present() and bank.available()


def test_roles_use_the_expected_voices_and_analyst_gets_male_speaker() -> None:
    fake = _FakePiper()
    fake.install()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            _fake_voices(Path(tmp), speaker_map={"M": 7, "F": 9})
            bank = PiperVoiceBank(Path(tmp))
            assert bank.synthesize("Relator", "Buenas noches") is not None
            assert bank.synthesize("Analista", "Gracias") is not None
            assert fake.calls == [("Buenas noches", None), ("Gracias", 7)]
    finally:
        fake.uninstall()


def test_shipped_sharvard_config_maps_male_speaker_to_zero() -> None:
    config = REPO / "voces" / "es_ES-sharvard-medium.onnx.json"
    if not config.is_file():
        return
    mapping = json.loads(config.read_text(encoding="utf-8"))["speaker_id_map"]
    assert mapping["M"] == 0 and mapping["F"] == 1
    assert PiperVoiceBank._speaker_id(config, ROLE_VOICES["Analista"]) == 0


def test_repeated_line_is_cached_and_models_load_once() -> None:
    fake = _FakePiper()
    fake.install()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            _fake_voices(Path(tmp))
            bank = PiperVoiceBank(Path(tmp))
            first = bank.synthesize("Relator", "Hola amigos")
            assert first == bank.synthesize("Relator", "Hola amigos")
            assert len(fake.calls) == 1 and fake.loads == 1
    finally:
        fake.uninstall()


def test_bank_gives_up_after_repeated_failures_so_caller_can_fall_back() -> None:
    fake = _FakePiper()
    fake.install()
    fake.fail = True
    try:
        with tempfile.TemporaryDirectory() as tmp:
            _fake_voices(Path(tmp))
            bank = PiperVoiceBank(Path(tmp))
            for i in range(MAX_CONSECUTIVE_FAILURES):
                assert bank.synthesize("Relator", f"Linea {i}") is None
            assert bank.disabled_reason and not bank.available()
            fake.fail = False
            assert bank.synthesize("Relator", "Otra") is None  # stays off this session
    finally:
        fake.uninstall()


def test_missing_piper_package_falls_back_instead_of_crashing() -> None:
    sys.modules["piper"] = None  # type: ignore[assignment]  # makes `import piper` fail
    try:
        with tempfile.TemporaryDirectory() as tmp:
            _fake_voices(Path(tmp))
            bank = PiperVoiceBank(Path(tmp))
            assert bank.synthesize("Relator", "Hola") is None
    finally:
        sys.modules.pop("piper", None)


def _audio(**cfg: float) -> tuple[AudioEngine, MagicMock]:
    audio = AudioEngine(AppPaths.detect(), GameConfig(**cfg), init_mixer=False)
    audio.ok = True
    audio._pygame = MagicMock()
    channel = MagicMock()
    sound = MagicMock()
    sound.play.return_value = channel
    sound.get_length.return_value = 2.5
    audio._pygame.mixer.Sound.return_value = sound
    return audio, channel


def test_play_voice_uses_booth_volume_and_reports_length() -> None:
    audio, channel = _audio(vol_maestro=0.65, vol_cabina=0.8)
    result = audio.play_voice(b"RIFF....")
    assert result == (channel, 2500)
    left, right = channel.set_volume.call_args[0]
    assert left == right and 0.05 < left < 0.4
    quiet, quiet_channel = _audio(vol_maestro=0.65, vol_cabina=0.2)
    quiet.play_voice(b"RIFF....")
    assert quiet_channel.set_volume.call_args[0][0] < left


def test_play_voice_is_silent_at_zero_volume_and_none_when_mixer_is_off() -> None:
    audio, channel = _audio(vol_cabina=0.0)
    assert audio.play_voice(b"x") == (None, 0)
    channel.set_volume.assert_not_called()
    audio.ok = False
    assert audio.play_voice(b"x") is None


def test_stop_voice_and_busy() -> None:
    audio, channel = _audio()
    audio.play_voice(b"x")
    channel.get_busy.return_value = True
    assert audio.voice_busy()
    audio.stop_voice()
    channel.stop.assert_called_once()
    assert not audio.voice_busy()


class _Backend(SpeechBackend):
    name = "fake"

    def __init__(self) -> None:
        self.spoken: list[str] = []
        self.cancelled = 0

    def is_available(self) -> bool:
        return True

    def speak(self, text: str, interrupt: bool = False) -> bool:
        self.spoken.append(text)
        return True

    def cancel(self) -> None:
        self.cancelled += 1


def test_record_only_keeps_history_without_speaking_and_silence_notifies() -> None:
    backend = _Backend()
    service = SpeechService([backend], braille_enabled=False)
    seen: list[str] = []
    service.add_listener(lambda text, _interrupt: seen.append(text))
    stops: list[int] = []
    service.add_silence_listener(lambda: stops.append(1))
    assert service.record_only("Relator: Buenas noches")
    assert backend.spoken == [] and seen == ["Relator: Buenas noches"]
    assert service.history[-1] == "Relator: Buenas noches"
    service.silence()
    assert stops == [1] and backend.cancelled == 1


def test_headless_io_labels_booth_lines() -> None:
    io = HeadlessMatchIO()
    io.speak_voice("Analista", "Buen partido.")
    assert io.messages == ["Analista: Buen partido."]


def _ctx(wav: bytes | None, *, available: bool = True, played=("chan", 400), skip=None):
    voices = MagicMock()
    voices.available.return_value = available
    voices.synthesize.return_value = wav
    audio = MagicMock()
    audio.play_voice.return_value = played
    audio.voice_busy.return_value = True
    window = MagicMock()
    window.wait_or_skip_action.return_value = skip
    return SimpleNamespace(
        config=GameConfig(cabina=True),
        voices=voices,
        audio=audio,
        speech=MagicMock(),
        window=window,
    )


def test_match_io_plays_voice_records_history_and_waits() -> None:
    from audiofutbol.scenes.match_scene import PygameMatchIO

    ctx = _ctx(b"wav")
    PygameMatchIO(ctx).speak_voice("Relator", "Hola")  # type: ignore[arg-type]
    ctx.audio.play_voice.assert_called_once_with(b"wav")
    ctx.speech.record_only.assert_called_once_with("Relator: Hola")
    ctx.speech.speak.assert_not_called()
    assert ctx.window.wait_or_skip_action.call_count >= 3  # waited in short steps


def test_match_io_space_or_escape_skips_the_line() -> None:
    from audiofutbol.scenes.match_scene import PygameMatchIO

    ctx = _ctx(b"wav", skip="space")
    PygameMatchIO(ctx).speak_voice("Analista", "Largo")  # type: ignore[arg-type]
    ctx.audio.stop_voice.assert_called_once()
    assert ctx.window.wait_or_skip_action.call_count == 1


def test_match_io_falls_back_to_screen_reader_when_voice_is_unavailable() -> None:
    from audiofutbol.scenes.match_scene import PygameMatchIO

    for ctx in (_ctx(None, available=False), _ctx(None), _ctx(b"wav", played=None)):
        PygameMatchIO(ctx).speak_voice("Relator", "Hola")  # type: ignore[arg-type]
        ctx.speech.speak.assert_called_once_with("Relator: Hola")
        ctx.speech.record_only.assert_not_called()


def test_match_io_respects_booth_switch_and_zero_volume() -> None:
    from audiofutbol.scenes.match_scene import PygameMatchIO

    off = _ctx(b"wav")
    off.config = GameConfig(cabina=False)
    PygameMatchIO(off).speak_voice("Relator", "Hola")  # type: ignore[arg-type]
    off.voices.synthesize.assert_not_called()
    mute = _ctx(b"wav", played=(None, 0))
    PygameMatchIO(mute).speak_voice("Relator", "Hola")  # type: ignore[arg-type]
    mute.speech.speak.assert_not_called()  # volume 0 means silence, not a screen reader fallback
    mute.speech.record_only.assert_called_once()


def test_config_clamps_booth_volume() -> None:
    cfg = GameConfig(vol_cabina=5)
    cfg.clamp()
    assert 0.0 <= cfg.vol_cabina <= 1.0
    cfg = GameConfig(vol_cabina="x")  # type: ignore[arg-type]
    cfg.clamp()
    assert cfg.vol_cabina == 0.8
    assert GameConfig().to_dict()["vol_cabina"] == 0.8


def test_engine_uses_voice_channel_and_falls_back_without_it() -> None:
    import random

    from audiofutbol.data.csv_loader import create_generic_team
    from audiofutbol.domain.match.engine import MatchEngine
    from audiofutbol.domain.match.ports import MatchSettings

    def build(io):
        return MatchEngine(
            create_generic_team("A", 70), create_generic_team("B", 70), io=io,
            rng=random.Random(1), auto=False, prematch_menu=False,
            settings=MatchSettings(booth_enabled=True),
        )

    io = MagicMock()
    build(io)._speak_as("Relator", "Hola")
    io.speak_voice.assert_called_once_with("Relator", "Hola")

    class Plain:
        def __init__(self) -> None:
            self.messages: list[str] = []

        def speak(self, text: str, interrupt: bool = False) -> None:
            self.messages.append(text)

    plain = Plain()
    build(plain)._speak_as("Analista", "Hola")
    assert plain.messages == ["Analista: Hola"]


def test_marker_exists_only_while_native_code_runs() -> None:
    fake = _FakePiper()
    fake.install()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            voices, state = Path(tmp) / "voces", Path(tmp) / "logs"
            voices.mkdir()
            _fake_voices(voices)
            marker = state / "voz_en_curso.flag"
            seen: list[bool] = []
            fake.probe = lambda: seen.append(marker.exists())
            bank = PiperVoiceBank(voices, state_dir=state)
            assert bank.synthesize("Relator", "Hola") is not None
            assert seen and all(seen)  # present during load and during synthesis
            assert not marker.exists()  # gone afterwards
    finally:
        fake.uninstall()


def test_leftover_marker_means_the_last_session_crashed_so_voices_turn_off() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        voices, state = Path(tmp) / "voces", Path(tmp) / "logs"
        voices.mkdir()
        state.mkdir()
        _fake_voices(voices)
        (state / "voz_en_curso.flag").write_text("sintetizando como Relator", encoding="utf-8")
        bank = PiperVoiceBank(voices, state_dir=state)
        assert bank.crash_recovered and not bank.available()
        assert bank.synthesize("Relator", "Hola") is None
        assert not (state / "voz_en_curso.flag").exists()
        assert (state / "voces_desactivadas.txt").exists()
        # Stays off on later launches until the user turns the booth back on.
        again = PiperVoiceBank(voices, state_dir=state)
        assert not again.crash_recovered and not again.available()
        again.reset()
        assert again.available() and not (state / "voces_desactivadas.txt").exists()


def test_app_builds_voice_bank_with_logs_as_state_dir(tmp_path: Path) -> None:
    import logging

    from audiofutbol.app import AudioFutbolApp

    logger = logging.getLogger("audiofutbol")
    previous = list(logger.handlers)
    base = tmp_path.resolve()
    (base / "competiciones").mkdir()
    try:
        app = AudioFutbolApp(base_dir=base, headless=True)
        # Compare resolved paths: Windows may report 8.3 short names for the temp folder.
        assert app.voices.voices_dir.resolve() == base / "voces"
        assert app.voices.isolated
        assert app.voices._marker.resolve() == base / "logs" / "voz_en_curso.flag"
        assert not app.voices.available()  # no voices folder in this temporary game
    finally:
        # The app logger is process-wide; release any log file opened in tmp_path.
        for handler in list(logger.handlers):
            if handler not in previous:
                logger.removeHandler(handler)
                handler.close()


def test_piper_only_runs_in_one_worker_thread_never_in_the_caller() -> None:
    import threading

    fake = _FakePiper()
    fake.install()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            _fake_voices(Path(tmp))
            threads: list[str] = []
            fake.probe = lambda: threads.append(threading.current_thread().name)
            bank = PiperVoiceBank(Path(tmp))
            bank.warm_up()
            assert bank.synthesize("Relator", "Uno") is not None
            assert bank.synthesize("Analista", "Dos") is not None
            assert threads and set(threads) == {"piper-worker"}
            assert threading.current_thread().name not in threads
    finally:
        fake.uninstall()


def test_waiting_calls_pump_and_can_be_cancelled() -> None:
    import threading

    fake = _FakePiper()
    fake.install()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            _fake_voices(Path(tmp))
            gate = threading.Event()
            fake.probe = lambda: gate.wait(5)  # keeps the worker busy until released
            bank = PiperVoiceBank(Path(tmp))
            pumped: list[int] = []

            def pump() -> bool:
                pumped.append(1)
                return len(pumped) >= 3  # the user presses Space on the third check

            assert bank.synthesize("Relator", "Largo", pump=pump) is None
            assert len(pumped) == 3
            assert bank.available()  # cancelling is not a failure
            gate.set()
    finally:
        fake.uninstall()


def test_a_stuck_voice_times_out_and_turns_voices_off() -> None:
    import threading

    from audiofutbol.engine.tts import piper_voices

    fake = _FakePiper()
    fake.install()
    gate = threading.Event()
    old = piper_voices.SYNTH_TIMEOUT
    piper_voices.SYNTH_TIMEOUT = 0.3
    try:
        with tempfile.TemporaryDirectory() as tmp:
            _fake_voices(Path(tmp))
            fake.probe = lambda: gate.wait(5)
            bank = PiperVoiceBank(Path(tmp))
            assert bank.synthesize("Relator", "Se cuelga") is None
            assert not bank.available() and "demasiado" in bank.disabled_reason
    finally:
        piper_voices.SYNTH_TIMEOUT = old
        gate.set()
        fake.uninstall()


# ---------------------------------------------------------------- isolated mode
STUB_PIPER = '''
import os, wave

class SynthesisConfig:
    def __init__(self, speaker_id=None):
        self.speaker_id = speaker_id

class PiperVoice:
    @staticmethod
    def load(path):
        return PiperVoice()

    def synthesize_wav(self, text, wav_file, syn_config=None):
        if "CRASH" in text:
            os._exit(139)  # like a segfault: no Python error, the process just dies
        if "print" in text:
            print("noise that must not break the protocol")
        speaker = getattr(syn_config, "speaker_id", None)
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(22050)
        wav_file.writeframes(bytes([255 if speaker is None else speaker, 0]) * 2205)
'''


def _isolated_bank(tmp: str):
    root = Path(tmp)
    stub = root / "stub"
    (stub / "piper").mkdir(parents=True)
    (stub / "piper" / "__init__.py").write_text(STUB_PIPER, encoding="utf-8")
    voices, logs = root / "voces", root / "logs"
    voices.mkdir()
    _fake_voices(voices, speaker_map={"M": 3})
    sys.path.insert(0, str(stub))  # the child inherits the parent's sys.path
    return PiperVoiceBank(voices, state_dir=logs, isolated=True), stub, logs


def test_isolated_voice_process_returns_audio_for_each_role() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        bank, stub, logs = _isolated_bank(tmp)
        try:
            relator = bank.synthesize("Relator", "Hola amigos print")
            analista = bank.synthesize("Analista", "Buenas")
            assert relator is not None and analista is not None
            assert relator[44] == 255  # davefx: single speaker
            assert analista[44] == 3  # sharvard: the male speaker from the config
            assert bank._deaths == 0
        finally:
            bank.close()
            sys.path.remove(str(stub))


def test_a_crash_inside_piper_does_not_take_the_caller_down() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        bank, stub, logs = _isolated_bank(tmp)
        try:
            assert bank.synthesize("Relator", "esto hace CRASH") is None  # child died
            assert bank.available()  # one death: it will try a fresh process
            assert bank.synthesize("Relator", "ahora normal") is not None
            assert bank.synthesize("Relator", "otro CRASH") is None
            assert not bank.available()  # second death: voices off, caller falls back
            assert bank.synthesize("Relator", "ya no") is None
            assert (logs / "piper_worker.log").exists()
        finally:
            bank.close()
            sys.path.remove(str(stub))


def test_a_child_that_cannot_start_is_reported_as_failure() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        bank, stub, logs = _isolated_bank(tmp)
        (stub / "piper" / "__init__.py").write_text("raise RuntimeError('no arranca')\n", encoding="utf-8")
        try:
            assert bank.synthesize("Relator", "Hola") is None
            assert bank.synthesize("Relator", "Hola otra vez") is None
            assert not bank.available()
        finally:
            bank.close()
            sys.path.remove(str(stub))
