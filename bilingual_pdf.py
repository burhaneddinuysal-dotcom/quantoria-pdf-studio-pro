"""Layout-preserving bilingual PDF translator (side-by-side mirror or inline overlay)."""
from __future__ import annotations

import os
from pathlib import Path
import sys
import tempfile

import fitz

from translation_engine import normalize_text_for_translation, translate


def _dejavu_font_path() -> str | None:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    cand = base / "assets" / "DejaVuSans.ttf"
    return str(cand) if cand.is_file() else None


def _translate_cached(
    text: str,
    source_lang: str,
    target_lang: str,
    translator,
    cache: dict[str, str],
) -> str:
    clean = normalize_text_for_translation(text)
    if not clean:
        return ""
    if clean in cache:
        return cache[clean]
    if source_lang == target_lang:
        cache[clean] = clean
        return clean

    parts: list[str] = []
    remaining = clean
    while len(remaining) > 12000:
        cut = remaining.rfind(". ", 0, 12000)
        if cut < 4000:
            cut = remaining.rfind(" ", 0, 12000)
        if cut <= 0:
            cut = 12000
        parts.append(remaining[:cut].strip())
        remaining = remaining[cut:].strip()
    if remaining:
        parts.append(remaining)

    translated_parts = [str(translator(p, source_lang, target_lang)).strip() for p in parts if p]
    out = " ".join(translated_parts)
    cache[clean] = out
    return out


def _fit_textbox(
    page: fitz.Page,
    rect: fitz.Rect,
    text: str,
    fontname: str,
    max_y: float,
    sizes: tuple[float, ...],
) -> float:
    for size in sizes:
        rc = page.insert_textbox(rect, text, fontsize=size, fontname=fontname, color=(0.08, 0.1, 0.14), overlay=True)
        if rc >= 0:
            return rect.y1
    # Do not publish a PDF with silently omitted translation or overlapping blocks.
    raise ValueError("Çeviri metni ayrılan alana sığmadı. Kaynak korunmuştur; daha az sayfa veya farklı düzen seçin.")


