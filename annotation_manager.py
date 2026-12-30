"""Annotation inspector, threaded replies, review status, history, merge, and attachment manager."""
from __future__ import annotations

import csv
from datetime import datetime
import json
import os
from pathlib import Path
import re
import tempfile
import uuid

import fitz

from pro_tools import _document, _write


_ANNOT_LABELS = {
    fitz.PDF_ANNOT_TEXT: "Yapışkan Not",
    fitz.PDF_ANNOT_FREE_TEXT: "Metin Kutusu",
    fitz.PDF_ANNOT_LINE: "Çizgi / Ölçüm",
    fitz.PDF_ANNOT_SQUARE: "Dikdörtgen",
    fitz.PDF_ANNOT_CIRCLE: "Daire / Elips",
    fitz.PDF_ANNOT_POLYGON: "Çokgen / Alan",
    fitz.PDF_ANNOT_POLY_LINE: "Çoklu Çizgi",
    fitz.PDF_ANNOT_HIGHLIGHT: "Vurgu",
    fitz.PDF_ANNOT_UNDERLINE: "Alt Çizgi",
    fitz.PDF_ANNOT_SQUIGGLY: "Dalgalı Çizgi",
    fitz.PDF_ANNOT_STRIKE_OUT: "Üstü Çizili",
    fitz.PDF_ANNOT_STAMP: "Damga",
    fitz.PDF_ANNOT_INK: "Serbest Kalem",
    fitz.PDF_ANNOT_FILE_ATTACHMENT: "Sayfa Eki",
    fitz.PDF_ANNOT_REDACT: "Bekleyen Karartma",
}

REVIEW_STATES = ("None", "Accepted", "Rejected", "Cancelled", "Completed")
REVIEW_STATE_LABELS = {
    "None": "Açık / Belirsiz",
    "Accepted": "Kabul edildi",
    "Rejected": "Reddedildi",
    "Cancelled": "İptal edildi",
    "Completed": "Tamamlandı",
}

_PDF_DATE_RE = re.compile(r"^D:(\d{4})(\d{2})?(\d{2})?(\d{2})?(\d{2})?(\d{2})?")


def pdf_timestamp(dt: datetime | None = None) -> str:
    """Return an ISO 32000-1 local-offset PDF timestamp string."""
    now = dt or datetime.now().astimezone()
    base = now.strftime("D:%Y%m%d%H%M%S")
    offset = now.strftime("%z")
    if len(offset) == 5:
        return f"{base}{offset[:3]}'{offset[3:]}'"
    return base + "Z"


def format_pdf_timestamp(raw: str) -> str:
    """Format a PDF date string or ISO string as 'YYYY-MM-DD HH:MM:SS'."""
    text = str(raw or "").strip()
    if not text:
        return ""
    m = _PDF_DATE_RE.match(text)
    if m:
        yr = m.group(1)
        mo = m.group(2) or "01"
        dy = m.group(3) or "01"
        hr = m.group(4) or "00"
        mn = m.group(5) or "00"
        sc = m.group(6) or "00"
        return f"{yr}-{mo}-{dy} {hr}:{mn}:{sc}"
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        return parsed.strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return text[:19]


def _ts_sort_key(raw: str) -> str:
    text = str(raw or "").strip()
    m = _PDF_DATE_RE.match(text)
    if m:
        return "".join((m.group(i) or ("01" if i in (2, 3) else "00")) for i in range(1, 7))
    digits = re.sub(r"\D", "", text)
    if len(digits) >= 14:
        return digits[:14]
    if digits:
        return digits.ljust(14, "0")
    return ""


def _unpdf_str(raw: str) -> str:
    text = str(raw or "").strip()
    if len(text) >= 2 and text[0] == "(" and text[-1] == ")":
        text = text[1:-1]
    elif text.startswith("/"):
        text = text[1:]
    return text.replace(r"\(", "(").replace(r"\)", ")").replace(r"\\", "\\").strip()


def _xref_str(doc: fitz.Document, xref: int, key: str) -> str:
    try:
        kind, val = doc.xref_get_key(int(xref), key)
    except Exception:
        return ""
    if kind in {"null", "undefined"} or not val:
        return ""
    if kind == "string":
        return str(val)
    return _unpdf_str(val)


def _parse_irt_xref(doc: fitz.Document, xref: int) -> int | None:
    try:
        kind, val = doc.xref_get_key(int(xref), "IRT")
    except Exception:
        return None
    if kind != "xref" or not val:
        return None
    parts = str(val).split()
    if parts and parts[0].isdigit():
        return int(parts[0])
    return None


