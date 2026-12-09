"""Offline unit & UI tests for Quantoria's 18-language Speech Studio & Audiobook exporter."""
from __future__ import annotations

import os
from pathlib import Path
import time
from types import SimpleNamespace

import fitz
from PySide6.QtCore import QCoreApplication, QLocale, QObject, Signal
from PySide6.QtTextToSpeech import QTextToSpeech
from PySide6.QtWidgets import QApplication

from neural_speech import (
    NeuralSpeechEngine,
    export_audiobook,
    rate_to_edge_str,
    volume_to_edge_str,
)
from preferences_dialog import PreferencesDialog
from reading_tools import SpeechReader
from speech_languages import (
    LOCALES,
    SUPPORTED,
    all_speech_language_choices,
    default_neural_voice,
    detect_speech_language,
    neural_voices_for_language,
)
from speech_prosody import prepare_speech_text, speech_units
from speech_studio_ui import AudiobookExportDialog, SpeechStudioBar
from studio_preferences import Preferences, validated


def _qt_app():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    return QApplication.instance() or QApplication([])


class _FakeVoice:
    def __init__(self, name):
        self._name = name

    def name(self):
        return self._name


class _FakeSpeechEngine(QObject):
    stateChanged = Signal(object)
    errorOccurred = Signal(object, str)

    def __init__(self):
        super().__init__()
        self._state = QTextToSpeech.State.Ready
        self._locale = QLocale("en_US")
        self.spoken = []

    def state(self):
        return self._state

    def errorString(self):
        return ""

    def setRate(self, rate):
        pass

    def setVolume(self, volume):
        pass

    def availableLocales(self):
        return [QLocale("en_US"), QLocale("tr_TR"), QLocale("de_DE")]

    def setLocale(self, locale):
        self._locale = locale

    def availableVoices(self):
        return [_FakeVoice(f"Voice-{self._locale.name()}")]

    def setVoice(self, voice):
        pass

    def say(self, text):
        self.spoken.append(text)
        self._state = QTextToSpeech.State.Speaking
        self.stateChanged.emit(self._state)

    def finish_utterance(self):
        self._state = QTextToSpeech.State.Ready
        self.stateChanged.emit(self._state)

    def pause(self):
        self._state = QTextToSpeech.State.Paused
        self.stateChanged.emit(self._state)

    def resume(self):
        self._state = QTextToSpeech.State.Speaking
        self.stateChanged.emit(self._state)

    def stop(self):
        self._state = QTextToSpeech.State.Ready


class _FakeMediaPlayer(QObject):
    mediaStatusChanged = Signal(object)
    errorOccurred = Signal(object, str)

    def __init__(self):
        super().__init__()
        self.sources = []
        self.played = False
        self.paused = False

    def setSource(self, url):
        self.sources.append(url.toLocalFile() if hasattr(url, "toLocalFile") else str(url))

    def play(self):
        self.played = True
        self.paused = False

    def pause(self):
        self.paused = True

    def stop(self):
        self.played = False


def test_all_18_languages_and_neural_voices():
    expected = {"tr", "en", "de", "fr", "es", "it", "pt", "ru", "ar", "zh", "ja", "ko", "nl", "pl", "sv", "el", "hi", "uk"}
    assert SUPPORTED == expected
    assert set(LOCALES) == expected
    choices = all_speech_language_choices()
    assert choices[0][1] == "auto"
    assert len(choices) == 19
    for lang in expected:
        voices = neural_voices_for_language(lang)
        assert voices, f"Missing neural voices for {lang}"
        assert default_neural_voice(lang) == voices[0][0]
        assert "Neural" in voices[0][0]


def test_detect_speech_language_multilingual_scripts_and_latin():
    samples = {
        "ko": "안녕하세요. 오늘 PDF 문서를 한국어로 읽어 드립니다.",
        "el": "Καλημέρα σας. Αυτό είναι ένα δοκιμαστικό κείμενο στα ελληνικά.",
        "hi": "नमस्ते। यह हिंदी भाषा में एक परीक्षण दस्तावेज़ है।",
        "uk": "Привіт! Це тестовий документ українською мовою для читання.",
        "ru": "Здравствуйте! Это тестовый документ на русском языке для чтения.",
        "de": "Guten Morgen! Dies ist ein deutsches Dokument über Softwareentwicklung.",
        "it": "Buongiorno! Questo è un documento di prova in lingua italiana.",
        "nl": "Goedemorgen! Dit is een Nederlands document over de nieuwe functies.",
        "pl": "Dzień dobry! To jest przykładowy dokument napisany w języku polskim.",
        "sv": "God morgon! Detta är ett svenskt dokument som beskriver systemet.",
        "tr": "Ödevler çağdaş ölçütlerle hazırlanmış.",
    }
    for code, text in samples.items():
        assert detect_speech_language(text) == code


