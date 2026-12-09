import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from dataclasses import replace
import fitz
import pytest
from PySide6.QtWidgets import QApplication
from PySide6.QtTextToSpeech import QTextToSpeech
from speech_prosody import speech_units, prepare_speech_text
from studio_preferences import Preferences, validated
from reading_tools import SpeechReader
from tests.test_reading_tools import FakeEngine


@pytest.mark.parametrize("language,text,first", [
    ("tr","Dr. Yılmaz konuştu. Sonra ayrıldı.","Dr. Yılmaz konuştu."),
    ("en","Dr. Smith spoke. Then he left.","Dr. Smith spoke."),
    ("fr","Mme. Martin parle. Elle sourit.","Mme. Martin parle."),
    ("es","Dra. García habla. Después sale.","Dra. García habla."),
    ("pt","Dra. Silva falou. Depois saiu.","Dra. Silva falou."),
    ("zh","这是第一句话。这是第二句话。","这是第一句话。"),
    ("ja","これは最初の文です。次の文です。","これは最初の文です。"),
    ("ar","هذا سؤال؟ هذه إجابة.","هذا سؤال؟"),
])
def test_eight_language_sentence_flow(language,text,first):
    units = speech_units(text,language)
    assert len(units)==2 and units[0].text==first
    assert units[0].pause_ms>0 and units[-1].pause_ms==0


def test_numbers_and_pdf_characters_are_not_mispronunciation_rewrites():
    text="The ﬁnal value is 3.14 and 95%.\n\nA pro\u00ad\nfessional result."
    prepared=prepare_speech_text(text)
    assert prepared=="The final value is 3.14 and 95%.\n\nA professional result."
    units=speech_units(text,"en")
    assert units[0].text=="The final value is 3.14 and 95%."
    assert units[0].pause_ms==420
    assert units[1].text=="A professional result."


def test_meaningful_hyphen_and_technical_text_remain_intact():
    text="well-known; p < 0.05; x = 1.2; https://example.org."
    assert prepare_speech_text(text)==text
    assert " ".join(unit.text for unit in speech_units(text,"en"))==text


def test_user_can_disable_pacing_and_preference_is_validated():
    assert validated({}).speech_natural_pacing is True
    assert validated({"speech_natural_pacing":False}).speech_natural_pacing is False
    units=speech_units("First. Second.","en",False)
    assert len(units)==1 and units[0].pause_ms==0


def test_long_sentences_are_bounded_without_dropping_words():
    text="word "*2000
    units=speech_units(text,"en",limit=400)
    assert all(len(unit.text)<=400 for unit in units)
    assert " ".join(unit.text for unit in units)==" ".join(text.split())


def test_pause_between_sentences_can_be_paused_resumed_and_stopped(tmp_path):
    app=QApplication.instance() or QApplication([])
    path=tmp_path/"speech.pdf"
    with fitz.open() as pdf:
        pdf.new_page().insert_text((40,60),"First sentence. Second sentence.")
        pdf.save(path)
    engine=FakeEngine()
    reader=SpeechReader(engine=engine)
    reader.configure(replace(Preferences(),speech_language="en"))
    reader.read(path)
    assert engine.spoken==["First sentence."]
    engine.change(QTextToSpeech.State.Ready)
    assert reader.pause_timer.isActive()
    reader.pause_resume()
    assert reader._paused_between and not reader.pause_timer.isActive()
    reader.pause_resume()
    assert reader.pause_timer.isActive()
    reader.pause_timer.stop()
    reader._advance()
    assert engine.spoken==["First sentence.","Second sentence."]
    reader.stop()
    assert not reader.pause_timer.isActive() and not reader.active
    app.processEvents()
    assert len(engine.spoken)==2



def test_turkish_nfc_diacritics_hyphenation_and_rules():
    # NFD decomposed ç, ş, ü, ö, ğ, İ + line-end hyphenation + Turkish ordinal & abbreviations
    decomposed = "c\u0327 s\u0327 u\u0308 o\u0308 g\u0306 I\u0307"
    assert prepare_speech_text(decomposed, language="tr") == "ç ş ü ö ğ İ"

    hyphenated = "Bilgi-\nsayar ve çöz-\nümleme, Türkiye’-\nnin 1. madde-\nsidir."
    prepared = prepare_speech_text(hyphenated, language="tr")
    assert prepared == "Bilgisayar ve çözümleme, Türkiye'nin 1. maddesidir."

    units = speech_units("Prof. Dr. İhsan 1. maddeyi okudu. Sonra durdu.", "tr")
    assert [u.text for u in units] == [
        "Prof. Dr. İhsan 1. maddeyi okudu.",
        "Sonra durdu.",
    ]



