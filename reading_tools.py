"""Local asynchronous speech; PDF content is never sent to a service."""
from collections import deque
import os
from pathlib import Path
import re
import unicodedata

import fitz
from PySide6.QtCore import QObject, QTimer, Signal, QLocale
from PySide6.QtTextToSpeech import QTextToSpeech
from speech_citations import omit_sentence_citations
from speech_prosody import speech_units
from speech_languages import (
    LOCALES,
    SPEECH_LANGUAGE_LABELS,
    default_neural_voice,
    detect_speech_language,
    neural_voices_for_language,
    normalize_language,
)


_NON_WORD_RE = re.compile(r"[^\w]")
_DIGITS_RE = re.compile(r"\d+")
_PAGE_NUM_RE = re.compile(
    r"(?:[-–—|•\[\]()\s]*(?:(?:sayfa|page|seite|página|pág|صفحة|p|pp|pg|s)\.?\s*)?\d{1,5}(?:\s*(?:/|of|von|de)\s*\d{1,5})?[-–—|•\[\]()\s]*|[-–—|•\s]*第\s*\d{1,5}\s*[页頁](?:\s*/\s*共\s*\d{1,5}\s*[页頁])?[-–—|•\s]*|[-–—|•\s]*\d{1,5}\s*ページ[-–—|•\s]*)",
    re.I,
)
_ROMAN_RE = re.compile(r"[-–—|•\s]*[ivxlcdm]{1,7}[-–—|•\s]*", re.I)
_URL_RE = re.compile(r"(?:https?://|www\.|file:///)", re.I)
_DATE_RE = re.compile(
    r"\b\d{1,2}[./-]\d{1,2}[./-]\d{2,4}(?:[,\s]+\d{1,2}:\d{2}(?:\s*[ap]m)?)?\b",
    re.I,
)
_SEP_SPLIT_RE = re.compile(r"[|•·›»¦]")
_TR_WORD_STRIP_RE = re.compile(r"[^\wçğıöşüÇĞİÖŞÜ]")


_NAV_KEYWORDS = {
    "home", "about", "contact", "login", "sign", "menu", "search", "docs", "pricing",
    "privacy", "terms", "cookies", "blog", "support", "help",
    "anasayfa", "hakkımızda", "iletişim", "giriş", "kayıt", "gizlilik",
    "koşullar", "menü", "ürünler", "hizmetler", "ara", "fiyatlar", "yardım", "destek",
    "accueil", "contact", "confidentialité", "conditions", "tarifs", "aide",
    "inicio", "contacto", "privacidad", "términos", "ayuda",
    "início", "contato", "privacidade", "termos", "ajuda",
    "首页", "关于", "联系", "隐私", "条款", "帮助",
    "ホーム", "お問い合わせ", "プライバシー", "規約", "ヘルプ",
    "الرئيسية", "اتصل", "الخصوصية", "الشروط", "مساعدة",
}


def create_local_tts_engine(parent=None) -> QTextToSpeech:
    """Create the strongest available offline Qt TTS backend (prefer WinRT OneCore on Windows)."""
    try:
        available = list(QTextToSpeech.availableEngines())
    except Exception:
        available = []
    for backend in ("winrt", "sapi"):
        if backend in available:
            try:
                candidate = QTextToSpeech(backend, parent)
                if candidate.state() != QTextToSpeech.State.Error:
                    return candidate
            except Exception:
                continue
    return QTextToSpeech(parent)


def _normalize_margin_text(text: str) -> str:
    clean = " ".join(str(text or "").split()).casefold()
    return _DIGITS_RE.sub("#", clean)


