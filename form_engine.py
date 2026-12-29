"""Advanced form designer, flattening, JSON/CSV data import/export, and batch mail-merge."""
from __future__ import annotations

import csv
import json
from pathlib import Path

import fitz

from advanced_pdf_tools import _area, _page, _unicode_appearance, clear_need_appearances, form_fields, save_copy
from pro_tools import _document


def create_advanced_field(
    source: str,
    output: str,
    page_index: int,
    bounds,
    name: str,
    kind: str = "signature",
    group_value: str = "Secenek1",
    password: str | None = None,
) -> Path:
    """Create advanced interactive PDF form fields: signature, radio, date, or number."""
    name = name.strip()
    if not name or len(name) > 120:
        raise ValueError("1–120 karakterlik bir alan adı girin.")
    if kind not in {"signature", "radio", "date", "number"}:
        raise ValueError("Desteklenmeyen gelişmiş form alanı türü.")

    with _document(source, password) as doc:
        if kind != "radio":
            for page in doc:
                if any(w.field_name == name for w in page.widgets() or ()):
                    raise ValueError("Bu alan adı zaten kullanılıyor.")
        page = _page(doc, page_index)
        area = _area(page, bounds)
        widget = fitz.Widget()
        widget.field_name = name
        widget.field_label = name
        widget.rect = area
        widget.border_width = 1
        widget.border_color = (0.2, 0.4, 0.7)
        widget.fill_color = (0.96, 0.98, 1.0)
        widget.text_fontsize = 11

        if kind == "signature":
            widget.field_type = fitz.PDF_WIDGET_TYPE_SIGNATURE
        elif kind == "radio":
            widget.field_type = fitz.PDF_WIDGET_TYPE_RADIOBUTTON
            widget.button_caption = group_value.strip() or "Secenek"
            widget.field_value = False
        else:
            widget.field_type = fitz.PDF_WIDGET_TYPE_TEXT
            if kind == "date":
                widget.field_label = f"{name} (YYYY-MM-DD)"
            elif kind == "number":
                widget.field_label = f"{name} (Sayı)"

        page.add_widget(widget)
        return save_copy(doc, source, output)


def flatten_forms(source: str, output: str, password: str | None = None) -> Path:
    """Permanently flatten all form fields into static page content."""
    with _document(source, password) as doc:
        doc.bake(annots=False, widgets=True)
        return save_copy(doc, source, output)