def test_speech_reader_emits_highlight_and_clears_on_stop(tmp_path):
    app = QApplication.instance() or QApplication([])
    path = tmp_path / "highlight.pdf"
    with fitz.open() as pdf:
        p = pdf.new_page()
        p.insert_text((40, 60), "Birinci cümle burada. İkinci cümle altta.")
        pdf.save(path)
    engine = FakeEngine()
    reader = SpeechReader(engine=engine)
    reader.configure(replace(Preferences(), speech_language="tr"))
    highlights = []
    cleared = []
    reader.highlight.connect(lambda pg, rects: highlights.append((pg, rects)))
    reader.highlight_cleared.connect(lambda: cleared.append(True))

    reader.read(path)
    assert len(highlights) == 1
    assert highlights[0][0] == 0 and len(highlights[0][1]) >= 1

    engine.change(QTextToSpeech.State.Ready)
    reader.pause_timer.stop()
    reader._advance()
    assert len(highlights) == 2
    assert highlights[1][0] == 0 and len(highlights[1][1]) >= 1

    reader.stop()
    assert len(cleared) >= 1
    app.processEvents()


def test_short_wrapped_lines_and_block_hyphens_merge_cleanly():
    raw = "Bu raporda yer alan bilgi-\n\nsayar ve Quantoria\n\nSistemi incelendi."
    prepared = prepare_speech_text(raw, language="tr")
    assert prepared == "Bu raporda yer alan bilgisayar ve Quantoria Sistemi incelendi."
    units = speech_units(raw, "tr")
    assert [u.text for u in units] == ["Bu raporda yer alan bilgisayar ve Quantoria Sistemi incelendi."]


def test_neural_engine_pause_before_synthesis_completes(tmp_path):
    from neural_speech import NeuralSpeechEngine

    class DummyPlayer:
        def __init__(self):
            self.played = 0
            self.paused = 0
            self.sources = []
        def setSource(self, url):
            self.sources.append(url)
        def play(self):
            self.played += 1
        def pause(self):
            self.paused += 1
        def stop(self):
            pass

    player = DummyPlayer()
    eng = NeuralSpeechEngine(player_factory=lambda: player)
    eng._state = QTextToSpeech.State.Speaking
    eng._generation = 1
    eng.pause()
    assert eng.state() == QTextToSpeech.State.Paused
    sample = tmp_path / "chunk.mp3"
    sample.write_bytes(b"ID3")
    eng._on_synthesized(1, str(sample), "")
    assert player.played == 0
    assert eng.state() == QTextToSpeech.State.Paused
    eng.resume()
    assert player.played == 1
    assert eng.state() == QTextToSpeech.State.Speaking


def test_neural_engine_prefetch_uses_cached_audio_without_resynthesis(tmp_path):
    from neural_speech import NeuralSpeechEngine

    calls = []

    def fake_synth(text, voice, rate="+0%", volume="+0%", out_path=""):
        calls.append(text)
        p = tmp_path / f"{len(calls)}.mp3"
        p.write_bytes(b"ID3" + text.encode("utf-8"))
        return p

    class DummyPlayer:
        def __init__(self):
            self.played = 0
            self.sources = []
        def setSource(self, url):
            self.sources.append(url.toLocalFile())
        def play(self):
            self.played += 1
        def pause(self):
            pass
        def stop(self):
            pass

    player = DummyPlayer()
    eng = NeuralSpeechEngine(synthesizer=fake_synth, player_factory=lambda: player)
    eng.setLocale(QApplication.instance().inputMethod() if False else "en_US")
    cached = fake_synth("Second sentence.", "en-US-AvaMultilingualNeural")
    key = ("en-US-AvaMultilingualNeural", "+0%", "Second sentence.")
    eng._prefetch_inflight.add(key)
    eng._on_prefetched(key, str(cached), "")
    calls.clear()

    eng.say("Second sentence.")
    assert calls == []
    assert player.played == 1
    assert eng.state() == QTextToSpeech.State.Speaking
    eng.stop()