def _drop_popup_companion(doc: fitz.Document, page: fitz.Page, annot_xref: int) -> None:
    try:
        popup_key = doc.xref_get_key(int(annot_xref), "Popup")
        if popup_key[0] == "xref" and popup_key[1]:
            popup_xref = int(popup_key[1].split()[0])
            doc.xref_set_key(int(annot_xref), "Popup", "null")
            ann_key = doc.xref_get_key(page.xref, "Annots")
            if ann_key[0] == "array" and ann_key[1]:
                cleaned = re.sub(rf"\b{popup_xref}\s+0\s+R\b", "", ann_key[1]).strip()
                doc.xref_set_key(page.xref, "Annots", cleaned)
    except Exception:
        pass


def ensure_annot_nm(doc: fitz.Document, xref: int) -> str:
    """Ensure annotation carries a stable unique /NM string and return it."""
    existing = _xref_str(doc, xref, "NM")
    if existing and not existing.startswith("fitz-"):
        return existing
    new_nm = f"quantoria-{uuid.uuid4().hex[:12]}"
    doc.xref_set_key(int(xref), "NM", fitz.get_pdf_str(new_nm))
    return new_nm


def _read_annot_history(doc: fitz.Document, xref: int) -> list[dict]:
    raw = _xref_str(doc, xref, "QuantoriaHistory")
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            return [item for item in parsed if isinstance(item, dict)]
    except Exception:
        pass
    return []


def _write_annot_history(doc: fitz.Document, xref: int, history: list[dict]) -> None:
    payload = json.dumps(history[-100:], ensure_ascii=False)
    doc.xref_set_key(int(xref), "QuantoriaHistory", fitz.get_pdf_str(payload))


def _resolve_root_xref(xref: int, by_xref: dict[int, dict]) -> int:
    seen: set[int] = set()
    cur = xref
    while cur in by_xref and cur not in seen:
        seen.add(cur)
        parent = by_xref[cur].get("irt_xref")
        if parent is None or parent not in by_xref or parent == cur:
            return cur
        cur = parent
    return cur


def _create_irt_child(
    doc: fitz.Document,
    page: fitz.Page,
    parent_annot: fitz.Annot,
    *,
    content: str,
    author: str,
    ts: str,
    nm: str | None = None,
    rt: str | None = None,
    state_model: str | None = None,
    state: str | None = None,
) -> int:
    ensure_annot_nm(doc, parent_annot.xref)
    child = page.add_text_annot(fitz.Point(parent_annot.rect.tl), content)
    info = {
        "title": str(author or "").strip(),
        "creationDate": ts,
        "modDate": ts,
    }
    child.set_info(info)
    child.update()
    child_xref = int(child.xref)
    _drop_popup_companion(doc, page, child_xref)
    if nm:
        doc.xref_set_key(child_xref, "NM", fitz.get_pdf_str(nm))
    else:
        ensure_annot_nm(doc, child_xref)
    doc.xref_set_key(child_xref, "IRT", f"{int(parent_annot.xref)} 0 R")
    if rt:
        doc.xref_set_key(child_xref, "RT", rt if rt.startswith("/") else f"/{rt}")
    if state_model:
        doc.xref_set_key(child_xref, "StateModel", f"({state_model})")
    if state:
        doc.xref_set_key(child_xref, "State", f"({state})")
    doc.xref_set_key(child_xref, "F", "30")
    return child_xref


