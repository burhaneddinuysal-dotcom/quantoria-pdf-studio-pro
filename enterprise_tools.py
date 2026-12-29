"""Enterprise & legal PDF tools: Bates numbering, headers/footers, PII auto-redact, preflight, PDF/A, sanitize."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
import re
import sys
import tempfile
from xml.sax.saxutils import escape as _xml_escape

import fitz
from PIL import ImageCms

from document_audit import valid_tckn, valid_tr_iban
from pro_tools import _document, _write


def valid_luhn_card(value: str) -> bool:
    """Validate a 13-19 digit payment card number using the Luhn checksum."""
    digits = re.sub(r"\D", "", value)
    if not (13 <= len(digits) <= 19):
        return False
    total = 0
    reverse = digits[::-1]
    for idx, ch in enumerate(reverse):
        n = int(ch)
        if idx % 2 == 1:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return total % 10 == 0


def _is_valid_pii(category: str, value: str) -> bool:
    if category == "tckn":
        return valid_tckn(value)
    if category == "iban":
        return valid_tr_iban(value)
    if category == "card":
        return valid_luhn_card(value)
    if category == "phone":
        digits = re.sub(r"\D", "", value)
        return 10 <= len(digits) <= 13
    return True


PII_PATTERNS = {
    "email": re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
    "iban": re.compile(r"\bTR\d{2}(?:\s?\d{4}){5}\s?\d{2}\b", re.IGNORECASE),
    "tckn": re.compile(r"\b[1-9]\d{10}\b"),
    "phone": re.compile(r"(?:\+?90|0)?\s?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{2}[\s.-]?\d{2}\b"),
    "card": re.compile(r"\b(?:\d{4}[-\s]?){3}\d{4}\b"),
}


def _dejavu_path() -> str | None:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    candidate = base / "assets" / "DejaVuSans.ttf"
    return str(candidate) if candidate.is_file() else None


def _draw_stamp_text(page: fitz.Page, x: float, y: float, text: str, fontsize: float,
                     color: tuple[float, float, float], align: int = 0) -> None:
    if not text:
        return
    font_file = _dejavu_path()
    if font_file:
        page.insert_font(fontname="QuantoriaStamp", fontfile=font_file)
        fname = "QuantoriaStamp"
    else:
        fname = "helv"
    # Insert inside a single-line box at (x, y)
    rect = fitz.Rect(
        max(8.0, x - 180.0 if align == 1 else (x - 360.0 if align == 2 else x)),
        max(4.0, y - fontsize),
        min(page.rect.width - 8.0, x + 180.0 if align == 1 else (x if align == 2 else x + 360.0)),
        min(page.rect.height - 4.0, y + fontsize * 1.4),
    )
    page.insert_textbox(rect, text, fontsize=fontsize, fontname=fname, color=color, align=align, overlay=True)


def apply_bates_numbering(
    items: list[tuple[str, str]],
    prefix: str = "",
    suffix: str = "",
    start_number: int = 1,
    digits: int = 6,
    position: str = "bottom_right",
    font_size: float = 9.0,
    color: tuple[float, float, float] = (0.12, 0.14, 0.2),
    passwords: dict[str, str] | None = None,
) -> list[dict]:
    """Apply sequential Bates numbering across one or more PDF files."""
    if not items:
        raise ValueError("En az bir kaynak ve çıktı dosyası belirtin.")
    if start_number < 0 or not (1 <= digits <= 12):
        raise ValueError("Başlangıç numarası >= 0 ve basamak sayısı 1-12 arasında olmalıdır.")
    if position not in {"top_left", "top_center", "top_right", "bottom_left", "bottom_center", "bottom_right"}:
        raise ValueError("Geçersiz Bates konumu.")

    counter = int(start_number)
    results = []
    for src, dst in items:
        pw = (passwords or {}).get(src)
        doc = _document(src, pw)
        try:
            first_code = f"{prefix}{counter:0{digits}d}{suffix}"
            for page in doc:
                code = f"{prefix}{counter:0{digits}d}{suffix}"
                w, h = page.rect.width, page.rect.height
                y = 22.0 if position.startswith("top") else h - 22.0
                if position.endswith("left"):
                    x, align = 28.0, 0
                elif position.endswith("center"):
                    x, align = w / 2.0, 1
                else:
                    x, align = w - 28.0, 2
                _draw_stamp_text(page, x, y, code, font_size, color, align=align)
                counter += 1
            last_code = f"{prefix}{counter - 1:0{digits}d}{suffix}"
            saved = _write(doc, src, dst)
            results.append({"output": str(saved), "pages": len(doc), "first": first_code, "last": last_code})
        finally:
            doc.close()
    return results


def apply_headers_footers(
    source: str,
    output: str,
    header_left: str = "",
    header_center: str = "",
    header_right: str = "",
    footer_left: str = "",
    footer_center: str = "",
    footer_right: str = "",
    font_size: float = 9.0,
    color: tuple[float, float, float] = (0.2, 0.24, 0.32),
    page_indices: list[int] | None = None,
    password: str | None = None,
) -> Path:
    """Apply customizable headers/footers with {page}, {pages}, {date}, {filename} placeholders."""
    doc = _document(source, password)
    try:
        total = len(doc)
        targets = set(range(total)) if page_indices is None else set(page_indices)
        if not targets or any(i < 0 or i >= total for i in targets):
            raise ValueError("Geçerli sayfa seçilmedi.")
        today = datetime.now().strftime("%Y-%m-%d")
        fname = Path(source).name

        def fmt(tpl: str, page_num: int) -> str:
            return (
                tpl.replace("{page}", str(page_num))
                .replace("{pages}", str(total))
                .replace("{date}", today)
                .replace("{filename}", fname)
            )

        for idx in sorted(targets):
            page = doc[idx]
            w, h = page.rect.width, page.rect.height
            pnum = idx + 1
            slots = [
                (28.0, 22.0, fmt(header_left, pnum), 0),
                (w / 2.0, 22.0, fmt(header_center, pnum), 1),
                (w - 28.0, 22.0, fmt(header_right, pnum), 2),
                (28.0, h - 22.0, fmt(footer_left, pnum), 0),
                (w / 2.0, h - 22.0, fmt(footer_center, pnum), 1),
                (w - 28.0, h - 22.0, fmt(footer_right, pnum), 2),
            ]
            for x, y, txt, align in slots:
                if txt.strip():
                    _draw_stamp_text(page, x, y, txt, font_size, color, align=align)
        return _write(doc, source, output)
    finally:
        doc.close()


def preview_pii_matches(
    source: str,
    categories: list[str] | None = None,
    page_indices: list[int] | None = None,
    password: str | None = None,
    validate_checksums: bool = True,
) -> dict:
    """Count candidate PII matches per category and page without returning raw PII values."""
    selected = list(PII_PATTERNS.keys()) if not categories else [c for c in categories if c in PII_PATTERNS]
    if not selected:
        raise ValueError("En az bir geçerli kişisel veri kategorisi seçin.")

    doc = _document(source, password)
    by_category = {cat: 0 for cat in selected}
    by_page: dict[int, dict[str, int]] = {}
    try:
        total = len(doc)
        targets = list(range(total)) if page_indices is None else list(dict.fromkeys(page_indices))
        for idx in targets:
            if not 0 <= idx < total:
                continue
            page = doc[idx]
            text = page.get_text("text")
            page_hits: dict[str, int] = {}
            for cat in selected:
                pattern = PII_PATTERNS[cat]
                matches = {
                    m.group(0).strip()
                    for m in pattern.finditer(text)
                    if m.group(0).strip() and (not validate_checksums or _is_valid_pii(cat, m.group(0).strip()))
                }
                count = 0
                for match in matches:
                    count += len(page.search_for(match))
                if count:
                    by_category[cat] += count
                    page_hits[cat] = count
            if page_hits:
                by_page[idx + 1] = page_hits
        return {
            "total": sum(by_category.values()),
            "by_category": by_category,
            "by_page": by_page,
        }
    finally:
        doc.close()


def auto_redact_pii(
    source: str,
    output: str,
    categories: list[str] | None = None,
    page_indices: list[int] | None = None,
    password: str | None = None,
    validate_checksums: bool = False,
) -> tuple[Path, dict[str, int]]:
    """Detect PII (email, iban, tckn, phone, card) and permanently redact matching regions."""
    selected = list(PII_PATTERNS.keys()) if not categories else [c for c in categories if c in PII_PATTERNS]
    if not selected:
        raise ValueError("En az bir geçerli kişisel veri kategorisi seçin.")

    doc = _document(source, password)
    counts = {cat: 0 for cat in selected}
    try:
        total = len(doc)
        targets = list(range(total)) if page_indices is None else list(dict.fromkeys(page_indices))
        for idx in targets:
            if not 0 <= idx < total:
                continue
            page = doc[idx]
            text = page.get_text("text")
            rects_to_redact = []
            for cat in selected:
                pattern = PII_PATTERNS[cat]
                matches = {
                    m.group(0).strip()
                    for m in pattern.finditer(text)
                    if m.group(0).strip() and (not validate_checksums or _is_valid_pii(cat, m.group(0).strip()))
                }
                for match in matches:
                    found = page.search_for(match)
                    if found:
                        counts[cat] += len(found)
                        rects_to_redact.extend(found)
            for rect in rects_to_redact:
                page.add_redact_annot(rect, fill=(0, 0, 0), cross_out=False)
            if rects_to_redact:
                page.apply_redactions(images=0, graphics=1, text=0)
        saved = _write(doc, source, output)
        return saved, counts
    finally:
        doc.close()


def inspect_accessibility(source: str, password: str | None = None) -> dict:
    """Read-only accessibility and PDF/UA preflight audit (does not auto-tag documents)."""
    doc = _document(source, password)
    try:
        cat = doc.pdf_catalog()
        st_kind, st_val = doc.xref_get_key(cat, "StructTreeRoot")
        has_struct_tree = st_kind != "null"

        def _resolve_dict_str(kind: str, val: str) -> str:
            if kind == "null":
                return ""
            if kind == "xref":
                m = re.match(r"\s*(\d+)\s+0\s+R", val or "")
                if m:
                    try:
                        return doc.xref_object(int(m.group(1))) or ""
                    except Exception:
                        return ""
            return val or ""

        mi_kind, mi_val = doc.xref_get_key(cat, "MarkInfo")
        mi_text = _resolve_dict_str(mi_kind, mi_val)
        marked = bool(re.search(r"/Marked\s+true\b", mi_text, re.I))
        tagged = bool(has_struct_tree and marked)

        lang_kind, lang_val = doc.xref_get_key(cat, "Lang")
        lang = ""
        if lang_kind != "null" and lang_val:
            lang = lang_val.strip().strip("()").strip()

        title = str((doc.metadata or {}).get("title") or "").strip()
        vp_kind, vp_val = doc.xref_get_key(cat, "ViewerPreferences")
        vp_text = _resolve_dict_str(vp_kind, vp_val)
        display_doc_title = bool(re.search(r"/DisplayDocTitle\s+true\b", vp_text, re.I))

        xmp = doc.get_xml_metadata() or ""
        has_pdfua_xmp = "pdfuaid:part" in xmp

        struct_elem_count = 0
        heading_count = 0
        figure_count = 0
        figures_with_alt = 0
        tag_order_sample: list[str] = []
        heading_tags = {"H", "H1", "H2", "H3", "H4", "H5", "H6"}

        if has_struct_tree and st_kind == "xref":
            m_root = re.match(r"\s*(\d+)\s+0\s+R", st_val or "")
            if m_root:
                visited: set[int] = set()
                queue: list[int] = [int(m_root.group(1))]
                cursor = 0
                max_nodes = 5000
                while cursor < len(queue) and len(visited) < max_nodes:
                    xref = queue[cursor]
                    cursor += 1
                    if xref <= 0 or xref in visited:
                        continue
                    visited.add(xref)
                    try:
                        obj_text = doc.xref_object(xref) or ""
                    except Exception:
                        continue
                    s_kind, s_val = doc.xref_get_key(xref, "S")
                    if s_kind == "name" and s_val:
                        role = s_val.lstrip("/")
                        struct_elem_count += 1
                        if len(tag_order_sample) < 25:
                            tag_order_sample.append(role)
                        if role in heading_tags:
                            heading_count += 1
                        if role == "Figure":
                            figure_count += 1
                            alt_kind, alt_val = doc.xref_get_key(xref, "Alt")
                            alt_clean = (alt_val or "").strip()
                            if alt_kind != "null" and alt_clean and alt_clean != "()":
                                figures_with_alt += 1
                    k_kind, k_val = doc.xref_get_key(xref, "K")
                    if k_kind != "null" and k_val:
                        for child_m in re.findall(r"(\d+)\s+0\s+R", k_val):
                            cid = int(child_m)
                            if cid not in visited:
                                queue.append(cid)

        figures_missing_alt = max(0, figure_count - figures_with_alt)
        textless_pages = [
            idx + 1 for idx, page in enumerate(doc) if not (page.get_text("text") or "").strip()
        ]

        issues: list[str] = []
        if not tagged:
            issues.append("Belgede tam etiket yapısı (/StructTreeRoot + /MarkInfo /Marked true) yok.")
        if not lang:
            issues.append("Belge dili (/Lang) tanımlanmamış.")
        if not title:
            issues.append("Belge başlığı (Title üstverisi) eksik.")
        if not display_doc_title:
            issues.append("ViewerPreferences /DisplayDocTitle true tanımlı değil.")
        if not has_pdfua_xmp:
            issues.append("PDF/UA XMP bildirimi (pdfuaid:part) bulunmuyor.")
        if figures_missing_alt > 0:
            issues.append(f"Alternatif metni (/Alt) eksik {figures_missing_alt} görsel etiketi (/Figure) var.")
        if textless_pages:
            issues.append(f"Metin katmanı olmayan sayfa sayısı: {len(textless_pages)} (OCR gerekebilir).")

        pdfua_basic_checks_passed = bool(
            tagged
            and lang
            and title
            and display_doc_title
            and has_pdfua_xmp
            and figures_missing_alt == 0
            and not textless_pages
        )

        return {
            "has_struct_tree": has_struct_tree,
            "marked": marked,
            "tagged": tagged,
            "lang": lang,
            "title": title,
            "display_doc_title": display_doc_title,
            "has_pdfua_xmp": has_pdfua_xmp,
            "struct_elem_count": struct_elem_count,
            "heading_count": heading_count,
            "figure_count": figure_count,
            "figures_with_alt": figures_with_alt,
            "figures_missing_alt": figures_missing_alt,
            "tag_order_sample": tag_order_sample,
            "textless_pages": textless_pages,
            "issues": issues,
            "pdfua_basic_checks_passed": pdfua_basic_checks_passed,
            "pdfua_tagging_supported": False,
            "boundary_note": (
                "Salt okunur erişilebilirlik ve PDF/UA ön denetimidir; "
                "tam ISO 14289-1 (PDF/UA) otomatik etiketleme ve sertifikasyon yerine geçmez."
            ),
        }
    finally:
        doc.close()


def run_preflight(source: str, password: str | None = None) -> dict:
    """Inspect fonts, image DPI, page box consistency, annotations, and PDF/A readiness."""
    doc = _document(source, password)
    try:
        unembedded_fonts = set()
        low_dpi_images = []
        inconsistent_boxes = []
        annotation_count = 0
        widget_count = 0
        page_sizes = set()

        for idx, page in enumerate(doc):
            page_sizes.add((round(page.rect.width, 1), round(page.rect.height, 1)))
            if page.mediabox != page.cropbox:
                inconsistent_boxes.append(idx + 1)
            for font in page.get_fonts(full=True):
                # (xref, ext, type, basefont, name, encoding, referencer)
                ext = font[1]
                basefont = font[3] or font[4] or "Unknown"
                if not ext:
                    unembedded_fonts.add(str(basefont))
            for img in page.get_image_info(xrefs=True):
                bbox = fitz.Rect(img["bbox"])
                w_pt, h_pt = max(1.0, bbox.width), max(1.0, bbox.height)
                dpi_x = img.get("width", 0) / (w_pt / 72.0)
                dpi_y = img.get("height", 0) / (h_pt / 72.0)
                min_dpi = round(min(dpi_x, dpi_y), 1)
                if 0 < min_dpi < 150.0:
                    low_dpi_images.append({"page": idx + 1, "dpi": min_dpi})
            annotation_count += sum(1 for _ in (page.annots() or ()))
            widget_count += sum(1 for _ in (page.widgets() or ()))

        issues = []
        if unembedded_fonts:
            issues.append(f"Gömülü olmayan yazı tipleri: {', '.join(sorted(unembedded_fonts))}")
        if low_dpi_images:
            issues.append(f"150 DPI altı düşük çözünürlüklü görseller: {len(low_dpi_images)} adet")
        if len(page_sizes) > 1:
            issues.append(f"Farklı sayfa boyutları mevcut ({len(page_sizes)} çeşit)")
        if annotation_count or widget_count:
            issues.append(f"Düzleştirilmemiş açıklama ({annotation_count}) / form alanı ({widget_count})")
        if doc.is_encrypted:
            issues.append("Belge şifreli (PDF/A arşivleme için şifresiz olmalıdır)")

        return {
            "pages": len(doc),
            "encrypted": bool(doc.is_encrypted),
            "unembedded_fonts": sorted(unembedded_fonts),
            "low_dpi_images": low_dpi_images,
            "inconsistent_boxes": inconsistent_boxes,
            "annotation_count": annotation_count,
            "widget_count": widget_count,
            "mixed_page_sizes": len(page_sizes) > 1,
            "pdfa_ready": not (unembedded_fonts or doc.is_encrypted or annotation_count or widget_count),
            "issues": issues,
            "accessibility": inspect_accessibility(source, password=password),
        }
    finally:
        doc.close()


def convert_to_pdfa(
    source: str,
    output: str,
    flatten_annotations: bool = True,
    add_output_intent: bool = True,
    password: str | None = None,
) -> Path:
    """Create a flattened, archival PDF/A-2b oriented copy with XML-safe XMP metadata and sRGB OutputIntent."""
    doc = _document(source, password)
    try:
        if flatten_annotations:
            doc.bake(annots=True, widgets=True)
        meta = doc.metadata or {}
        title = _xml_escape(str(meta.get("title") or Path(source).stem))
        author = _xml_escape(str(meta.get("author") or ""))
        author_block = (
            f'<dc:creator><rdf:Seq><rdf:li>{author}</rdf:li></rdf:Seq></dc:creator>'
            if author
            else ""
        )
        xmp = (
            '<?xpacket begin="\ufeff" id="W5M0MpCehiHzreSzNTczkc9d"?>'
            '<x:xmpmeta xmlns:x="adobe:ns:meta/">'
            '<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
            '<rdf:Description rdf:about="" xmlns:pdfaid="http://www.aiim.org/pdfa/ns/id/">'
            '<pdfaid:part>2</pdfaid:part><pdfaid:conformance>B</pdfaid:conformance>'
            '</rdf:Description>'
            '<rdf:Description rdf:about="" xmlns:dc="http://purl.org/dc/elements/1.1/">'
            f'<dc:title><rdf:Alt><rdf:li xml:lang="x-default">{title}</rdf:li></rdf:Alt></dc:title>'
            f'{author_block}'
            '</rdf:Description>'
            '</rdf:RDF></x:xmpmeta><?xpacket end="w"?>'
        )
        doc.set_xml_metadata(xmp)

        if add_output_intent:
            try:
                srgb_profile = ImageCms.createProfile("sRGB")
                icc_bytes = ImageCms.ImageCmsProfile(srgb_profile).tobytes()
                icc_xref = doc.get_new_xref()
                doc.update_object(icc_xref, "<</N 3>>")
                doc.update_stream(icc_xref, icc_bytes)
                oi_xref = doc.get_new_xref()
                doc.update_object(
                    oi_xref,
                    "<</Type /OutputIntent /S /GTS_PDFA1 "
                    "/OutputConditionIdentifier (sRGB IEC61966-2.1) "
                    "/RegistryName (http://www.color.org) "
                    "/Info (sRGB IEC61966-2.1) "
                    f"/DestOutputProfile {icc_xref} 0 R>>",
                )
                doc.xref_set_key(doc.pdf_catalog(), "OutputIntents", f"[{oi_xref} 0 R]")
            except Exception:
                pass

        return _write(doc, source, output)
    finally:
        doc.close()


def sanitize_document(
    source: str,
    output: str,
    *,
    clean_meta: bool = True,
    redact_pii: bool = True,
    pii_categories: list[str] | None = None,
    validate_pii_checksums: bool = True,
    apply_pending_redactions: bool = True,
    remove_attachments: bool = True,
    strip_annotations: bool = False,
    flatten_annotations: bool = True,
    flatten_forms: bool = True,
    remove_unsafe_links: bool = True,
    compress_profile: str | None = None,
    password: str | None = None,
) -> dict:
    """One-click privacy & sharing sanitizer combining PII redaction, cleanup, flattening, and compression."""
    src_path = Path(source).expanduser().resolve()
    dst_path = Path(output).expanduser().resolve()
    if src_path == dst_path or (dst_path.exists() and dst_path.samefile(src_path)):
        raise ValueError("Kaynak PDF üzerine yazmayın. Farklı bir çıktı adı seçin.")
    before_bytes = src_path.stat().st_size

    selected = list(PII_PATTERNS.keys()) if not pii_categories else [c for c in pii_categories if c in PII_PATTERNS]
    pii_counts = {cat: 0 for cat in selected}
    pending_redactions_applied = 0
    attachments_removed = 0
    annotations_processed = 0
    unsafe_links_removed = 0
    forms_flattened = 0

    doc = _document(str(src_path), password)
    stage_tmp: Path | None = None
    try:
        if remove_attachments:
            for name in list(doc.embfile_names()):
                doc.embfile_del(name)
                attachments_removed += 1

        for page in doc:
            if remove_attachments:
                for annot in list(page.annots() or ()):
                    if annot.type and annot.type[0] == fitz.PDF_ANNOT_FILE_ATTACHMENT:
                        page.delete_annot(annot)
                        attachments_removed += 1

            if apply_pending_redactions:
                pending = [a for a in (page.annots() or ()) if a.type and a.type[0] == fitz.PDF_ANNOT_REDACT]
                if pending:
                    page.apply_redactions(images=2, graphics=1, text=0)
                    pending_redactions_applied += len(pending)

            if redact_pii and selected:
                text = page.get_text("text")
                rects_to_redact = []
                for cat in selected:
                    pattern = PII_PATTERNS[cat]
                    matches = {
                        m.group(0).strip()
                        for m in pattern.finditer(text)
                        if m.group(0).strip() and (not validate_pii_checksums or _is_valid_pii(cat, m.group(0).strip()))
                    }
                    for match in matches:
                        found = page.search_for(match)
                        if found:
                            pii_counts[cat] += len(found)
                            rects_to_redact.extend(found)
                for rect in rects_to_redact:
                    page.add_redact_annot(rect, fill=(0, 0, 0), cross_out=False)
                if rects_to_redact:
                    page.apply_redactions(images=0, graphics=1, text=0)

            if remove_unsafe_links:
                for link in list(page.get_links()):
                    kind = link.get("kind")
                    uri = str(link.get("uri") or "").strip().lower()
                    if kind in (fitz.LINK_LAUNCH, fitz.LINK_GOTOR) or (
                        kind == fitz.LINK_URI and not uri.startswith(("http://", "https://", "mailto:"))
                    ):
                        page.delete_link(link)
                        unsafe_links_removed += 1

            if strip_annotations:
                for annot in list(page.annots() or ()):
                    page.delete_annot(annot)
                    annotations_processed += 1
            elif flatten_annotations:
                annotations_processed += sum(1 for _ in (page.annots() or ()))

            if flatten_forms:
                forms_flattened += sum(1 for _ in (page.widgets() or ()))

        if not strip_annotations and (flatten_annotations or flatten_forms):
            doc.bake(annots=flatten_annotations, widgets=flatten_forms)
        elif flatten_forms:
            doc.bake(annots=False, widgets=True)

        if clean_meta:
            doc.set_metadata({})
            doc.del_xml_metadata()

        if compress_profile:
            with tempfile.NamedTemporaryFile(
                prefix=".quantoria-san-", suffix=".pdf", dir=dst_path.parent, delete=False
            ) as handle:
                stage_tmp = Path(handle.name)
            doc.save(str(stage_tmp), garbage=4, deflate=True, encryption=fitz.PDF_ENCRYPT_KEEP)
            doc.close()
            from pdf_compressor import compress_pdf
            compress_pdf(
                str(stage_tmp),
                str(dst_path),
                profile=compress_profile,
                strip_metadata=clean_meta,
                password=password,
            )
            saved = dst_path
        else:
            saved = _write(doc, str(src_path), str(dst_path))

        after_bytes = saved.stat().st_size
        return {
            "output": str(saved),
            "before_bytes": before_bytes,
            "after_bytes": after_bytes,
            "pii_counts": pii_counts,
            "pending_redactions_applied": pending_redactions_applied,
            "attachments_removed": attachments_removed,
            "annotations_processed": annotations_processed,
            "unsafe_links_removed": unsafe_links_removed,
            "metadata_cleaned": bool(clean_meta),
            "forms_flattened": forms_flattened,
        }
    finally:
        try:
            doc.close()
        except Exception:
            pass
        if stage_tmp is not None and stage_tmp.exists():
            stage_tmp.unlink(missing_ok=True)
