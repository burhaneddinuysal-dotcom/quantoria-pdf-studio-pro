"""Full-document PDF translation engine (16 languages, auto-detect, overflow-safe reflow PDF/DOCX/MD/TXT)."""
from __future__ import annotations

import os
from pathlib import Path
import sys
import tempfile

import fitz

from bilingual_pdf import _translate_cached, create_bilingual_pdf
from speech_languages import detect_speech_language
from translation_engine import LANGS, normalize_text_for_translation, translate

OUTPUT_FORMATS = {
    "reflow_pdf",
    "docx",
    "bilingual_docx",
    "bilingual_mirror",
    "overlay_pdf",
    "md",
    "txt",
}


def _dejavu_font_path() -> str | None:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    cand = base / "assets" / "DejaVuSans.ttf"
    return str(cand) if cand.is_file() else None


def detect_document_language(
    source: str,
    *,
    page_numbers: list[int] | None = None,
    password: str | None = None,
) -> str:
    """Detect source document language from sampled text and PDF catalog Lang hint."""
    src_path = Path(source).expanduser().resolve()
    if not src_path.is_file():
        raise FileNotFoundError("PDF dosyası bulunamadı.")

    with fitz.open(str(src_path)) as doc:
        if doc.needs_pass and not doc.authenticate(password or ""):
            raise ValueError("PDF parolası eksik veya hatalı.")
        total_pages = len(doc)
        if page_numbers is None:
            selected = list(range(1, min(4, total_pages + 1)))
        else:
            selected = sorted({int(p) for p in page_numbers if 1 <= int(p) <= total_pages})[:3]
            if not selected:
                selected = list(range(1, min(4, total_pages + 1)))

        try:
            doc_lang = str(doc.xref_get_key(doc.pdf_catalog(), "Lang")[1] or "")
        except Exception:
            doc_lang = ""

        sample = "\n".join(doc[p - 1].get_text("text", sort=True) for p in selected)
        detected = detect_speech_language(sample, doc_lang)
        return detected if detected in LANGS else "en"


def translate_document_pages(
    source: str,
    *,
    source_lang: str = "auto",
    target_lang: str = "tr",
    provider: str = "offline",
    page_numbers: list[int] | None = None,
    password: str | None = None,
    translator=None,
    progress_cb=None,
    cancel_check=None,
) -> dict:
    """Translate selected PDF pages block-by-block with caching and OCR empty-page tracking."""
    if target_lang not in LANGS:
        raise ValueError("Desteklenmeyen hedef dil seçimi.")
    if source_lang != "auto" and source_lang not in LANGS:
        raise ValueError("Desteklenmeyen kaynak dil seçimi.")

    src_path = Path(source).expanduser().resolve()
    if not src_path.is_file():
        raise FileNotFoundError("PDF dosyası bulunamadı.")

    resolved_src = (
        detect_document_language(str(src_path), page_numbers=page_numbers, password=password)
        if source_lang == "auto"
        else source_lang
    )
    tr_fn = translator or (lambda txt, s, t: translate(txt, source=s, target=t, provider=provider))
    block_cache: dict[str, str] = {}

    pages_out: list[dict] = []
    empty_pages: list[int] = []
    total_paragraphs = 0

    with fitz.open(str(src_path)) as doc:
        if doc.needs_pass and not doc.authenticate(password or ""):
            raise ValueError("PDF parolası eksik veya hatalı.")
        total_pages = len(doc)
        if page_numbers is None:
            selected = list(range(1, total_pages + 1))
        else:
            selected = sorted({int(p) for p in page_numbers})
            if not selected or any(p < 1 or p > total_pages for p in selected):
                raise ValueError(f"Sayfalar 1 ile {total_pages} arasında olmalıdır.")

        total_sel = len(selected)
        for done_idx, page_no in enumerate(selected, 1):
            if cancel_check and cancel_check():
                raise InterruptedError("Doküman çevirisi iptal edildi.")

            page = doc[page_no - 1]
            raw_blocks = [
                b for b in page.get_text("blocks", sort=True)
                if len(b) >= 7 and int(b[6]) == 0 and " ".join(str(b[4]).split())
            ]
            if not raw_blocks:
                empty_pages.append(page_no)
                pages_out.append({
                    "page": page_no,
                    "original": "",
                    "translated": "",
                    "paragraphs": [],
                    "has_text": False,
                })
            else:
                para_pairs: list[tuple[str, str]] = []
                merged_text = normalize_text_for_translation("\n\n".join(str(b[4]) for b in raw_blocks))
                for orig in [p.strip() for p in merged_text.split("\n\n") if p.strip()]:
                    tr_text = _translate_cached(orig, resolved_src, target_lang, tr_fn, block_cache)
                    if not tr_text:
                        raise ValueError(f"Sayfa {page_no}: çeviri boş döndü.")
                    para_pairs.append((orig, tr_text))
                    total_paragraphs += 1
                pages_out.append({
                    "page": page_no,
                    "original": "\n\n".join(o for o, _ in para_pairs),
                    "translated": "\n\n".join(t for _, t in para_pairs),
                    "paragraphs": para_pairs,
                    "has_text": True,
                })

            if progress_cb:
                progress_cb(done_idx, total_sel)

    if not any(p["has_text"] for p in pages_out):
        raise ValueError("Seçilen sayfalarda çevrilecek metin bulunamadı. Önce OCR uygulayın.")

    return {
        "source_lang": resolved_src,
        "target_lang": target_lang,
        "pages": pages_out,
        "empty_pages": empty_pages,
        "paragraphs_translated": total_paragraphs,
    }