def list_annotations(
    source: str,
    password: str | None = None,
    *,
    include_raw_children: bool = False,
    doc=None,
) -> list[dict]:
    """Return annotations across pages, folding ISO 32000-1 /IRT replies and /State entries into roots."""
    owns_doc = doc is None
    if owns_doc:
        doc = _document(source, password)
    try:
        output_items: list[dict] = []
        for page_idx in range(len(doc)):
            page = doc[page_idx]
            raw_items: list[dict] = []
            for annot in page.annots() or ():
                xref = int(annot.xref)
                kind_id = int(annot.type[0]) if annot.type else -1
                kind_name = annot.type[1] if annot.type and len(annot.type) > 1 else "Açıklama"
                info = annot.info or {}
                created = str(info.get("creationDate") or "").strip() or _xref_str(doc, xref, "CreationDate")
                modified = str(info.get("modDate") or "").strip() or _xref_str(doc, xref, "M")
                raw_items.append({
                    "page": page_idx,
                    "xref": xref,
                    "nm": _xref_str(doc, xref, "NM"),
                    "irt_xref": _parse_irt_xref(doc, xref),
                    "rt": _xref_str(doc, xref, "RT"),
                    "state_model": _xref_str(doc, xref, "StateModel"),
                    "state": _xref_str(doc, xref, "State"),
                    "type_id": kind_id,
                    "type_label": _ANNOT_LABELS.get(kind_id, kind_name),
                    "author": str(info.get("title") or "").strip(),
                    "content": str(info.get("content") or "").strip(),
                    "subject": str(info.get("subject") or "").strip(),
                    "rect": tuple(round(float(v), 2) for v in annot.rect),
                    "created": created,
                    "modified": modified,
                    "q_history": _read_annot_history(doc, xref),
                })

            if include_raw_children:
                output_items.extend(raw_items)
                continue

            by_xref = {item["xref"]: item for item in raw_items}
            roots_map: dict[int, dict] = {}
            root_order: list[int] = []
            children_by_root: dict[int, list[dict]] = {}

            for item in raw_items:
                root_xref = _resolve_root_xref(item["xref"], by_xref)
                if root_xref == item["xref"]:
                    entry = {
                        "page": item["page"],
                        "xref": item["xref"],
                        "type_id": item["type_id"],
                        "type_label": item["type_label"],
                        "author": item["author"],
                        "content": item["content"],
                        "subject": item["subject"],
                        "rect": item["rect"],
                        "modified": item["modified"],
                        "created": item["created"],
                        "nm": item["nm"],
                        "review_status": "None",
                        "review_status_label": REVIEW_STATE_LABELS["None"],
                        "review_status_author": "",
                        "review_status_modified": "",
                        "replies": [],
                        "reply_count": 0,
                        "history": [],
                    }
                    roots_map[root_xref] = entry
                    root_order.append(root_xref)
                    children_by_root.setdefault(root_xref, [])
                else:
                    children_by_root.setdefault(root_xref, []).append(item)

            for root_xref in root_order:
                root = roots_map[root_xref]
                root_raw = by_xref[root_xref]
                events: list[tuple[str, int, dict]] = []
                seq = 0
                base_ts = root_raw["created"] or root_raw["modified"]
                events.append((
                    _ts_sort_key(base_ts),
                    seq,
                    {
                        "action": "create",
                        "ts": base_ts,
                        "author": root_raw["author"],
                        "content": root_raw["content"],
                    },
                ))
                seq += 1

                for h in root_raw["q_history"]:
                    ts = str(h.get("ts") or "")
                    ev = dict(h)
                    ev.setdefault("action", "edit")
                    events.append((_ts_sort_key(ts), seq, ev))
                    seq += 1

                status_events: list[tuple[str, int, dict]] = []
                for child in children_by_root.get(root_xref, []):
                    c_ts = child["modified"] or child["created"]
                    is_state = (
                        child["state_model"] == "Review"
                        or (child["state"] in REVIEW_STATES and not child["content"])
                    )
                    if is_state:
                        st_val = child["state"] if child["state"] in REVIEW_STATES else "None"
                        st_label = REVIEW_STATE_LABELS.get(st_val, st_val)
                        st_ev = {
                            "action": "status",
                            "ts": c_ts,
                            "author": child["author"],
                            "status": st_val,
                            "status_label": st_label,
                            "xref": child["xref"],
                        }
                        status_events.append((_ts_sort_key(c_ts), seq, st_ev))
                        events.append((_ts_sort_key(c_ts), seq, st_ev))
                    else:
                        rep = {
                            "xref": child["xref"],
                            "nm": child["nm"],
                            "parent_xref": child["irt_xref"],
                            "author": child["author"],
                            "content": child["content"],
                            "created": child["created"],
                            "modified": child["modified"],
                        }
                        root["replies"].append(rep)
                        events.append((
                            _ts_sort_key(c_ts),
                            seq,
                            {
                                "action": "reply",
                                "ts": c_ts,
                                "author": child["author"],
                                "content": child["content"],
                            },
                        ))
                    seq += 1

                if status_events:
                    status_events.sort(key=lambda pair: (pair[0], pair[1]))
                    latest_st = status_events[-1][2]
                    root["review_status"] = latest_st["status"]
                    root["review_status_label"] = latest_st["status_label"]
                    root["review_status_author"] = latest_st["author"]
                    root["review_status_modified"] = latest_st["ts"]

                events.sort(key=lambda pair: (pair[0], pair[1]))
                root["history"] = [pair[2] for pair in events]
                root["reply_count"] = len(root["replies"])
                output_items.append(root)

        return output_items
    finally:
        if owns_doc:
            doc.close()


