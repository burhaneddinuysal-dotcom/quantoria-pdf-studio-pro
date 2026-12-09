from pathlib import Path
import fitz
from pdf_core import replace_text_at,find_word_at,search_words


def _make_pdf(path):
    d=fitz.open(); p=d.new_page();p.insert_text((72,90),'Merhaba dunya',fontsize=13)
    d.save(path);d.close()


def test_replace_removes_original_content(tmp_path):
    original=tmp_path/'original.pdf'; out=tmp_path/'edited.pdf';_make_pdf(original)
    rect=search_words(str(original),0,'dunya')[0]
    replace_text_at(str(original),0,rect,'evren',str(out))
    with fitz.open(out) as d:
        text=d[0].get_text()
        assert 'dunya' not in text
        assert 'evren' in text
    with fitz.open(original) as d:assert 'dunya' in d[0].get_text()


def test_delete_and_detect(tmp_path):
    original=tmp_path/'original.pdf'; out=tmp_path/'deleted.pdf';_make_pdf(original)
    word,rect=find_word_at(str(original),0,80,85)
    assert word=='Merhaba'
    replace_text_at(str(original),0,rect,'',str(out))
    with fitz.open(out) as d:
        assert 'Merhaba' not in d[0].get_text()
        assert 'dunya' in d[0].get_text()


def test_turkish_unicode(tmp_path):
    original=tmp_path/'original.pdf';out=tmp_path/'turkce.pdf';_make_pdf(original)
    rect=search_words(str(original),0,'dunya')[0]
    font=Path(__file__).resolve().parents[1]/'assets'/'DejaVuSans.ttf'
    replace_text_at(str(original),0,rect,'dünya',str(out),font_path=str(font))
    with fitz.open(out) as d:assert 'dünya' in d[0].get_text()


def test_do_not_overwrite_original(tmp_path):
    original=tmp_path/'original.pdf';_make_pdf(original)
    rect=search_words(str(original),0,'dunya')[0]
    import pytest
    with pytest.raises(ValueError):
        replace_text_at(str(original),0,rect,'evren',str(original))
