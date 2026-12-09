# Quantoria 1.3: restore missing project modules without overwriting existing files.
from pathlib import Path
import ast
import importlib.util
import shutil
import sys

root = Path(__file__).resolve().parent
bundle = root / "modules"
known = {p.stem for p in bundle.glob("*.py")}
entry = root / "main.py"
if not entry.exists():
    print("[HATA] main.py bu klasorde yok. Bu arac dosyasini Quantoria klasorune kopyalayin.")
    sys.exit(1)
try:
    tree = ast.parse(entry.read_text(encoding="utf-8-sig"))
except Exception as ex:
    print("[HATA] main.py okunamadi:", ex)
    sys.exit(1)
imports = set()
for node in ast.walk(tree):
    if isinstance(node, ast.ImportFrom) and node.module:
        imports.add(node.module.split('.')[0])
    elif isinstance(node, ast.Import):
        imports.update(x.name.split('.')[0] for x in node.names)
missing = sorted(known.intersection(imports))
restored=[]
for mod in missing:
    dest=root/(mod+'.py')
    if not dest.exists():
        shutil.copy2(bundle/(mod+'.py'),dest)
        restored.append(dest.name)
print('Yuklenen eksik proje modulleri:', ', '.join(restored) if restored else 'Yok')
for mod in sorted(known):
    if (root/(mod+'.py')).exists():
        try: ast.parse((root/(mod+'.py')).read_text(encoding='utf-8-sig'))
        except SyntaxError as ex:
            print('[HATA] Sozdizimi:', mod, ex)
            sys.exit(1)
for mod in ['PySide6','pypdfium2','pypdf','PIL','pymupdf','reportlab']:
    if importlib.util.find_spec(mod) is None:
        print('[EKSIK DIS PAKET]', mod, ': KUR_WINDOWS.bat calistirin')
print('Kontrol tamamlandi. BASLAT.bat ile deneyin.')
