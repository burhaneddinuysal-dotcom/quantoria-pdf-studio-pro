from pathlib import Path
from pypdf import PdfReader, PdfWriter
from PIL import Image
from pdf_core import images_to_pdf, pdf_to_images, export_text, add_text_box, add_watermark, add_page_numbers


def test_new_tools(tmp_path):
    pdf = tmp_path / 'source.pdf'
    w=PdfWriter(); w.add_blank_page(width=600,height=800); w.add_blank_page(width=600,height=800)
    with pdf.open('wb') as f: w.write(f)
    w.close()
    annotated = tmp_path / 'text-box.pdf'
    add_text_box(str(pdf),0,'hello',str(annotated))
    annotation = PdfReader(annotated).pages[0]['/Annots'][0].get_object()
    assert annotation['/Subtype']=='/FreeText'
    assert annotation['/Contents']=='hello'
    wm=tmp_path/'wm.pdf'; add_watermark(str(pdf),'DRAFT',str(wm))
    assert len(PdfReader(wm).pages)==2
    numbered=tmp_path/'numbered.pdf'; add_page_numbers(str(pdf),str(numbered))
    assert len(PdfReader(numbered).pages)==2
    txt=tmp_path/'text.txt'; export_text(str(numbered),str(txt))
    assert 'Sayfa 1' in txt.read_text(encoding='utf8')
    pngfolder=tmp_path/'pictures';pngfolder.mkdir()
    files=pdf_to_images(str(pdf),str(pngfolder),scale=.7)
    assert len(files)==2 and all(f.stat().st_size>0 for f in files)
    image=tmp_path/'photo.png';Image.new('RGB',(100,100),'blue').save(image)
    im_pdf=tmp_path/'images.pdf'; images_to_pdf([str(image),str(image)],str(im_pdf))
    assert len(PdfReader(im_pdf).pages)==2


def test_existing_png_refusal(tmp_path):
    pdf=tmp_path/'input.pdf';w=PdfWriter();w.add_blank_page(width=100,height=100)
    with pdf.open('wb') as f:w.write(f)
    w.close()
    dst=tmp_path/'input_sayfa_001.png';dst.write_bytes(b'original')
    import pytest
    with pytest.raises(FileExistsError):pdf_to_images(str(pdf),str(tmp_path))
    assert dst.read_bytes()==b'original'
