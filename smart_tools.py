"""Quantoria selection intelligence: conservative offline corrections and opt-in online services.

All PDF writes remain in main.py's existing guarded replace/edit mechanism.
Never silently send document content to a third party.
"""
from __future__ import annotations
import re
import json
from urllib.request import Request, urlopen
from urllib.parse import quote

# Deliberately modest Turkish suggestions: not a full morphological spelling checker.
COMMON_TR = {
    "yanlız":"yalnız", "herkez":"herkes", "şöför":"şoför",
    "orjinal":"orijinal", "traş":"tıraş", "laboratuar":"laboratuvar",
    "döküman":"doküman", "müsade":"müsaade", "süpriz":"sürpriz",
    "birşey":"bir şey", "hiçbirşey":"hiçbir şey", "pekçok":"pek çok",
    "yada":"ya da", "şuan":"şu an", "birçok":"birçok",
    "değilmi":"değil mi", "herhangibir":"herhangi bir",
}
DOI_RE = re.compile(r"(?<![\w])10\.\d{4,9}/[^\s<>\"\'\]\)\}]+", re.I)

def suggest_turkish(text: str) -> list[dict]:
    """Return cautious, reviewable suggestions with offsets; never change text."""
    result=[]
    for match in re.finditer(r"[A-Za-zÇĞİÖŞÜçğıöşü]+", text):
        old=match.group(); new=COMMON_TR.get(old.casefold())
        if new and new != old.casefold():
            if old[0].isupper(): new=new[0].upper()+new[1:]
            result.append({"start":match.start(),"end":match.end(),"original":old,"suggestion":new,"reason":"Yaygın yazım önerisi"})
    for match in re.finditer(r" {2,}", text):
        result.append({"start":match.start(),"end":match.end(),"original":match.group(),"suggestion":" ","reason":"Tekrarlanan boşluk"})
    return sorted(result,key=lambda r:r['start'])

def apply_suggestions(text: str, suggestions: list[dict]) -> str:
    """Apply non-overlapping offset-based suggestions safely, right to left."""
    used=len(text)
    result=text
    for item in sorted(suggestions,key=lambda v:v['start'],reverse=True):
        a,b=item['start'],item['end']
        if not (0<=a<b<=used) or text[a:b]!=item['original']:
            raise ValueError('Geçersiz ya da çakışan öneri.')
        result=result[:a]+item['suggestion']+result[b:]
        used=a
    return result

def smart_cleanup(text: str) -> tuple[str,list[dict]]:
    proposals=suggest_turkish(text)
    return apply_suggestions(text,proposals), proposals

def find_dois(text: str) -> list[str]:
    found=[]
    for match in DOI_RE.finditer(text):
        doi=match.group().rstrip('.,;:')
        if doi.lower() not in {v.lower() for v in found}:found.append(doi)
    return found

def verify_doi(doi: str, timeout: int = 9) -> dict:
    """Fetch Crossref metadata for a DOI; online, only after explicit UI consent."""
    if not re.fullmatch(r'10\.\d{4,9}/[^\s<>]+',doi,re.I):
        raise ValueError('Geçersiz DOI biçimi.')
    url='https://api.crossref.org/works/'+quote(doi,safe='')
    request=Request(url,headers={'User-Agent':'QuantoriaPDFStudio/1.3 (DOI metadata validation)','Accept':'application/json'})
    with urlopen(request,timeout=timeout) as response:
        if response.status != 200:raise RuntimeError('Crossref yanıt kodu: '+str(response.status))
        data=json.load(response)['message']
    return {'doi':data.get('DOI',doi), 'title':(data.get('title') or [''])[0],
            'journal':(data.get('container-title') or [''])[0],
            'year': next(iter((data.get('published') or {}).get('date-parts') or [[None]]))[0],
            'url':data.get('URL',''), 'authors':', '.join(
                a.get('family','') for a in data.get('author',[])[:5]), 'source':'Crossref'}

def split_translation_text(text: str, max_chars: int = 850) -> list[str]:
    """Split paragraphs into bounded requests while preserving their whitespace."""
    if max_chars < 20:
        raise ValueError('Çeviri parçası sınırı çok küçük.')
    if not text:
        return []
    # Keep every newline / space; joining all chunks reproduces the input exactly.
    chunks = []
    remaining = text
    while remaining:
        if len(remaining) <= max_chars:
            chunks.append(remaining)
            break
        window = remaining[:max_chars + 1]
        # Prefer paragraph breaks, then sentence boundaries, then spaces.
        breaks = [window.rfind('\n\n'), window.rfind('. '),
                  window.rfind('! '), window.rfind('? '), window.rfind('\n'), window.rfind(' ')]
        cutoff = next((v + (2 if window[v:v+2] in ('. ', '! ', '? ', '\n\n') else 1)
                       for v in breaks if v >= max_chars // 3), max_chars)
        cutoff = min(cutoff, max_chars)
        chunks.append(remaining[:cutoff])
        remaining = remaining[cutoff:]
    return chunks


def translate_text(text: str, target: str = 'en') -> str:
    """Translate user-approved selection in bounded chunks; keep TLS validation enabled.

    Note: GoogleTranslator is an unofficial web-based client. It can fail if
    Google blocks or closes its endpoint; no successful translation is promised.
    """
    from translation_engine import LANGS as _TRANSLATION_LANGS, _ONLINE_LANG_CODES
    if target not in _TRANSLATION_LANGS:
        raise ValueError('Desteklenmeyen hedef dil.')
    if not text or not text.strip():
        raise ValueError('Çevirmek için metin seçin.')
    if len(text) > 15000:
        raise ValueError('Tek seferde en fazla 15.000 karakter seçin.')
    try:
        from deep_translator import GoogleTranslator
    except ImportError as exc:
        raise RuntimeError('Çeviri modülü bulunamadı. AKILLI_ARACLAR_KUR.bat dosyasını çalıştırın.') from exc

    import time
    translator = GoogleTranslator(source='auto', target=_ONLINE_LANG_CODES.get(target, target))
    result = []
    parts = split_translation_text(text, 850)
    for idx, part in enumerate(parts, 1):
        if not part.strip():
            result.append(part)
            continue
        # Preserve leading/trailing whitespace without sending it to the service.
        leading = len(part) - len(part.lstrip())
        trailing = len(part) - len(part.rstrip())
        content = part.strip()
        last_error = None
        for attempt in range(2):
            try:
                converted = translator.translate(content)
                if not isinstance(converted, str) or not converted.strip():
                    raise RuntimeError('Boş çeviri yanıtı')
                result.append(part[:leading] + converted + (part[len(part)-trailing:] if trailing else ''))
                last_error = None
                break
            except Exception as exc:
                last_error = exc
                if attempt == 0:
                    time.sleep(0.6)
        if last_error is not None:
            raise RuntimeError(
                f'Çeviri sunucusuna güvenli bağlantı kurulamadı veya bağlantı kesildi '
                f'(parça {idx}/{len(parts)}). İnternet, VPN, proxy ve güvenlik yazılımını '
                'kontrol edin; kısa bir metinle tekrar deneyin. Sorun devam ederse '
                'Google çeviri uç noktası geçici olarak erişilemiyor olabilir. '
                'SSL doğrulamasını kapatmayın.'
            ) from last_error
    return ''.join(result)
