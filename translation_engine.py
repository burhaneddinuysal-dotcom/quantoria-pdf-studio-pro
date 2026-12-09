"""Quantoria translation providers. Remote transmission is never automatic across providers."""
from __future__ import annotations
import json
import re
import ssl
import time
import unicodedata
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

LANGS = {
    'tr', 'en', 'de', 'fr', 'es', 'it', 'pt', 'ru',
    'ar', 'zh', 'ja', 'ko', 'nl', 'pl', 'sv', 'el', 'hi', 'uk',
}
LANGUAGE_LABELS = {
    'tr': 'Türkçe', 'en': 'English', 'de': 'Deutsch', 'fr': 'Français',
    'es': 'Español', 'it': 'Italiano', 'pt': 'Português', 'ru': 'Русский',
    'ar': 'العربية', 'zh': '简体中文', 'ja': '日本語', 'ko': '한국어',
    'nl': 'Nederlands', 'pl': 'Polski', 'sv': 'Svenska', 'el': 'Ελληνικά',
    'hi': 'हिन्दी', 'uk': 'Українська',
}

_ONLINE_LANG_CODES = {'zh': 'zh-CN'}

_LIGATURES = str.maketrans({'ﬁ': 'fi', 'ﬂ': 'fl', 'ﬀ': 'ff', 'ﬃ': 'ffi', 'ﬄ': 'ffl', 'ﬅ': 'st', 'ﬆ': 'st'})
_LINE_HYPHEN_RE = re.compile(r"([^\W\d_]+['’]?)[-‐‑\u00ad][ \t]*\n+[ \t]*([^\W\d_]+)", re.UNICODE)
_LIST_ITEM_RE = re.compile(r"^(?:[•●◦▪▫–—*-]\s|\d{1,3}[.)]\s|[a-zA-ZçğıöşüÇĞİÖŞÜ][.)]\s)")
_ENDINGS = '.!?。！？؟।:'
_CLOSING = "\"'”’»）)]」』"


def _join_hyphenated_line(match) -> str:
    left, right = match.group(1), match.group(2)
    left_core = left.rstrip("'’")
    if left_core and left_core[-1].islower() and right[0].islower():
        return left + right
    if left_core.isupper() and right.isupper() and len(left_core) >= 2 and len(right) >= 2:
        return left + right
    return f"{left}-{right}"


def _merge_wrapped_lines(lines: list[str]) -> str:
    if not lines:
        return ''
    merged = [lines[0]]
    for line in lines[1:]:
        if _LIST_ITEM_RE.match(line):
            merged.append(line)
        else:
            merged[-1] = merged[-1] + ' ' + line
    return '\n'.join(merged)


def _merge_broken_paragraphs(paragraphs: list[str]) -> list[str]:
    if len(paragraphs) <= 1:
        return paragraphs
    merged = [paragraphs[0]]
    for fragment in paragraphs[1:]:
        prev = merged[-1].rstrip()
        cur = fragment.lstrip()
        if not prev or not cur:
            merged.append(fragment)
            continue
        prev_end = prev[-1]
        cur_start = cur[0]
        ends_sentence = (
            prev_end in _ENDINGS
            or (prev_end in _CLOSING and len(prev) >= 2 and prev[-2] in _ENDINGS)
        )
        lowercase_or_punct = (
            cur_start.islower()
            or cur_start.isdigit()
            or cur_start in ',;:–—-/(["\''
            or unicodedata.category(cur_start) == 'Lo'
        )
        wrapped_prose = (
            not _LIST_ITEM_RE.match(prev)
            and not _LIST_ITEM_RE.match(cur)
            and (len(prev) >= 24 or len(prev.split()) >= 4)
            and not prev.isupper()
        )
        if not ends_sentence and (lowercase_or_punct or wrapped_prose):
            merged[-1] = prev + ' ' + cur
        else:
            merged.append(fragment)
    return merged


def normalize_text_for_translation(text: str) -> str:
    """Unwrap PDF visual line breaks and rejoin hyphenated line-end splits before translating."""
    if not text or not text.strip():
        return ''
    clean = unicodedata.normalize('NFC', text)
    clean = clean.replace('\r\n', '\n').replace('\r', '\n')
    clean = re.sub(r'\u00ad[ \t]*\n+[ \t]*', '', clean)
    clean = clean.replace('\u00ad', '').replace('\u200b', '').translate(_LIGATURES)
    clean = _LINE_HYPHEN_RE.sub(_join_hyphenated_line, clean)
    paragraphs = []
    for block in re.split(r'\n[ \t]*\n+', clean):
        lines = [' '.join(line.split()) for line in block.split('\n') if line.strip()]
        if lines:
            paragraphs.append(_merge_wrapped_lines(lines))
    paragraphs = _merge_broken_paragraphs(paragraphs)
    return '\n\n'.join(paragraphs)


