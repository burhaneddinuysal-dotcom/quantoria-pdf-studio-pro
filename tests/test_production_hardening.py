import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pytest, fitz
from pypdf import PdfReader, PdfWriter
from pdf_core import merge, extract, encrypt
from security_tools import encrypt_with_permissions, remove_security
from bilingual_pdf import _fit_textbox, create_bilingual_pdf
from ai_detector import analyze_ai_traces
from production_recovery import protected_replace

@pytest.fixture
def sample(tmp_path):
    path=tmp_path/'sample.pdf'
    with fitz.open() as doc:
        page=doc.new_page();page.insert_text((72,72),'A short human written document. Example text.');doc.save(path)
    return path

def test_owner_password(sample,tmp_path):
    secured=tmp_path/'secured.pdf';out=tmp_path/'unlocked.pdf'
    encrypt_with_permissions(str(sample),str(secured),user_password='reader',owner_password='owner',allow_copy=False)
    with pytest.raises(ValueError):remove_security(str(secured),str(out),'reader')
    assert not out.exists()
    remove_security(str(secured),str(out),'owner')
    assert not PdfReader(out).is_encrypted

def test_owner_only(sample,tmp_path):
    secured=tmp_path/'secured.pdf';out=tmp_path/'unlocked.pdf'
    encrypt_with_permissions(str(sample),str(secured),owner_password='owner',allow_copy=False)
    with pytest.raises(ValueError):remove_security(str(secured),str(out),'')
    with pytest.raises(ValueError):remove_security(str(secured),str(out),'wrong')
    remove_security(str(secured),str(out),'owner')
    assert not PdfReader(out).is_encrypted

def test_same_password_restrictions(sample,tmp_path):
    with pytest.raises(ValueError):encrypt_with_permissions(str(sample),str(tmp_path/'out.pdf'),user_password='same',owner_password='same',allow_copy=False)

def test_overflow_raises():
    with fitz.open() as doc:
        p=doc.new_page()
        with pytest.raises(ValueError):_fit_textbox(p,fitz.Rect(10,10,30,22),'LONG '*1000,'helv',50,(10,6))

def test_translation_failure_keeps_output(sample,tmp_path):
    out=tmp_path/'output.pdf';out.write_bytes(b'existing')
    with pytest.raises(ValueError):create_bilingual_pdf(str(sample),str(out),translator=lambda *a:'long '*4000)
    assert out.read_bytes()==b'existing'

def test_ai_no_certainty(sample):
    r=analyze_ai_traces(str(sample));assert r['calibrated'] is False
    assert 'olasılığı' in r['limitations'] and ('kanıt' in r['verdict'] or 'incelemesi' in r['verdict'])

def test_recovery_on_error(sample):
    before=sample.read_bytes()
    def fail():
        sample.write_bytes(b'changed');raise RuntimeError('simulated failure')
    with pytest.raises(RuntimeError):protected_replace(sample,fail)
    copies=list(sample.parent.glob('.*.quantoria-recovery-*.pdf'))
    assert len(copies)==1 and copies[0].read_bytes()==before

def test_recovery_success(sample):
    assert protected_replace(sample,lambda:42)==42
    assert not list(sample.parent.glob('.*.quantoria-recovery-*.pdf'))

def test_corrupt_input_preserves_existing(sample,tmp_path):
    bad=tmp_path/'bad.pdf';bad.write_bytes(b'%PDF-1.7\ncorrupt');out=tmp_path/'out.pdf';out.write_bytes(b'existing')
    with pytest.raises(Exception):merge([str(sample),str(bad)],str(out))
    assert out.read_bytes()==b'existing'

def test_password_wrong(sample,tmp_path):
    enc=tmp_path/'enc.pdf';out=tmp_path/'out.pdf'
    encrypt(str(sample),str(enc),'secret')
    with pytest.raises(ValueError):extract(str(enc),[0],str(out),'wrong')
    assert not out.exists()
    extract(str(enc),[0],str(out),'secret');assert len(PdfReader(out).pages)==1

@pytest.mark.parametrize('count',[500,1000,2000])
def test_large_pdf(count,tmp_path):
    w=PdfWriter()
    for _ in range(count):w.add_blank_page(width=300,height=400)
    src=tmp_path/'large.pdf';out=tmp_path/'subset.pdf'
    with src.open('wb') as f:w.write(f)
    w.close()
    extract(str(src),[0,count//2,count-1],str(out));assert len(PdfReader(out).pages)==3
