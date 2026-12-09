import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from dataclasses import replace
import fitz
import pytest
from PySide6.QtWidgets import QApplication
from speech_citations import omit_sentence_citations
from reading_tools import SpeechReader
from studio_preferences import Preferences, validated
from tests.test_reading_tools import FakeEngine


@pytest.mark.parametrize("original, expected", [
    ("Sonuç doğrulandı (Yılmaz, 2023).", "Sonuç doğrulandı."),
    ("Result confirmed. (Smith et al., 2022).", "Result confirmed."),
    ("Result confirmed (Smith et al., 2022).", "Result confirmed."),
    ("Supported (Smith & Jones, 2020; García et al., 2021a).", "Supported."),
    ("Supported (de Vries, 2020, pp. 45–47).", "Supported."),
    ("Supported (Smith,2020).", "Supported."),
    ("Supported (Smith, 2020, 2021).", "Supported."),
    ("Supported [12–14].", "Supported."),
    ("Supported [2, 5, 8].", "Supported."),
    ("Supported. (Smith, 2020) Next sentence.", "Supported. Next sentence."),
    ("Sonuç (Yılmaz ve Demir, 2023)!", "Sonuç!"),
    ("Result (Smith et al.,\n2022).", "Result."),
])
def test_remove_final_citations(original, expected):
    assert omit_sentence_citations(original) == expected


@pytest.mark.parametrize("text", [
    "The experiment (n = 42) was completed.",
    "The rate was high (95%).",
    "The result was significant (p < 0.05).",
    "Data were collected (2023).",
    "The observation was recorded [2023].",
    "The interval was (10–20).",
    "Smith (2020) showed an effect.",
    "Prior work (Smith, 2020) supports our hypothesis.",
    "The event (which occurred in 2020) was significant.",
    "The event (Data collected in 2020).",
    "A reference to Equation [12] appears here.",
    "The unit was recorded (12 mg).",
    "See Equation [12].",
    "The vector is x = [1, 2].",
    "The matrix entry is A[12].",
])
def test_preserve_scientific_content_and_narrative_citations(text):
    assert omit_sentence_citations(text) == text


def test_filter_changes_only_speech_and_can_be_disabled(tmp_path):
    app = QApplication.instance() or QApplication([])
    path = tmp_path / "paper.pdf"
    with fitz.open() as doc:
        doc.new_page().insert_text((40, 60), "The result was confirmed (Smith et al., 2022).")
        doc.save(path)
    original = path.read_bytes()
    engine = FakeEngine()
    reader = SpeechReader(engine=engine)
    reader.configure(replace(Preferences(), speech_language="en"))
    reader.read(path)
    assert engine.spoken[-1] == "The result was confirmed."
    reader.stop()
    reader.configure(replace(Preferences(), speech_language="en", speech_skip_citations=False))
    reader.read(path)
    assert "(Smith et al., 2022)" in engine.spoken[-1]
    reader.stop()
    assert path.read_bytes() == original
    assert validated({}).speech_skip_citations is True
    assert validated({"speech_skip_citations": False}).speech_skip_citations is False
