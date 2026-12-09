from pathlib import Path
import pytest
import fitz
from PIL import Image
from pro_tools import annotate_selection, redact_area, place_image, optimize_pdf, clean_metadata

@pytest.fixture
def sample(tmp_path):
    src=tmp_path/'source.pdf'
    d=fitz.open();p=d.new_page();p.insert_text((70,90),'KALICI GIZLI METIN',fontsize=14)
    d.set_metadata({'title':'Private sample'});d.save(src);d.close()
    return src

def get_rect(path):
    with fitz.open(path) as d:
        return tuple(d[0].search_for('GIZLI')[0])

@pytest.mark.parametrize('kind',['highlight','underline','strikeout','squiggly'])
def test_annotations(sample,tmp_path,kind):
    r=get_rect(sample);out=tmp_path/f'{kind}.pdf'
    assert annotate_selection(str(sample),str(out),0,[r],kind)==out
    with fitz.open(out) as d:
        assert len(list(d[0].annots()))==1
    assert sample.exists()

def test_redaction_removes_searchable_text(sample,tmp_path):
    out=tmp_path/'redacted.pdf'
    redact_area(str(sample),str(out),0,get_rect(sample))
    with fitz.open(out) as d:
        assert 'GIZLI' not in d[0].get_text()
        assert not d[0].search_for('GIZLI')

def test_image_insertion(sample,tmp_path):
    img=tmp_path/'pic.png';Image.new('RGB',(100,50),'red').save(img)
    out=tmp_path/'image.pdf'
    place_image(str(sample),str(out),0,str(img),100,125,120)
    with fitz.open(out) as d:
        assert d[0].get_images()

def test_compression_and_metadata(sample,tmp_path):
    compressed=tmp_path/'optimized.pdf'; optimize_pdf(str(sample),str(compressed))
    out=tmp_path/'clean.pdf'; clean_metadata(str(compressed),str(out))
    with fitz.open(out) as d:
        assert not d.metadata.get('title')
        assert 'GIZLI' in d[0].get_text()

def test_no_overwrite_and_invalid_modes(sample,tmp_path):
    r=get_rect(sample)
    with pytest.raises(ValueError):
        annotate_selection(str(sample),str(sample),0,[r],'highlight')
    with pytest.raises(ValueError):
        annotate_selection(str(sample),str(tmp_path/'x.pdf'),0,[r],'invalid')
