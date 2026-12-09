"""Explicitly install Argos Translate language model requested by user."""
import sys

try:
    from translation_engine import LANGS
except ImportError:
    LANGS = {
        'tr', 'en', 'de', 'fr', 'es', 'it', 'pt', 'ru',
        'ar', 'zh', 'ja', 'ko', 'nl', 'pl', 'sv', 'el', 'hi', 'uk',
    }
source = sys.argv[1] if len(sys.argv)>1 else 'en'
target = sys.argv[2] if len(sys.argv)>2 else 'tr'
if source not in LANGS or target not in LANGS or source == target:
    raise SystemExit('Desteklenmeyen dil kodları. Örnek: en tr')
try:
    import argostranslate.package as package
except ImportError:
    raise SystemExit('Önce argostranslate yükleyin: python -m pip install argostranslate')
print('Argos paket listesi indiriliyor...')
package.update_package_index()
available = package.get_available_packages()
match = next((p for p in available if p.from_code==source and p.to_code==target),None)
if not match:
    raise SystemExit(f'{source} -> {target} çevrim dışı dil paketi bulunamadı.')
print(f'Dil paketi indiriliyor ve kuruluyor: {source} -> {target}')
path = match.download()
package.install_from_path(path)
print('Dil modeli kuruldu.')