def _is_header_footer_artifact(text: str, *, is_top: bool, is_bottom: bool) -> bool:
    clean = " ".join(str(text or "").split())
    if not clean or not (is_top or is_bottom):
        return False
    # 1. Standalone page numbers, Roman numerals, or "Sayfa X / Y" counters
    if _PAGE_NUM_RE.fullmatch(clean):
        return True
    if _ROMAN_RE.fullmatch(clean) and len(clean.strip(" -–—|•")) <= 5:
        return True
    # 2. Browser-printed header/footer URLs and timestamps
    if len(clean) <= 220 and _URL_RE.search(clean) and not clean.endswith((".", "!", "?")):
        return True
    if len(clean) <= 90 and len(clean.split()) <= 8 and _DATE_RE.search(clean):
        return True
    # 3. Top/bottom navigation menu strips (e.g. "Home | Docs | Pricing | Contact")
    if len(clean) <= 180 and not clean.endswith((".", "!", "?")):
        seps = sum(clean.count(s) for s in ("|", "•", "·", "›", "»", "¦"))
        if seps >= 2:
            segs = [s.strip() for s in _SEP_SPLIT_RE.split(clean) if s.strip()]
            if segs and (sum(len(s) for s in segs) / len(segs)) <= 28:
                return True
        if len(clean) <= 140:
            toks = {_TR_WORD_STRIP_RE.sub("", t).casefold() for t in clean.split()}
            if len(toks & _NAV_KEYWORDS) >= 3:
                return True
    # 4. Copyright / legal / journal running footers
    low = clean.casefold()
    if len(clean) <= 200 and any(
        k in low for k in (
            "©", "copyright", "all rights reserved", "tüm hakları saklıdır",
            "tous droits réservés", "todos los derechos reservados",
            "todos os direitos reservados", "版权所有", "無断転載", "جميع الحقوق محفوظة",
            "issn", "isbn", "doi: 10.", "downloaded from", "confidential",
            "confidentialité", "confidencial", "gizlidir",
        )
    ):
        return True
    return False


def detect_running_headers_footers(document, *, max_sample: int = 12) -> tuple[set[str], set[str]]:
    """Detect repeating top headers and bottom footers across multi-page PDF documents."""
    total = len(document) if document is not None else 0
    if total < 2:
        return set(), set()
    if total <= max_sample:
        indices = list(range(total))
    else:
        step = total / max_sample
        indices = sorted({min(total - 1, int(i * step)) for i in range(max_sample)})

    top_pages: dict[str, set[int]] = {}
    bot_pages: dict[str, set[int]] = {}
    for pno in indices:
        page = document[pno]
        h = float(page.rect.height) or 1.0
        for b in page.get_text("blocks", sort=True):
            if len(b) < 7 or int(b[6]) != 0:
                continue
            txt = " ".join(str(b[4]).split())
            if not txt or len(txt) > 220:
                continue
            norm = _normalize_margin_text(txt)
            if not norm:
                continue
            if float(b[3]) <= h * 0.13:
                top_pages.setdefault(norm, set()).add(pno)
            elif float(b[1]) >= h * 0.87:
                bot_pages.setdefault(norm, set()).add(pno)

    min_hits = max(2, int(len(indices) * 0.28)) if len(indices) >= 5 else 2
    headers = {k for k, pages in top_pages.items() if len(pages) >= min_hits}
    footers = {k for k, pages in bot_pages.items() if len(pages) >= min_hits}
    return headers, footers


