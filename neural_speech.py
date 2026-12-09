"""Opt-in Microsoft Neural TTS engine and MP3/WAV audiobook exporter."""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
import json
import os
from pathlib import Path
import subprocess
import tempfile

from PySide6.QtCore import QLocale, QObject, QThread, QUrl, Signal
from PySide6.QtTextToSpeech import QTextToSpeech

from speech_languages import (
    LOCALES,
    default_neural_voice,
    detect_speech_language,
    neural_voices_for_language,
    normalize_language,
)
from speech_prosody import speech_units


@dataclass(frozen=True)
class NeuralVoice:
    """QTextToSpeech.voice()-compatible metadata holder for neural voices."""

    voice_id: str
    display_label: str

    def name(self) -> str:
        return self.voice_id


def rate_to_edge_str(rate: float) -> str:
    """Convert normalized Qt rate (-1.0..1.0) into an edge-tts rate percentage string."""
    pct = int(round(max(-0.5, min(1.0, float(rate))) * 100))
    return f"+{pct}%" if pct >= 0 else f"{pct}%"


def volume_to_edge_str(volume: float) -> str:
    """Convert normalized Qt volume (0.0..1.0) into an edge-tts volume percentage string."""
    pct = int(round((max(0.0, min(1.0, float(volume))) - 1.0) * 100))
    return f"+{pct}%" if pct >= 0 else f"{pct}%"


def synthesize_neural_chunk(
    text: str,
    voice: str,
    rate: str = "+0%",
    volume: str = "+0%",
    out_path: str | Path = "",
) -> Path:
    """Synthesize ``text`` to an MP3 file via ``edge_tts`` in an isolated asyncio loop."""
    if not str(text or "").strip():
        raise ValueError("Seslendirilecek metin boş.")
    import edge_tts

    if out_path:
        target = Path(out_path)
    else:
        fd, name = tempfile.mkstemp(prefix="quantoria_tts_", suffix=".mp3")
        os.close(fd)
        target = Path(name)
    target.parent.mkdir(parents=True, exist_ok=True)

    async def _run():
        comm = edge_tts.Communicate(text=text, voice=voice, rate=rate, volume=volume)
        await comm.save(str(target))

    loop = asyncio.new_event_loop()
    try:
        loop.run_until_complete(_run())
    except BaseException:
        if not out_path:
            target.unlink(missing_ok=True)
        raise
    finally:
        loop.close()
    return target


class _SynthesisWorker(QThread):
    finished_synthesis = Signal(int, str, str)

    def __init__(self, generation: int, text: str, voice: str, rate_str: str, out_path: str, synthesizer):
        super().__init__()
        self._generation = generation
        self._text = text
        self._voice = voice
        self._rate_str = rate_str
        self._out_path = out_path
        self._synthesizer = synthesizer

    def run(self):
        try:
            result = self._synthesizer(
                self._text,
                self._voice,
                rate=self._rate_str,
                volume="+0%",
                out_path=self._out_path,
            )
            self.finished_synthesis.emit(self._generation, str(result or self._out_path), "")
        except Exception as exc:
            try:
                Path(self._out_path).unlink(missing_ok=True)
            except OSError:
                pass
            self.finished_synthesis.emit(self._generation, "", str(exc) or exc.__class__.__name__)