def test_skips_repeating_headers_footers_and_page_numbers(tmp_path):
    app = QApplication.instance() or QApplication([])
    pdf_path = tmp_path / "running_headers.pdf"
    font_path = "assets/DejaVuSans.ttf"
    with fitz.open() as pdf:
        for pno, body in ((1, "Birinci sayfa ana metni burada."), (2, "İkinci sayfa ana metni devam ediyor.")):
            p = pdf.new_page(width=595, height=842)
            p.insert_font(fontname="DJ", fontfile=font_path)
            p.insert_text((54, 42), f"Quantoria Kılavuz | Sayfa {pno}", fontname="DJ")
            p.insert_text((54, 220), body, fontname="DJ")
            p.insert_text((54, 800), f"© 2026 Quantoria Inc. — {pno} / 2", fontname="DJ")
        pdf.save(pdf_path)

    engine = FakeEngine()
    reader = SpeechReader(engine=engine)
    reader.configure(replace(Preferences(), speech_language="tr", speech_natural_pacing=False, speech_skip_headers_footers=True))
    reader.read(pdf_path, 0, True)
    while reader.active and engine.state() == QTextToSpeech.State.Speaking:
        engine.change(QTextToSpeech.State.Ready)
        app.processEvents()
    assert engine.spoken == ["Birinci sayfa ana metni burada.", "İkinci sayfa ana metni devam ediyor."]

    # Disabling the filter reads the running headers/footers again.
    engine2 = FakeEngine()
    reader2 = SpeechReader(engine=engine2)
    reader2.configure(replace(Preferences(), speech_language="tr", speech_natural_pacing=False, speech_skip_headers_footers=False))
    reader2.read(pdf_path, 0, False)
    reader2.stop()
    joined = " ".join(engine2.spoken)
    assert "Quantoria Kılavuz" in joined and "Quantoria Inc." in joined


def test_skips_single_page_top_bottom_navigation_menus_and_print_chrome(tmp_path):
    from reading_tools import extract_speech_page_text

    pdf_path = tmp_path / "web_nav_print.pdf"
    font_path = "assets/DejaVuSans.ttf"
    with fitz.open() as pdf:
        p = pdf.new_page(width=595, height=842)
        p.insert_font(fontname="DJ", fontfile=font_path)
        p.insert_text((45, 36), "Anasayfa | Ürünler | Fiyatlar | İletişim", fontname="DJ")
        p.insert_text((45, 58), "Giriş", fontname="DJ")
        p.insert_text((240, 58), "Menü", fontname="DJ")
        p.insert_text((440, 58), "Ara", fontname="DJ")
        p.insert_text((54, 240), "Asıl makale içeriği burada başlar ve kesintisiz okunur.", fontname="DJ")
        p.insert_text((45, 795), "https://quantoria.example/makale", fontname="DJ")
        p.insert_text((280, 815), "Sayfa 1 / 4", fontname="DJ")
        pdf.save(pdf_path)

    with fitz.open(pdf_path) as doc:
        extracted = extract_speech_page_text(doc[0], skip_headers_footers=True)
    assert extracted == "Asıl makale içeriği burada başlar ve kesintisiz okunur."


def test_prosody_noise_cleanup_preserves_technical_tokens():
    noisy = "--------\n\nBölüm 1 .......... 14\n\n• İlk madde—ikinci parça."
    cleaned = prepare_speech_text(noisy, language="tr")
    assert cleaned == "Bölüm 1, 14\n\nİlk madde — ikinci parça."


def test_local_voice_ranking_and_pitch_preference():
    from tests.test_reading_tools import FakeVoice

    _ = QApplication.instance() or QApplication([])
    engine = FakeEngine()
    engine.setPitch_calls = []
    engine.setPitch = lambda val: engine.setPitch_calls.append(val)
    engine.voices["en"] = [
        FakeVoice("Microsoft David Desktop"),
        FakeVoice("Microsoft Mark"),
    ]
    reader = SpeechReader(engine=engine)
    prefs = validated({"speech_pitch": 15})
    assert prefs.speech_pitch == 15
    assert validated({"speech_pitch": 99}).speech_pitch == 50
    reader.configure(prefs)
    assert engine.setPitch_calls == [0.15]
    # Modern OneCore voice ("Microsoft Mark") beats legacy "Microsoft David Desktop"
    assert reader._select_voice("en") == "Microsoft Mark"
    # Natural voice beats both
    engine.voices["en"].append(FakeVoice("Microsoft Aria Natural"))
    assert reader._select_voice("en") == "Microsoft Aria Natural"