def update_annotation_text(
    source: str,
    output: str,
    page_index: int,
    xref: int,
    new_content: str,
    password: str | None = None,
    author: str = "",
) -> Path:
    """Update annotation text, stamp modDate, and record prior content in /QuantoriaHistory."""
    doc = _document(source, password)
    try:
        if not 0 <= page_index < len(doc):
            raise ValueError("Sayfa numarası geçersiz.")
        page = doc[page_index]
        annot = page.load_annot(int(xref))
        if annot is None:
            raise ValueError("Belirtilen açıklama bulunamadı.")
        cleaned = new_content.strip()
        info = dict(annot.info or {})
        old_content = str(info.get("content") or "").strip()
        old_author = str(info.get("title") or "").strip()
        ts = pdf_timestamp()
        ensure_annot_nm(doc, int(xref))
        if old_content != cleaned:
            history = _read_annot_history(doc, int(xref))
            history.append({
                "ts": ts,
                "author": str(author or old_author).strip(),
                "action": "edit",
                "previous_content": old_content,
                "new_content": cleaned,
            })
            _write_annot_history(doc, int(xref), history)
        info["content"] = cleaned
        if not str(info.get("creationDate") or "").strip():
            info["creationDate"] = ts
        info["modDate"] = ts
        annot.set_info(info)
        annot.update()
        return _write(doc, source, output)
    finally:
        doc.close()


def add_annotation_reply(
    source: str,
    output: str,
    page_index: int,
    parent_xref: int,
    reply_text: str,
    *,
    author: str = "",
    password: str | None = None,
) -> Path:
    """Add an ISO 32000-1 threaded reply (/IRT + /RT /R) to an existing annotation."""
    cleaned = str(reply_text or "").strip()
    if not cleaned:
        raise ValueError("Yanıt metni boş olamaz.")
    doc = _document(source, password)
    try:
        if not 0 <= page_index < len(doc):
            raise ValueError("Sayfa numarası geçersiz.")
        page = doc[page_index]
        parent = page.load_annot(int(parent_xref))
        if parent is None:
            raise ValueError("Yanıtlanacak açıklama bulunamadı.")
        _create_irt_child(
            doc,
            page,
            parent,
            content=cleaned,
            author=author,
            ts=pdf_timestamp(),
            rt="/R",
        )
        return _write(doc, source, output)
    finally:
        doc.close()


def set_annotation_review_status(
    source: str,
    output: str,
    page_index: int,
    parent_xref: int,
    status: str,
    *,
    author: str = "",
    password: str | None = None,
) -> Path:
    """Append an ISO 32000-1 review state annotation (/StateModel (Review) /State (...))."""
    if status not in REVIEW_STATES:
        raise ValueError(f"Geçersiz inceleme durumu: {status}")
    doc = _document(source, password)
    try:
        if not 0 <= page_index < len(doc):
            raise ValueError("Sayfa numarası geçersiz.")
        page = doc[page_index]
        parent = page.load_annot(int(parent_xref))
        if parent is None:
            raise ValueError("Durumu güncellenecek açıklama bulunamadı.")
        _create_irt_child(
            doc,
            page,
            parent,
            content="",
            author=author,
            ts=pdf_timestamp(),
            state_model="Review",
            state=status,
        )
        return _write(doc, source, output)
    finally:
        doc.close()


def delete_annotation(
    source: str,
    output: str,
    page_index: int,
    xref: int,
    password: str | None = None,
) -> Path:
    """Delete an annotation and cascade-delete any /IRT reply/status descendants."""
    doc = _document(source, password)
    try:
        if not 0 <= page_index < len(doc):
            raise ValueError("Sayfa numarası geçersiz.")
        page = doc[page_index]
        target_xref = int(xref)
        target = page.load_annot(target_xref)
        if target is None:
            raise ValueError("Silinecek açıklama bulunamadı.")

        parent_map: dict[int, int | None] = {}
        all_xrefs: list[int] = []
        for annot in page.annots() or ():
            ax = int(annot.xref)
            all_xrefs.append(ax)
            parent_map[ax] = _parse_irt_xref(doc, ax)

        descendants: list[int] = []
        for ax in all_xrefs:
            if ax == target_xref:
                continue
            seen: set[int] = set()
            cur = parent_map.get(ax)
            while cur is not None and cur not in seen:
                if cur == target_xref:
                    descendants.append(ax)
                    break
                seen.add(cur)
                cur = parent_map.get(cur)

        for dx in descendants:
            child = page.load_annot(dx)
            if child is not None:
                page.delete_annot(child)
        target = page.load_annot(target_xref)
        if target is not None:
            page.delete_annot(target)
        return _write(doc, source, output)
    finally:
        doc.close()


