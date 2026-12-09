from selection_gestures import select_word_at,select_line_at,select_paragraph_at
W=[(10,10,35,20,'Merhaba',0,0,0),(40,10,65,20,'dünya',0,0,1),(10,30,35,40,'İkinci',0,1,0)]
def test_double():
    assert select_word_at(W,(18,15))[0]=='Merhaba'
def test_triple():
    text,rects,bbox=select_line_at(W,(18,15))
    assert text=='Merhaba dünya' and len(rects)==2
def test_outside():
    assert select_word_at(W,(300,300))[0]==''
def test_turkish():
    assert select_word_at(W,(20,35))[0]=='İkinci'


def _line_words(y0, y1, text, block, line_no, x0=54.0, step=42.0, right_max=None):
    out = []
    cx = float(x0)
    for idx, tok in enumerate(text.split()):
        w = max(14.0, len(tok) * 5.2)
        if right_max is not None and idx == len(text.split()) - 1 and cx + w > right_max:
            w = max(10.0, right_max - cx)
        out.append((cx, float(y0), cx + w, float(y1), tok, block, line_no, idx))
        cx += w + 4.0
    return out


def test_paragraph_gap_separation():
    words = (
        _line_words(100, 110, 'First paragraph line one continues across', 0, 0)
        + _line_words(113, 123, 'and finishes the sentence cleanly.', 0, 1)
        + _line_words(136, 146, 'Second paragraph starts after blank gap', 0, 2)
        + _line_words(149, 159, 'and continues on line two.', 0, 3)
    )
    txt, rects, _ = select_paragraph_at(words, (80, 105))
    assert txt == 'First paragraph line one continues across\nand finishes the sentence cleanly.'
    assert len(rects) == 11


def test_paragraph_same_block_indent_and_short_tail():
    words_indented = (
        _line_words(100, 110, 'Birinci paragraf normal sol hizada baslar', 0, 0, x0=54)
        + _line_words(113, 123, 've burada satirin ortasinda biter.', 0, 1, x0=54)
        + _line_words(126, 136, 'Girintili ikinci paragraf burada baslar.', 0, 2, x0=74)
    )
    txt1, _, _ = select_paragraph_at(words_indented, (65, 105))
    assert txt1 == 'Birinci paragraf normal sol hizada baslar\nve burada satirin ortasinda biter.'

    words_short_tail = (
        _line_words(100, 110, 'First paragraph fills the full column width completely across page', 0, 0, x0=54)
        + _line_words(113, 123, 'Short end.', 0, 1, x0=54)
        + _line_words(126, 136, 'Next paragraph starts flush left right underneath.', 0, 2, x0=54)
    )
    txt2, _, _ = select_paragraph_at(words_short_tail, (65, 105))
    assert txt2 == 'First paragraph fills the full column width completely across page\nShort end.'


def test_paragraph_merges_fragmented_blocks():
    words = (
        _line_words(100, 110, 'This single paragraph was split by PDF', 0, 0)
        + _line_words(113, 123, 'layout into three separate PyMuPDF blocks', 1, 0)
        + _line_words(126, 136, 'without any paragraph break between lines.', 2, 0)
    )
    txt, rects, _ = select_paragraph_at(words, (70, 118))
    assert txt == (
        'This single paragraph was split by PDF\n'
        'layout into three separate PyMuPDF blocks\n'
        'without any paragraph break between lines.'
    )
    assert len(rects) == 19


def test_paragraph_two_column_isolation():
    # Interleaved left and right column lines at identical y positions.
    words = (
        _line_words(100, 110, 'Left column line one', 0, 0, x0=54)
        + _line_words(100, 110, 'Right column line one', 1, 0, x0=320)
        + _line_words(113, 123, 'Left column line two.', 0, 1, x0=54)
        + _line_words(113, 123, 'Right column line two.', 1, 1, x0=320)
    )
    txt, _, _ = select_paragraph_at(words, (70, 105))
    assert txt == 'Left column line one\nLeft column line two.'
    assert 'Right' not in txt


def test_paragraph_excludes_larger_heading():
    words = (
        _line_words(70, 88, 'Section Heading', 0, 0, x0=54)
        + _line_words(93, 103, 'Body text starts directly below heading', 1, 0, x0=54)
        + _line_words(106, 116, 'and stays together as one paragraph.', 1, 1, x0=54)
    )
    txt, _, _ = select_paragraph_at(words, (80, 98))
    assert txt == 'Body text starts directly below heading\nand stays together as one paragraph.'
    assert 'Heading' not in txt


def test_paragraph_space_between_words_and_outside():
    words = [
        (54.0, 100.0, 90.0, 110.0, 'First', 0, 0, 0),
        (110.0, 100.0, 150.0, 110.0, 'word', 0, 0, 1),
        (54.0, 113.0, 120.0, 123.0, 'continues.', 0, 1, 0),
    ]
    # Click in the whitespace gap between 'First' (90) and 'word' (110).
    txt, rects, _ = select_paragraph_at(words, (100.0, 105.0))
    assert txt == 'First word\ncontinues.'
    assert len(rects) == 3
    assert select_paragraph_at(words, (400.0, 400.0)) == ('', [], None)


def test_clickable_page_triple_click_selects_paragraph():
    import os
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    from PySide6.QtCore import QEvent, QPointF, Qt
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtWidgets import QApplication
    from ui_document_tab import ClickablePage

    _ = QApplication.instance() or QApplication([])
    words = (
        _line_words(100, 110, 'Paragraph one line one', 0, 0, x0=54)
        + _line_words(113, 123, 'Paragraph one line two.', 0, 1, x0=54)
        + _line_words(140, 150, 'Paragraph two isolated.', 1, 0, x0=54)
    )
    page = ClickablePage(0, lambda _idx: words)
    captured = []
    page.selected.connect(lambda p, txt, payload: captured.append((p, txt, payload)))

    pt = QPointF(70.0, 105.0)
    dbl = QMouseEvent(
        QEvent.Type.MouseButtonDblClick,
        pt,
        pt,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    page.mouseDoubleClickEvent(dbl)
    triple = QMouseEvent(
        QEvent.Type.MouseButtonPress,
        pt,
        pt,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    page.mousePressEvent(triple)

    assert captured
    last_page, last_txt, last_payload = captured[-1]
    assert last_page == 0
    assert last_txt == 'Paragraph one line one\nParagraph one line two.'
    assert last_payload is not None and len(last_payload[1]) == 8