def _classify_page_blocks(page, skip_headers_footers: bool, header_patterns, footer_patterns):
    """Return (raw_blocks, skipped_indices) classifying running headers, footers, and nav bars."""
    raw_blocks = [
        b for b in page.get_text("blocks", sort=True)
        if len(b) >= 7 and int(b[6]) == 0 and " ".join(str(b[4]).split())
    ]
    if not skip_headers_footers or not raw_blocks:
        return raw_blocks, set()

    h = float(page.rect.height) or 1.0
    has_body = any(float(b[3]) > h * 0.12 and float(b[1]) < h * 0.88 for b in raw_blocks)
    skipped: set[int] = set()

    if has_body:
        # Detect multi-block horizontal nav bars inside top 10% or bottom 10%
        for band_top in (True, False):
            cand = []
            for idx, b in enumerate(raw_blocks):
                txt = " ".join(str(b[4]).split())
                cy = (float(b[1]) + float(b[3])) / 2.0
                in_band = float(b[3]) <= h * 0.10 if band_top else float(b[1]) >= h * 0.90
                if in_band and len(txt.split()) <= 3 and not txt.endswith((".", "!", "?")):
                    cand.append((idx, cy))
            for i_idx, cy_i in cand:
                row_mates = [j_idx for j_idx, cy_j in cand if abs(cy_j - cy_i) <= 6.0]
                if len(row_mates) >= 3:
                    skipped.update(row_mates)

    for idx, b in enumerate(raw_blocks):
        if idx in skipped:
            continue
        txt = " ".join(str(b[4]).split())
        norm = _normalize_margin_text(txt)
        in_top_repeat = float(b[3]) <= h * 0.13 and bool(header_patterns and norm in header_patterns)
        in_bot_repeat = float(b[1]) >= h * 0.87 and bool(footer_patterns and norm in footer_patterns)
        is_top = has_body and float(b[3]) <= h * 0.12
        is_bot = has_body and float(b[1]) >= h * 0.88
        if in_top_repeat or in_bot_repeat or _is_header_footer_artifact(txt, is_top=is_top, is_bottom=is_bot):
            skipped.add(idx)

    return raw_blocks, skipped


def extract_speech_page_text(
    page,
    *,
    skip_headers_footers: bool = True,
    header_patterns: set[str] | None = None,
    footer_patterns: set[str] | None = None,
) -> str:
    """Extract readable body text on a page while filtering running headers, footers, and nav strips."""
    raw_blocks, skipped = _classify_page_blocks(page, skip_headers_footers, header_patterns, footer_patterns)
    if not raw_blocks:
        return ""
    kept = [str(b[4]).strip() for idx, b in enumerate(raw_blocks) if idx not in skipped and str(b[4]).strip()]
    return "\n\n".join(kept)


def text_chunks(text, limit=3000):
    text = " ".join(text.replace("\u00ad", "").split())
    while text:
        cut = min(limit, len(text))
        if cut < len(text):
            endings = list(re.finditer(r"[.!?。！？؟](?:\s|$)|[。！？]", text[:cut]))
            boundary = endings[-1].end() if endings and endings[-1].end() >= limit * .4 else text.rfind(" ", 0, cut)
            if boundary > 0:
                cut = boundary
        yield text[:cut].rstrip()
        text = text[cut:].lstrip()


def text_from_position(
    page,
    point=None,
    rect=None,
    *,
    skip_headers_footers: bool = False,
    header_patterns: set[str] | None = None,
    footer_patterns: set[str] | None = None,
):
    """Read in the same sorted word order used by the selection tools."""
    words = page.get_text("words", sort=True)
    if not words:
        return ""
    if rect is not None:
        target = fitz.Rect(rect)
        point = ((target.x0 + target.x1) / 2, (target.y0 + target.y1) / 2)
    else:
        # Mouse positions use the displayed, rotated page coordinates.
        position = fitz.Point(*point) * page.derotation_matrix
        point = (position.x, position.y)
    x, y = point
    def distance(word):
        return max(word[0] - x, 0, x - word[2]) ** 2 + max(word[1] - y, 0, y - word[3]) ** 2
    first = min(range(len(words)), key=lambda i: distance(words[i]))
    clicked_block = int(words[first][5])
    skipped_blocks: set[int] = set()
    if skip_headers_footers:
        raw_blocks, skipped_idx = _classify_page_blocks(page, True, header_patterns, footer_patterns)
        skipped_blocks = {
            int(raw_blocks[idx][5])
            for idx in skipped_idx
            if int(raw_blocks[idx][5]) != clicked_block
        }
    output, previous_line, previous_block = [], None, None
    for word in words[first:]:
        block_no, line_no = int(word[5]), int(word[6])
        if block_no in skipped_blocks:
            continue
        if previous_line is not None:
            if block_no != previous_block:
                output.append("\n\n")
            elif line_no != previous_line:
                output.append("\n")
            else:
                output.append(" ")
        output.append(word[4])
        previous_block = block_no
        previous_line = line_no
    return "".join(output)