def create_bilingual_pdf(
    source: str,
    output: str,
    *,
    source_lang: str = "en",
    target_lang: str = "tr",
    provider: str = "mymemory",
    mode: str = "mirror",
    page_numbers: list[int] | None = None,
    password: str | None = None,
    translator=None,
    progress_cb=None,
    cancel_check=None,
) -> dict:
    """Create a side-by-side bilingual mirror PDF or layout-preserving translated overlay PDF."""
    if mode not in {"mirror", "overlay"}:
        raise ValueError(f"Geçersiz çift dilli çeviri modu: {mode}")

    src_path = Path(source).expanduser().resolve()
    dst_path = Path(output).expanduser().resolve()
    if src_path == dst_path or (dst_path.exists() and dst_path.samefile(src_path)):
        raise ValueError("Kaynak PDF üzerine yazmayın. Farklı bir çıktı adı seçin.")
    if dst_path.suffix.lower() != ".pdf":
        raise ValueError("Çıktı uzantısı .pdf olmalıdır.")
    if not dst_path.parent.is_dir():
        raise FileNotFoundError("Hedef klasör bulunamadı.")

    tr_fn = translator or (lambda txt, s, t: translate(txt, source=s, target=t, provider=provider))
    font_path = _dejavu_font_path()
    block_cache: dict[str, str] = {}

    src_doc = fitz.open(str(src_path))
    out_doc = fitz.open()
    tmp: Path | None = None
    try:
        if src_doc.needs_pass and not src_doc.authenticate(password or ""):
            raise ValueError("PDF parolası eksik veya hatalı.")
        total_pages = len(src_doc)
        if page_numbers is None:
            selected = list(range(1, total_pages + 1))
        else:
            selected = sorted({int(p) for p in page_numbers})
            if not selected or any(p < 1 or p > total_pages for p in selected):
                raise ValueError(f"Sayfalar 1 ile {total_pages} arasında olmalıdır.")

        total_blocks = 0
        total_selected = len(selected)
        for done_idx, page_no in enumerate(selected, 1):
            if cancel_check and cancel_check():
                raise InterruptedError("Çift dilli çeviri iptal edildi.")
            pno = page_no - 1
            src_page = src_doc[pno]
            w, h = float(src_page.rect.width), float(src_page.rect.height)
            raw_blocks = [
                b for b in src_page.get_text("blocks", sort=True)
                if len(b) >= 7 and int(b[6]) == 0 and " ".join(str(b[4]).split())
            ]

            if not raw_blocks:
                raise ValueError(f"Sayfa {page_no}: çıkarılabilir metin yok; önce OCR uygulayın.")
            if mode == "mirror":
                out_page = out_doc.new_page(width=w * 2, height=h)
                out_page.show_pdf_page(fitz.Rect(0, 0, w, h), src_doc, pno)
                out_page.draw_line(fitz.Point(w, 12), fitz.Point(w, h - 12), color=(0.82, 0.85, 0.90), width=0.75)
                if font_path:
                    out_page.insert_font(fontname="QuantoriaUnicode", fontfile=font_path)
                    fname = "QuantoriaUnicode"
                else:
                    fname = "helv"
                cursor_y = 12.0
                for b in raw_blocks:
                    x0, y0, x1, y1, raw_txt = float(b[0]), float(b[1]), float(b[2]), float(b[3]), str(b[4])
                    translated = _translate_cached(raw_txt, source_lang, target_lang, tr_fn, block_cache)
                    if not translated:
                        raise ValueError(f"Sayfa {page_no}: çeviri boş döndü.")
                    top_y = max(y0, cursor_y)
                    box_w = max(60.0, x1 - x0)
                    rx0 = min(w * 2 - 20.0, x0 + w)
                    rx1 = min(w * 2 - 10.0, max(rx0 + 40.0, rx0 + box_w))
                    bot_y = min(h - 10.0, max(y1, top_y + 20.0))
                    if top_y >= h - 14.0 or bot_y <= top_y:
                        raise ValueError(f"Sayfa {page_no}: çeviri için yeterli alan yok.")
                    used_y = _fit_textbox(
                        out_page,
                        fitz.Rect(rx0, top_y, rx1, bot_y),
                        translated,
                        fname,
                        h - 10.0,
                        (10.5, 9.5, 8.5, 7.5, 6.5),
                    )
                    cursor_y = used_y + 4.0
                    total_blocks += 1
            else:
                out_page = out_doc.new_page(width=w, height=h)
                out_page.show_pdf_page(fitz.Rect(0, 0, w, h), src_doc, pno)
                translated_items: list[tuple[fitz.Rect, str]] = []
                for b in raw_blocks:
                    rect = fitz.Rect(float(b[0]), float(b[1]), float(b[2]), float(b[3]))
                    translated = _translate_cached(str(b[4]), source_lang, target_lang, tr_fn, block_cache)
                    if not translated or rect.is_empty:
                        raise ValueError(f"Sayfa {page_no}: çeviri bloğu boş veya geçersiz.")
                    if translated and not rect.is_empty:
                        out_page.add_redact_annot(rect, fill=(1, 1, 1), cross_out=False)
                        translated_items.append((rect, translated))
                if translated_items:
                    out_page.apply_redactions(images=0, graphics=0, text=0)
                    if font_path:
                        out_page.insert_font(fontname="QuantoriaUnicode", fontfile=font_path)
                        fname = "QuantoriaUnicode"
                    else:
                        fname = "helv"
                    for rect, translated in translated_items:
                        target_rect = fitz.Rect(rect.x0, rect.y0, min(w - 8.0, max(rect.x1, rect.x0 + 40.0)), min(h - 8.0, max(rect.y1 + 6.0, rect.y0 + 18.0)))
                        _fit_textbox(
                            out_page,
                            target_rect,
                            translated,
                            fname,
                            h - 8.0,
                            (10.0, 9.0, 8.0, 7.0, 6.0),
                        )
                        total_blocks += 1

            if progress_cb:
                progress_cb(done_idx, total_selected)

        with tempfile.NamedTemporaryFile(
            prefix=".quantoria-bilingual-", suffix=".pdf", dir=dst_path.parent, delete=False
        ) as handle:
            tmp = Path(handle.name)
        out_doc.save(str(tmp), garbage=4, deflate=True)
        os.replace(tmp, dst_path)
        return {
            "output": str(dst_path),
            "pages_translated": total_selected,
            "blocks_translated": total_blocks,
            "mode": mode,
            "source_lang": source_lang,
            "target_lang": target_lang,
        }
    finally:
        out_doc.close()
        src_doc.close()
        if tmp is not None and tmp.exists():
            tmp.unlink(missing_ok=True)
