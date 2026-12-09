from pathlib import Path
import pytest
import fitz
from context_tools import add_selection_note, add_selection_bookmark, add_selection_link, selection_html

@pytest.fixture
def pdf(tmp_path):
    p=tmp_path/'in.pdf';d=fitz.open();page=d.new_page();page.insert_text((72,100),'QUANTORIA test selected text');d.save(p);d.close();return p

def test_comment(pdf,tmp_path):
    dest=tmp_path/'out.pdf';add_selection_note(str(pdf),str(dest),0,(70,85,220,106),'Yorum','comment')
    d=fitz.open(dest);a=list(d[0].annots());assert len(a)==1 and a[0].info['content']=='Yorum';d.close()

def test_replacement_suggestion(pdf,tmp_path):
    dest=tmp_path/'out.pdf';add_selection_note(str(pdf),str(dest),0,(70,85,220,106),'Yeni ifade','replacement')
    d=fitz.open(dest);a=list(d[0].annots());assert 'Yeni ifade' in a[0].info['content'];assert 'QUANTORIA' in d[0].get_text();d.close()

def test_bookmark(pdf,tmp_path):
    dest=tmp_path/'out.pdf';add_selection_bookmark(str(pdf),str(dest),0,'Yeni Yer İmi')
    d=fitz.open(dest);assert d.get_toc()==[[1,'Yeni Yer İmi',1]];d.close()

def test_link(pdf,tmp_path):
    dest=tmp_path/'out.pdf';add_selection_link(str(pdf),str(dest),0,(70,85,220,106),'https://example.org')
    d=fitz.open(dest);assert d[0].get_links()[0]['uri']=='https://example.org';d.close()

def test_bad_link(pdf,tmp_path):
    with pytest.raises(ValueError):add_selection_link(str(pdf),str(tmp_path/'out.pdf'),0,(70,85,220,106),'javascript:alert(1)')

def test_invalid_area(pdf,tmp_path):
    with pytest.raises(ValueError):add_selection_note(str(pdf),str(tmp_path/'out.pdf'),0,(0,0,0,0),'x')

def test_html_copy(pdf):
    html=selection_html(str(pdf),0,'Merhaba <dünya>\nİkinci',[])
    assert '&lt;dünya&gt;' in html and '<br>' in html