def test_multilingual_prosody_abbreviations_hyphenation_and_pauses():
    assert prepare_speech_text("Pro-\ngrammierung und при-\nвет", "de") == "Programmierung und привет"

    de_units = speech_units("Vgl. S. 12 bzw. Abs. 3. 1. kapitel folgt! Wie geht es? Ende.", "de")
    assert len(de_units) == 4
    assert de_units[0].text == "Vgl. S. 12 bzw. Abs. 3."
    assert de_units[1].text == "1. kapitel folgt!"
    assert de_units[1].pause_ms == 240  # ends with '!'
    assert de_units[2].pause_ms == 240  # ends with '?'
    assert de_units[3].pause_ms == 0    # final unit has 0 pause

    ru_units = speech_units("См. рис. 4 и т.д. в тексте. Следующая фраза.", "ru")
    assert len(ru_units) == 2

    hi_units = speech_units("पहला वाक्य। दूसरा वाक्य।", "hi")
    assert len(hi_units) == 2


def test_line_breaks_inside_sentence_do_not_split_or_pause(tmp_path):
    # Simulates PDFs where each visual line is a separate block (\n\n between lines).
    broken_blocks = (
        "Bu sözleşme tarafların karşılıklı rızası ile düzenlenmiş\n\n"
        "olup yürürlüğe girmiştir.\n\n"
        "Taraflar arasında çıkan uyuşmazlıklarda yetkili merci olarak\n\n"
        "Ankara mahkemeleri kabul edilmiştir."
    )
    units = speech_units(broken_blocks, "tr")
    assert len(units) == 2
    assert units[0].text == "Bu sözleşme tarafların karşılıklı rızası ile düzenlenmiş olup yürürlüğe girmiştir."
    assert units[1].text == "Taraflar arasında çıkan uyuşmazlıklarda yetkili merci olarak Ankara mahkemeleri kabul edilmiştir."

    # Real headings and bullet items should stay separated.
    structured = "BÖLÜM 1\n\nMadde metni burada başlar.\n\n• İlk madde devamı\n\n• İkinci madde"
    structured_units = speech_units(structured, "tr")
    assert len(structured_units) == 4
    assert structured_units[0].text == "BÖLÜM 1"

    # Multi-line PDF via SpeechReader should speak the whole sentence as one unit.
    _qt_app()
    pdf_path = tmp_path / "wrapped_lines.pdf"
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), "This sentence starts on the first line")
    page.insert_text((72, 92), "and continues smoothly on the second line.")
    doc.save(pdf_path)
    doc.close()

    fake = _FakeSpeechEngine()
    reader = SpeechReader(engine=fake)
    reader.configure(Preferences(speech_language="en", speech_natural_pacing=True))
    reader.read(str(pdf_path), page=0, to_end=False)
    assert fake.spoken == ["This sentence starts on the first line and continues smoothly on the second line."]


def test_speech_reader_sentence_navigation_and_progress(tmp_path):
    _qt_app()
    pdf_path = tmp_path / "sample.pdf"
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), "First sentence. Second sentence! Third sentence.")
    doc.save(pdf_path)
    doc.close()

    fake = _FakeSpeechEngine()
    reader = SpeechReader(engine=fake)
    reader.configure(Preferences(speech_language="en", speech_natural_pacing=True))
    progress_events = []
    states = []
    reader.progress.connect(lambda c, t, lang, voice: progress_events.append((c, t, lang, voice)))
    reader.state_updated.connect(states.append)

    reader.read(str(pdf_path), page=0, to_end=False)
    assert fake.spoken == ["First sentence."]
    assert progress_events[-1][:3] == (1, 3, "en")

    reader.next_sentence()
    assert fake.spoken == ["First sentence.", "Second sentence!"]
    assert progress_events[-1][:2] == (2, 3)

    reader.prev_sentence()
    assert fake.spoken[-1] == "First sentence."
    assert progress_events[-1][:2] == (1, 3)

    reader.pause_resume()
    reader.pause_resume()
    reader.stop()
    assert "playing" in states and "paused" in states and states[-1] == "stopped"
    reader.deleteLater()
    fake.deleteLater()
    QCoreApplication.processEvents()