def _norm_token(token: str) -> str:
    return _NON_WORD_RE.sub("", unicodedata.normalize("NFC", token)).casefold()


def locate_speech_rects(
    page,
    spoken_text: str,
    cursor: int = 0,
    *,
    words=None,
    norm_words: list[str] | None = None,
) -> tuple[list[tuple[float, float, float, float]], int]:
    """Locate bounding boxes on `page` for `spoken_text`, handling line-end hyphenation."""
    if words is None:
        words = page.get_text("words", sort=True)
    if not words or not spoken_text.strip():
        return [], cursor

    target_tokens = [_norm_token(t) for t in spoken_text.split() if _norm_token(t)]
    if not target_tokens:
        return [], cursor

    if norm_words is None:
        norm_words = [_norm_token(w[4]) for w in words]

    start_pos = max(0, min(cursor, len(words) - 1))
    first_tok = target_tokens[0]
    match_start = None
    match_end = None

    for i in range(start_pos, len(words)):
        w_tok = norm_words[i]
        if not w_tok:
            continue
        # Match either exact first token or prefix if hyphen-split across lines
        if w_tok == first_tok or (words[i][4].endswith(("-", "\u00ad", "‐", "‑")) and first_tok.startswith(w_tok)):
            # Walk forward consuming target tokens
            ti = 0
            wi = i
            while wi < len(words) and ti < len(target_tokens):
                raw_w = words[wi][4]
                wt = norm_words[wi]
                if not wt:
                    wi += 1
                    continue
                tt = target_tokens[ti]
                if wt == tt:
                    ti += 1
                    wi += 1
                elif raw_w.endswith(("-", "\u00ad", "‐", "‑")) and wi + 1 < len(words):
                    combined = _norm_token(raw_w[:-1] + words[wi + 1][4])
                    if combined == tt:
                        ti += 1
                        wi += 2
                    else:
                        break
                elif tt.startswith(wt) and wi + 1 < len(words) and _norm_token(raw_w + words[wi + 1][4]) == tt:
                    ti += 1
                    wi += 2
                else:
                    break
            if ti >= min(len(target_tokens), 3) or ti == len(target_tokens):
                match_start = i
                match_end = wi
                break

    if match_start is None:
        # Fallback: PyMuPDF search_for on first ~60 chars
        snippet = spoken_text.strip()[:60]
        found = [tuple(map(float, r)) for r in page.search_for(snippet) if not r.is_empty]
        return found, cursor

    # Merge word boxes per (block, line) for clean line-by-line highlighting
    by_line: dict[tuple[int, int], list[tuple[float, float, float, float]]] = {}
    for w in words[match_start:match_end]:
        key = (int(w[5]), int(w[6]))
        by_line.setdefault(key, []).append((float(w[0]), float(w[1]), float(w[2]), float(w[3])))
    rects = [
        (min(r[0] for r in rs), min(r[1] for r in rs), max(r[2] for r in rs), max(r[3] for r in rs))
        for rs in by_line.values()
    ]
    return rects, match_end