def _wrap_lines(text: str, font_obj: fitz.Font, fontsize: float, max_width: float) -> list[str]:
    lines: list[str] = []
    for raw_para in text.splitlines():
        words = raw_para.split()
        if not words:
            continue
        cur = words[0]
        for w in words[1:]:
            cand = f"{cur} {w}"
            if font_obj.text_length(cand, fontsize=fontsize) <= max_width:
                cur = cand
            else:
                lines.append(cur)
                cur = w
        lines.append(cur)
    return lines


def _write_reflow_pdf(result: dict, src_name: str, out_path: Path) -> None:
    font_path = _dejavu_font_path()
    font_obj = fitz.Font(fontfile=font_path) if font_path else fitz.Font("helv")
    fontname = "QuantoriaUnicode" if font_path else "helv"

    w, h = 595.0, 842.0
    margin_x = 54.0
    margin_top = 56.0
    margin_bottom = 54.0
    max_w = w - 2 * margin_x

    doc = fitz.open()
    try:
        def new_page() -> tuple[fitz.Page, float]:
            pg = doc.new_page(width=w, height=h)
            if font_path:
                pg.insert_font(fontname="QuantoriaUnicode", fontfile=font_path)
            hdr = f"{src_name}  •  {result['source_lang'].upper()} -> {result['target_lang'].upper()}"
            pg.insert_text((margin_x, 30.0), hdr, fontsize=8.5, fontname=fontname, color=(0.42, 0.48, 0.58))
            pg.draw_line(fitz.Point(margin_x, 36.0), fitz.Point(w - margin_x, 36.0), color=(0.86, 0.89, 0.94), width=0.6)
            return pg, margin_top

        page, y = new_page()
        for pg_item in result["pages"]:
            if y > h - margin_bottom - 42.0:
                page, y = new_page()
            sec_title = f"— Sayfa {pg_item['page']} —"
            page.insert_text((margin_x, y), sec_title, fontsize=11.0, fontname=fontname, color=(0.15, 0.25, 0.45))
            y += 18.0

            if not pg_item["has_text"]:
                page.insert_text((margin_x, y), "[Metin katmanı bulunamadı / OCR gerekli]", fontsize=9.5, fontname=fontname, color=(0.55, 0.58, 0.65))
                y += 20.0
                continue

            for _, tr_para in pg_item["paragraphs"]:
                wrapped = _wrap_lines(tr_para, font_obj, 10.5, max_w)
                for line in wrapped:
                    if y > h - margin_bottom:
                        page, y = new_page()
                    page.insert_text((margin_x, y), line, fontsize=10.5, fontname=fontname, color=(0.08, 0.1, 0.14))
                    y += 15.0
                y += 7.0
            y += 6.0

        doc.save(str(out_path), garbage=4, deflate=True)
    finally:
        doc.close()


def _write_docx(result: dict, src_name: str, out_path: Path, bilingual: bool = False) -> None:
    from docx import Document

    d = Document()
    d.add_heading(f"{src_name} ({result['source_lang'].upper()} → {result['target_lang'].upper()})", level=1)
    for pg_item in result["pages"]:
        d.add_heading(f"Sayfa {pg_item['page']}", level=2)
        if not pg_item["has_text"]:
            d.add_paragraph("[Metin katmanı bulunamadı / OCR gerekli]")
            continue
        if bilingual:
            tbl = d.add_table(rows=1, cols=2)
            tbl.style = "Table Grid"
            hdr_cells = tbl.rows[0].cells
            hdr_cells[0].text = "Orijinal"
            hdr_cells[1].text = "Çeviri"
            for orig_p, tr_p in pg_item["paragraphs"]:
                row_cells = tbl.add_row().cells
                row_cells[0].text = orig_p
                row_cells[1].text = tr_p
        else:
            for _, tr_p in pg_item["paragraphs"]:
                d.add_paragraph(tr_p)
    d.save(str(out_path))