def test_neural_helpers_engine_and_audiobook_export(tmp_path):
    _qt_app()
    assert rate_to_edge_str(0.0) == "+0%"
    assert rate_to_edge_str(0.5) == "+50%"
    assert rate_to_edge_str(-0.25) == "-25%"
    assert volume_to_edge_str(1.0) == "+0%"
    assert volume_to_edge_str(0.8) == "-20%"

    written = []

    def fake_synth(text, voice, rate="+0%", volume="+0%", out_path=""):
        p = Path(out_path)
        p.write_bytes(f"{voice}|{rate}|{text}\n".encode("utf-8"))
        written.append(p)
        return p

    fake_player = _FakeMediaPlayer()
    engine = NeuralSpeechEngine(synthesizer=fake_synth, player_factory=lambda: fake_player)
    engine.setLocale(QLocale("de_DE"))
    engine.setVoice("de-DE-KatjaNeural")
    engine.setRate(0.25)

    seen_states = []
    engine.stateChanged.connect(seen_states.append)
    engine.say("Hallo Welt!")
    for _ in range(200):
        QCoreApplication.processEvents()
        if fake_player.played and not engine._workers:
            break
        time.sleep(0.01)
    assert fake_player.played is True
    assert QTextToSpeech.State.Speaking in seen_states

    from PySide6.QtMultimedia import QMediaPlayer

    fake_player.mediaStatusChanged.emit(QMediaPlayer.MediaStatus.EndOfMedia)
    assert engine.state() == QTextToSpeech.State.Ready
    assert fake_player.sources[-1] == ""
    for w in list(engine._workers):
        w.wait(2000)
    engine.stop()
    engine.deleteLater()
    fake_player.deleteLater()
    QCoreApplication.processEvents()

    mp3_out = tmp_path / "book.mp3"
    progress = []
    export_audiobook(
        ["İlk cümle. İkinci cümle.", "Üçüncü cümle."],
        mp3_out,
        language="tr",
        mode="neural_mp3",
        synthesizer=fake_synth,
        progress_cb=lambda d, t: progress.append((d, t)),
    )
    assert mp3_out.exists()
    content = mp3_out.read_text(encoding="utf-8")
    assert "tr-TR-EmelNeural" in content
    assert progress == [(1, 3), (2, 3), (3, 3)]

    wav_out = tmp_path / "book.wav"
    export_audiobook(
        ["Offline WAV sentence."],
        wav_out,
        language="en",
        mode="local_wav",
        synthesizer=fake_synth,
    )
    assert wav_out.exists()

    cancelled_out = tmp_path / "cancelled.mp3"
    calls = 0

    def cancel_after_one():
        nonlocal calls
        calls += 1
        return calls > 1

    try:
        export_audiobook(
            ["One.", "Two."],
            cancelled_out,
            language="en",
            mode="neural_mp3",
            synthesizer=fake_synth,
            cancel_check=cancel_after_one,
        )
        assert False, "Expected InterruptedError"
    except InterruptedError:
        pass
    assert not cancelled_out.exists()


def test_preferences_and_speech_studio_ui_widgets(tmp_path):
    app = _qt_app()
    default_prefs = Preferences()
    assert default_prefs.speech_engine == "local"

    valid = validated({"speech_engine": "neural", "speech_language": "uk", "speech_rate": 25})
    assert valid.speech_engine == "neural"
    assert valid.speech_language == "uk"
    assert validated({"speech_engine": "invalid", "speech_language": "xx"}).speech_engine == "local"

    dlg = PreferencesDialog(valid, ["Local Voice 1"])
    dlg.fields["speech_engine"].setCurrentIndex(dlg.fields["speech_engine"].findData("neural"))
    dlg.fields["speech_language"].setCurrentIndex(dlg.fields["speech_language"].findData("ko"))
    out_prefs = dlg.values()
    assert out_prefs.speech_engine == "neural"
    assert out_prefs.speech_language == "ko"
    dlg.close()
    dlg.deleteLater()
    app.processEvents()

    bar = SpeechStudioBar()
    bar.sync_from_preferences(Preferences(speech_engine="neural", speech_language="de", speech_rate=25), ["Local A"])
    assert bar.engine_combo.currentData() == "neural"
    assert bar.language_combo.currentData() == "de"
    assert bar.voice_combo.count() >= 2
    bar.update_progress(2, 5, "de", "de-DE-KatjaNeural")
    assert "2/5" in bar.progress_label.text()
    bar.update_state("playing")
    assert bar.btn_play_pause.text() in {"Duraklat", "Pause"}
    bar.update_state("stopped")
    assert bar.btn_play_pause.text() in {"Oynat", "Play"}
    applied = bar.apply_to_preferences(Preferences())
    assert applied.speech_engine == "neural"
    assert applied.speech_language == "de"
    bar.close()
    bar.deleteLater()
    app.processEvents()

    pdf_path = tmp_path / "ui_book.pdf"
    doc = fitz.open()
    doc.new_page().insert_text((72, 72), "Hallo aus Berlin.")
    doc.save(pdf_path)
    doc.close()

    def fake_exporter(pages, out_path, **kwargs):
        if kwargs.get("progress_cb"):
            kwargs["progress_cb"](1, 1)
        Path(out_path).write_bytes(b"ID3")
        return Path(out_path)

    ab_out = tmp_path / "ui_book.mp3"
    ab_dlg = AudiobookExportDialog(pdf_path, 1, valid, local_voices=["Local A"], exporter=fake_exporter)
    ab_dlg.start_job([1], ab_out)
    for _ in range(200):
        QCoreApplication.processEvents()
        if ab_dlg._last_output and ab_dlg._worker is None:
            break
        time.sleep(0.01)
    assert ab_dlg._last_output == str(ab_out)
    assert ab_out.exists()
    ab_dlg.close()
    ab_dlg.deleteLater()
    app.processEvents()