def available_local_voices(engine=None) -> list[str]:
    """Collect unique installed local TTS voice names across all available locales."""
    from PySide6.QtCore import QCoreApplication

    tts = engine or create_local_tts_engine(QCoreApplication.instance())
    seen: list[str] = []
    previous_locale = None
    try:
        previous_locale = tts.locale() if hasattr(tts, "locale") else None
        for locale in tts.availableLocales():
            tts.setLocale(locale)
            for voice in tts.availableVoices():
                name = voice.name() if hasattr(voice, "name") else str(voice)
                if name and name not in seen:
                    seen.append(name)
        if not seen:
            for voice in tts.availableVoices():
                name = voice.name() if hasattr(voice, "name") else str(voice)
                if name and name not in seen:
                    seen.append(name)
    except Exception:
        pass
    finally:
        if engine is not None and previous_locale is not None:
            try:
                tts.setLocale(previous_locale)
            except Exception:
                pass
        elif engine is None and hasattr(tts, "deleteLater"):
            try:
                tts.deleteLater()
            except Exception:
                pass
    return seen


class SpeechReader(QObject):
    status = Signal(str)
    failed = Signal(str)
    highlight = Signal(int, object)
    highlight_cleared = Signal()
    progress = Signal(int, int, str, str)
    state_updated = Signal(str)

    def __init__(self, parent=None, engine=None):
        super().__init__(parent)
        self._custom_engine = engine is not None
        self._local_engine = engine or create_local_tts_engine(self)
        self._neural_engine = None
        self.engine = self._local_engine
        self._connect_engine(self._local_engine)
        self.document = None
        self.active = False
        self.remaining = deque()
        self.chunks = deque()
        self.pages_read = 0
        self.speech_engine = "local"
        self.speech_language = "auto"
        self.skip_citations = True
        self.skip_headers_footers = True
        self.preferred_voice = ""
        self._selecting_voice = False
        self._speaking_started = False
        self._document_language = ""
        self.natural_pacing = True
        self.speech_pitch = 0
        self._header_patterns = set()
        self._footer_patterns = set()
        self._last_pause_ms = 0
        self._paused_between = False
        self._pause_remaining = 0
        self._page_word_cursor = {}
        self._page_words_cache = {}
        self._margin_cache = {}
        self._spoken_history = []
        self._current_unit = None
        self._current_lang = ""
        self._current_voice = ""
        self._active_voice_key = None
        self.pause_timer = QTimer(self)
        self.pause_timer.setSingleShot(True)
        self.pause_timer.timeout.connect(self._advance)

    def _connect_engine(self, engine):
        engine.stateChanged.connect(self._state_changed)
        engine.errorOccurred.connect(lambda *args, eng=engine: self._error(eng))

    def _ensure_neural_engine(self):
        if self._neural_engine is None:
            from neural_speech import NeuralSpeechEngine

            self._neural_engine = NeuralSpeechEngine(self)
            self._connect_engine(self._neural_engine)
        return self._neural_engine

    def configure(self, preferences):
        desired_engine = getattr(preferences, "speech_engine", "local")
        if desired_engine not in {"local", "neural"}:
            desired_engine = "local"
        self.speech_engine = desired_engine
        if not self._custom_engine:
            target = self._ensure_neural_engine() if desired_engine == "neural" else self._local_engine
            if target is not self.engine:
                if self.active:
                    self.stop()
                else:
                    self.engine.stop()
                self.engine = target
        self.engine.setRate(preferences.speech_rate / 100)
        self.engine.setVolume(preferences.speech_volume / 100)
        self.speech_pitch = getattr(preferences, "speech_pitch", 0)
        if hasattr(self.engine, "setPitch"):
            self.engine.setPitch(self.speech_pitch / 100.0)
        self.speech_language = getattr(preferences, "speech_language", "auto")
        self.preferred_voice = preferences.speech_voice
        self.skip_citations = getattr(preferences, "speech_skip_citations", True)
        self.skip_headers_footers = getattr(preferences, "speech_skip_headers_footers", True)
        self.natural_pacing = getattr(preferences, "speech_natural_pacing", True)
        self._active_voice_key = None

    def _select_voice(self, language):
        if not language:
            raise ValueError("Metnin dili güvenle belirlenemedi. Tercihlerden konuşma dilini seçin.")
        if self.speech_engine == "neural" and not self._custom_engine:
            from PySide6.QtCore import QLocale

            available = [vid for vid, _ in neural_voices_for_language(language)]
            chosen = self.preferred_voice if self.preferred_voice in available else default_neural_voice(language)
            self._selecting_voice = True
            try:
                self.engine.setLocale(QLocale(LOCALES.get(language, "en_US")))
                self.engine.setVoice(chosen)
                return chosen
            finally:
                self._selecting_voice = False
        all_locales = list(self.engine.availableLocales())
        locales = [locale for locale in all_locales if normalize_language(locale.name()) == language]
        if not locales:
            installed = ", ".join(sorted({normalize_language(loc.name()) for loc in all_locales if loc.name()}))
            hint = f" Kurulu yerel diller: {installed}." if installed else ""
            lang_label = SPEECH_LANGUAGE_LABELS.get(language, language)
            raise ValueError(
                f"Bu dil için kurulu yerel Windows sesi bulunamadı: {lang_label} ({language}). "
                f"Windows Ayarları'ndan ses paketi yükleyebilir veya Neural Stüdyo motorunu seçebilirsiniz.{hint}"
            )
        preferred_locale = LOCALES.get(language, "")
        locales.sort(key=lambda locale: locale.name() != preferred_locale)
        self._selecting_voice = True
        try:
            selected = None
            best_score = None
            for locale in locales:
                self.engine.setLocale(locale)
                for voice in self.engine.availableVoices():
                    name = voice.name()
                    low = name.casefold()
                    natural = any(marker in low for marker in ("natural", "neural"))
                    not_legacy_desktop = "desktop" not in low
                    score = (
                        bool(self.preferred_voice and name == self.preferred_voice),
                        natural,
                        not_legacy_desktop,
                        locale.name() == preferred_locale,
                    )
                    if best_score is None or score > best_score:
                        selected = (locale, voice)
                        best_score = score
            if selected is None:
                raise ValueError(f"Bu dil için kullanılabilir ses yok: {language}")
            self.engine.setLocale(selected[0])
            self.engine.setVoice(selected[1])
            return selected[1].name()
        finally:
            self._selecting_voice = False

    def read(self, source, page=0, to_end=False, password=None, *, start_point=None, start_rect=None):
        self.stop()
        if self.engine.state() == QTextToSpeech.State.Error:
            raise ValueError(self.engine.errorString() or "Sesli okuma motoru kullanılamıyor.")
        document = fitz.open(source)
        try:
            if document.needs_pass and not document.authenticate(password or ""):
                raise ValueError("PDF parolası eksik veya yanlış.")
            if not 0 <= page < len(document):
                raise ValueError("Sayfa numarası geçersiz.")
        except BaseException:
            document.close()
            raise
        self.start_page = page
        self.start_point = start_point
        self.start_rect = start_rect
        self.document = document
        try:
            self._document_language = document.xref_get_key(document.pdf_catalog(), "Lang")[1]
        except Exception:
            self._document_language = ""
        if self.skip_headers_footers:
            margin_key = None
            if isinstance(source, (str, Path)):
                try:
                    st = Path(source).stat()
                    margin_key = (str(Path(source).resolve()), st.st_mtime_ns, st.st_size)
                except OSError:
                    margin_key = None
            cached_margins = self._margin_cache.get(margin_key) if margin_key else None
            if cached_margins is not None:
                self._header_patterns, self._footer_patterns = cached_margins
            else:
                self._header_patterns, self._footer_patterns = detect_running_headers_footers(document)
                if margin_key is not None:
                    while len(self._margin_cache) >= 8:
                        self._margin_cache.pop(next(iter(self._margin_cache)))
                    self._margin_cache[margin_key] = (self._header_patterns, self._footer_patterns)
        else:
            self._header_patterns, self._footer_patterns = set(), set()
        self.remaining = deque(range(page, len(document)) if to_end else [page])
        self.pages_read = 0
        self.active = True
        self.state_updated.emit("playing")
        self._advance()

    def read_text(self, text: str, language: str = "auto"):
        """Speak an in-memory text script (such as an audio briefing) without requiring PDF highlight pages."""
        clean = str(text or "").strip()
        if not clean:
            raise ValueError("Seslendirilecek metin boş.")
        self.stop()
        if self.engine.state() == QTextToSpeech.State.Error:
            raise ValueError(self.engine.errorString() or "Sesli okuma motoru kullanılamıyor.")
        lang = (
            detect_speech_language(clean, "")
            if not language or language == "auto"
            else (normalize_language(language) or language)
        )
        if not lang:
            lang = "tr"
        voice_key = (self.speech_engine, lang, self.preferred_voice)
        voice = self._select_voice(lang)
        self._active_voice_key = voice_key
        self._current_lang = lang
        self._current_voice = voice
        self.chunks.extend((-1, unit) for unit in speech_units(clean, lang, self.natural_pacing))
        self.pages_read = 1
        self.active = True
        self.state_updated.emit("playing")
        self.status.emit(f"Sesli okuma • {lang} • {voice}")
        self._advance()

    def _advance(self):
        if (not self.active or self._paused_between or self.pause_timer.isActive()
                or self.engine.state() in (QTextToSpeech.State.Speaking, QTextToSpeech.State.Paused)):
            return
        try:
            while not self.chunks and self.remaining:
                index = self.remaining.popleft()
                page_obj = self.document[index]
                if index == self.start_page and (self.start_point is not None or self.start_rect is not None):
                    text = text_from_position(
                        page_obj,
                        self.start_point,
                        self.start_rect,
                        skip_headers_footers=self.skip_headers_footers,
                        header_patterns=self._header_patterns,
                        footer_patterns=self._footer_patterns,
                    )
                    self.start_point = self.start_rect = None
                else:
                    text = extract_speech_page_text(
                        page_obj,
                        skip_headers_footers=self.skip_headers_footers,
                        header_patterns=self._header_patterns,
                        footer_patterns=self._footer_patterns,
                    )
                language_sample = text or page_obj.get_text("text", sort=True)
                if self.skip_citations:
                    text = omit_sentence_citations(text)
                if text.strip():
                    language = (detect_speech_language(language_sample, self._document_language)
                                if self.speech_language == "auto" else self.speech_language)
                    voice_key = (self.speech_engine, language, self.preferred_voice)
                    if voice_key == self._active_voice_key and self._current_voice:
                        voice = self._current_voice
                    else:
                        voice = self._select_voice(language)
                        self._active_voice_key = voice_key
                    self._current_lang = language
                    self._current_voice = voice
                    self.chunks.extend((index, unit) for unit in speech_units(text, language, self.natural_pacing))
                    self.status.emit(f"Sesli okuma • {language} • {voice}")
                if self.chunks:
                    self.pages_read += 1
                    self.status.emit(f"Sesli okuma • Sayfa {index+1} • {language} • {voice}")
            if self.chunks:
                if self._current_unit is not None:
                    self._spoken_history.append(self._current_unit)
                page_idx, unit = self.chunks.popleft()
                self._current_unit = (page_idx, unit)
                self._last_pause_ms = unit.pause_ms
                if self.document is not None and 0 <= page_idx < len(self.document):
                    cursor = self._page_word_cursor.get(page_idx, 0)
                    cached_words = self._page_words_cache.get(page_idx)
                    if cached_words is None:
                        page_words = self.document[page_idx].get_text("words", sort=True)
                        cached_words = (page_words, [_norm_token(w[4]) for w in page_words])
                        self._page_words_cache[page_idx] = cached_words
                    page_words, norm_words = cached_words
                    rects, next_cursor = locate_speech_rects(
                        self.document[page_idx],
                        unit.text,
                        cursor,
                        words=page_words,
                        norm_words=norm_words,
                    )
                    self._page_word_cursor[page_idx] = next_cursor
                    if rects:
                        self.highlight.emit(page_idx, rects)
                total = len(self._spoken_history) + 1 + len(self.chunks)
                self.progress.emit(len(self._spoken_history) + 1, total, self._current_lang, self._current_voice)
                self.engine.say(unit.text)
                if self.chunks and hasattr(self.engine, "prefetch"):
                    _, next_unit = self.chunks[0]
                    self.engine.prefetch(next_unit.text)
            else:
                had_text = self.pages_read > 0
                self.stop()
                self.status.emit("Sesli okuma tamamlandı." if had_text else
                                 "Seçilen sayfalarda okunabilir metin yok. OCR gerekebilir.")
        except Exception as exc:
            self.stop()
            self.failed.emit(str(exc))

    def _state_changed(self, state):
        sender = self.sender()
        if sender is not None and sender is not self.engine:
            return
        if self.active and state == QTextToSpeech.State.Speaking:
            self._speaking_started = True
        if (self.active and not self._selecting_voice and self._speaking_started
                and state == QTextToSpeech.State.Ready):
            self._speaking_started = False
            if self._last_pause_ms:
                # Keep natural TTS punctuation cadence without sluggish artificial silence gaps.
                if self.speech_engine == "local":
                    fluent_pause = 80 if self._last_pause_ms >= 400 else 15
                else:
                    fluent_pause = 60 if self._last_pause_ms >= 400 else 20
                self.pause_timer.start(fluent_pause)
            else:
                QTimer.singleShot(0, self._advance)

    def _error(self, source_engine=None):
        if source_engine is not None and source_engine is not self.engine:
            return
        if self.active:
            message = self.engine.errorString()
            self.stop()
            self.failed.emit(message or "Sesli okuma motoru kullanılamıyor.")

    def pause_resume(self):
        if not self.active:
            return
        if self._paused_between:
            self._paused_between = False
            self.pause_timer.start(max(1, self._pause_remaining))
            self.state_updated.emit("playing")
        elif self.pause_timer.isActive():
            self._pause_remaining = self.pause_timer.remainingTime()
            self.pause_timer.stop()
            self._paused_between = True
            self.state_updated.emit("paused")
        elif self.engine.state() == QTextToSpeech.State.Paused:
            self.engine.resume()
            self.state_updated.emit("playing")
        else:
            self.engine.pause()
            self.state_updated.emit("paused")

    def next_sentence(self):
        """Skip immediately to the next queued sentence."""
        if not self.active:
            return
        self.pause_timer.stop()
        self._paused_between = False
        self._speaking_started = False
        self.engine.stop()
        self.state_updated.emit("playing")
        self._advance()

    def prev_sentence(self):
        """Rewind to the previous sentence (or restart current sentence if at start)."""
        if not self.active:
            return
        if self._spoken_history:
            if self._current_unit is not None:
                self.chunks.appendleft(self._current_unit)
            prev_item = self._spoken_history.pop()
            self.chunks.appendleft(prev_item)
            self._current_unit = None
            self._page_word_cursor[prev_item[0]] = 0
        elif self._current_unit is not None:
            self.chunks.appendleft(self._current_unit)
            self._page_word_cursor[self._current_unit[0]] = 0
            self._current_unit = None
        self.pause_timer.stop()
        self._paused_between = False
        self._speaking_started = False
        self.engine.stop()
        self.state_updated.emit("playing")
        self._advance()

    def stop(self):
        self.pause_timer.stop()
        self._last_pause_ms = 0
        self._paused_between = False
        self.active = False
        self._speaking_started = False
        self.remaining.clear()
        self.chunks.clear()
        self._page_word_cursor.clear()
        self._page_words_cache.clear()
        self._spoken_history.clear()
        self._current_unit = None
        self._active_voice_key = None
        self.engine.stop()
        self.highlight_cleared.emit()
        self.state_updated.emit("stopped")
        if self.document is not None:
            self.document.close()
            self.document = None