def export_annotations_summary(
    source: str,
    output_path: str,
    fmt: str = "md",
    password: str | None = None,
) -> Path:
    """Export annotation threads to Markdown (.md), plain text (.txt), CSV (.csv), or JSON (.json)."""
    fmt = fmt.lower().strip()
    if fmt not in {"md", "txt", "csv", "json"}:
        raise ValueError("Biçim 'md', 'txt', 'csv' veya 'json' olmalıdır.")
    target = Path(output_path).expanduser().resolve()
    if not target.parent.is_dir():
        raise FileNotFoundError("Hedef klasör bulunamadı.")

    items = list_annotations(source, password=password)
    src_name = Path(source).name

    if fmt == "csv":
        with open(target, "w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.DictWriter(
                handle,
                fieldnames=["page", "type", "author", "content", "xref", "status", "reply_count", "modified"],
            )
            writer.writeheader()
            for it in items:
                writer.writerow({
                    "page": it["page"] + 1,
                    "type": it["type_label"],
                    "author": it["author"],
                    "content": it["content"],
                    "xref": it["xref"],
                    "status": it.get("review_status", "None"),
                    "reply_count": it.get("reply_count", 0),
                    "modified": format_pdf_timestamp(it.get("modified", "")),
                })
    elif fmt == "json":
        payload = {
            "source": src_name,
            "count": len(items),
            "annotations": items,
        }
        target.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    elif fmt == "md":
        lines = [f"# Yorum ve Açıklama Özeti — {src_name}", "", f"Toplam açıklama: {len(items)}", ""]
        for it in items:
            who = f" ({it['author']})" if it["author"] else ""
            status_tag = f" `[{it['review_status_label']}]`" if it.get("review_status", "None") != "None" else ""
            body = it["content"] or "_(Metin yok)_"
            lines.append(f"- **Sayfa {it['page'] + 1}** · {it['type_label']}{who}{status_tag}: {body}")
            for rep in it.get("replies") or []:
                r_who = rep.get("author") or "Kullanıcı"
                r_ts = format_pdf_timestamp(rep.get("modified") or rep.get("created") or "")
                r_stamp = f" ({r_ts})" if r_ts else ""
                lines.append(f"  - ↳ **{r_who}**{r_stamp}: {rep.get('content', '')}")
        target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    else:
        lines = [f"Yorum ve Açıklama Özeti — {src_name}", f"Toplam açıklama: {len(items)}", ""]
        for it in items:
            who = f" ({it['author']})" if it["author"] else ""
            status_tag = f" [{it['review_status_label']}]" if it.get("review_status", "None") != "None" else ""
            body = it["content"] or "(Metin yok)"
            lines.append(f"[Sayfa {it['page'] + 1}] {it['type_label']}{who}{status_tag}: {body}")
            for rep in it.get("replies") or []:
                r_who = rep.get("author") or "Kullanıcı"
                lines.append(f"  -> {r_who}: {rep.get('content', '')}")
        target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return target


def detect_external_conflict(path: str, expected_digest: str) -> dict:
    """Check whether `path` has changed on disk relative to `expected_digest`."""
    from production_recovery import digest

    target = Path(path).resolve()
    if not target.is_file():
        return {
            "conflict": True,
            "exists": False,
            "expected_digest": str(expected_digest or ""),
            "current_digest": "",
        }
    current = digest(target)
    return {
        "conflict": bool(expected_digest) and current != expected_digest,
        "exists": True,
        "expected_digest": str(expected_digest or ""),
        "current_digest": current,
    }


def _rect_center(rect: tuple[float, float, float, float]) -> tuple[float, float]:
    return ((rect[0] + rect[2]) * 0.5, (rect[1] + rect[3]) * 0.5)


def _match_incoming_root(inc: dict, base_roots_on_page: list[dict]) -> dict | None:
    inc_nm = inc.get("nm") or ""
    inc_rect = tuple(inc["rect"])
    icx, icy = _rect_center(inc_rect)

    if inc_nm:
        for b in base_roots_on_page:
            b_nm = b.get("nm") or ""
            if b_nm != inc_nm:
                continue
            if inc_nm.startswith("quantoria-"):
                return b
            bcx, bcy = _rect_center(tuple(b["rect"]))
            if b["type_id"] == inc["type_id"] and abs(icx - bcx) <= 12.0 and abs(icy - bcy) <= 12.0:
                return b

    rounded_inc = (inc["type_id"], tuple(round(float(v), 1) for v in inc_rect))
    for b in base_roots_on_page:
        rounded_b = (b["type_id"], tuple(round(float(v), 1) for v in b["rect"]))
        if rounded_b == rounded_inc:
            return b
    return None


