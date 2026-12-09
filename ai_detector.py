"""Offline AI-Generated Document & Trace Forensics Detector for Quantoria PDF Studio Pro.

Combines 5 forensic layers:
1. Metadata, XMP, C2PA Content Credentials & Programmatic PDF Pipeline Signatures
2. Embedded Image AI Generator Forensics (EXIF/PNG chunks/C2PA/AI native dimensions)
3. Formatting, Invisible Unicode Watermarks, Markdown Syntax Leaks & Chat Prompt Artifacts
4. Turkish & English LLM Discourse Markers / Cliché Fingerprint Lexicon
5. Stylometric Linguistics: Sentence Burstiness (CV & adjacent delta), Paragraph Symmetry & MATTR
"""
from __future__ import annotations

from collections import Counter
import json
import math
import os
from pathlib import Path
import re
import tempfile

import fitz


# 1. Metadata & Pipeline Signatures
_DIRECT_AI_META_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("OpenAI / ChatGPT", re.compile(r"\b(?:chatgpt|openai|gpt-4|gpt-4o|gpt-3\.5|o1-preview|o3-mini|dall[-·]?e)\b", re.I)),
    ("Anthropic / Claude", re.compile(r"\b(?:claude|anthropic)\b", re.I)),
    ("Google Gemini / NotebookLM", re.compile(r"\b(?:gemini|notebooklm|google\s+ai|bard|imagen)\b", re.I)),
    ("Microsoft Copilot / Bing AI", re.compile(r"\b(?:microsoft\s+copilot|bing\s+ai|bing\s+image\s+creator)\b", re.I)),
    ("Perplexity / DeepSeek / Mistral", re.compile(r"\b(?:perplexity|deepseek|mistral\s+ai|llama[-\s]?3)\b", re.I)),
    ("AI Sunum / Belge Platformu (Gamma/Tome/Canva AI/Jasper)", re.compile(r"\b(?:gamma\.app|made\s+with\s+gamma|tome\.app|beautiful\.ai|jasper\.ai|writesonic|copy\.ai|notion\s+ai)\b", re.I)),
    ("C2PA / IPTC Yapay Zeka İçerik Kimliği", re.compile(r"(?:trainedalgorithmicmedia|compositewithtrainedalgorithmicmedia|c2pa\.ai_generated|c2pa\.training|digitalsourcetype)", re.I)),
    ("AI Görsel Üretici (Üretken Görsel Metaverisi)", re.compile(r"\b(?:midjourney|stable\s+diffusion|automatic1111|comfyui|adobe\s+firefly|flux\.1)\b", re.I)),
]

_SANDBOX_PDF_GENERATORS: list[tuple[str, re.Pattern]] = [
    ("ReportLab PDF Kütüphanesi (Sıkça LLM Kod Ortamlarında Kullanılır)", re.compile(r"reportlab", re.I)),
    ("FPDF / PyFPDF / fpdf2", re.compile(r"\b(?:pyfpdf|fpdf2?)\b", re.I)),
    ("WeasyPrint / wkhtmltopdf / Prince", re.compile(r"\b(?:weasyprint|wkhtmltopdf|prince\s*\d)\b", re.I)),
    ("Pandoc / LaTeX Otomatik Dönüştürücü", re.compile(r"\bpandoc\b", re.I)),
    ("Headless Chromium / Skia Otomatik PDF Çıktısı", re.compile(r"(?:headlesschrome|skia/pdf)", re.I)),
]

# 2. Conversational LLM / Prompt Leak Patterns
_CHAT_LEAK_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("LLM Öz-Referans Kalıntısı (TR)", re.compile(r"\b(?:bir\s+yapay\s+zeka\s+(?:modeli|asistan[ıi])\s+olarak|yapay\s+zeka\s+dil\s+modeli|bilgi\s+kesim\s+tarihim)\b", re.I)),
    ("LLM Sohbet Giriş/Kapanış Kalıntısı (TR)", re.compile(r"(?:^\s*(?:elbette|tabii(?:\s+ki)?),?\s+(?:i[şs]te|a[şs]a[ğg][ıi]da)\b|\bumar[ıi]m\s+bu\s+(?:bilgiler\s+)?yard[ıi]mc[ıi]\s+olur\b|\bba[şs]ka\s+bir\s+sorunuz\s+olursa\b)", re.I | re.M)),
    ("LLM Öz-Referans Kalıntısı (EN)", re.compile(r"\b(?:as\s+an\s+ai\s+(?:language\s+)?model|as\s+a\s+large\s+language\s+model|my\s+knowledge\s+cutoff)\b", re.I)),
    ("LLM Sohbet Giriş/Kapanış Kalıntısı (EN)", re.compile(r"(?:^\s*(?:sure|certainly|of\s+course)[!,]?\s+here\s+(?:is|are)\b|\bi\s+hope\s+this\s+helps\b|\bfeel\s+free\s+to\s+ask\s+if\s+you\b)", re.I | re.M)),
    ("ChatGPT / OpenAI Atıf İzleri", re.compile(r"(?:oai_citation|contentreference\[oaicite|turn0search\d+|utm_source=chatgpt\.com)", re.I)),
    ("Doldurulmamış LLM Şablon Yer Tutucusu", re.compile(r"\[(?:şirket\s+ad[ıi]|ad[ıi]n[ıi]z|buraya\s+[^\]]{2,30}|tarih\s+ekleyin|insert\s+[^\]]{2,30}|company\s+name|your\s+name)\]", re.I)),
]

# 3. Unrendered Markdown Leaks in PDF Text
_MARKDOWN_BOLD_RE = re.compile(r"\*\*[^*\n]{2,65}\*\*")
_MARKDOWN_HEADING_RE = re.compile(r"(?m)^\s*#{1,6}\s+[A-ZÇĞİÖŞÜa-zçğıöşü0-9]")
_MARKDOWN_FENCE_RE = re.compile(r"(?m)^\s*```[a-zA-Z0-9_-]*\s*$")
_MARKDOWN_LINK_RE = re.compile(r"\[[^\]\n]{2,60}\]\(https?://[^\s)]+\)")

