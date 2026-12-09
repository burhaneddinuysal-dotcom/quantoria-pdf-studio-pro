import tempfile
import unittest
from pathlib import Path
from pypdf import PdfReader, PdfWriter
from pdf_core import parse_pages, merge, extract, delete_pages, rotate, encrypt, metadata


class CoreTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.root = Path(self.folder.name)
        self.first = self.root / 'first.pdf'
        self.second = self.root / 'second.pdf'
        for p, count in ((self.first,3),(self.second,2)):
            writer = PdfWriter()
            for i in range(count):
                writer.add_blank_page(width=612, height=792)
            writer.add_metadata({'/Title': p.stem})
            writer.write(str(p))
            writer.close()

    def tearDown(self):
        self.folder.cleanup()

    def test_parse(self):
        self.assertEqual(parse_pages('1, 3-5,3', 5), [0,2,3,4])
        for bad in ['1-0','0','6','x','1,','3-2']:
            with self.assertRaises(ValueError):
                parse_pages(bad,5)

    def test_merge(self):
        out = self.root/'merged.pdf'
        merge([str(self.first),str(self.second)], str(out))
        self.assertEqual(len(PdfReader(out).pages), 5)

    def test_extract(self):
        out = self.root/'extract.pdf'
        extract(str(self.first),[2,0],str(out))
        self.assertEqual(len(PdfReader(out).pages), 2)

    def test_delete(self):
        out = self.root/'delete.pdf'
        delete_pages(str(self.first),[0,2],str(out))
        self.assertEqual(len(PdfReader(out).pages), 1)
        with self.assertRaises(ValueError):
            delete_pages(str(self.first),[0,1,2],str(out))

    def test_rotate(self):
        out = self.root/'rotated.pdf'
        rotate(str(self.first),[1],90,str(out))
        reader = PdfReader(out)
        self.assertEqual([p.get('/Rotate', 0) for p in reader.pages], [0,90,0])

    def test_encrypt(self):
        out = self.root/'protected.pdf'
        encrypt(str(self.first),str(out),'test-pw')
        reader = PdfReader(out)
        self.assertTrue(reader.is_encrypted)
        self.assertEqual(len(reader.pages) if reader.decrypt('test-pw') else -1, 3)

    def test_metadata(self):
        self.assertEqual(metadata(str(self.first))['Title'], 'first')

    def test_source_protection(self):
        with self.assertRaises(ValueError):
            extract(str(self.first),[0],str(self.first))


if __name__ == '__main__':
    unittest.main()


class NewCoreTests(unittest.TestCase):
    setUp = CoreTests.setUp
    tearDown = CoreTests.tearDown
    def test_reorder(self):
        from pdf_core import reorder
        from pypdf.generic import NameObject, TextStringObject
        # mark source pages, then verify permutation preserves content ordering
        w = PdfWriter()
        for label in ('A', 'B', 'C'):
            p = w.add_blank_page(width=612, height=792)
            p[NameObject('/QuantoriaTest')] = TextStringObject(label)
        w.write(str(self.first)); w.close()
        out = self.root / 'reordered.pdf'
        reorder(str(self.first), [2, 0, 1], str(out))
        self.assertEqual([p['/QuantoriaTest'] for p in PdfReader(out).pages], ['C', 'A', 'B'])
        with self.assertRaises(ValueError):
            reorder(str(self.first), [0, 0, 1], str(self.root / 'bad.pdf'))

    def test_split(self):
        from pdf_core import split_every
        paths = split_every(str(self.first), 2, str(self.root))
        self.assertEqual([len(PdfReader(x).pages) for x in paths], [2, 1])
        with self.assertRaises(FileExistsError):
            split_every(str(self.first), 2, str(self.root))

    def test_note(self):
        from pdf_core import add_note
        out = self.root / 'noted.pdf'
        add_note(str(self.first), 0, 'Test note', str(out))
        self.assertEqual(len(PdfReader(out).pages[0]['/Annots']), 1)
        self.assertEqual(PdfReader(out).pages[0]['/Annots'][0].get_object()['/Contents'], 'Test note')
        with self.assertRaises(ValueError):
            add_note(str(self.first), 0, '', str(self.root/'empty.pdf'))