def _recreate_root_annot(
    base_doc: fitz.Document,
    page: fitz.Page,
    inc_doc: fitz.Document,
    inc_item: dict,
) -> fitz.Annot:
    kind_id = int(inc_item.get("type_id", -1))
    inc_xref = int(inc_item["xref"])
    inc_page = inc_doc[int(inc_item["page"])]
    src_annot = inc_page.load_annot(inc_xref)
    rect = fitz.Rect(*inc_item["rect"])
    content = str(inc_item.get("content") or "")
    author = str(inc_item.get("author") or "")
    subject = str(inc_item.get("subject") or "")
    ts_create = str(inc_item.get("created") or pdf_timestamp())
    ts_mod = str(inc_item.get("modified") or ts_create)

    stroke = None
    fill = None
    if src_annot is not None:
        cols = src_annot.colors or {}
        stroke = cols.get("stroke")
        fill = cols.get("fill")

    annot: fitz.Annot | None = None
    try:
        if kind_id == fitz.PDF_ANNOT_TEXT:
            annot = page.add_text_annot(rect.tl, content)
        elif kind_id == fitz.PDF_ANNOT_HIGHLIGHT:
            annot = page.add_highlight_annot(rect)
        elif kind_id == fitz.PDF_ANNOT_UNDERLINE:
            annot = page.add_underline_annot(rect)
        elif kind_id == fitz.PDF_ANNOT_STRIKE_OUT:
            annot = page.add_strikeout_annot(rect)
        elif kind_id == fitz.PDF_ANNOT_SQUIGGLY:
            annot = page.add_squiggly_annot(rect)
        elif kind_id == fitz.PDF_ANNOT_FREE_TEXT:
            annot = page.add_freetext_annot(rect, content or " ")
        elif kind_id == fitz.PDF_ANNOT_SQUARE:
            annot = page.add_rect_annot(rect)
        elif kind_id == fitz.PDF_ANNOT_CIRCLE:
            annot = page.add_circle_annot(rect)
        elif kind_id == fitz.PDF_ANNOT_LINE:
            verts = list(src_annot.vertices or ()) if src_annot is not None else []
            if len(verts) >= 2:
                annot = page.add_line_annot(fitz.Point(verts[0]), fitz.Point(verts[1]))
            else:
                annot = page.add_line_annot(rect.tl, rect.br)
        elif kind_id == fitz.PDF_ANNOT_INK:
            verts = list(src_annot.vertices or ()) if src_annot is not None else []
            if verts:
                annot = page.add_ink_annot(verts)
        elif kind_id == fitz.PDF_ANNOT_STAMP:
            annot = page.add_stamp_annot(rect, stamp=0)
    except Exception:
        annot = None

    if annot is None:
        annot = page.add_text_annot(rect.tl, content or inc_item.get("type_label", "Açıklama"))

    color_kwargs = {}
    if stroke:
        color_kwargs["stroke"] = stroke
    if fill and kind_id in {fitz.PDF_ANNOT_SQUARE, fitz.PDF_ANNOT_CIRCLE, fitz.PDF_ANNOT_FREE_TEXT}:
        color_kwargs["fill"] = fill
    if color_kwargs:
        try:
            annot.set_colors(**color_kwargs)
        except Exception:
            pass

    annot.set_info({
        "title": author,
        "content": content,
        "subject": subject,
        "creationDate": ts_create,
        "modDate": ts_mod,
    })
    annot.update()
    _drop_popup_companion(base_doc, page, int(annot.xref))
    inc_nm = str(inc_item.get("nm") or "").strip()
    if inc_nm and not inc_nm.startswith("fitz-"):
        base_doc.xref_set_key(int(annot.xref), "NM", fitz.get_pdf_str(inc_nm))
    else:
        ensure_annot_nm(base_doc, int(annot.xref))
    if src_annot is not None:
        hist = _read_annot_history(inc_doc, inc_xref)
        if hist:
            _write_annot_history(base_doc, int(annot.xref), hist)
    return annot


