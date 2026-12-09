"""Real PDF compression engine and space-breakdown analyzer."""
from __future__ import annotations

from io import BytesIO
import os
from pathlib import Path
import tempfile

import fitz
from PIL import Image

from pro_tools import _document


COMPRESSION_PROFILES: dict[str, dict] = {
    "web": {
        "label": "Maksimum Sıkıştırma (Web / E-posta)",
        "max_dpi": 96,
        "jpeg_quality": 60,
        "grayscale": False,
        "strip_metadata": True,
    },
    "balanced": {
        "label": "Dengeli (Önerilen / Ofis)",
        "max_dpi": 150,
        "jpeg_quality": 78,
        "grayscale": False,
        "strip_metadata": False,
    },
    "print": {
        "label": "Yüksek Kalite (Baskı)",
        "max_dpi": 240,
        "jpeg_quality": 90,
        "grayscale": False,
        "strip_metadata": False,
    },
    "grayscale": {
        "label": "Taranmış Belge / Gri Tonlama (En Küçük Boyut)",
        "max_dpi": 150,
        "jpeg_quality": 72,
        "grayscale": True,
        "strip_metadata": True,
    },
}


def analyze_pdf_size(source: str, password: str | None = None) -> dict:
    """Inspect a PDF's byte footprint across images, fonts, attachments, and annotations."""
    src_path = Path(source).expanduser().resolve()
    total_bytes = src_path.stat().st_size
    doc = _document(str(src_path), password)
    try:
        seen_xrefs: set[int] = set()
        images_bytes = 0
        fonts: set[tuple] = set()
        annotations_count = 0
        widgets_count = 0

        for page in doc:
            for img in page.get_image_info(xrefs=True):
                xref = int(img.get("xref", 0) or 0)
                if xref > 0 and xref not in seen_xrefs:
                    seen_xrefs.add(xref)
                    try:
                        raw = doc.xref_stream_raw(xref)
                        images_bytes += len(raw) if raw else 0
                    except Exception:
                        extracted = doc.extract_image(xref) or {}
                        images_bytes += len(extracted.get("image", b""))
            for f in page.get_fonts(full=True):
                fonts.add((f[0], f[3] or f[4] or ""))
            annotations_count += sum(1 for _ in (page.annots() or ()))
            widgets_count += sum(1 for _ in (page.widgets() or ()))

        attachments_count = doc.embfile_count()
        attachments_bytes = 0
        for name in doc.embfile_names():
            try:
                info = doc.embfile_info(name) or {}
                size = int(info.get("size", 0) or 0)
                if not size:
                    size = len(doc.embfile_get(name))
                attachments_bytes += size
            except Exception:
                pass

        return {
            "total_bytes": total_bytes,
            "pages": len(doc),
            "images_bytes": images_bytes,
            "image_count": len(seen_xrefs),
            "font_count": len(fonts),
            "attachments_count": attachments_count,
            "attachments_bytes": attachments_bytes,
            "annotations_count": annotations_count,
            "widgets_count": widgets_count,
        }
    finally:
        doc.close()