def test_all_eight_app_languages_covered_in_speech_selectors_briefing_and_filters(tmp_path):
    from audio_briefing import build_audio_briefing
    from phase2_dialogs import AudioBriefingDialog
    from reading_tools import _is_header_footer_artifact
    from speech_languages import PRIMARY_APP_SPEECH_LANGUAGES, featured_neural_voices

    app = _qt_app()

    # 1. Featured neural voices include all 8 app languages in auto mode
    featured = featured_neural_voices()
    featured_ids = {vid for _, vid in featured}
    for code in PRIMARY_APP_SPEECH_LANGUAGES:
        voices = neural_voices_for_language(code)
        assert len(voices) >= 2, f"{code} should offer >= 2 neural voices"
        assert voices[0][0] in featured_ids, f"{code} default voice missing from featured list"

    bar = SpeechStudioBar()
    bar.sync_from_preferences(Preferences(speech_engine="neural", speech_language="auto"), [])
    bar_ids = {bar.voice_combo.itemData(i) for i in range(bar.voice_combo.count())}
    for code in PRIMARY_APP_SPEECH_LANGUAGES:
        assert default_neural_voice(code) in bar_ids
    bar.close()
    bar.deleteLater()

    dlg = PreferencesDialog(Preferences(speech_engine="neural", speech_language="auto"), [])
    pref_combo = dlg.fields["speech_voice"]
    pref_ids = {pref_combo.itemData(i) for i in range(pref_combo.count())}
    for code in PRIMARY_APP_SPEECH_LANGUAGES:
        assert default_neural_voice(code) in pref_ids
    dlg.close()
    dlg.deleteLater()

    # 2. Spoken executive briefing produces native text for all 8 languages
    pdf_path = tmp_path / "briefing_sample.pdf"
    with fitz.open() as doc:
        doc.new_page().insert_text((72, 72), "Sample clause 1. Termination requires 30 days notice. Amount: 5000 USD.")
        doc.save(pdf_path)

    expected_markers = {
        "tr": "Belge sesli özeti",
        "en": "Audio briefing for",
        "fr": "Synthèse audio pour",
        "es": "Resumen de audio para",
        "zh": "的语音摘要简报",
        "ja": "の音声要約ブリーフィングです",
        "pt": "Resumo em áudio de",
        "ar": "ملخص صوتي للمستند",
    }
    for code, marker in expected_markers.items():
        res = build_audio_briefing(str(pdf_path), language=code)
        assert res["language"] == code
        assert marker in res["script"], f"{code} missing native marker: {res['script']}"

    # 3. AudioBriefingDialog exposes language selector for all languages
    b_dlg = AudioBriefingDialog(None, pdf_path, Preferences(speech_language="fr"))
    assert b_dlg.language_combo.currentData() == "fr"
    assert "Synthèse audio pour" in b_dlg.script_edit.toPlainText()
    ja_idx = b_dlg.language_combo.findData("ja")
    assert ja_idx >= 0
    b_dlg.language_combo.setCurrentIndex(ja_idx)
    app.processEvents()
    assert "音声要約ブリーフィング" in b_dlg.script_edit.toPlainText()
    b_dlg.close()
    b_dlg.deleteLater()

    # 4. Header/footer artifact filter covers FR, ES, PT, ZH, JA, AR
    for sample in (
        "© 2026 Acme — Tous droits réservés",
        "Página 3 de 12",
        "Todos os direitos reservados",
        "第 4 页 / 共 10 页",
        "2026 © 無断転載禁止",
        "صفحة 2 • جميع الحقوق محفوظة",
    ):
        assert _is_header_footer_artifact(sample, is_top=False, is_bottom=True), f"Should filter: {sample}"

    app.processEvents()