def export_translated_document(
    source: str,
    output: str | Path,
    *,
    output_format: str = "reflow_pdf",
    source_lang: str = "auto",
    target_lang: str = "tr",
    provider: str = "offline",
    page_numbers: list[int] | None = None,
    password: str | None = None,
    translator=None,
    progress_cb=None,
    cancel_check=None,
) -> dict:
    """Translate a PDF document and atomically save in the requested format without altering the source PDF."""
    if output_format not in OUTPUT_FORMATS:
        raise ValueError(f"Geçersiz çıktı biçimi: {output_format}")

    src_path = Path(source).expanduser().resolve()
    dst_path = Path(output).expanduser().resolve()
    if src_path == dst_path or (dst_path.exists() and dst_path.samefile(src_path)):
        raise ValueError("Kaynak PDF üzerine yazmayın. Farklı bir çıktı adı seçin.")
    if not dst_path.parent.is_dir():
        raise FileNotFoundError("Hedef klasör bulunamadı.")

    if output_format in {"bilingual_mirror", "overlay_pdf"}:
        resolved_src = (
            detect_document_language(str(src_path), page_numbers=page_numbers, password=password)
            if source_lang == "auto"
            else source_lang
        )
        res = create_bilingual_pdf(
            str(src_path),
            str(dst_path),
            source_lang=resolved_src,
            target_lang=target_lang,
            provider=provider,
            mode="mirror" if output_format == "bilingual_mirror" else "overlay",
            page_numbers=page_numbers,
            password=password,
            translator=translator,
            progress_cb=progress_cb,
            cancel_check=cancel_check,
        )
        return {**res, "output_format": output_format, "empty_pages": []}

    result = translate_document_pages(
        str(src_path),
        source_lang=source_lang,
        target_lang=target_lang,
        provider=provider,
        page_numbers=page_numbers,
        password=password,
        translator=translator,
        progress_cb=progress_cb,
        cancel_check=cancel_check,
    )

    ext = ".pdf" if output_format == "reflow_pdf" else (".docx" if output_format in {"docx", "bilingual_docx"} else f".{output_format}")
    tmp: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            prefix=".quantoria-doctr-", suffix=ext, dir=dst_path.parent, delete=False
        ) as handle:
            tmp = Path(handle.name)

        if output_format == "reflow_pdf":
            _write_reflow_pdf(result, src_path.name, tmp)
        elif output_format == "docx":
            _write_docx(result, src_path.name, tmp, bilingual=False)
        elif output_format == "bilingual_docx":
            _write_docx(result, src_path.name, tmp, bilingual=True)
        elif output_format == "md":
            lines = [f"# {src_path.name} ({result['source_lang'].upper()} → {result['target_lang'].upper()})", ""]
            for pg_item in result["pages"]:
                lines.append(f"## Sayfa {pg_item['page']}")
                lines.append(pg_item["translated"] if pg_item["has_text"] else "_[Metin katmanı bulunamadı / OCR gerekli]_")
                lines.append("")
            tmp.write_text("\n".join(lines), encoding="utf-8")
        else:
            lines = [f"{src_path.name} ({result['source_lang'].upper()} -> {result['target_lang'].upper()})", ""]
            for pg_item in result["pages"]:
                lines.append(f"=== Sayfa {pg_item['page']} ===")
                lines.append(pg_item["translated"] if pg_item["has_text"] else "[Metin katmanı bulunamadı / OCR gerekli]")
                lines.append("")
            tmp.write_text("\n".join(lines), encoding="utf-8")

        os.replace(tmp, dst_path)
        return {
            "output": str(dst_path),
            "output_format": output_format,
            "source_lang": result["source_lang"],
            "target_lang": result["target_lang"],
            "pages_translated": len(result["pages"]),
            "empty_pages": result["empty_pages"],
            "paragraphs_translated": result["paragraphs_translated"],
        }
    finally:
        if tmp is not None and tmp.exists():
            tmp.unlink(missing_ok=True)