def compress_pdf(
    source: str,
    output: str,
    *,
    profile: str = "balanced",
    max_dpi: int | None = None,
    jpeg_quality: int | None = None,
    grayscale: bool | None = None,
    strip_metadata: bool | None = None,
    flatten_forms: bool = False,
    password: str | None = None,
) -> dict:
    """Compress a PDF by downsampling/recompressing oversized images and pruning redundant objects."""
    if profile not in COMPRESSION_PROFILES:
        raise ValueError(f"Geçersiz sıkıştırma profili: {profile}")

    src_path = Path(source).expanduser().resolve()
    dst_path = Path(output).expanduser().resolve()
    if src_path == dst_path or (dst_path.exists() and dst_path.samefile(src_path)):
        raise ValueError("Kaynak PDF üzerine yazmayın. Farklı bir çıktı adı seçin.")
    if dst_path.suffix.lower() != ".pdf":
        raise ValueError("Çıktı uzantısı .pdf olmalıdır.")
    if not dst_path.parent.is_dir():
        raise FileNotFoundError("Hedef klasör bulunamadı.")

    cfg = COMPRESSION_PROFILES[profile]
    target_dpi = int(cfg["max_dpi"] if max_dpi is None else max_dpi)
    quality = int(cfg["jpeg_quality"] if jpeg_quality is None else jpeg_quality)
    use_gray = bool(cfg["grayscale"] if grayscale is None else grayscale)
    do_strip_meta = bool(cfg["strip_metadata"] if strip_metadata is None else strip_metadata)

    if not (50 <= target_dpi <= 600):
        raise ValueError("Maksimum DPI 50 ile 600 arasında olmalıdır.")
    if not (20 <= quality <= 98):
        raise ValueError("JPEG kalitesi 20 ile 98 arasında olmalıdır.")

    before_bytes = src_path.stat().st_size
    doc = _document(str(src_path), password)
    tmp: Path | None = None
    try:
        # Track unique image xrefs, whether any placement uses an alpha smask, and max effective DPI.
        image_specs: dict[int, dict] = {}
        for pno, page in enumerate(doc):
            for info in page.get_image_info(xrefs=True):
                xref = int(info.get("xref", 0) or 0)
                if xref <= 0:
                    continue
                bbox = fitz.Rect(info["bbox"])
                w_pt = max(1.0, bbox.width)
                h_pt = max(1.0, bbox.height)
                img_w = int(info.get("width", 0) or 0)
                img_h = int(info.get("height", 0) or 0)
                eff_dpi = max(img_w / (w_pt / 72.0), img_h / (h_pt / 72.0)) if img_w and img_h else 0.0
                has_smask = bool(info.get("smask", 0))
                entry = image_specs.get(xref)
                if entry is None:
                    image_specs[xref] = {
                        "page": pno,
                        "max_dpi": eff_dpi,
                        "smask": has_smask,
                    }
                else:
                    entry["max_dpi"] = max(entry["max_dpi"], eff_dpi)
                    entry["smask"] = entry["smask"] or has_smask

        recompressed = 0
        for xref, spec in image_specs.items():
            if spec["smask"]:
                continue
            try:
                extracted = doc.extract_image(xref)
            except Exception:
                continue
            if not extracted or not extracted.get("image"):
                continue
            orig_bytes = extracted["image"]
            try:
                raw_stream = doc.xref_stream_raw(xref)
                orig_stream_len = len(raw_stream) if raw_stream else len(orig_bytes)
            except Exception:
                orig_stream_len = len(orig_bytes)

            bpc = int(extracted.get("bpc", 8) or 8)
            ext = str(extracted.get("ext", "")).lower()
            try:
                with Image.open(BytesIO(orig_bytes)) as im:
                    w, h = im.size
                    if w < 16 or h < 16:
                        continue
                    needs_resize = spec["max_dpi"] > target_dpi * 1.05
                    if not needs_resize and not use_gray and ext == "jpeg" and orig_stream_len < 16_384:
                        continue
                    work = im
                    if use_gray:
                        if work.mode != "L":
                            work = work.convert("L")
                    elif work.mode not in ("RGB", "L"):
                        work = work.convert("RGB")

                    if needs_resize:
                        scale = target_dpi / spec["max_dpi"]
                        new_w = max(1, round(w * scale))
                        new_h = max(1, round(h * scale))
                        if new_w < w or new_h < h:
                            work = work.resize((new_w, new_h), Image.Resampling.LANCZOS)

                    buf = BytesIO()
                    if bpc == 1 and not use_gray and not needs_resize:
                        work.save(buf, format="PNG", optimize=True)
                    else:
                        if work.mode not in ("RGB", "L"):
                            work = work.convert("RGB")
                        work.save(buf, format="JPEG", quality=quality, optimize=True)
                    candidate = buf.getvalue()
            except Exception:
                continue

            if len(candidate) < orig_stream_len * 0.97:
                try:
                    doc[spec["page"]].replace_image(xref, stream=candidate)
                    recompressed += 1
                except Exception:
                    continue

        if do_strip_meta:
            doc.set_metadata({})
            doc.del_xml_metadata()

        if flatten_forms:
            doc.bake(annots=False, widgets=True)

        with tempfile.NamedTemporaryFile(
            prefix=".quantoria-compress-", suffix=".pdf", dir=dst_path.parent, delete=False
        ) as handle:
            tmp = Path(handle.name)

        doc.save(
            str(tmp),
            garbage=4,
            deflate=True,
            deflate_images=True,
            deflate_fonts=True,
            clean=True,
            encryption=fitz.PDF_ENCRYPT_KEEP,
        )
        os.replace(tmp, dst_path)
        after_bytes = dst_path.stat().st_size
        saved_bytes = max(0, before_bytes - after_bytes)
        saved_percent = round((saved_bytes / max(1, before_bytes)) * 100.0, 1)
        return {
            "output": str(dst_path),
            "before_bytes": before_bytes,
            "after_bytes": after_bytes,
            "saved_bytes": saved_bytes,
            "saved_percent": saved_percent,
            "images_recompressed": recompressed,
            "profile": profile,
        }
    finally:
        doc.close()
        if tmp is not None and tmp.exists():
            tmp.unlink(missing_ok=True)