# 4. Invisible Unicode / Watermark Characters
_ZERO_WIDTH_CHARS = {
    "\u200b": "Sıfır Genişlikli Boşluk (U+200B)",
    "\u200c": "Sıfır Genişlikli Birleştirmeyici (U+200C)",
    "\u200d": "Sıfır Genişlikli Birleştirici (U+200D)",
    "\u2060": "Kelime Birleştirici (U+2060)",
    "\ufeff": "Metin İçi BOM Filigranı (U+FEFF)",
    "\u202f": "Dar Bölünmez Boşluk (U+202F)",
}

# Structured "Label: Explanation" bullet pattern favored by LLMs
_COLON_BULLET_RE = re.compile(
    r"(?m)^\s*(?:[•\-*▪▸●]|\d{1,2}[.)])\s+[A-ZÇĞİÖŞÜ][^\n:]{2,48}:\s+[A-ZÇĞİÖŞÜa-zçğıöşü]"
)

# 5. Turkish & English AI Discourse Markers & Clichés
_AI_DISCOURSE_PATTERNS: list[tuple[str, int, re.Pattern]] = [
    # Turkish LLM signatures
    ("Sonuç olarak / Özetlemek gerekirse", 2, re.compile(r"\b(?:sonu[çc]\s+olarak|[öo]zetlemek\s+gerekirse|[öo]zetle\s+belirtmek\s+gerekirse)\b", re.I)),
    ("Bununla birlikte / Öte yandan", 1, re.compile(r"\b(?:bununla\s+birlikte|[öo]te\s+yandan)\b", re.I)),
    ("Kritik bir rol oynamaktadır", 3, re.compile(r"\b(?:kritik\s+bir\s+rol\s+oyna|hayati\s+bir\s+rol\s+oyna|kilit\s+bir\s+rol\s+oyna)[a-zçğıöşü]*\b", re.I)),
    ("Büyük önem taşımaktadır / Yadsınamaz", 2, re.compile(r"\b(?:b[üu]y[üu]k\s+(?:bir\s+)?[öo]nem\s+ta[şs][ıi]makta|yads[ıi]namaz\s+bir\s+ger[çc]ek)\b", re.I)),
    ("Bu bağlamda / Bu çerçevede", 1, re.compile(r"\b(?:bu\s+ba[ğg]lamda|bu\s+[çc]er[çc]evede|bu\s+do[ğg]rultuda)\b", re.I)),
    ("Dikkat çekici bir şekilde / Kapsamlı bir şekilde", 2, re.compile(r"\b(?:dikkat\s+[çc]ekici\s+bir\s+[şs]ekilde|kapsaml[ıi]\s+bir\s+[şs]ekilde|derinlemesine\s+bir)\b", re.I)),
    ("Çok yönlü / Bütüncül bir yaklaşım", 3, re.compile(r"\b(?:[çc]ok\s+y[öo]nl[üu]\s+bir|b[üu]t[üu]nc[üu]l\s+bir\s+yakla[şs][ıi]m|geniş\s+bir\s+yelpaze)\b", re.I)),
    ("Günümüzün hızla gelişen/değişen dünyasında", 3, re.compile(r"\b(?:g[üu]n[üu]m[üu]z[üu]n\s+h[ıi]zla\s+(?:geli[şs]en|de[ğg]i[şs]en)|g[üu]n[üu]m[üu]z\s+d[üu]nyas[ıi]nda|dijital\s+[çc]a[ğg]da)\b", re.I)),
    ("Köprü görevi / Mihenk taşı / Işık tutmak", 3, re.compile(r"\b(?:k[öo]pr[üu]\s+g[öo]revi\s+g[öo]r|mihenk\s+ta[şs][ıi]|ı[şs][ıi]k\s+tutmakta|paradigma\s+de[ğg]i[şs]imi)\b", re.I)),
    ("Sadece ... değil, aynı zamanda ...", 2, re.compile(r"\bsadece\s+[^.!?\n]{3,60}\s+de[ğg]il,?\s+ayn[ıi]\s+zamanda\b", re.I)),
    ("Unutulmamalıdır ki / Belirtmek gerekir ki", 2, re.compile(r"\b(?:unutulmamal[ıi]d[ıi]r\s+ki|belirtmek\s+gerekir\s+ki|vurgulamak\s+gerekir\s+ki)\b", re.I)),
    ("Sürdürülebilir bir gelecek / Gelecek nesiller", 2, re.compile(r"\b(?:s[üu]rd[üu]r[üu]lebilir\s+bir\s+gelecek|gelecek\s+nesillere)\b", re.I)),
    # English LLM signatures
    ("delve into / rich tapestry / testament to", 3, re.compile(r"\b(?:delve\s+into|delves\s+into|rich\s+tapestry|tapestry\s+of|testament\s+to)\b", re.I)),
    ("plays a crucial / pivotal role", 3, re.compile(r"\b(?:plays?\s+a\s+(?:crucial|pivotal|vital|key)\s+role|of\s+paramount\s+importance)\b", re.I)),
    ("it is important / worth noting", 2, re.compile(r"\b(?:it\s+is\s+(?:important|worth)\s+to\s+note|it'?s\s+worth\s+noting\s+that| Notably,)\b", re.I)),
    ("in conclusion / to summarize / furthermore / moreover", 1, re.compile(r"\b(?:in\s+conclusion|to\s+summarize|furthermore|moreover)\b", re.I)),
    ("ever-evolving / multifaceted / digital landscape", 3, re.compile(r"\b(?:ever[-\s]evolving|multifaceted|in\s+today'?s\s+fast[-\s]paced|digital\s+landscape)\b", re.I)),
    ("underscore / harness / leverage / foster", 2, re.compile(r"\b(?:underscores?\s+the|harness(?:ing)?\s+the\s+power|leverag(?:e|ing)\s+the|foster(?:ing)?\s+a)\b", re.I)),
    ("not only ... but also ...", 2, re.compile(r"\bnot\s+only\s+[^.!?\n]{3,60}\s+but\s+also\b", re.I)),
    ("holistic approach / paradigm shift / cornerstone", 3, re.compile(r"\b(?:holistic\s+approach|paradigm\s+shift|cornerstone\s+of|seamless\s+integration|beacon\s+of)\b", re.I)),
]