def export_form_data(source: str, output_path: str, fmt: str = "json", password: str | None = None) -> Path:
    """Export all interactive PDF form field values to JSON or CSV."""
    fmt = fmt.lower().strip()
    if fmt not in {"json", "csv"}:
        raise ValueError("Biçim 'json' veya 'csv' olmalıdır.")
    fields = form_fields(source, password=password)
    target = Path(output_path).expanduser().resolve()
    if not target.parent.is_dir():
        raise FileNotFoundError("Hedef klasör bulunamadı.")

    if fmt == "json":
        payload = {f["name"]: f["value"] for f in fields if f["name"]}
        target.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    else:
        with open(target, "w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.DictWriter(handle, fieldnames=["page", "name", "type", "value"])
            writer.writeheader()
            for f in fields:
                writer.writerow({
                    "page": f["page"] + 1,
                    "name": f["name"],
                    "type": f["type"],
                    "value": f["value"],
                })
    return target


def _apply_mapping_to_doc(doc: fitz.Document, values: dict[str, object]) -> int:
    updated = 0
    for page in doc:
        for widget in page.widgets() or ():
            name = widget.field_name
            if not name or name not in values:
                continue
            if widget.field_flags & fitz.PDF_FIELD_IS_READ_ONLY:
                continue
            val = values[name]
            if widget.field_type == fitz.PDF_WIDGET_TYPE_CHECKBOX:
                truthy = val if isinstance(val, bool) else str(val).strip().lower() in {"1", "true", "yes", "evet", "on"}
                widget.field_value = widget.on_state() if truthy else "Off"
            elif widget.field_type == fitz.PDF_WIDGET_TYPE_RADIOBUTTON:
                on_val = widget.on_state() or "Yes"
                if isinstance(val, bool):
                    widget.field_value = on_val if val else "Off"
                else:
                    sval = str(val).strip()
                    truthy = sval.lower() in {"1", "true", "yes", "evet", "on", on_val.lower()}
                    widget.field_value = on_val if truthy else "Off"
            elif widget.field_type in {
                fitz.PDF_WIDGET_TYPE_TEXT,
                fitz.PDF_WIDGET_TYPE_COMBOBOX,
                fitz.PDF_WIDGET_TYPE_LISTBOX,
            }:
                text_val = "" if val is None else str(val)
                widget.field_value = text_val
            else:
                continue
            widget.update()
            if (
                widget.field_type in {
                    fitz.PDF_WIDGET_TYPE_TEXT,
                    fitz.PDF_WIDGET_TYPE_COMBOBOX,
                    fitz.PDF_WIDGET_TYPE_LISTBOX,
                }
                and widget.field_value
                and not str(widget.field_value).isascii()
            ):
                _unicode_appearance(doc, page, widget, str(widget.field_value))
            updated += 1
    if updated > 0:
        clear_need_appearances(doc)
    return updated


def import_form_data(source: str, data_path: str, output_pdf: str, password: str | None = None) -> tuple[Path, int]:
    """Import form values from a JSON dict or 2-column/row CSV into a new PDF copy."""
    data_file = Path(data_path)
    if not data_file.is_file():
        raise FileNotFoundError("Veri dosyası bulunamadı.")
    suffix = data_file.suffix.lower()
    if suffix == ".json":
        raw = json.loads(data_file.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError("JSON dosyası alan_adı: değer sözlüğü içermelidir.")
        mapping = raw
    elif suffix == ".csv":
        with open(data_file, "r", encoding="utf-8-sig", newline="") as handle:
            rows = list(csv.DictReader(handle))
        if not rows:
            raise ValueError("CSV dosyası boş.")
        if "name" in rows[0] and "value" in rows[0]:
            mapping = {r["name"]: r["value"] for r in rows if r.get("name")}
        else:
            mapping = dict(rows[0])
    else:
        raise ValueError("Desteklenen veri biçimleri: .json veya .csv")

    with _document(source, password) as doc:
        count = _apply_mapping_to_doc(doc, mapping)
        saved = save_copy(doc, source, output_pdf)
        return saved, count


def batch_fill_forms(
    template_pdf: str,
    dataset_path: str,
    output_dir: str,
    filename_column: str | None = None,
    flatten: bool = False,
    password: str | None = None,
) -> list[Path]:
    """Generate one filled PDF per row from a CSV or JSON-list dataset."""
    data_file = Path(dataset_path)
    if not data_file.is_file():
        raise FileNotFoundError("Veri kümesi dosyası bulunamadı.")
    dest_dir = Path(output_dir).expanduser().resolve()
    if not dest_dir.is_dir():
        raise FileNotFoundError("Çıktı klasörü bulunamadı.")

    suffix = data_file.suffix.lower()
    if suffix == ".json":
        rows = json.loads(data_file.read_text(encoding="utf-8"))
        if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
            raise ValueError("Toplu doldurma için JSON dosyası nesne listesi ([{...}, ...]) olmalıdır.")
    elif suffix == ".csv":
        with open(data_file, "r", encoding="utf-8-sig", newline="") as handle:
            rows = list(csv.DictReader(handle))
    else:
        raise ValueError("Desteklenen veri biçimleri: .json veya .csv")

    if not rows:
        raise ValueError("Veri kümesinde işlenecek satır yok.")

    stem = Path(template_pdf).stem
    created: list[Path] = []
    for idx, row in enumerate(rows, start=1):
        raw_name = str(row.get(filename_column, "")).strip() if filename_column else ""
        safe_name = "".join(c for c in raw_name if c.isalnum() or c in "-_ ").strip() or f"{stem}_{idx:03d}"
        out_path = dest_dir / f"{safe_name}.pdf"
        if out_path.exists():
            out_path = dest_dir / f"{safe_name}_{idx:03d}.pdf"
        with _document(template_pdf, password) as doc:
            _apply_mapping_to_doc(doc, row)
            if flatten:
                doc.bake(annots=False, widgets=True)
            created.append(save_copy(doc, template_pdf, out_path))
    return created


def _slug_field_name(raw: str, fallback: str, used: set[str]) -> str:
    cleaned = "".join(ch if ch.isalnum() else "_" for ch in raw.strip().lower()).strip("_")
    base = cleaned[:40] if cleaned else fallback
    candidate = base
    idx = 2
    while candidate in used:
        candidate = f"{base}_{idx}"
        idx += 1
    used.add(candidate)
    return candidate


def detect_form_field_candidates(
    source: str,
    page_indices: list[int] | None = None,
    password: str | None = None,
) -> list[dict]:
    """Scan PDF pages for underscore blanks, checkboxes, and vector input boxes without mutating the file."""
    with _document(source, password) as doc:
        targets = list(range(len(doc))) if page_indices is None else list(dict.fromkeys(page_indices))
        used_names = {
            w.field_name
            for p in doc
            for w in (p.widgets() or ())
            if w.field_name
        }
        detected: list[dict] = []

        for idx in targets:
            if not 0 <= idx < len(doc):
                continue
            page = doc[idx]
            existing_rects = [fitz.Rect(w.rect) for w in (page.widgets() or ())]
            words = page.get_text("words", sort=True)
            candidates: list[tuple[fitz.Rect, str, str, str]] = []

            def overlaps_existing(r: fitz.Rect) -> bool:
                return any(r.intersects(ex) and (r & ex).get_area() > 4.0 for ex in existing_rects)

            def nearest_label(r: fitz.Rect) -> str:
                best = ""
                best_dist = 1e9
                for wx0, wy0, wx1, wy1, wtxt, *_ in words:
                    if wx1 <= r.x0 + 4 and abs((wy0 + wy1) / 2 - (r.y0 + r.y1) / 2) < 18:
                        dist = r.x0 - wx1
                        if 0 <= dist < 140 and dist < best_dist:
                            best_dist = dist
                            best = wtxt.rstrip(":.")
                return best

            # 1. Detect underscore / dot blanks and checkbox glyphs in text words
            for wi, (wx0, wy0, wx1, wy1, wtxt, *_) in enumerate(words):
                is_split_cb = (
                    wtxt == "[" and wi + 1 < len(words) and words[wi + 1][4] == "]"
                    and abs(words[wi + 1][1] - wy0) < 6 and 0 <= words[wi + 1][0] - wx1 < 14
                )
                if any(ch in wtxt for ch in ("☐", "□")) or wtxt in {"[ ]", "[]"} or is_split_cb:
                    x_end = words[wi + 1][2] if is_split_cb else max(wx0 + 14, wx1)
                    box = fitz.Rect(wx0, wy0, max(wx0 + 14, x_end), max(wy0 + 14, wy1))
                    if not overlaps_existing(box):
                        lbl_idx = wi + 2 if is_split_cb else wi + 1
                        lbl = words[lbl_idx][4] if lbl_idx < len(words) else f"onay_{idx + 1}"
                        candidates.append((box, "checkbox", lbl, "onay_isareti"))
                elif len(wtxt) >= 4 and (set(wtxt) <= {"_"} or set(wtxt) <= {"."} or "____" in wtxt):
                    box = fitz.Rect(wx0, max(2.0, wy0 - 4), max(wx0 + 60, wx1), wy1 + 3)
                    if not overlaps_existing(box):
                        lbl = nearest_label(box) or f"alan_{idx + 1}"
                        kind = "signature" if any(k in lbl.casefold() for k in ("imza", "sign")) else "text"
                        candidates.append((box, kind, lbl, "metin_boslugu"))

            # 2. Detect vector input rectangles and small square checkboxes from drawings
            for d in page.get_drawings():
                r = fitz.Rect(d["rect"])
                if r.is_empty or r.is_infinite:
                    continue
                # Small square -> checkbox
                if 8.0 <= r.width <= 20.0 and 8.0 <= r.height <= 20.0 and abs(r.width - r.height) <= 3.0:
                    if not overlaps_existing(r):
                        candidates.append((r, "checkbox", nearest_label(r) or f"secim_{idx + 1}", "vektor_onay"))
                # Horizontal input box
                elif 45.0 <= r.width <= page.rect.width * 0.9 and 14.0 <= r.height <= 38.0:
                    if not overlaps_existing(r):
                        lbl = nearest_label(r) or f"kutu_{idx + 1}"
                        kind = "signature" if any(k in lbl.casefold() for k in ("imza", "sign")) else "text"
                        candidates.append((r, kind, lbl, "vektor_kutu"))
                # Thin horizontal line (underscore line drawn as vector)
                elif 50.0 <= r.width <= page.rect.width * 0.9 and r.height <= 2.5:
                    box = fitz.Rect(r.x0, max(2.0, r.y0 - 16.0), r.x1, r.y0)
                    if not overlaps_existing(box):
                        lbl = nearest_label(box) or f"cizgi_{idx + 1}"
                        kind = "signature" if any(k in lbl.casefold() for k in ("imza", "sign")) else "text"
                        candidates.append((box, kind, lbl, "vektor_cizgi"))

            for rect, kind, raw_lbl, detector_tag in candidates:
                if overlaps_existing(rect) or not page.rect.contains(rect):
                    continue
                field_name = _slug_field_name(raw_lbl, f"alan_{len(detected) + 1}", used_names)
                existing_rects.append(rect)
                detected.append({
                    "page": idx,
                    "rect": (
                        round(float(rect.x0), 2),
                        round(float(rect.y0), 2),
                        round(float(rect.x1), 2),
                        round(float(rect.y1), 2),
                    ),
                    "kind": kind,
                    "name": field_name,
                    "label": raw_lbl,
                    "source": detector_tag,
                    "enabled": True,
                })

        return detected


def apply_detected_form_fields(
    source: str,
    output: str,
    fields: list[dict],
    password: str | None = None,
) -> tuple[Path, int]:
    """Create interactive PDF form widgets from reviewed/edited form field candidates."""
    with _document(source, password) as doc:
        used_names = {
            w.field_name
            for p in doc
            for w in (p.widgets() or ())
            if w.field_name
        }
        created = 0
        for item in fields:
            if not item.get("enabled", True):
                continue
            try:
                page_idx = int(item.get("page", -1))
            except (TypeError, ValueError):
                continue
            if not 0 <= page_idx < len(doc):
                continue
            page = doc[page_idx]
            coords = item.get("rect")
            if not coords or len(coords) != 4:
                continue
            rect = fitz.Rect(*(float(c) for c in coords))
            if not page.rect.contains(rect):
                rect = rect & page.rect
            if rect.is_empty or rect.width <= 1.0 or rect.height <= 1.0:
                continue

            kind = str(item.get("kind") or "text").strip().lower()
            if kind not in {"text", "checkbox", "signature"}:
                kind = "text"

            raw_name = str(item.get("name") or item.get("label") or "").strip()
            raw_lbl = str(item.get("label") or raw_name or f"Alan {created + 1}").strip()

            widget = fitz.Widget()
            widget.field_name = _slug_field_name(raw_name, f"alan_{created + 1}", used_names)
            widget.field_label = raw_lbl
            widget.rect = rect
            widget.border_width = 1
            widget.border_color = (0.2, 0.4, 0.7)
            widget.fill_color = (0.96, 0.98, 1.0)
            widget.text_fontsize = 10
            if kind == "checkbox":
                widget.field_type = fitz.PDF_WIDGET_TYPE_CHECKBOX
            elif kind == "signature":
                widget.field_type = fitz.PDF_WIDGET_TYPE_SIGNATURE
            else:
                widget.field_type = fitz.PDF_WIDGET_TYPE_TEXT
            page.add_widget(widget)
            created += 1

        saved = save_copy(doc, source, output)
        return saved, created


def auto_detect_form_fields(
    source: str,
    output: str,
    page_indices: list[int] | None = None,
    password: str | None = None,
) -> tuple[Path, int]:
    """Automatically detect underscore lines, checkbox glyphs, and empty input boxes into interactive PDF form fields."""
    candidates = detect_form_field_candidates(source, page_indices=page_indices, password=password)
    return apply_detected_form_fields(source, output, candidates, password=password)