TARGET_SIZE_LADDER: tuple[tuple[int, int, bool], ...] = (
    (240, 90, False),
    (200, 85, False),
    (180, 82, False),
    (150, 78, False),
    (130, 74, False),
    (110, 68, False),
    (96, 62, False),
    (85, 55, False),
    (75, 48, False),
    (65, 40, False),
    (55, 32, True),
    (50, 22, True),
)


def compress_pdf_to_target_size(
    source: str,
    output: str,
    target_bytes: int,
    *,
    grayscale: bool = False,
    strip_metadata: bool = True,
    flatten_forms: bool = False,
    password: str | None = None,
) -> dict:
    """Binary-search compression settings to fit under target_bytes with highest feasible quality."""
    target_bytes = int(target_bytes)
    if target_bytes < 10_240:
        raise ValueError("Hedef boyut en az 10 KB olmalıdır.")

    src_path = Path(source).expanduser().resolve()
    dst_path = Path(output).expanduser().resolve()
    if src_path == dst_path or (dst_path.exists() and dst_path.samefile(src_path)):
        raise ValueError("Kaynak PDF üzerine yazmayın. Farklı bir çıktı adı seçin.")
    if dst_path.suffix.lower() != ".pdf":
        raise ValueError("Çıktı uzantısı .pdf olmalıdır.")
    if not dst_path.parent.is_dir():
        raise FileNotFoundError("Hedef klasör bulunamadı.")

    cache: dict[int, tuple[dict, Path]] = {}
    with tempfile.TemporaryDirectory(prefix=".quantoria-target-", dir=dst_path.parent) as tmp_dir:
        tmp_root = Path(tmp_dir)

        def run_step(idx: int) -> tuple[dict, Path]:
            if idx in cache:
                return cache[idx]
            dpi, quality, step_gray = TARGET_SIZE_LADDER[idx]
            cand_path = tmp_root / f"attempt_{idx}.pdf"
            res = compress_pdf(
                str(src_path),
                str(cand_path),
                profile="balanced",
                max_dpi=dpi,
                jpeg_quality=quality,
                grayscale=bool(grayscale or step_gray),
                strip_metadata=strip_metadata,
                flatten_forms=flatten_forms,
                password=password,
            )
            cache[idx] = (res, cand_path)
            return cache[idx]

        first_res, _ = run_step(0)
        best_meeting: int | None = 0 if first_res["after_bytes"] <= target_bytes else None

        if best_meeting is None:
            low, high = 1, len(TARGET_SIZE_LADDER) - 1
            while low <= high:
                mid = (low + high) // 2
                res, _ = run_step(mid)
                if res["after_bytes"] <= target_bytes:
                    best_meeting = mid
                    high = mid - 1
                else:
                    low = mid + 1

        if best_meeting is not None:
            chosen_idx = best_meeting
        else:
            chosen_idx = min(cache.keys(), key=lambda idx: cache[idx][0]["after_bytes"])

        best_res, best_path = cache[chosen_idx]
        dpi, quality, _ = TARGET_SIZE_LADDER[chosen_idx]
        os.replace(best_path, dst_path)
        return {
            **best_res,
            "output": str(dst_path),
            "target_bytes": target_bytes,
            "target_met": best_res["after_bytes"] <= target_bytes,
            "chosen_dpi": dpi,
            "chosen_quality": quality,
            "attempts": len(cache),
        }