def merge_annotations_from_pdf(
    base_source: str,
    incoming_source: str,
    output: str,
    *,
    base_password: str | None = None,
    incoming_password: str | None = None,
) -> dict:
    """Merge comment threads, review statuses, and annotations from `incoming_source` into `base_source`."""
    base_items = list_annotations(base_source, password=base_password)
    inc_items = list_annotations(incoming_source, password=incoming_password)

    base_by_page: dict[int, list[dict]] = {}
    for b in base_items:
        base_by_page.setdefault(int(b["page"]), []).append(b)

    added_roots = 0
    added_replies = 0
    updated_statuses = 0
    conflicts: list[dict] = []

    base_doc = _document(base_source, base_password)
    inc_doc = _document(incoming_source, incoming_password)
    try:
        for inc in inc_items:
            p_idx = int(inc["page"])
            if not 0 <= p_idx < len(base_doc):
                continue
            page = base_doc[p_idx]
            page_bases = base_by_page.setdefault(p_idx, [])
            matched = _match_incoming_root(inc, page_bases)

            if matched is None:
                new_root = _recreate_root_annot(base_doc, page, inc_doc, inc)
                added_roots += 1
                new_nm = _xref_str(base_doc, int(new_root.xref), "NM")
                for rep in inc.get("replies") or []:
                    r_ts = str(rep.get("modified") or rep.get("created") or pdf_timestamp())
                    _create_irt_child(
                        base_doc,
                        page,
                        new_root,
                        content=str(rep.get("content") or ""),
                        author=str(rep.get("author") or ""),
                        ts=r_ts,
                        nm=rep.get("nm") if str(rep.get("nm") or "").startswith("quantoria-") else None,
                        rt="/R",
                    )
                    added_replies += 1
                inc_status = str(inc.get("review_status") or "None")
                if inc_status != "None":
                    s_ts = str(inc.get("review_status_modified") or pdf_timestamp())
                    _create_irt_child(
                        base_doc,
                        page,
                        new_root,
                        content="",
                        author=str(inc.get("review_status_author") or ""),
                        ts=s_ts,
                        state_model="Review",
                        state=inc_status,
                    )
                    updated_statuses += 1
                page_bases.append({
                    **inc,
                    "xref": int(new_root.xref),
                    "nm": new_nm,
                })
                continue

            base_annot = page.load_annot(int(matched["xref"]))
            if base_annot is None:
                continue
            ensure_annot_nm(base_doc, int(base_annot.xref))
            base_hist = _read_annot_history(base_doc, int(base_annot.xref))
            base_content = str(matched.get("content") or "").strip()
            inc_content = str(inc.get("content") or "").strip()

            existing_replies = list(matched.get("replies") or [])
            existing_rep_nms = {str(r.get("nm") or "") for r in existing_replies if str(r.get("nm") or "").startswith("quantoria-")}
            existing_rep_keys = {(str(r.get("author") or ""), str(r.get("content") or "").strip()) for r in existing_replies}

            if inc_content and inc_content != base_content:
                previous_texts = {str(h.get("previous_content") or "").strip() for h in base_hist}
                if inc_content not in previous_texts:
                    if not base_content:
                        info = dict(base_annot.info or {})
                        info["content"] = inc_content
                        info["modDate"] = str(inc.get("modified") or pdf_timestamp())
                        base_annot.set_info(info)
                        base_annot.update()
                        matched["content"] = inc_content
                    else:
                        who = str(inc.get("author") or "Diğer kullanıcı").strip()
                        conflict_reply = f"[Çatışan düzenleme — {who}]: {inc_content}"
                        already_recorded = any(
                            h.get("action") == "conflict"
                            and str(h.get("incoming_content") or "").strip() == inc_content
                            for h in base_hist
                        ) or any(str(r.get("content") or "").strip() == conflict_reply for r in existing_replies)
                        if not already_recorded:
                            ts = str(inc.get("modified") or pdf_timestamp())
                            base_hist.append({
                                "ts": ts,
                                "author": who,
                                "action": "conflict",
                                "base_content": base_content,
                                "incoming_content": inc_content,
                            })
                            _write_annot_history(base_doc, int(base_annot.xref), base_hist)
                            _create_irt_child(
                                base_doc,
                                page,
                                base_annot,
                                content=conflict_reply,
                                author=who,
                                ts=ts,
                                rt="/R",
                            )
                            existing_replies.append({"nm": "", "author": who, "content": conflict_reply})
                            existing_rep_keys.add((who, conflict_reply))
                            added_replies += 1
                            conflicts.append({
                                "page": p_idx,
                                "xref": int(base_annot.xref),
                                "base_content": base_content,
                                "incoming_content": inc_content,
                                "incoming_author": who,
                            })

            for rep in inc.get("replies") or []:
                r_nm = str(rep.get("nm") or "")
                r_author = str(rep.get("author") or "")
                r_content = str(rep.get("content") or "").strip()
                if (r_nm.startswith("quantoria-") and r_nm in existing_rep_nms) or ((r_author, r_content) in existing_rep_keys):
                    continue
                r_ts = str(rep.get("modified") or rep.get("created") or pdf_timestamp())
                _create_irt_child(
                    base_doc,
                    page,
                    base_annot,
                    content=r_content,
                    author=r_author,
                    ts=r_ts,
                    nm=r_nm if r_nm.startswith("quantoria-") else None,
                    rt="/R",
                )
                if r_nm.startswith("quantoria-"):
                    existing_rep_nms.add(r_nm)
                existing_rep_keys.add((r_author, r_content))
                added_replies += 1

            inc_status = str(inc.get("review_status") or "None")
            base_status = str(matched.get("review_status") or "None")
            if inc_status != "None" and inc_status != base_status:
                inc_sts_ts = str(inc.get("review_status_modified") or "")
                base_sts_ts = str(matched.get("review_status_modified") or "")
                if base_status == "None" or _ts_sort_key(inc_sts_ts) >= _ts_sort_key(base_sts_ts):
                    _create_irt_child(
                        base_doc,
                        page,
                        base_annot,
                        content="",
                        author=str(inc.get("review_status_author") or ""),
                        ts=inc_sts_ts or pdf_timestamp(),
                        state_model="Review",
                        state=inc_status,
                    )
                    matched["review_status"] = inc_status
                    matched["review_status_modified"] = inc_sts_ts
                    updated_statuses += 1

        saved = _write(base_doc, base_source, output)
        return {
            "output": saved,
            "added_roots": added_roots,
            "added_replies": added_replies,
            "updated_statuses": updated_statuses,
            "conflicts": conflicts,
        }
    finally:
        inc_doc.close()
        base_doc.close()