class NeuralSpeechEngine(QObject):
    """Async QTextToSpeech-compatible wrapper using Edge Neural TTS + QtMultimedia."""

    stateChanged = Signal(object)
    errorOccurred = Signal(object, str)

    def __init__(self, parent=None, synthesizer=None, player_factory=None):
        super().__init__(parent)
        self._synthesizer = synthesizer or synthesize_neural_chunk
        self._player_factory = player_factory
        self._state = QTextToSpeech.State.Ready
        self._error_string = ""
        self._rate = 0.0
        self._volume = 0.8
        self._language = "tr"
        self._voice = ""
        self._generation = 0
        self._pause_requested = False
        self._temp_file: str | None = None
        self._player = None
        self._audio_output = None
        self._worker: _SynthesisWorker | None = None
        self._workers: set[_SynthesisWorker] = set()
        self._prefetch_cache: dict[tuple[str, str, str], str] = {}
        self._prefetch_inflight: set[tuple[str, str, str]] = set()

    def state(self):
        return self._state

    def errorString(self) -> str:
        return self._error_string

    def setRate(self, rate: float):
        self._rate = max(-1.0, min(1.0, float(rate)))

    def setVolume(self, volume: float):
        self._volume = max(0.0, min(1.0, float(volume)))
        if self._audio_output is not None and hasattr(self._audio_output, "setVolume"):
            self._audio_output.setVolume(self._volume)

    def setLocale(self, locale):
        name = locale.name() if hasattr(locale, "name") else str(locale or "")
        norm = normalize_language(name)
        if norm:
            self._language = norm

    def setVoice(self, voice):
        name = voice.name() if hasattr(voice, "name") else str(voice or "")
        self._voice = name.strip()

    def availableLocales(self):
        return [QLocale(loc) for loc in LOCALES.values()]

    def availableVoices(self):
        return [NeuralVoice(vid, label) for vid, label in neural_voices_for_language(self._language)]

    def _set_state(self, new_state):
        if self._state != new_state:
            self._state = new_state
            self.stateChanged.emit(new_state)

    def _ensure_player(self):
        if self._player is not None:
            return self._player
        if self._player_factory is not None:
            self._player = self._player_factory()
        else:
            from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer

            self._audio_output = QAudioOutput(self)
            self._audio_output.setVolume(self._volume)
            player = QMediaPlayer(self)
            player.setAudioOutput(self._audio_output)
            self._player = player
        if hasattr(self._player, "mediaStatusChanged"):
            self._player.mediaStatusChanged.connect(self._on_media_status)
        if hasattr(self._player, "errorOccurred"):
            self._player.errorOccurred.connect(self._on_player_error)
        return self._player

    def _release_audio_file(self):
        if self._player is not None:
            try:
                self._player.stop()
            except Exception:
                pass
            if hasattr(self._player, "setSource"):
                try:
                    self._player.setSource(QUrl())
                except Exception:
                    pass
        if self._temp_file:
            try:
                Path(self._temp_file).unlink(missing_ok=True)
            except OSError:
                pass
            self._temp_file = None

    def _clear_prefetch_cache(self):
        for path in self._prefetch_cache.values():
            try:
                Path(path).unlink(missing_ok=True)
            except OSError:
                pass
        self._prefetch_cache.clear()
        self._prefetch_inflight.clear()

    def prefetch(self, text: str):
        """Pre-synthesize upcoming sentence in background so transitions are gapless."""
        clean = str(text or "").strip()
        if not clean:
            return
        voice_id = self._voice or default_neural_voice(self._language)
        rate_str = rate_to_edge_str(self._rate)
        key = (voice_id, rate_str, clean)
        if key in self._prefetch_cache or key in self._prefetch_inflight:
            return
        while len(self._prefetch_cache) >= 3:
            old_key = next(iter(self._prefetch_cache))
            old_path = self._prefetch_cache.pop(old_key)
            try:
                Path(old_path).unlink(missing_ok=True)
            except OSError:
                pass
        fd, tmp_path = tempfile.mkstemp(prefix="quantoria_prefetch_", suffix=".mp3")
        os.close(fd)
        self._prefetch_inflight.add(key)
        worker = _SynthesisWorker(0, clean, voice_id, rate_str, tmp_path, self._synthesizer)
        self._workers.add(worker)
        worker.finished_synthesis.connect(
            lambda _gen, path, err, k=key: self._on_prefetched(k, path, err)
        )
        worker.finished.connect(lambda w=worker: self._workers.discard(w))
        worker.finished.connect(worker.deleteLater)
        worker.start()

    def _on_prefetched(self, key: tuple[str, str, str], audio_path: str, error_msg: str):
        pending = key in self._prefetch_inflight
        self._prefetch_inflight.discard(key)
        if not pending or error_msg or not audio_path or not Path(audio_path).exists():
            if audio_path:
                try:
                    Path(audio_path).unlink(missing_ok=True)
                except OSError:
                    pass
            return
        self._prefetch_cache[key] = audio_path

    def say(self, text: str):
        clean = str(text or "").strip()
        if not clean:
            self._set_state(QTextToSpeech.State.Ready)
            return
        self._generation += 1
        generation = self._generation
        self._pause_requested = False
        self._error_string = ""
        self._release_audio_file()

        voice_id = self._voice or default_neural_voice(self._language)
        rate_str = rate_to_edge_str(self._rate)
        key = (voice_id, rate_str, clean)
        cached_path = self._prefetch_cache.pop(key, None)
        if cached_path and Path(cached_path).exists():
            self._set_state(QTextToSpeech.State.Speaking)
            self._temp_file = cached_path
            player = self._ensure_player()
            if self._audio_output is not None and hasattr(self._audio_output, "setVolume"):
                self._audio_output.setVolume(self._volume)
            player.setSource(QUrl.fromLocalFile(cached_path))
            if self._pause_requested:
                self._set_state(QTextToSpeech.State.Paused)
                return
            player.play()
            return

        fd, tmp_path = tempfile.mkstemp(prefix="quantoria_neural_", suffix=".mp3")
        os.close(fd)

        self._set_state(QTextToSpeech.State.Speaking)
        worker = _SynthesisWorker(generation, clean, voice_id, rate_str, tmp_path, self._synthesizer)
        self._worker = worker
        self._workers.add(worker)
        worker.finished_synthesis.connect(self._on_synthesized)
        worker.finished.connect(lambda w=worker: self._workers.discard(w))
        worker.finished.connect(worker.deleteLater)
        worker.start()

    def _on_synthesized(self, generation: int, audio_path: str, error_msg: str):
        if generation != self._generation:
            if audio_path:
                try:
                    Path(audio_path).unlink(missing_ok=True)
                except OSError:
                    pass
            return
        if error_msg or not audio_path:
            self._error_string = error_msg or "Nöral ses sentezlenemedi."
            self._set_state(QTextToSpeech.State.Error)
            self.errorOccurred.emit(QTextToSpeech.ErrorReason.Synthesis, self._error_string)
            return
        self._temp_file = audio_path
        player = self._ensure_player()
        if self._audio_output is not None and hasattr(self._audio_output, "setVolume"):
            self._audio_output.setVolume(self._volume)
        player.setSource(QUrl.fromLocalFile(audio_path))
        if self._pause_requested:
            self._set_state(QTextToSpeech.State.Paused)
            return
        player.play()

    def _on_media_status(self, status):
        from PySide6.QtMultimedia import QMediaPlayer

        if status == QMediaPlayer.MediaStatus.EndOfMedia:
            self._release_audio_file()
            self._set_state(QTextToSpeech.State.Ready)
        elif status == QMediaPlayer.MediaStatus.InvalidMedia:
            self._error_string = "Nöral ses dosyası oynatılamadı."
            self._release_audio_file()
            self._set_state(QTextToSpeech.State.Error)
            self.errorOccurred.emit(QTextToSpeech.ErrorReason.Playback, self._error_string)

    def _on_player_error(self, _error, error_str: str = ""):
        self._error_string = error_str or "Ses oynatma hatası."
        self._release_audio_file()
        self._set_state(QTextToSpeech.State.Error)
        self.errorOccurred.emit(QTextToSpeech.ErrorReason.Playback, self._error_string)

    def pause(self):
        if self._state == QTextToSpeech.State.Speaking:
            self._pause_requested = True
            if self._player is not None and self._temp_file is not None:
                self._player.pause()
            self._set_state(QTextToSpeech.State.Paused)

    def resume(self):
        if self._state == QTextToSpeech.State.Paused:
            self._pause_requested = False
            if self._player is not None and self._temp_file is not None:
                self._player.play()
            self._set_state(QTextToSpeech.State.Speaking)

    def stop(self):
        self._generation += 1
        self._pause_requested = False
        self._release_audio_file()
        self._clear_prefetch_cache()
        self._set_state(QTextToSpeech.State.Ready)