class TranslationError(RuntimeError):
    pass


def _pieces(text: str, max_bytes: int = 420) -> list[str]:
    """Chunk on UTF-8 size while retaining all characters; UTF-8 URL encoded payload stays small."""
    if not text:
        return []
    pieces = []
    remaining = text
    while remaining:
        current = []
        used = 0
        for char in remaining:
            length = len(char.encode('utf-8'))
            if current and used + length > max_bytes:
                break
            current.append(char)
            used += length
        if not current:
            raise TranslationError('Metin uygun parçalara ayrılamadı.')
        limit = len(current)
        if limit < len(remaining):
            segment = ''.join(current)
            cut = max(segment.rfind('. '), segment.rfind('! '), segment.rfind('? '), segment.rfind('\n'),segment.rfind(' '))
            if cut > limit//2:
                limit = cut + (2 if segment[cut:cut+2] in ('. ','! ','? ') else 1)
        pieces.append(remaining[:limit])
        remaining = remaining[limit:]
    return pieces


def _mymemory_translate(text: str, source: str, target: str) -> str:
    pieces = _pieces(text, 420)
    results = []
    for i, piece in enumerate(pieces,1):
        if not piece.strip():
            results.append(piece)
            continue
        lead = piece[:len(piece)-len(piece.lstrip())]
        tail = piece[len(piece.rstrip()):]
        src_code = _ONLINE_LANG_CODES.get(source, source)
        dst_code = _ONLINE_LANG_CODES.get(target, target)
        data = urlencode({'q':piece.strip(),'langpair':f'{src_code}|{dst_code}'})
        req = Request('https://api.mymemory.translated.net/get?'+data,
                      headers={'User-Agent':'QuantoriaPDFStudio/1.4','Accept':'application/json'})
        try:
            with urlopen(req,timeout=16) as response:
                payload = json.load(response)
            status = int(payload.get('responseStatus', 200))
            translated = payload.get('responseData',{}).get('translatedText','')
            if status == 429 or (isinstance(translated, str) and 'MYMEMORY WARNING' in translated.upper()):
                raise TranslationError(
                    f'MyMemory ücretsiz kullanım sınırına ulaşıldı (HTTP 429, bölüm {i}/{len(pieces)}). '
                    'Çevrimiçi Google Translate sağlayıcısını seçebilirsiniz.'
                )
            if status != 200 or not isinstance(translated,str) or not translated.strip():
                raise TranslationError('MyMemory hizmeti bu metne yanıt vermedi veya kullanım sınırına ulaşıldı.')
            results.append(lead+translated+tail)
        except TranslationError:
            raise
        except HTTPError as exc:
            if exc.code == 429:
                raise TranslationError(
                    f'MyMemory ücretsiz kullanım sınırına ulaşıldı (HTTP 429, bölüm {i}/{len(pieces)}). '
                    'Çevrimiçi Google Translate sağlayıcısını seçebilirsiniz.'
                ) from exc
            raise TranslationError(
                f'MyMemory hizmeti HTTP {exc.code} hatası döndürdü (bölüm {i}/{len(pieces)}).'
            ) from exc
        except (OSError, ValueError, TypeError) as exc:
            raise TranslationError(f'MyMemory bağlantısı başarısız (bölüm {i}/{len(pieces)}). İnternet/VPN/proxy ayarlarını kontrol edin.') from exc
    return ''.join(results)


def has_offline_model(source: str, target: str) -> bool:
    """Return True if an offline Argos Translate package exists for ``source -> target``."""
    if source == target:
        return True
    try:
        import argostranslate.translate as argos
        langs = argos.get_installed_languages()
    except Exception:
        return False
    dst = next((lang for lang in langs if lang.code == target), None)
    if dst is None:
        return False
    if source == "auto":
        return any(lang.code != target and lang.get_translation(dst) is not None for lang in langs)
    src = next((lang for lang in langs if lang.code == source), None)
    if src is None:
        return False
    try:
        return src.get_translation(dst) is not None
    except Exception:
        return False


def default_translation_provider(source: str, target: str) -> str:
    """Return 'offline' when the local Argos model exists, otherwise 'google'."""
    return 'offline' if has_offline_model(source, target) else 'google'