def list_attachments(source: str, password: str | None = None) -> list[dict]:
    """List all document-level embedded files in a PDF."""
    doc = _document(source, password)
    try:
        items: list[dict] = []
        for name in doc.embfile_names():
            info = doc.embfile_info(name) or {}
            size = int(info.get("size", 0) or 0)
            if not size:
                try:
                    size = len(doc.embfile_get(name))
                except Exception:
                    size = 0
            items.append({
                "name": str(name),
                "filename": str(info.get("filename") or name),
                "size": size,
                "desc": str(info.get("desc") or "").strip(),
            })
        return items
    finally:
        doc.close()


def add_attachment(
    source: str,
    output: str,
    file_path: str,
    desc: str = "",
    password: str | None = None,
) -> Path:
    """Embed a local file as a PDF attachment."""
    src_file = Path(file_path).expanduser().resolve()
    if not src_file.is_file():
        raise FileNotFoundError("Eklenecek dosya bulunamadı.")
    data = src_file.read_bytes()
    doc = _document(source, password)
    try:
        existing = set(doc.embfile_names())
        key = src_file.name
        if key in existing:
            idx = 2
            while f"{src_file.stem}_{idx}{src_file.suffix}" in existing:
                idx += 1
            key = f"{src_file.stem}_{idx}{src_file.suffix}"
        doc.embfile_add(key, data, filename=src_file.name, desc=desc.strip())
        return _write(doc, source, output)
    finally:
        doc.close()


def extract_attachment(
    source: str,
    name: str,
    dest_path: str,
    password: str | None = None,
) -> Path:
    """Extract an embedded attachment by its catalog name to `dest_path`."""
    target = Path(dest_path).expanduser().resolve()
    if not target.parent.is_dir():
        raise FileNotFoundError("Hedef klasör bulunamadı.")
    doc = _document(source, password)
    tmp: Path | None = None
    try:
        if name not in set(doc.embfile_names()):
            raise ValueError(f"Ek dosya bulunamadı: {name}")
        data = doc.embfile_get(name)
        with tempfile.NamedTemporaryFile(
            prefix=".quantoria-att-", dir=target.parent, delete=False
        ) as handle:
            tmp = Path(handle.name)
            handle.write(data)
        os.replace(tmp, target)
        return target
    finally:
        doc.close()
        if tmp is not None and tmp.exists():
            tmp.unlink(missing_ok=True)


def delete_attachment(
    source: str,
    output: str,
    name: str,
    password: str | None = None,
) -> Path:
    """Delete an embedded attachment by its catalog name."""
    doc = _document(source, password)
    try:
        if name not in set(doc.embfile_names()):
            raise ValueError(f"Silinecek ek bulunamadı: {name}")
        doc.embfile_del(name)
        return _write(doc, source, output)
    finally:
        doc.close()
