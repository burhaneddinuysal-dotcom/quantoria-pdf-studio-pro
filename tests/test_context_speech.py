import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from dataclasses import replace
from types import SimpleNamespace
import fitz
from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QApplication, QMenu
from PySide6.QtTextToSpeech import QTextToSpeech
from reading_tools import text_from_position, SpeechReader
from studio_preferences import Preferences
from tests.test_reading_tools import FakeEngine


def make_pdf(path, rotation=0):
    with fitz.open() as doc:
        page = doc.new_page()
        page.insert_text((40, 60), "Before selected after.")
        page.insert_text((40, 90), "Second sentence.")
        page.set_rotation(rotation)
        doc.new_page().insert_text((40, 60), "Next page.")
        doc.save(path)


def test_clicked_word_and_rotated_coordinates(tmp_path):
    for rotation in (0, 90, 180, 270):
        path = tmp_path / f"rotated-{rotation}.pdf"
        make_pdf(path, rotation)
        with fitz.open(path) as doc:
            page = doc[0]
            word = page.get_text("words", sort=True)[1]
            raw = fitz.Rect(word[:4])
            center = (raw.tl + raw.br) / 2
            shown = center * page.rotation_matrix
            assert text_from_position(page, tuple(shown)) == "selected after.\n\nSecond sentence."
            assert text_from_position(page, rect=word[:4]).startswith("selected after.")


def test_speech_starts_at_word_then_continues_to_next_page(tmp_path):
    app = QApplication.instance() or QApplication([])
    path = tmp_path / "speech.pdf"
    make_pdf(path)
    with fitz.open(path) as doc:
        rect = doc[0].get_text("words", sort=True)[1][:4]
    original = path.read_bytes()
    engine = FakeEngine()
    reader = SpeechReader(engine=engine)
    reader.configure(replace(Preferences(), speech_language="en", speech_natural_pacing=False))
    reader.read(path, 0, True, start_rect=rect)
    assert engine.spoken == ["selected after. Second sentence."]
    engine.change(QTextToSpeech.State.Ready)
    app.processEvents()
    assert engine.spoken[-1] == "Next page."
    reader.stop()
    assert path.read_bytes() == original


def test_context_uses_selection_start_only_on_clicked_page():
    from main import MainWindow
    calls = []
    reader = SimpleNamespace(read=lambda *args, **kwargs: calls.append((args, kwargs)))
    owner = SimpleNamespace(_reader=lambda: reader)
    rect = (1, 2, 30, 15)
    tab = SimpleNamespace(path="document.pdf", password=None,
                          selection=(2, "selected", ((1, 2, 100, 20), [rect])))
    MainWindow.read_from_context(owner, tab, 2, 200, 300)
    assert calls[-1][1] == {"start_point": None, "start_rect": rect}
    MainWindow.read_from_context(owner, tab, 3, 200, 300)
    assert calls[-1][1] == {"start_point": (200, 300), "start_rect": None}
    assert calls[-1][0][2] is True


def test_context_menu_read_enabled_without_selection(monkeypatch):
    from main import ClickablePage
    app = QApplication.instance() or QApplication([])
    label = ClickablePage(0, lambda page: [])
    label.zoom = 2
    calls = []
    label.context_action.connect(lambda *args: calls.append(args))
    label.last_click = label._pdf_point(QPoint(30, 40))
    menu = label._context_menu()
    action = next(a for a in menu.actions() if a.text() == "Buradan sesli oku")
    assert action.isEnabled()
    action.trigger()
    assert calls == [("read_from_here", 0, 15.0, 20.0)]
    label.close()