def _export_sapi_wav(units, tmp_out: Path, voice: str, rate: float, progress_cb=None, cancel_check=None):
    """Render offline Windows SAPI speech directly into one WAV file using PowerShell."""
    total = len(units)
    chunks_path = tmp_out.with_suffix(".chunks.json")
    chunks_path.write_text(json.dumps([u.text for u in units], ensure_ascii=False), encoding="utf-8")
    sapi_rate = int(round(max(-1.0, min(1.0, float(rate))) * 10))
    ps_script = (
        "$ErrorActionPreference='Stop';"
        "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8;"
        "Add-Type -AssemblyName System.Speech;"
        "$chunks=@(Get-Content -Raw -Encoding UTF8 $env:QT_CHUNKS | ConvertFrom-Json);"
        "$synth=New-Object System.Speech.Synthesis.SpeechSynthesizer;"
        "$synth.Rate=[int]$env:QT_RATE;"
        "if($env:QT_VOICE){try{$synth.SelectVoice($env:QT_VOICE)}catch{}};"
        "$synth.SetOutputToWaveFile($env:QT_OUT);"
        "$i=0;"
        "try{foreach($c in $chunks){$i++;$synth.Speak([string]$c);Write-Output ('P:'+$i)}}finally{$synth.Dispose()}"
    )
    env = os.environ.copy()
    env.update({
        "QT_CHUNKS": str(chunks_path),
        "QT_RATE": str(sapi_rate),
        "QT_VOICE": voice or "",
        "QT_OUT": str(tmp_out),
    })
    proc = subprocess.Popen(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps_script],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    try:
        assert proc.stdout is not None
        for line in proc.stdout:
            if cancel_check and cancel_check():
                proc.kill()
                proc.wait(timeout=5)
                raise InterruptedError("Sesli kitap oluşturma iptal edildi.")
            stripped = line.strip()
            if stripped.startswith("P:") and progress_cb:
                try:
                    progress_cb(int(stripped[2:]), total)
                except ValueError:
                    pass
        rc = proc.wait()
        if rc != 0:
            err = proc.stderr.read().strip() if proc.stderr else ""
            raise RuntimeError(err or "Yerel WAV sesli kitap oluşturulamadı.")
    finally:
        try:
            chunks_path.unlink(missing_ok=True)
        except OSError:
            pass


