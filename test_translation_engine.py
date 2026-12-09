import io
import json
import unittest
from urllib.error import HTTPError
from unittest.mock import patch
import translation_engine as t

class Response:
    def __init__(self, payload):
        raw = payload if isinstance(payload, (dict, list)) else {'responseStatus':200,'responseData':{'translatedText':payload}}
        self.b = io.BytesIO(json.dumps(raw).encode())
    def __enter__(self):return self
    def __exit__(self,*args):pass
    def read(self,*args):return self.b.read(*args)

class Tests(unittest.TestCase):
    def test_chunk_roundtrip(self):
        s=('This is a sentence. '*100)+' Türkçe şiir 😀'
        self.assertEqual(''.join(t._pieces(s)),s)
        self.assertTrue(all(len(x.encode('utf8'))<=420 for x in t._pieces(s)))
    def test_offline_missing(self):
        with patch.dict('sys.modules', {'argostranslate':None}):
            with self.assertRaises(t.TranslationError):t.translate('Hello','en','tr','offline')
    def test_empty(self):
        with self.assertRaises(t.TranslationError):t.translate('   ')
    def test_same_language(self):
        self.assertEqual(t.translate('merhaba','tr','tr'),'merhaba')
    def test_invalid_provider(self):
        with self.assertRaises(t.TranslationError):t.translate('Hello','en','tr','oops')
    def test_online_mock(self):
        with patch.object(t,'urlopen',return_value=Response('Merhaba')) as mock:
            self.assertEqual(t.translate('Hello','en','tr','mymemory'),'Merhaba')
            self.assertIn('api.mymemory.translated.net',mock.call_args.args[0].full_url)
    def test_network_error(self):
        with patch.object(t,'urlopen',side_effect=OSError('SSL EOF')):
            with self.assertRaisesRegex(t.TranslationError,'MyMemory bağlantısı'):t.translate('Hello','en','tr','mymemory')
    def test_only_requested_provider(self):
        with patch.object(t,'_google_translate',side_effect=AssertionError('wrong provider')):
            with patch.object(t,'urlopen',return_value=Response('Merhaba')):
                self.assertEqual(t.translate('Hello','en','tr','mymemory'),'Merhaba')
    def test_offline_detection_and_multilingual_online_pairs(self):
        with patch.dict('sys.modules', {'argostranslate':None}):
            self.assertFalse(t.has_offline_model('en','it'))
            self.assertTrue(t.has_offline_model('it','it'))
            self.assertEqual(t.default_translation_provider('en','it'),'google')
        with patch.object(t,'urlopen',side_effect=[Response('Ciao'), Response('你好')]) as mock:
            self.assertEqual(t.translate('Hello','en','it','mymemory'),'Ciao')
            self.assertIn('langpair=en%7Cit',mock.call_args_list[0].args[0].full_url)
            self.assertEqual(t.translate('Hello','en','zh','mymemory'),'你好')
            self.assertIn('langpair=en%7Czh-CN',mock.call_args_list[1].args[0].full_url)

    def test_mymemory_http_429_reports_quota_and_never_switches_provider(self):
        err = HTTPError('https://api.mymemory.translated.net/get', 429, 'Too Many Requests', None, None)
        with patch.object(t, '_google_translate', side_effect=AssertionError('wrong provider')):
            with patch.object(t, 'urlopen', side_effect=err):
                with self.assertRaisesRegex(t.TranslationError, r'HTTP 429|kullanım sınırına'):
                    t.translate('Hello', 'en', 'it', 'mymemory')

    def test_mymemory_warning_payload_rejected(self):
        warn_payload = {
            'responseStatus': 429,
            'responseData': {'translatedText': 'MYMEMORY WARNING: YOU USED ALL AVAILABLE FREE TRANSLATIONS FOR TODAY.'},
        }
        with patch.object(t, 'urlopen', return_value=Response(warn_payload)):
            with self.assertRaisesRegex(t.TranslationError, r'HTTP 429|kullanım sınırına'):
                t.translate('Hello', 'en', 'it', 'mymemory')

    def test_google_translate_stdlib_post_mock(self):
        google_payload = [[['Ciao mondo.', 'Hello world.', None, None, 10]], None, 'en']
        with patch.object(t, 'urlopen', return_value=Response(google_payload)) as mock:
            out = t.translate('Hello world.', 'en', 'it', 'google')
            self.assertEqual(out, 'Ciao mondo.')
            req = mock.call_args.args[0]
            self.assertIn('translate.googleapis.com/translate_a/single', req.full_url)
            self.assertIn('sl=en', req.full_url)
            self.assertIn('tl=it', req.full_url)
            self.assertIsNotNone(req.data)

if __name__=='__main__':unittest.main()
