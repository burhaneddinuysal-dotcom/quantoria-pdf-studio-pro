"""PAdES-B / PAdES-T (RFC 3161 Timestamped) digital signing with optional visible stamps via pyHanko 0.31."""
from __future__ import annotations

from datetime import datetime, timezone
import ipaddress
import os
from pathlib import Path
import sys
import tempfile
from urllib.parse import urlparse

import fitz
from PIL import Image, ImageDraw, ImageFont
from pyhanko import stamp
from pyhanko.pdf_utils import images
from pyhanko.pdf_utils.incremental_writer import IncrementalPdfFileWriter
from pyhanko.sign import fields, signers
from pyhanko.sign.timestamps import HTTPTimeStamper


def _font_path() -> str | None:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    candidate = base / "assets" / "DejaVuSans.ttf"
    return str(candidate) if candidate.is_file() else None


def _load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    fpath = _font_path()
    if fpath:
        try:
            return ImageFont.truetype(fpath, size=size)
        except OSError:
            pass
    return ImageFont.load_default()


def _extract_signer_cn(signer: signers.SimpleSigner) -> str:
    try:
        native = signer.signing_cert.subject.native
        cn = native.get("common_name")
        if cn:
            return str(cn)
        return signer.signing_cert.subject.human_friendly
    except Exception:
        return "Quantoria Signer"


def _build_stamp_image(
    signer_cn: str,
    reason: str,
    location: str,
    *,
    is_timestamped: bool,
    is_certified: bool,
    stamp_image: str | None = None,
) -> Image.Image:
    w, h = 660, 200
    card = Image.new("RGB", (w, h), (248, 250, 252))
    draw = ImageDraw.Draw(card)
    # Outer crisp frame and left accent bar
    draw.rectangle([1, 1, w - 2, h - 2], outline=(29, 78, 216), width=3)
    draw.rectangle([4, 4, 14, h - 5], fill=(29, 78, 216))

    text_x = 28
    if stamp_image:
        img_path = Path(stamp_image)
        if not img_path.is_file():
            raise FileNotFoundError("İmza damga görseli bulunamadı.")
        with Image.open(img_path) as raw_im:
            rgba = raw_im.convert("RGBA")
            rgba.thumbnail((156, 168), Image.Resampling.LANCZOS)
            paste_y = (h - rgba.height) // 2
            card.paste(rgba, (24, paste_y), rgba)
        text_x = 196

    f_title = _load_font(22)
    f_body = _load_font(18)
    f_small = _load_font(16)

    profile = "PAdES-T" if is_timestamped else "PAdES-B"
    badge = "SERTİFİKALI İMZA" if is_certified else "DİJİTAL İMZA"
    draw.text((text_x, 18), f"{badge} • {profile}", fill=(23, 55, 130), font=f_title)
    draw.line([(text_x, 48), (w - 20, 48)], fill=(203, 213, 225), width=2)

    lines = [
        f"İmzalayan: {signer_cn[:38]}",
        f"Tarih: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
    ]
    if reason.strip():
        lines.append(f"Neden: {reason.strip()[:42]}")
    if location.strip():
        lines.append(f"Konum: {location.strip()[:42]}")

    y = 60
    for idx, line in enumerate(lines):
        draw.text((text_x, y), line, fill=(15, 23, 42) if idx == 0 else (51, 65, 85), font=f_body if idx < 2 else f_small)
        y += 30
    return card


def _preset_box(page_w: float, page_h: float, position: str) -> tuple[int, int, int, int]:
    bw = min(210.0, max(120.0, page_w - 28.0))
    bh = min(68.0, max(44.0, page_h - 28.0))
    margin = 16.0
    if position == "bottom_left":
        x0, y0 = margin, margin
    elif position == "top_right":
        x0, y0 = max(margin, page_w - bw - margin), max(margin, page_h - bh - margin)
    elif position == "top_left":
        x0, y0 = margin, max(margin, page_h - bh - margin)
    else:  # bottom_right
        x0, y0 = max(margin, page_w - bw - margin), margin
    return (int(round(x0)), int(round(y0)), int(round(x0 + bw)), int(round(y0 + bh)))


_BLOCKED_TSA_HOSTS = {
    "localhost",
    "localhost.localdomain",
    "ip6-localhost",
    "metadata.google.internal",
}


def validate_tsa_url(tsa_url: str) -> str:
    """Validate an RFC 3161 TSA endpoint to prevent SSRF and plaintext HTTP transport."""
    clean = (tsa_url or "").strip()
    if not clean:
        return ""
    if any(ord(c) < 32 for c in clean) or len(clean) > 2048:
        raise ValueError("Geçersiz TSA zaman damgası URL'si.")
    parsed = urlparse(clean)
    if parsed.scheme.lower() != "https" or not parsed.netloc or not parsed.hostname:
        raise ValueError("Zaman damgası sunucusu yalnızca güvenli HTTPS (https://) adresini destekler.")
    host = parsed.hostname.strip().lower().rstrip(".")
    if host in _BLOCKED_TSA_HOSTS or host.endswith((".local", ".internal", ".localhost")):
        raise ValueError("Yerel veya iç ağ TSA adreslerine güvenlik nedeniyle izin verilmez.")
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        ip = None
    if ip is not None and (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    ):
        raise ValueError("Özel, yerel veya link-local IP TSA adreslerine izin verilmez.")
    return clean


