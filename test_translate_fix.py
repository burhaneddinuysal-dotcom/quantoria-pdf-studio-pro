import sys, types, unittest
from unittest.mock import patch
from smart_tools import split_translation_text, translate_text

class FakeTranslator:
    calls=[]
    def __init__(self,source,target): self.target=target
    def translate(self, text):
        self.calls.append(text)
        return 'TR:' + text

class Tests(unittest.TestCase):
    def test_chunks_round_trip(self):
        for text in ['a'*2500, 'Hello. '+('Next sentence. '*120), 'a\n\nb\n'*300, ' Türkçe kelime  ' * 140]:
            chunks=split_translation_text(text)
            self.assertEqual(''.join(chunks),text)
            self.assertTrue(all(len(c)<=850 for c in chunks))
    def test_translates_batches(self):
        mod=types.ModuleType('deep_translator');mod.GoogleTranslator=FakeTranslator
        FakeTranslator.calls=[]
        with patch.dict(sys.modules, {'deep_translator':mod}):
            out=translate_text('Hello world. '*180,'tr')
        self.assertIn('TR:',out)
        self.assertGreater(len(FakeTranslator.calls),1)
        self.assertTrue(all(len(c)<=850 for c in FakeTranslator.calls))
    def test_connection_error_sanitized(self):
        class Broken(FakeTranslator):
            def translate(self,text): raise RuntimeError('HTTPSConnectionPool full private sentence')
        mod=types.ModuleType('deep_translator');mod.GoogleTranslator=Broken
        with patch.dict(sys.modules,{'deep_translator':mod}), patch('time.sleep'):
            with self.assertRaises(RuntimeError) as e:
                translate_text('An example', 'tr')
        self.assertIn('güvenli bağlantı',str(e.exception))
        self.assertNotIn('private sentence',str(e.exception))
    def test_invalid(self):
        with self.assertRaises(ValueError): translate_text('x','xx')
        with self.assertRaises(ValueError): translate_text('  ','tr')

if __name__=='__main__': unittest.main()