def _export_local_wav(
    units,
    tmp_out: Path,
    voice: str,
    rate: float,
    *,
    language: str = "",
    pitch: float = 0.0,
    progress_cb=None,
    cancel_check=None,
):
    """Render offline Windows OneCore (WinRT) WAV speech with automatic SAPI5 fallback."""
    import shutil
    import wave

    total = len(units)
    tmp_dir = Path(tempfile.mkdtemp(prefix="quantoria_winrt_"))
    chunks_path = tmp_dir / "chunks.json"
    script_path = tmp_dir / "synth.ps1"
    try:
        chunks_path.write_text(json.dumps([u.text for u in units], ensure_ascii=False), encoding="utf-8")
        winrt_rate = max(0.5, min(2.0, 1.0 + float(rate) * 0.75))
        winrt_pitch = max(0.5, min(1.5, 1.0 + float(pitch) * 0.5))
        script_path.write_text(
            "\n".join([
                "$ErrorActionPreference='Stop'",
                "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8",
                "Add-Type -AssemblyName System.Runtime.WindowsRuntime",
                "[Windows.Media.SpeechSynthesis.SpeechSynthesizer,Windows.Media.SpeechSynthesis,ContentType=WindowsRuntime] | Out-Null",
                "$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]",
                "function Await($op, $type) { $t = $asTask.MakeGenericMethod($type).Invoke($null, @($op)); $t.Wait(-1) | Out-Null; return $t.Result }",
                "$chunks = @(Get-Content -Raw -Encoding UTF8 $env:QT_CHUNKS | ConvertFrom-Json)",
                "$synth = New-Object Windows.Media.SpeechSynthesis.SpeechSynthesizer",
                "$voices = [Windows.Media.SpeechSynthesis.SpeechSynthesizer]::AllVoices",
                "$picked = $null",
                "if ($env:QT_VOICE) { $picked = $voices | Where-Object { $_.DisplayName -eq $env:QT_VOICE -or $_.Id -eq $env:QT_VOICE } | Select-Object -First 1 }",
                "if (-not $picked -and $env:QT_LANG) {",
                "  $pref = $env:QT_LANG.ToLowerInvariant()",
                "  $matches = @($voices | Where-Object { $_.Language.ToLowerInvariant() -eq $pref -or $_.Language.ToLowerInvariant().StartsWith($pref + '-') })",
                "  if ($matches.Count -gt 0) { $picked = $matches | Sort-Object @{Expression={ if ($_.DisplayName -match 'Natural|Neural') { 0 } else { 1 } }}, @{Expression={ if ($_.DisplayName -match 'Desktop') { 1 } else { 0 } }} | Select-Object -First 1 }",
                "}",
                "if ($picked) { $synth.Voice = $picked }",
                "$rateVal = [double]::Parse($env:QT_RATE, [System.Globalization.CultureInfo]::InvariantCulture)",
                "$pitchVal = [double]::Parse($env:QT_PITCH, [System.Globalization.CultureInfo]::InvariantCulture)",
                "try { $synth.Options.SpeakingRate = [Math]::Max(0.5, [Math]::Min(2.0, $rateVal)) } catch {}",
                "try { $synth.Options.AudioPitch = [Math]::Max(0.5, [Math]::Min(1.5, $pitchVal)) } catch {}",
                "$i = 0",
                "try {",
                "  foreach ($c in $chunks) {",
                "    $i++",
                "    $stream = Await ($synth.SynthesizeTextToStreamAsync([string]$c)) ([Windows.Media.SpeechSynthesis.SpeechSynthesisStream])",
                "    $net = [System.IO.WindowsRuntimeStreamExtensions]::AsStreamForRead($stream)",
                "    $ms = New-Object System.IO.MemoryStream",
                "    $net.CopyTo($ms)",
                "    $outFile = Join-Path $env:QT_DIR ('chunk_' + $i.ToString('D5') + '.wav')",
                "    [System.IO.File]::WriteAllBytes($outFile, $ms.ToArray())",
                "    $ms.Dispose(); $net.Dispose(); $stream.Dispose()",
                "    Write-Output ('P:' + $i)",
                "  }",
                "} finally { $synth.Dispose() }",
            ]),
            encoding="utf-8",
        )
        env = os.environ.copy()
        env.update({
            "QT_CHUNKS": str(chunks_path),
            "QT_DIR": str(tmp_dir),
            "QT_VOICE": voice or "",
            "QT_LANG": normalize_language(language) or "",
            "QT_RATE": f"{winrt_rate:.3f}",
            "QT_PITCH": f"{winrt_pitch:.3f}",
        })
        proc = subprocess.Popen(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script_path)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        assert proc.stdout is not None
        for line in proc.stdout:
            if cancel_check and cancel_check():
                proc.kill()
                proc.wait(timeout=5)
                raise InterruptedError("Sesli kitap oluşturma iptal edildi.")
            stripped = line.strip()
            if stripped.startswith("P:") and progress_cb:
                try:
                    progress_cb(int(stripped[2:]), total)
                except ValueError:
                    pass
        rc = proc.wait()
        if rc != 0:
            raise RuntimeError(proc.stderr.read().strip() if proc.stderr else "WinRT WAV başarısız.")

        wav_out = None
        try:
            for idx, unit in enumerate(units, 1):
                part = tmp_dir / f"chunk_{idx:05d}.wav"
                if not part.is_file():
                    raise RuntimeError("WinRT WAV chunk eksik.")
                with wave.open(str(part), "rb") as win:
                    if wav_out is None:
                        wav_out = wave.open(str(tmp_out), "wb")
                        wav_out.setparams(win.getparams())
                    wav_out.writeframes(win.readframes(win.getnframes()))
                    pause_ms = min(450, max(0, int(getattr(unit, "pause_ms", 0))))
                    if pause_ms > 0 and idx < total:
                        n_silent = int(win.getframerate() * (pause_ms / 1000.0))
                        wav_out.writeframes(b"\x00" * (n_silent * win.getnchannels() * win.getsampwidth()))
        finally:
            if wav_out is not None:
                wav_out.close()
    except InterruptedError:
        raise
    except Exception:
        _export_sapi_wav(units, tmp_out, voice, rate, progress_cb=progress_cb, cancel_check=cancel_check)
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def export_audiobook(
    pages: list[str],
    out_path: str | Path,
    language: str = "auto",
    voice: str = "",
    rate: float = 0.0,
    mode: str = "neural_mp3",
    pitch: float = 0.0,
    synthesizer=None,
    progress_cb=None,
    cancel_check=None,
) -> Path:
    """Export document pages to an MP3 (neural TTS) or WAV (offline Windows TTS) audiobook."""
    target = Path(out_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    non_empty = [p for p in (pages or []) if str(p or "").strip()]
    if not non_empty:
        raise ValueError("Seslendirilecek metin bulunamadı.")

    lang = normalize_language(language) if language and language != "auto" else ""
    if not lang:
        sample = "\n\n".join(non_empty[:3])
        lang = detect_speech_language(sample, "") or "en"

    units = []
    for page_text in non_empty:
        units.extend(speech_units(page_text, lang, natural=True, limit=1800))
    if not units:
        raise ValueError("Seslendirilecek metin bulunamadı.")

    tmp_out = target.with_name(f"{target.name}.{os.getpid()}.tmp")
    try:
        if mode == "neural_mp3":
            total = len(units)
            resolved_voice = voice or default_neural_voice(lang)
            rate_str = rate_to_edge_str(rate)
            synth = synthesizer or synthesize_neural_chunk
            with tmp_out.open("wb") as handle:
                for idx, unit in enumerate(units, 1):
                    if cancel_check and cancel_check():
                        raise InterruptedError("Sesli kitap oluşturma iptal edildi.")
                    fd, part_path = tempfile.mkstemp(prefix="quantoria_ab_", suffix=".mp3")
                    os.close(fd)
                    try:
                        produced = Path(
                            synth(
                                unit.text,
                                resolved_voice,
                                rate=rate_str,
                                volume="+0%",
                                out_path=part_path,
                            ) or part_path
                        )
                        handle.write(produced.read_bytes())
                    finally:
                        try:
                            Path(part_path).unlink(missing_ok=True)
                        except OSError:
                            pass
                    if progress_cb:
                        progress_cb(idx, total)
        elif mode == "local_wav":
            if synthesizer is not None:
                import wave
                total = len(units)
                wav_out = None
                try:
                    for idx, unit in enumerate(units, 1):
                        if cancel_check and cancel_check():
                            raise InterruptedError("Sesli kitap oluşturma iptal edildi.")
                        fd, part_path = tempfile.mkstemp(prefix="quantoria_ab_", suffix=".wav")
                        os.close(fd)
                        try:
                            produced = Path(
                                synthesizer(unit.text, voice or "", rate=str(rate), volume="+0%", out_path=part_path)
                                or part_path
                            )
                            try:
                                with wave.open(str(produced), "rb") as win:
                                    if wav_out is None:
                                        wav_out = wave.open(str(tmp_out), "wb")
                                        wav_out.setparams(win.getparams())
                                    wav_out.writeframes(win.readframes(win.getnframes()))
                            except wave.Error:
                                if wav_out is not None:
                                    wav_out.close()
                                    wav_out = None
                                with tmp_out.open("ab") as handle:
                                    handle.write(produced.read_bytes())
                        finally:
                            try:
                                Path(part_path).unlink(missing_ok=True)
                            except OSError:
                                pass
                        if progress_cb:
                            progress_cb(idx, total)
                finally:
                    if wav_out is not None:
                        wav_out.close()
            else:
                _export_local_wav(
                    units,
                    tmp_out,
                    voice,
                    rate,
                    language=lang,
                    pitch=pitch,
                    progress_cb=progress_cb,
                    cancel_check=cancel_check,
                )
        else:
            raise ValueError(f"Desteklenmeyen sesli kitap biçimi: {mode}")

        os.replace(tmp_out, target)
        return target
    except Exception:
        try:
            tmp_out.unlink(missing_ok=True)
        except OSError:
            pass
        raise
