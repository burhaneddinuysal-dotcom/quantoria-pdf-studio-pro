import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from dataclasses import replace

import fitz
from PySide6.QtCore import QObject, Signal, QLocale
from PySide6.QtTextToSpeech import QTextToSpeech
from PySide6.QtWidgets import QApplication

from reading_tools import SpeechReader, text_chunks
from studio_preferences import Preferences


class FakeVoice:
    def __init__(self, name):
        self._name = name
    def name(self):
        return self._name


class FakeEngine(QObject):
    stateChanged = Signal(object)
    errorOccurred = Signal()
    def __init__(self):
        super().__init__()
        self.current = QTextToSpeech.State.Ready
        self.spoken = []
        self.locale = QLocale("en_US")
        self.voice = None
        self.voices = {"en": [FakeVoice("English")], "fr": [FakeVoice("French Natural")],
                       "tr": [FakeVoice("Turkish")]}
    def state(self): return self.current
    def errorString(self): return "Test error"
    def change(self, state):
        self.current = state
        self.stateChanged.emit(state)
    def say(self, text):
        self.spoken.append(text)
        self.change(QTextToSpeech.State.Speaking)
    def stop(self): self.change(QTextToSpeech.State.Ready)
    def pause(self): self.change(QTextToSpeech.State.Paused)
    def resume(self): self.change(QTextToSpeech.State.Speaking)
    def setRate(self, value): self.rate = value
    def setVolume(self, value): self.volume = value
    def availableVoices(self): return self.voices.get(self.locale.name().split("_")[0], [])
    def availableLocales(self): return [QLocale("en_US"), QLocale("fr_FR"), QLocale("tr_TR")]
    def setLocale(self, locale):
        self.locale = locale
        self.change(QTextToSpeech.State.Ready)
    def setVoice(self, voice): self.voice = voice


def test_chunks_preserve_text():
    text = "word " * 1500
    chunks = list(text_chunks(text))
    assert all(len(value) <= 3000 for value in chunks)
    assert " ".join(chunks) == " ".join(text.split())


def test_local_speech_pause_resume_stop_and_page_queue(tmp_path):
    app = QApplication.instance() or QApplication([])
    source = tmp_path/"speech.pdf"
    with fitz.open() as pdf:
        pdf.new_page().insert_text((30,50), "First page.")
        pdf.new_page()
        pdf.new_page().insert_text((30,50), "Third page.")
        pdf.save(source)
    original = source.read_bytes()
    engine = FakeEngine()
    reader = SpeechReader(engine=engine)
    reader.configure(replace(Preferences(), speech_rate=25, speech_volume=40, speech_language="en"))
    assert engine.rate == .25 and engine.volume == .4
    reader.read(source, 0, True)
    assert engine.spoken == ["First page."]
    reader.pause_resume()
    assert engine.state() == QTextToSpeech.State.Paused
    reader.pause_resume()
    assert engine.state() == QTextToSpeech.State.Speaking
    engine.change(QTextToSpeech.State.Ready)
    app.processEvents()
    assert engine.spoken[-1] == "Third page."
    engine.change(QTextToSpeech.State.Ready)
    app.processEvents()
    assert not reader.active and reader.document is None
    reader.read(source, 2)
    reader.stop()
    app.processEvents()
    assert not reader.active and reader.document is None
    assert source.read_bytes() == original


def test_language_voice_matching_ignores_wrong_manual_voice():
    app = QApplication.instance() or QApplication([])
    engine = FakeEngine()
    reader = SpeechReader(engine=engine)
    reader.configure(replace(Preferences(), speech_voice="English"))
    assert reader._select_voice("fr") == "French Natural"
    assert engine.locale.name() == "fr_FR"
    assert engine.voice.name() == "French Natural"


def test_missing_voice_stops_without_reading_in_wrong_language(tmp_path):
    app = QApplication.instance() or QApplication([])
    source = tmp_path / "speech.pdf"
    with fitz.open() as pdf:
        pdf.new_page().insert_text((30, 50), "Text")
        pdf.save(source)
    engine = FakeEngine()
    reader = SpeechReader(engine=engine)
    reader.configure(replace(Preferences(), speech_language="ja"))
    failures = []
    reader.failed.connect(failures.append)
    reader.read(source)
    assert failures and "ja" in failures[0]
    assert engine.spoken == []
    assert not reader.active and reader.document is None


def test_natural_voice_is_preferred_when_available():
    app = QApplication.instance() or QApplication([])
    engine = FakeEngine()
    engine.voices["en"].append(FakeVoice("English Natural"))
    reader = SpeechReader(engine=engine)
    assert reader._select_voice("en") == "English Natural"


def test_sentence_boundary_and_soft_hyphen_cleanup():
    text = "A clear sentence. " * 400
    chunks = list(text_chunks(text, 200))
    assert all(len(part) <= 200 for part in chunks)
    assert all(part.endswith(".") for part in chunks)
    assert " ".join(chunks) == " ".join(text.split())
    assert list(text_chunks("pro\u00adfessional")) == ["professional"]


def test_pdf_language_hint_supports_short_text(tmp_path):
    app = QApplication.instance() or QApplication([])
    source = tmp_path / "short.pdf"
    with fitz.open() as pdf:
        pdf.new_page().insert_text((30, 50), "First page.")
        pdf.xref_set_key(pdf.pdf_catalog(), "Lang", "(en-US)")
        pdf.save(source)
    engine = FakeEngine()
    reader = SpeechReader(engine=engine)
    reader.read(source)
    assert engine.spoken == ["First page."]
    reader.stop()
