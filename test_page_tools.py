from pathlib import Path
from tempfile import TemporaryDirectory
from pypdf import PdfReader, PdfWriter
from page_tools import add_blank_pages, insert_pdf_pages, duplicate_pages, move_pages


def make(path, widths):
    w=PdfWriter()
    for x in widths: w.add_blank_page(width=x,height=842)
    with open(path,'wb') as f: w.write(f)
    w.close()


def widths(p):
    return [int(pg.mediabox.width) for pg in PdfReader(str(p)).pages]


def test():
    with TemporaryDirectory() as folder:
        d=Path(folder); src=d/'orig.pdf'; other=d/'other.pdf'
        make(src,[500,510,520]); make(other,[600,610])
        assert widths(add_blank_pages(src,0,1,d/'blank.pdf')) == [500,500,510,520]
        assert widths(add_blank_pages(src,3,2,d/'blankend.pdf')) == [500,510,520,520,520]
        assert widths(insert_pdf_pages(src,other,[1,0],1,d/'insert.pdf')) == [500,610,600,510,520]
        assert widths(duplicate_pages(src,[2,0],2,d/'dup.pdf')) == [500,510,520,500,520]
        assert widths(move_pages(src,[0],3,d/'move.pdf')) == [510,520,500]
        assert widths(move_pages(src,[2],0,d/'move2.pdf')) == [520,500,510]
        assert widths(src) == [500,510,520]
        for fn,args in [
            (add_blank_pages,(src,-1,1,d/'invalid1.pdf')),
            (insert_pdf_pages,(src,other,[5],0,d/'invalid2.pdf')),
            (duplicate_pages,(src,[3],0,d/'invalid3.pdf')),
            (move_pages,(src,[0],5,d/'invalid4.pdf')),
        ]:
            try:fn(*args)
            except ValueError:pass
            else:raise AssertionError('Invalid operation unexpectedly accepted')
        print('Sayfa araçları: 11 senaryo başarılı')

if __name__=='__main__':test()
