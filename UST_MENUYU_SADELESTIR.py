from pathlib import Path
import ast
import shutil
import sys
from datetime import datetime

BASE = Path(__file__).resolve().parent
MAIN = BASE / 'main.py'
START = "        smart_menu = menu.addMenu('Quantoria Akıllı Metin')"
END = "        annotate = menu.addMenu('Açıklamalar')"

def apply(path=MAIN):
    if not path.is_file():
        raise FileNotFoundError(f'main.py bulunamadı: {path}')
    raw = path.read_bytes()
    source = raw.decode('utf-8-sig')
    if START not in source:
        if "menu.addMenu('Metin ve Sağ Tık Araçları')" not in source and "menu.addMenu('Quantoria Akıllı Metin')" not in source:
            print('Bu iki üst menü zaten kaldırılmış; işlem gerekmiyor.')
            return False
        raise RuntimeError('Menü düzeni beklenen sürümden farklı. main.py değiştirilmedi.')
    if source.count(START) != 1 or source.count(END) != 1:
        raise RuntimeError('Menü sınırları benzersiz değil. main.py değiştirilmedi.')
    before, rest = source.split(START, 1)
    segment, after = rest.split(END, 1)
    if "context_menu = menu.addMenu('Metin ve Sağ Tık Araçları')" not in segment:
        raise RuntimeError('Sağ tık araçları üst menüsü bu blokta bulunamadı. main.py değiştirilmedi.')
    updated = before + END + after
    ast.parse(updated, filename='main.py')
    for keep in ['def contextMenuEvent(self,event):', "if action == 'translate':", "if action == 'copy_rich':", 'def smart_fix_selection(self):']:
        if keep not in updated:
            raise RuntimeError(f'Korunması gereken araç bulunamadı: {keep}')
    backup = path.with_name('main.py.menu_yedek_' + datetime.now().strftime('%Y%m%d_%H%M%S'))
    if backup.exists():
        raise FileExistsError(f'Yedek zaten var: {backup}')
    shutil.copy2(path, backup)
    tmp = path.with_name('main.py.menu_tmp')
    tmp.write_bytes((b'\xef\xbb\xbf' if raw.startswith(b'\xef\xbb\xbf') else b'') + updated.encode('utf-8'))
    tmp.replace(path)
    print('Üst menüler kaldırıldı: Quantoria Akıllı Metin / Metin ve Sağ Tık Araçları')
    print('PDF üzerindeki sağ tık menüsü, işlevler ve diğer menüler korundu.')
    print(f'Yedek: {backup.name}')
    return True

if __name__ == '__main__':
    try:
        apply()
    except Exception as exc:
        print('[HATA]', exc)
        sys.exit(1)