def sign_pades(
    source: str,
    output: str,
    pfx_path: str,
    pfx_password: str,
    field_name: str = "QuantoriaPAdES",
    reason: str = "",
    location: str = "",
    tsa_url: str = "",
    *,
    visible: bool = False,
    page_index: int = 0,
    box: tuple[float, float, float, float] | None = None,
    position: str = "bottom_right",
    stamp_image: str | None = None,
    certify_level: str = "approval",
) -> dict:
    """Sign a PDF with PAdES-B or PAdES-T (when an RFC 3161 TSA URL is provided)."""
    src = Path(source).expanduser().resolve()
    dst = Path(output).expanduser().resolve()
    if src == dst:
        raise ValueError("Kaynak PDF üzerine yazılamaz; yeni bir çıktı adı seçin.")
    if not src.is_file():
        raise FileNotFoundError("Kaynak PDF bulunamadı.")
    if not Path(pfx_path).is_file():
        raise FileNotFoundError("PFX/P12 sertifika dosyası bulunamadı.")
    if certify_level not in {"approval", "form_fill", "no_changes"}:
        raise ValueError("Geçersiz sertifikasyon düzeyi.")

    signer = signers.SimpleSigner.load_pkcs12(
        pfx_file=str(pfx_path),
        passphrase=pfx_password.encode("utf-8") if pfx_password else None,
    )
    if signer is None:
        raise ValueError("PFX/P12 sertifikası veya parolası geçersiz.")

    with fitz.open(str(src)) as probe:
        if probe.needs_pass:
            raise ValueError("İmzalamak için parolasız bir PDF seçin.")
        if not 0 <= page_index < len(probe):
            raise ValueError("İmza için seçilen sayfa numarası geçersiz.")
        p_rect = probe[page_index].rect
        page_w, page_h = float(p_rect.width), float(p_rect.height)
        existing_fields = {w.field_name for p in probe for w in (p.widgets() or ()) if w.field_name}

    base_name = field_name.strip() or "QuantoriaPAdES"
    actual_field = base_name
    suffix = 2
    while actual_field in existing_fields:
        actual_field = f"{base_name}_{suffix}"
        suffix += 1

    clean_tsa = validate_tsa_url(tsa_url)
    timestamper = HTTPTimeStamper(clean_tsa) if clean_tsa else None
    certify = certify_level in {"form_fill", "no_changes"}
    mdp_perm = fields.MDPPerm.NO_CHANGES if certify_level == "no_changes" else fields.MDPPerm.FILL_FORMS

    meta = signers.PdfSignatureMetadata(
        field_name=actual_field,
        reason=reason.strip() or None,
        location=location.strip() or None,
        certify=certify,
        docmdp_permissions=mdp_perm,
        use_pades_lta=False,
        subfilter=fields.SigSeedSubFilter.PADES,
    )

    stamp_style = None
    field_spec = None
    if visible:
        if box is not None:
            sig_box = (int(round(box[0])), int(round(box[1])), int(round(box[2])), int(round(box[3])))
        else:
            sig_box = _preset_box(page_w, page_h, position)
        card_img = _build_stamp_image(
            _extract_signer_cn(signer),
            reason,
            location,
            is_timestamped=bool(timestamper),
            is_certified=certify,
            stamp_image=stamp_image,
        )
        stamp_style = stamp.StaticStampStyle(
            border_width=0,
            background=images.PdfImage(card_img),
            background_opacity=1.0,
        )
        field_spec = fields.SigFieldSpec(
            sig_field_name=actual_field,
            on_page=page_index,
            box=sig_box,
        )

    pdf_signer = signers.PdfSigner(
        meta,
        signer=signer,
        timestamper=timestamper,
        stamp_style=stamp_style,
        new_field_spec=field_spec,
    )

    tmp: Path | None = None
    try:
        with open(src, "rb") as inf:
            writer = IncrementalPdfFileWriter(inf)
            with tempfile.NamedTemporaryFile(
                prefix=".quantoria-pades-", suffix=".pdf", dir=dst.parent, delete=False
            ) as out_handle:
                tmp = Path(out_handle.name)
            with open(tmp, "wb") as outf:
                pdf_signer.sign_pdf(writer, output=outf)
        os.replace(tmp, dst)
        return {
            "output": str(dst),
            "field_name": actual_field,
            "visible": bool(visible),
            "profile": "PAdES-T (RFC 3161)" if timestamper else "PAdES-B",
            "tsa_url": tsa_url.strip() if timestamper else "",
            "certify_level": certify_level,
        }
    finally:
        if tmp is not None and tmp.exists():
            tmp.unlink(missing_ok=True)
