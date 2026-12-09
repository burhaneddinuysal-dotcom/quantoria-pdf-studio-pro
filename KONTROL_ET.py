# Quantoria PDF Studio Professional 1.0 import / dependency diagnostic
from pathlib import Path
import ast
import importlib
import traceback

base = Path(__file__).resolve().parent
print('Klasor:', base)
print('Python dosyalari:')
for name in ('main.py','pdf_core.py','pro_tools.py'):
    file = base / name
    print(' -',name, 'VAR' if file.exists() else 'YOK')

try:
    for module in ('pdf_core', 'pro_tools'):
        actual = importlib.import_module(module)
        print(module, 'yuklendi:', getattr(actual,'__file__','?'))
    import pdf_core
    required = ('words_on_page','selected_word_range','insert_text_at', 'replace_text_at','search_words','find_word_at')
    missing = [n for n in required if not callable(getattr(pdf_core,n,None))]
    if missing:
        raise RuntimeError('Eksik PDF fonksiyonlari: ' + ', '.join(missing))
    main_path = base / 'main.py'
    if main_path.exists():
        tree = ast.parse(main_path.read_text(encoding='utf-8'))
        for stmt in tree.body:
            if isinstance(stmt, ast.ImportFrom) and stmt.module in ('pdf_core','pro_tools'):
                module = importlib.import_module(stmt.module)
                for imported in stmt.names:
                    if not hasattr(module, imported.name):
                        raise RuntimeError(f'{stmt.module} icinde eksik: {imported.name}')
    print('BASARILI: main.py cekirdek importlari uyumlu.')
except Exception:
    traceback.print_exc()
    raise SystemExit(1)