def _offline_translate(text: str, source: str, target: str) -> str:
    try:
        import argostranslate.translate as argos
    except ImportError as exc:
        raise TranslationError(
            'Çevrim dışı çeviri bileşeni kurulu değil. Tüm 18 dil için MyMemory / Google Translate (çevrimiçi) kullanabilir '
            'veya kaynak sürümde CEVRIMDISI_MODEL_KUR.bat dosyasını çalıştırabilirsiniz.'
        ) from exc
    langs = argos.get_installed_languages()
    src = next((lang for lang in langs if lang.code == source), None)
    dst = next((lang for lang in langs if lang.code == target), None)
    translation = None
    if src is not None and dst is not None:
        try:
            translation = src.get_translation(dst)
        except Exception:
            translation = None
    if src is None or dst is None or translation is None:
        raise TranslationError(
            f'Çevrim dışı {source} → {target} dil modeli kurulu değil. Tüm 18 dil için MyMemory / Google Translate (çevrimiçi) '
            f'seçebilir veya kaynak sürümde CEVRIMDISI_MODEL_KUR.bat {source} {target} çalıştırabilirsiniz.'
        )
    try:
        out_paras = []
        for para in text.split('\n\n'):
            if not para.strip():
                continue
            if '\n' in para:
                lines = [translation.translate(line).strip() if line.strip() else '' for line in para.split('\n')]
                out_paras.append('\n'.join(line for line in lines if line))
            else:
                out_paras.append(translation.translate(para).strip())
        result = '\n\n'.join(out_paras)
    except Exception as exc:
        raise TranslationError('Çevrim dışı çeviri başarısız: gerekli dil çifti kurulmamış olabilir.') from exc
    if not result.strip():
        raise TranslationError('Çevrim dışı motor boş sonuç döndürdü.')
    return result


def _google_translate(text: str, source: str, target: str) -> str:
    src_code = _ONLINE_LANG_CODES.get(source, source)
    dst_code = _ONLINE_LANG_CODES.get(target, target)
    endpoint = 'https://translate.googleapis.com/translate_a/single?' + urlencode({
        'client': 'gtx',
        'sl': src_code,
        'tl': dst_code,
        'dt': 't',
    })
    headers = {
        'User-Agent': 'Mozilla/5.0',
        'Content-Type': 'application/x-www-form-urlencoded; charset=utf-8',
        'Accept': 'application/json',
    }
    result = []
    pieces = _pieces(text, 1600)
    for i, piece in enumerate(pieces, 1):
        if not piece.strip():
            result.append(piece)
            continue
        lead = piece[:len(piece) - len(piece.lstrip())]
        tail = piece[len(piece.rstrip()):]
        body = urlencode({'q': piece.strip()}).encode('utf-8')
        translated = ''
        for attempt in range(2):
            req = Request(endpoint, data=body, headers=headers)
            try:
                with urlopen(req, timeout=16) as response:
                    data = json.load(response)
                translated = ''.join(seg[0] for seg in (data[0] or []) if seg and seg[0])
                if not translated.strip():
                    raise ValueError('Boş yanıt')
                break
            except HTTPError as exc:
                if exc.code == 429 and attempt == 0:
                    time.sleep(0.8)
                    continue
                if exc.code == 429:
                    raise TranslationError(
                        f'Google çeviri kullanım sınırına ulaşıldı (HTTP 429, bölüm {i}/{len(pieces)}). '
                        'Alternatif olarak MyMemory veya çevrim dışı motoru deneyin.'
                    ) from exc
                raise TranslationError(
                    f'Google çeviri hizmeti HTTP {exc.code} hatası döndürdü (bölüm {i}/{len(pieces)}).'
                ) from exc
            except (OSError, ValueError, TypeError, IndexError, KeyError) as exc:
                raise TranslationError(
                    f'Google çeviri bağlantısı başarısız (bölüm {i}/{len(pieces)}). '
                    'SSL/ağ engeli olabilir. Alternatif olarak MyMemory veya çevrim dışı motoru seçin.'
                ) from exc
        result.append(lead + translated + tail)
    return ''.join(result)


def translate(text: str, source: str = 'en', target: str = 'tr', provider: str = 'mymemory') -> str:
    if source not in LANGS or target not in LANGS:
        raise TranslationError('Desteklenmeyen dil seçimi.')
    if source == target:
        return text
    if not text or not text.strip():
        raise TranslationError('Çevirmek için metin seçin.')
    if len(text) > 15000:
        raise TranslationError('Tek seferde en fazla 15.000 karakter seçin.')
    services = {'mymemory':_mymemory_translate,'offline':_offline_translate,'google':_google_translate}
    if provider not in services:
        raise TranslationError('Bilinmeyen çeviri sağlayıcısı.')
    normalized = normalize_text_for_translation(text)
    if not normalized:
        raise TranslationError('Çevirmek için metin seçin.')
    return services[provider](normalized,source,target)
