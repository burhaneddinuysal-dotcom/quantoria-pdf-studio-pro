import tempfile
from pathlib import Path
import fitz
from search_engine import search_document

def build_pdf(path):
    with fitz.open() as d:
        p=d.new_page()
        p.insert_text((72,72),'Merhaba dunya merhaba dunya')
        p=d.new_page()
        p.insert_text((72,72),'Istanbul PDF arama')
        p.insert_text((72,100),'PDF arama ikinci sonuc')
        d.save(path)

def test_search():
    with tempfile.TemporaryDirectory() as tmp:
        path=str(Path(tmp)/'ornek.pdf');build_pdf(path)
        assert len(search_document(path,'merhaba'))==2
        assert len(search_document(path,'PDF'))==2
        assert [p for p,_ in search_document(path,'dunya')]==[0,0]
        assert len(search_document(path,'yok'))==0
        assert len(search_document(path,''))==0
        assert len(search_document(path,'istanbul'))==1
        assert len(search_document(path,'PDF arama'))==2
        assert search_document(path,'pdf')[0][1][2]>search_document(path,'pdf')[0][1][0]
        print('8 search assertions passed')
if __name__=='__main__': test_search()