# Typical native AI image dimensions
_AI_IMAGE_DIMS = {
    (1024, 1024), (1792, 1024), (1024, 1792),
    (1344, 768), (768, 1344), (1536, 1024), (1024, 1536),
    (512, 512), (768, 768),
}

_IMAGE_AI_BYTES_RE = re.compile(
    rb"(?:midjourney|dall-e|dalle|stable\s*diffusion|automatic1111|comfyui|negative\s*prompt|"
    rb"cfg\s*scale|adobe\s*firefly|flux\.1|trainedalgorithmicmedia|c2pa|bing\s*image\s*creator)",
    re.I,
)


def _split_sentences(text: str) -> list[str]:
    cleaned = re.sub(r"\s+", " ", text).strip()
    if not cleaned:
        return []
    raw = re.split(r"(?<=[.!?…])\s+", cleaned)
    return [s.strip() for s in raw if len(s.split()) >= 5]


def _words(text: str) -> list[str]:
    return re.findall(r"[^\W\d_]{2,}", text.casefold(), re.UNICODE)


def _compute_mattr(words: list[str], window: int = 50) -> float:
    """Moving-Average Type-Token Ratio (0.0 to 1.0)."""
    if not words:
        return 0.0
    if len(words) <= window:
        return len(set(words)) / len(words)
    ratios = []
    step = max(1, window // 5)
    for i in range(0, len(words) - window + 1, step):
        chunk = words[i : i + window]
        ratios.append(len(set(chunk)) / window)
    return sum(ratios) / max(1, len(ratios))


def analyze_ai_traces(path: str, password: str | None = None) -> dict:
    """Perform a 5-layer forensic and stylometric AI trace analysis on a PDF document."""
    src = Path(path)
    if not src.exists():
        raise FileNotFoundError(f"PDF dosyası bulunamadı: {path}")

    signals: list[dict] = []

    def add_signal(category: str, severity: str, title: str, detail: str, page: int | None = None, evidence: str = ""):
        signals.append({
            "category": category,
            "severity": severity,
            "title": title,
            "detail": detail,
            "page": page,
            "evidence": evidence[:240] if evidence else "",
        })

    with fitz.open(str(src)) as doc:
        if doc.needs_pass and not doc.authenticate(password or ""):
            raise ValueError("PDF parolası eksik veya hatalı.")
        total_pages = len(doc)
        if total_pages == 0:
            raise ValueError("Belge boş.")

        # --- LAYER 1: METADATA & XMP & PIPELINE SIGNATURES ---
        meta = doc.metadata or {}
        xmp = doc.get_xml_metadata() or ""
        meta_blob = " | ".join(f"{k}: {v}" for k, v in meta.items() if v)
        combined_meta = f"{meta_blob}\n{xmp}"

        metadata_score = 0
        direct_ai_meta_hits = 0
        for label, pat in _DIRECT_AI_META_PATTERNS:
            m = pat.search(combined_meta)
            if m:
                direct_ai_meta_hits += 1
                metadata_score = max(metadata_score, 85) + 10
                add_signal(
                    "metadata", "high",
                    f"Üstveride Doğrudan Yapay Zeka İmzası: {label}",
                    "PDF belge üstverisinde (Info/XMP/C2PA) doğrudan yapay zeka üretim aracı veya dijital kaynak etiketi tespit edildi.",
                    None,
                    m.group(0),
                )

        sandbox_hits = 0
        for label, pat in _SANDBOX_PDF_GENERATORS:
            m = pat.search(combined_meta)
            if m:
                sandbox_hits += 1
                metadata_score = max(metadata_score, 32)
                add_signal(
                    "metadata", "medium",
                    f"Programatik PDF Üretici İzi: {label}",
                    "Belge, genellikle yapay zeka kod yorumlayıcılarının (ChatGPT Code Interpreter, Claude Sandbox, Python otomasyonu) kullandığı bir kütüphaneyle üretilmiş.",
                    None,
                    f"Producer/Creator: {m.group(0)}",
                )
        metadata_score = min(100, metadata_score)

        # --- LAYER 2: EMBEDDED IMAGE AI FORENSICS ---
        images_score = 0
        ai_image_count = 0
        seen_xrefs: set[int] = set()
        for p_idx, page in enumerate(doc):
            for img_info in page.get_images(full=True):
                xref = int(img_info[0])
                if xref in seen_xrefs:
                    continue
                seen_xrefs.add(xref)
                try:
                    extracted = doc.extract_image(xref)
                except Exception:
                    extracted = None
                if not extracted:
                    continue
                img_bytes = extracted.get("image") or b""
                w = int(extracted.get("width") or 0)
                h = int(extracted.get("height") or 0)
                obj_str = ""
                try:
                    obj_str = doc.xref_object(xref) or ""
                except Exception:
                    pass
                probe = img_bytes[:65536] + img_bytes[-16384:] + obj_str.encode("utf-8", errors="ignore")
                m_img = _IMAGE_AI_BYTES_RE.search(probe)
                if m_img:
                    ai_image_count += 1
                    images_score = max(images_score, 85) + 10
                    token = m_img.group(0).decode("utf-8", errors="replace")
                    add_signal(
                        "images", "high",
                        f"Görsel İçinde Yapay Zeka Üretim İmzası ({w}×{h})",
                        "Gömülü görselin EXIF/PNG/XMP/C2PA bayt katmanında yapay zeka görsel üretici izi bulundu.",
                        p_idx + 1,
                        f"Görsel xref={xref}, İmza='{token}'",
                    )
                elif (w, h) in _AI_IMAGE_DIMS and b"Exif" not in img_bytes[:4096]:
                    ai_image_count += 1
                    images_score = max(images_score, 45)
                    add_signal(
                        "images", "low",
                        f"Tipik Yapay Zeka Görsel Çözünürlüğü ({w}×{h} px)",
                        "Görsel kamera EXIF verisi içermiyor ve DALL-E / Midjourney / SDXL standart üretim boyutunda.",
                        p_idx + 1,
                        f"Boyut: {w}×{h} px, Kamera EXIF yok",
                    )
        images_score = min(100, images_score)

        # --- PER-PAGE TEXT EXTRACTION & LAYER 3 / 4 / 5 ANALYSIS ---
        pages_text: list[tuple[int, str]] = []
        for idx, page in enumerate(doc):
            pages_text.append((idx + 1, page.get_text("text") or ""))

    full_text = "\n\n".join(t for _, t in pages_text)
    all_words = _words(full_text)
    total_words = len(all_words)

    # Layer 3: Formatting, Chat Leaks, Markdown Leaks, Invisible Unicode, Em-Dash & Colon Bullets
    chat_leak_count = 0
    markdown_leak_count = 0
    zero_width_count = 0
    em_dash_count = full_text.count("\u2014")
    colon_bullet_count = 0

    # Invisible unicode scan
    for zw_char, zw_name in _ZERO_WIDTH_CHARS.items():
        cnt = full_text.count(zw_char)
        if cnt > 0:
            zero_width_count += cnt
            first_page = next((pg for pg, pt in pages_text if zw_char in pt), 1)
            add_signal(
                "formatting", "medium" if cnt >= 3 else "low",
                f"Görünmez Unicode / Filigran Karakteri: {zw_name}",
                f"Belge metninde {cnt} adet görünmez '{zw_name}' karakteri bulundu. Web tabanlı LLM arayüzlerinden kopyalanan veya filigranlanan metinlerde sık görülür.",
                first_page,
                f"{cnt} adet {zw_name}",
            )

    # Zero-width watermark scan: flag sentences/lines containing invisible chars
    zw_pattern = re.compile("[" + "".join(re.escape(c) for c in _ZERO_WIDTH_CHARS) + "]")
    dense_em_dash_candidates: list[dict] = []

    # Per-page scans
    page_scores: list[dict] = []
    flagged_passages: list[dict] = []
    cliche_count = 0
    cliche_weighted_sum = 0
    all_sentences: list[tuple[int, str, int]] = []  # (page, sentence, word_len)
    paragraph_lengths: list[int] = []

    for page_num, ptext in pages_text:
        p_words = _words(ptext)
        p_word_count = len(p_words)
        p_signals: list[str] = []
        p_flagged: list[str] = []
        p_score_acc = 0.0

        # Paragraphs for symmetry check
        for para in re.split(r"\n\s*\n+", ptext):
            pw = len(_words(para))
            if pw >= 25:
                paragraph_lengths.append(pw)

        # 3a. Chat leaks on this page
        for label, pat in _CHAT_LEAK_PATTERNS:
            for m in pat.finditer(ptext):
                chat_leak_count += 1
                snippet = m.group(0).strip()
                p_score_acc += 45.0
                p_signals.append(label)
                add_signal(
                    "formatting", "high",
                    label,
                    "Metin içinde yapay zeka sohbet arayüzünden veya şablon çıktısından doğrudan kopyalanmış kalıntı ifade tespit edildi.",
                    page_num,
                    snippet,
                )
                flagged_passages.append({
                    "page": page_num,
                    "score": 95,
                    "reason": label,
                    "text": snippet,
                })

        # 3b. Markdown syntax leaks on this page
        md_hits = (
            _MARKDOWN_BOLD_RE.findall(ptext)
            + _MARKDOWN_HEADING_RE.findall(ptext)
            + _MARKDOWN_FENCE_RE.findall(ptext)
            + _MARKDOWN_LINK_RE.findall(ptext)
        )
        if md_hits:
            markdown_leak_count += len(md_hits)
            sample_md = md_hits[0].strip()
            p_score_acc += min(40.0, len(md_hits) * 14.0)
            p_signals.append(f"Ham Markdown Kalıntısı ({len(md_hits)} adet)")
            add_signal(
                "formatting", "high" if len(md_hits) >= 2 else "medium",
                f"İşlenmemiş Markdown Sözdizimi Kalıntısı ({len(md_hits)} adet)",
                "PDF metninde '**kalın**', '### Başlık' veya '```' gibi işlenmemiş Markdown işaretleri unutulmuş.",
                page_num,
                sample_md,
            )
            for md_item in dict.fromkeys(h.strip() for h in md_hits if h.strip()):
                flagged_passages.append({
                    "page": page_num,
                    "score": 88,
                    "reason": "İşlenmemiş Markdown Kalıntısı",
                    "text": md_item,
                })

        # 3c. Colon-headed bullets ("• Başlık: Açıklama")
        cb_matches = list(_COLON_BULLET_RE.finditer(ptext))
        if cb_matches:
            colon_bullet_count += len(cb_matches)
            if len(cb_matches) >= 3:
                p_score_acc += min(22.0, len(cb_matches) * 4.5)
                p_signals.append(f"'Başlık: Açıklama' Madde Kalıbı ({len(cb_matches)}x)")
                for cb_match in cb_matches[:8]:
                    line_end = ptext.find("\n", cb_match.start())
                    line_txt = (ptext[cb_match.start():] if line_end < 0 else ptext[cb_match.start():line_end]).strip()
                    if line_txt:
                        flagged_passages.append({
                            "page": page_num,
                            "score": 72,
                            "reason": "Yapısal 'Başlık: Açıklama' Madde Kalıbı",
                            "text": line_txt,
                        })

        # 4. Sentences & Discourse Clichés on this page
        p_sents = _split_sentences(ptext)
        page_flagged_before = len(flagged_passages)
        for sent in p_sents:
            w_cnt = len(sent.split())
            all_sentences.append((page_num, sent, w_cnt))
            if zw_pattern.search(sent):
                flagged_passages.append({
                    "page": page_num,
                    "score": 82,
                    "reason": "Görünmez Unicode / Filigran Karakteri",
                    "text": sent,
                })
            if sent.count("\u2014") >= 2:
                dense_em_dash_candidates.append({
                    "page": page_num,
                    "score": 68,
                    "reason": "Yoğun Uzun Tire (— Em-Dash) Kalıbı",
                    "text": sent,
                })
            sent_matches = []
            sent_weight = 0
            for label, weight, pat in _AI_DISCOURSE_PATTERNS:
                if pat.search(sent):
                    cliche_count += 1
                    cliche_weighted_sum += weight
                    sent_weight += weight
                    sent_matches.append(label)
            if sent_matches:
                p_score_acc += min(35.0, sent_weight * 9.0)
                reason_str = "Yapay Zeka Söylem Kalıbı: " + ", ".join(dict.fromkeys(sent_matches))
                p_flagged.append(sent)
                flagged_passages.append({
                    "page": page_num,
                    "score": min(92, 52 + sent_weight * 12),
                    "reason": reason_str,
                    "text": sent,
                })

        # Compute per-page sentence uniformity bonus if enough sentences
        if len(p_sents) >= 4:
            lens = [len(s.split()) for s in p_sents]
            mean_l = sum(lens) / len(lens)
            std_l = math.sqrt(sum((x - mean_l) ** 2 for x in lens) / len(lens))
            cv_l = std_l / max(1.0, mean_l)
            if cv_l < 0.28 and 11 <= mean_l <= 26:
                p_score_acc += 24.0
                p_signals.append(f"Düşük Cümle Varyansı (CV={cv_l:.2f})")
                if len(flagged_passages) == page_flagged_before:
                    for u_sent in p_sents[:3]:
                        flagged_passages.append({
                            "page": page_num,
                            "score": 70,
                            "reason": f"Düşük Cümle Varyansı (CV={cv_l:.2f})",
                            "text": u_sent,
                        })
            elif cv_l < 0.36 and 12 <= mean_l <= 25:
                p_score_acc += 14.0

        page_ai_score = int(round(min(100.0, p_score_acc)))
        page_scores.append({
            "page": page_num,
            "score": page_ai_score,
            "word_count": p_word_count,
            "top_signals": list(dict.fromkeys(p_signals))[:4],
            "flagged_sentences": p_flagged[:5],
        })

    # Summarize colon bullets & em-dashes at document level
    em_dash_per_1k = round((em_dash_count / max(1, total_words)) * 1000.0, 2)
    if em_dash_count >= 3 and em_dash_per_1k >= 3.5:
        add_signal(
            "formatting", "medium",
            f"Yüksek Uzun Tire (— Em-Dash) Yoğunluğu ({em_dash_count} adet, ‰{em_dash_per_1k})",
            "GPT-4 ve Claude modelleri, cümle içi ara açıklamalarda insan yazarlara kıyasla çok yüksek oranda uzun tire (—) kullanır.",
            None,
            f"Bin kelimede {em_dash_per_1k} uzun tire",
        )
        flagged_passages.extend(dense_em_dash_candidates)
    if colon_bullet_count >= 4:
        add_signal(
            "formatting", "medium" if colon_bullet_count >= 6 else "low",
            f"Yapısal 'Başlık: Açıklama' Madde İşareti Kalıbı ({colon_bullet_count} madde)",
            "Yapay zeka modelleri maddeli listeleri çoğunlukla 'Kavram: Tek cümlelik açıklama' şablonuyla üretir.",
            None,
            f"{colon_bullet_count} adet iki noktalı madde başlığı",
        )

    formatting_score = min(
        100,
        chat_leak_count * 48
        + markdown_leak_count * 22
        + (25 if zero_width_count >= 3 else (12 if zero_width_count > 0 else 0))
        + (22 if em_dash_count >= 3 and em_dash_per_1k >= 4.0 else (10 if em_dash_count >= 2 and em_dash_per_1k >= 2.5 else 0))
        + min(28, colon_bullet_count * 4),
    )

    # Layer 4: Discourse & Cliché Score
    cliche_per_1k = (cliche_weighted_sum / max(1, total_words)) * 1000.0
    if total_words < 120:
        # Short document scaling: direct weighted sum
        discourse_score = min(100, cliche_weighted_sum * 14)
    else:
        discourse_score = min(100, int(round(min(55, cliche_weighted_sum * 6) + min(45, cliche_per_1k * 2.2))))

    if cliche_count > 0:
        top_cliches = Counter(fp["reason"] for fp in flagged_passages if fp["reason"].startswith("Yapay Zeka Söylem"))
        sample_reasons = ", ".join(f"{k.replace('Yapay Zeka Söylem Kalıbı: ', '')} ({v}x)" for k, v in top_cliches.most_common(4))
        add_signal(
            "discourse",
            "high" if discourse_score >= 60 else ("medium" if discourse_score >= 30 else "low"),
            f"Yapay Zeka Söylem ve Klişe Kalıpları ({cliche_count} eşleşme)",
            f"Belgede LLM modellerinin yüksek olasılıkla tercih ettiği geçiş ve vurgu kalıpları tespit edildi: {sample_reasons}.",
            flagged_passages[0]["page"] if flagged_passages else 1,
            sample_reasons,
        )

    # Layer 5: Stylometric & Linguistic Rhythm (Burstiness, Adjacent Delta, Paragraph CV, MATTR)
    sent_count = len(all_sentences)
    if sent_count >= 3:
        sent_lens = [w_len for _, _, w_len in all_sentences]
        avg_sent_len = sum(sent_lens) / sent_count
        variance = sum((x - avg_sent_len) ** 2 for x in sent_lens) / sent_count
        std_sent_len = math.sqrt(variance)
        sentence_cv = std_sent_len / max(1.0, avg_sent_len)
        adj_deltas = [
            abs(sent_lens[i + 1] - sent_lens[i]) / max(1.0, max(sent_lens[i + 1], sent_lens[i]))
            for i in range(sent_count - 1)
        ]
        burstiness_index = sum(adj_deltas) / max(1, len(adj_deltas))
    else:
        avg_sent_len = float(total_words / max(1, sent_count or 1))
        sentence_cv = 0.5
        burstiness_index = 0.45

    if len(paragraph_lengths) >= 3:
        p_mean = sum(paragraph_lengths) / len(paragraph_lengths)
        p_std = math.sqrt(sum((x - p_mean) ** 2 for x in paragraph_lengths) / len(paragraph_lengths))
        paragraph_cv = p_std / max(1.0, p_mean)
    else:
        paragraph_cv = 0.5

    mattr = _compute_mattr(all_words, window=50)

    linguistics_score = 0
    if sent_count >= 4:
        # Low sentence CV (uniform sentence length) is a classic LLM indicator
        if sentence_cv < 0.25:
            linguistics_score += 52
        elif sentence_cv < 0.34:
            linguistics_score += 38
        elif sentence_cv < 0.42:
            linguistics_score += 22
        elif sentence_cv < 0.48:
            linguistics_score += 10

        # Low adjacent burstiness delta
        if burstiness_index < 0.22:
            linguistics_score += 28
        elif burstiness_index < 0.30:
            linguistics_score += 18
        elif burstiness_index < 0.36:
            linguistics_score += 8

        # Typical LLM mean sentence length sweet spot (13..24 words)
        if 13.0 <= avg_sent_len <= 24.5 and sentence_cv < 0.40:
            linguistics_score += 12

        if len(paragraph_lengths) >= 3 and paragraph_cv < 0.28:
            linguistics_score += 14
            add_signal(
                "linguistics", "medium",
                f"Yüksek Paragraf Simetrisi (Paragraf CV={paragraph_cv:.2f})",
                "Paragrafların kelime uzunlukları birbirine aşırı yakın; yapay zeka modelleri genellikle eşit bloklar halinde paragraf üretir.",
                None,
                f"Ortalama paragraf: {sum(paragraph_lengths)//len(paragraph_lengths)} kelime",
            )

        if sentence_cv < 0.36:
            add_signal(
                "linguistics",
                "high" if sentence_cv < 0.26 else "medium",
                f"Düşük Cümle Burstiness / Tekdüze Ritim (CV={sentence_cv:.2f})",
                f"İnsan yazımında kısa ve uzun cümleler bir arada kullanılır (CV ≥ 0.50). Bu belgede cümle uzunlukları metronom gibi tekdüze (Ortalama {avg_sent_len:.1f} kelime, CV={sentence_cv:.2f}).",
                None,
                f"Ortalama={avg_sent_len:.1f} kelime, Burstiness={burstiness_index:.2f}",
            )
            # Also locate the most uniform sentence cluster to highlight if no clichés were found yet
            if not flagged_passages and all_sentences:
                pg0, s0, _ = all_sentences[0]
                flagged_passages.append({
                    "page": pg0,
                    "score": min(78, linguistics_score),
                    "reason": f"Tekdüze Cümle Ritmi (CV={sentence_cv:.2f})",
                    "text": s0,
                })

    linguistics_score = min(100, linguistics_score)

    # Refresh per-page score floor with linguistics & discourse contribution
    for ps in page_scores:
        if ps["word_count"] >= 25:
            blended_page = int(round(min(100.0, ps["score"] * 0.65 + (linguistics_score * 0.45 + discourse_score * 0.45) * 0.55)))
            ps["score"] = max(ps["score"], blended_page)

    # --- OVERALL SCORE COMBINATION ---
    # Weighted blend + strong evidence overrides (e.g. direct metadata tag or chat leak)
    stylometric_blend = (
        discourse_score * 0.36
        + linguistics_score * 0.34
        + formatting_score * 0.30
    )
    overall = stylometric_blend
    if metadata_score >= 80:
        overall = max(overall, 82.0 + min(18.0, stylometric_blend * 0.25))
    elif metadata_score >= 30:
        overall = min(100.0, overall + metadata_score * 0.30)

    if chat_leak_count > 0:
        overall = max(overall, 86.0 + min(14.0, stylometric_blend * 0.2))
    if markdown_leak_count >= 2:
        overall = max(overall, 72.0 + min(24.0, stylometric_blend * 0.3))
    if images_score >= 80:
        overall = max(overall, 76.0 + min(20.0, stylometric_blend * 0.25))
    elif images_score >= 40:
        overall = min(100.0, overall + 10.0)

    overall_score = int(round(max(0.0, min(100.0, overall))))

    # Sample sufficiency is not statistical confidence. No validated classifier is used.
    if total_words >= 180:
        confidence = "Kalibre edilmemiş; metin örneği geniş"
    elif total_words >= 55 or sent_count >= 4:
        confidence = "Kalibre edilmemiş; metin örneği sınırlı"
    else:
        confidence = "Kalibre edilmemiş; kısa metin"

    if direct_ai_meta_hits > 0 or chat_leak_count > 0:
        verdict = "Teknik eşleşme bulundu; yazarlık kanıtı değildir"
    elif overall_score >= 68:
        verdict = "Yüksek sezgisel iz; insan incelemesi gerekli"
    elif overall_score >= 38:
        verdict = "Orta sezgisel iz; insan incelemesi gerekli"
    else:
        verdict = "Düşük sezgisel iz; insan yazımı kanıtı değildir"

    sev_rank = {"high": 0, "medium": 1, "low": 2, "info": 3}
    signals.sort(key=lambda s: (sev_rank.get(s["severity"], 9), s["page"] or 0))
    flagged_passages.sort(key=lambda fp: (-fp["score"], fp["page"]))

    return {
        "file": src.name,
        "pages": total_pages,
        "overall_score": overall_score,
        "verdict": verdict,
        "confidence": confidence,
        "calibrated": False,
        "limitations": "Sezgisel iz puanı, AI kullanım olasılığı veya yazarlık kanıtı değildir. Tek başına karar vermek için kullanmayın.",
        "category_scores": {
            "metadata": int(metadata_score),
            "formatting": int(formatting_score),
            "linguistics": int(linguistics_score),
            "discourse": int(discourse_score),
            "images": int(images_score),
        },
        "metrics": {
            "word_count": total_words,
            "sentence_count": sent_count,
            "avg_sentence_len": round(avg_sent_len, 1),
            "sentence_cv": round(sentence_cv, 3),
            "burstiness_index": round(burstiness_index, 3),
            "paragraph_cv": round(paragraph_cv, 3),
            "mattr": round(mattr, 3),
            "em_dash_count": em_dash_count,
            "em_dash_per_1k": em_dash_per_1k,
            "colon_bullet_count": colon_bullet_count,
            "zero_width_count": zero_width_count,
            "markdown_leak_count": markdown_leak_count,
            "chat_leak_count": chat_leak_count,
            "cliche_count": cliche_count,
            "ai_image_count": ai_image_count,
        },
        "signals": signals,
        "page_scores": page_scores,
        "flagged_passages": flagged_passages[:80],
    }


def _strip_zero_width(text: str) -> str:
    for zw in _ZERO_WIDTH_CHARS:
        text = text.replace(zw, "")
    return " ".join(text.split())


def _phrase_chunks(text: str, max_len: int = 58) -> list[str]:
    words = text.split()
    chunks: list[str] = []
    cur: list[str] = []
    cur_len = 0
    for word in words:
        add_len = len(word) + (1 if cur else 0)
        if cur and cur_len + add_len > max_len:
            chunks.append(" ".join(cur))
            cur = [word]
            cur_len = len(word)
        else:
            cur.append(word)
            cur_len += add_len
    if cur:
        chunks.append(" ".join(cur))
    return chunks


def _locate_passage_quads(page: fitz.Page, snippet: str):
    """Locate full-passage highlight coordinates across multi-line PDF wraps and zero-width marks."""
    cleaned = _strip_zero_width(snippet)
    if len(cleaned) < 4:
        return []
    quads = page.search_for(cleaned, quads=True) if len(cleaned) <= 220 else []
    if quads:
        return quads
    collected = []
    for chunk in _phrase_chunks(cleaned, max_len=58):
        if len(chunk) >= 6:
            collected.extend(page.search_for(chunk, quads=True))
    if collected:
        return collected
    # Fallback: normalized token sequence match across page words merged per (block, line)
    target_tokens = [re.sub(r"[^\w]", "", tok.casefold()) for tok in cleaned.split()]
    target_tokens = [t for t in target_tokens if t]
    if not target_tokens:
        return []
    raw_words = page.get_text("words", sort=True)
    page_tokens = [(w, re.sub(r"[^\w]", "", w[4].casefold())) for w in raw_words]
    page_tokens = [(w, t) for w, t in page_tokens if t]
    n = len(target_tokens)
    for start in range(len(page_tokens) - n + 1):
        if all(page_tokens[start + offset][1] == target_tokens[offset] for offset in range(n)):
            by_line: dict[tuple[int, int], fitz.Rect] = {}
            for w, _ in page_tokens[start : start + n]:
                rect = fitz.Rect(w[:4])
                key = (w[5], w[6])
                by_line[key] = (by_line[key] | rect) if key in by_line else rect
            return list(by_line.values())
    return []


def annotate_ai_traces_pdf(
    src_path: str,
    dst_path: str,
    password: str | None = None,
    color: tuple[float, float, float] = (1.0, 0.92, 0.23),
) -> dict:
    """Create a PDF copy where AI-flagged passages are painted yellow with forensic notes."""
    analysis = analyze_ai_traces(src_path, password=password)
    target = Path(dst_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".qnt_aitrace_", suffix=".pdf", dir=str(target.parent))
    os.close(fd)
    tmp = Path(tmp_name)

    highlighted = 0
    highlighted_pages: list[int] = []
    try:
        with fitz.open(src_path) as doc:
            if doc.needs_pass and not doc.authenticate(password or ""):
                raise ValueError("PDF parolası eksik veya hatalı.")

            seen_page_snippets: set[tuple[int, str]] = set()
            for item in analysis["flagged_passages"]:
                page_idx = int(item["page"]) - 1
                if not (0 <= page_idx < len(doc)):
                    continue
                snippet = item["text"].strip()
                norm_key = _strip_zero_width(snippet).casefold()
                if len(norm_key) < 4 or (page_idx, norm_key) in seen_page_snippets:
                    continue
                seen_page_snippets.add((page_idx, norm_key))
                page = doc[page_idx]
                quads = _locate_passage_quads(page, snippet)
                if not quads:
                    continue
                annot = page.add_highlight_annot(quads)
                annot.set_colors(stroke=color)
                annot.set_info(
                    title="Quantoria AI İzi Denetçisi",
                    content=f"[Skor: %{item['score']}] {item['reason']}\n\nÖrnek: {snippet[:180]}",
                )
                annot.update()
                highlighted += 1
                if page_idx + 1 not in highlighted_pages:
                    highlighted_pages.append(page_idx + 1)

            doc.save(str(tmp), garbage=3, deflate=True)
        os.replace(tmp, target)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass

    return {
        "output": str(target),
        "highlighted_count": highlighted,
        "highlighted_pages": highlighted_pages,
        "first_page": highlighted_pages[0] if highlighted_pages else None,
        "overall_score": analysis["overall_score"],
        "verdict": analysis["verdict"],
    }


def format_ai_trace_markdown(result: dict) -> str:
    """Format the forensic analysis result into a clean Turkish Markdown report."""
    cs = result["category_scores"]
    m = result["metrics"]
    lines = [
        f"# Quantoria Yapay Zeka İzi ve Belge Orijinallik Raporu",
        "",
        f"- **Belge:** {result['file']} ({result['pages']} sayfa)",
        f"- **Sezgisel İz Puanı (olasılık değildir):** **{result['overall_score']} / 100**",
        f"- **Sonuç Değerlendirmesi:** **{result['verdict']}**",
        f"- **Örneklem / Kalibrasyon Durumu:** {result['confidence']}",
        "",
        "**Sınırlama:** Bu skor kalibre edilmemiştir; yazarlık veya akademik ihlal kanıtı değildir.",
        "",
        "## 1. Kategori Bazlı İz Dağılımı",
        f"- **Üstveri, XMP, C2PA & Üretim Hattı İzleri:** %{cs['metadata']}",
        f"- **Biçimsel, Markdown & Görünmez Karakter İzleri:** %{cs['formatting']}",
        f"- **Dilbilimsel Ritim & Cümle Tekdüzeliği (Burstiness):** %{cs['linguistics']}",
        f"- **Yapay Zeka Söylem & Klişe Kalıpları:** %{cs['discourse']}",
        f"- **Gömülü Görsel Yapay Zeka İzleri:** %{cs['images']}",
        "",
        "## 2. Stilometrik ve Teknik Ölçümler",
        f"- **Toplam Kelime / Cümle:** {m['word_count']} kelime / {m['sentence_count']} cümle",
        f"- **Ortalama Cümle Uzunluğu:** {m['avg_sentence_len']} kelime",
        f"- **Cümle Uzunluğu Varyansı (CV):** {m['sentence_cv']} *(sezgisel eşik; doğrulanmış sınıflandırıcı değildir)*",
        f"- **Ardışık Cümle Dalgalanması (Burstiness):** {m['burstiness_index']}",
        f"- **Paragraf Simetrisi (CV):** {m['paragraph_cv']}",
        f"- **Kelime Çeşitliliği (MATTR-50):** {m['mattr']}",
        f"- **Uzun Tire (— Em-Dash) Sayısı:** {m['em_dash_count']} (‰{m['em_dash_per_1k']})",
        f"- **'Başlık: Açıklama' Madde Kalıbı:** {m['colon_bullet_count']} adet",
        f"- **Görünmez Unicode / Filigran Karakteri:** {m['zero_width_count']} adet",
        f"- **Ham Markdown / Sohbet Kalıntısı:** {m['markdown_leak_count']} Markdown / {m['chat_leak_count']} sohbet izi",
        f"- **Yapay Zeka Klişe İfade Eşleşmesi:** {m['cliche_count']} adet",
        "",
        "## 3. Tespit Edilen Bulgular ve Kanıtlar",
    ]
    if not result["signals"]:
        lines.append("- Belirgin bir yapay zeka üretim izi veya anomalisi tespit edilmedi.")
    else:
        sev_map = {"high": "YÜKSEK", "medium": "ORTA", "low": "DÜŞÜK", "info": "BİLGİ"}
        for s in result["signals"]:
            loc = f"Sayfa {s['page']}" if s["page"] else "Belge Geneli"
            lines.append(f"### [{sev_map.get(s['severity'], 'BİLGİ')}] {loc} — {s['title']}")
            lines.append(f"- **Açıklama:** {s['detail']}")
            if s["evidence"]:
                lines.append(f"- **Kanıt / Örnek:** `{s['evidence']}`")
            lines.append("")

    lines.append("## 4. Sayfa Bazlı Yapay Zeka İzi Tablosu")
    for ps in result["page_scores"]:
        sigs = ", ".join(ps["top_signals"]) if ps["top_signals"] else "Normal dağılım"
        lines.append(f"- **Sayfa {ps['page']}:** **%{ps['score']}** ({ps['word_count']} kelime) — {sigs}")

    lines.extend([
        "",
        "---",
        "*Not: Bu rapor yerel stilometrik, yapısal ve dijital üstveri izlerine dayalı teknik bir ön incelemedir; tek başına hukuki veya akademik kesin kanıt yerine geçmez.*",
    ])
    return "\n".join(lines)


def export_ai_trace_report(result: dict, dst_path: str) -> str:
    """Export the AI trace forensic report to .md, .txt, .json, or .pdf."""
    target = Path(dst_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    ext = target.suffix.lower()
    if ext == ".json":
        target.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    elif ext == ".pdf":
        from pdf_creator import create_pdf_from_text
        md_text = format_ai_trace_markdown(result)
        create_pdf_from_text(md_text, str(target), title=f"Yapay Zeka İzi Raporu - {result['file']}", is_markdown=True)
    else:
        target.write_text(format_ai_trace_markdown(result), encoding="utf-8")
    return str(target)
