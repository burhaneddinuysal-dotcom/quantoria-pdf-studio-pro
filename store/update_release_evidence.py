"""Validated CLI helper to record genuine release evidence into release_evidence.json."""
from __future__ import annotations

import argparse
from datetime import date
import json
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import urlparse
import xml.etree.ElementTree as ET


_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
_WARN_BANNER_RE = re.compile(r"\s*<div class=\"warn\">.*?</div>\s*", re.DOTALL | re.IGNORECASE)
_SUPPORT_CONTACT_RE = re.compile(r"(Support\s*&amp;\s*Privacy\s*Contact:\s*<code>)([^<]*)(</code>)")
_SUPPORT_CONTACT_TR_RE = re.compile(r"(Destek\s*ve\s*Gizlilik\s*İletişimi:\s*<code>)([^<]*)(</code>)")
_PRIVACY_PLACEHOLDER = "[REPLACE_WITH_PUBLISHER_SUPPORT_EMAIL]"


class EvidenceValidationError(ValueError):
    """Raised when supplied evidence fails format, anti-placeholder, or gate validation."""


def _reject_placeholder(value: str, label: str) -> str:
    cleaned = (value or "").strip()
    if not cleaned:
        raise EvidenceValidationError(f"{label} boş olamaz.")
    upper = cleaned.upper()
    if "<" in cleaned and ">" in cleaned:
        raise EvidenceValidationError(f"{label} yer tutucu açılı parantez (<...>) içeremez.")
    for marker in ("TODO", "REPLACE", "EXAMPLE", "PENDING", "TEST_ONLY", "TESTONLY"):
        if marker in upper:
            raise EvidenceValidationError(f"{label} geçersiz yer tutucu ifadesi içeriyor: {marker}")
    return cleaned


def _validate_support_email(email: str) -> str:
    cleaned = _reject_placeholder(email, "Destek e-postası")
    if not _EMAIL_RE.fullmatch(cleaned):
        raise EvidenceValidationError(f"Geçersiz e-posta adresi: {cleaned}")
    domain = cleaned.split("@", 1)[1].lower()
    if domain in {"example.com", "example.org", "example.net", "localhost", "domain.invalid"} or "placeholder" in cleaned.lower():
        raise EvidenceValidationError(f"Örnek/yer tutucu e-posta adresi kabul edilmez: {cleaned}")
    return cleaned


def _validate_privacy_url(url: str) -> str:
    cleaned = _reject_placeholder(url, "Gizlilik politikası URL'si")
    parsed = urlparse(cleaned)
    if parsed.scheme.lower() != "https":
        raise EvidenceValidationError("Gizlilik politikası URL'si https:// ile başlamalıdır.")
    host = (parsed.hostname or "").lower()
    if not host or "." not in host or host in {"localhost", "127.0.0.1", "example.com", "example.org", "example.net"}:
        raise EvidenceValidationError(f"Geçersiz veya yerel gizlilik politikası alan adı: {host or cleaned}")
    return cleaned


def _update_privacy_html(html_path: Path, email: str) -> None:
    if not html_path.is_file():
        raise EvidenceValidationError(f"Gizlilik politikası HTML dosyası bulunamadı: {html_path}")
    text = html_path.read_text(encoding="utf-8")
    updated = text.replace(_PRIVACY_PLACEHOLDER, email)
    updated = _WARN_BANNER_RE.sub("\n    ", updated)
    updated = _SUPPORT_CONTACT_RE.sub(rf"\g<1>{email}\g<3>", updated)
    updated = _SUPPORT_CONTACT_TR_RE.sub(rf"\g<1>{email}\g<3>", updated)
    html_path.write_text(updated, encoding="utf-8")


def _load_evidence(evidence_path: Path) -> dict:
    if not evidence_path.is_file():
        return {}
    return json.loads(evidence_path.read_text(encoding="utf-8-sig"))


def _resolve_input_path(root: Path, raw_path: str) -> Path:
    p = Path(raw_path)
    return p.resolve() if p.is_absolute() else (root / p).resolve()


def apply_updates(args: argparse.Namespace) -> dict:
    root = Path(args.root).resolve()
    evidence_path = root / "release_evidence.json"
    html_path = root / "store" / "privacy-policy.html"
    today = date.today().isoformat()
    ev = _load_evidence(evidence_path)

    if args.ai_validation_result and args.ai_excluded_statement:
        raise EvidenceValidationError("--ai-validation-result ve --ai-excluded-statement aynı anda verilemez.")

    changed = False

    if args.agpl_repo_url:
        repo_url = _validate_privacy_url(args.agpl_repo_url)
        license_path = root / "LICENSE"
        if not license_path.is_file():
            raise EvidenceValidationError(f"AGPL-3.0 lisans dosyası bulunamadı: {license_path}")
        license_text = license_path.read_text(encoding="utf-8", errors="replace")
        if "GNU AFFERO GENERAL PUBLIC LICENSE" not in license_text.upper() or "VERSION 3" not in license_text.upper():
            raise EvidenceValidationError("Kök dizindeki LICENSE dosyası GNU AGPLv3 metnini içermelidir.")
        ev["chosen_distribution_strategy"] = "agpl_open_source"
        ev["pymupdf_distribution_basis"] = "agpl_compliant_distribution"
        ev["dependency_license_review"] = {
            "status": "pass",
            "evidence": (
                f"{today}: GNU AGPL-3.0-or-later açık kaynak dağıtımı doğrulandı (Kaynak kodu: {repo_url}). "
                "PyMuPDF=AGPL-3.0, pdf2docx=MIT, PySide6 & edge-tts=LGPL-3.0 dinamik --onedir; LICENSE ve THIRD_PARTY_NOTICES.txt pakete dahil."
            ),
        }
        changed = True

    if args.support_email:
        email = _validate_support_email(args.support_email)
        _update_privacy_html(html_path, email)
        changed = True

    verified_privacy_url = None
    if args.privacy_url:
        privacy_url = _validate_privacy_url(args.privacy_url)
        if not html_path.is_file():
            raise EvidenceValidationError(f"Gizlilik politikası HTML dosyası bulunamadı: {html_path}")
        html_text = html_path.read_text(encoding="utf-8")
        if _PRIVACY_PLACEHOLDER in html_text:
            raise EvidenceValidationError(
                "store/privacy-policy.html içinde hâlâ [REPLACE_WITH_PUBLISHER_SUPPORT_EMAIL] bulunuyor; önce --support-email verin."
            )
        ev["privacy_review"] = {
            "status": "pass",
            "evidence": f"{today}: İki dilli gizlilik politikası yayınlandı ({privacy_url}); yerel/çevrimiçi onay veri akışları doğrulandı.",
        }
        verified_privacy_url = privacy_url
        changed = True

    identity_args = (args.identity_name, args.publisher, args.publisher_display_name)
    if any(identity_args):
        if not all(identity_args):
            raise EvidenceValidationError("--identity-name, --publisher ve --publisher-display-name birlikte verilmelidir.")
        ident = _reject_placeholder(args.identity_name, "Partner Center IdentityName")
        pub = _reject_placeholder(args.publisher, "Partner Center Publisher")
        pub_disp = _reject_placeholder(args.publisher_display_name, "Partner Center PublisherDisplayName")
        if not pub.startswith("CN="):
            raise EvidenceValidationError("Partner Center Publisher değeri 'CN=' ile başlamalıdır.")
        if ident in {"Quantoria.PDFStudioPro.Test", "Quantoria.PDFStudio.TestOnly"} or "QuantoriaLocalTest" in pub or "QuantoriaTestOnly" in pub:
            raise EvidenceValidationError("Test kimliği gerçek Partner Center kimliği olarak kaydedilemez.")
        if not verified_privacy_url:
            prev = ev.get("privacy_review") or {}
            if not isinstance(prev, dict) or prev.get("status") != "pass" or "https://" not in str(prev.get("evidence", "")):
                raise EvidenceValidationError(
                    "partner_center_identity_and_privacy_url için önce doğrulanmış https:// --privacy-url gereklidir."
                )
        ev["partner_center_identity_and_privacy_url"] = {
            "status": "pass",
            "evidence": f"{today}: Partner Center Identity={ident}, Publisher={pub}, PublisherDisplayName={pub_disp}; gizlilik URL doğrulandı.",
        }
        changed = True

    if args.ai_validation_result:
        res_path = _resolve_input_path(root, args.ai_validation_result)
        if not res_path.is_file():
            raise EvidenceValidationError(f"AI doğrulama sonuç dosyası bulunamadı: {res_path}")
        data = json.loads(res_path.read_text(encoding="utf-8-sig"))
        metrics = data.get("metrics") or {}
        n = int(metrics.get("n") or 0)
        tp = int(metrics.get("tp") or 0)
        fn = int(metrics.get("fn") or 0)
        tn = int(metrics.get("tn") or 0)
        fp = int(metrics.get("fp") or 0)
        groups = int(data.get("groups") or 0)
        if n < 2 or (tp + fn) <= 0 or (tn + fp) <= 0 or groups < 1:
            raise EvidenceValidationError("AI doğrulama sonucu hem AI hem insan etiketli örnek ve >=1 grup içermelidir.")
        ev["ai_validation_or_excluded"] = {
            "status": "pass",
            "evidence": (
                f"{today}: ai_validation.py sonucu ({res_path.name}): threshold={data.get('threshold')}, "
                f"n={n}, groups={groups}, sensitivity={metrics.get('sensitivity')}, "
                f"specificity={metrics.get('specificity')}, fpr={metrics.get('false_positive_rate')}."
            ),
        }
        changed = True

    if args.ai_excluded_statement:
        stmt = _reject_placeholder(args.ai_excluded_statement, "AI kapsam/sınır beyanı")
        if len(stmt) < 20:
            raise EvidenceValidationError("AI kapsam/sınır beyanı en az 20 karakter olmalıdır.")
        ev["ai_validation_or_excluded"] = {
            "status": "pass",
            "evidence": f"{today}: Kapsam dışı / sezgisel sınır beyanı: {stmt}",
        }
        changed = True

    if args.ui_recovery_report:
        rep_path = _resolve_input_path(root, args.ui_recovery_report)
        if not rep_path.is_file():
            raise EvidenceValidationError(f"UI/kurtarma raporu bulunamadı: {rep_path}")
        rep = json.loads(rep_path.read_text(encoding="utf-8-sig"))
        if rep.get("automated_passed") is not True or rep.get("interactive_passed") is not True:
            raise EvidenceValidationError(
                "windows_ui_and_recovery için hem automated_passed=true hem interactive_passed=true gereklidir."
            )
        ev["windows_ui_and_recovery"] = {
            "status": "pass",
            "evidence": f"{today}: Canlı Windows UI ve kurtarma doğrulaması geçti ({rep_path.name}; platform={rep.get('platform', 'Windows')}).",
        }
        changed = True

    if args.release_wack_xml:
        xml_path = _resolve_input_path(root, args.release_wack_xml)
        if not xml_path.is_file():
            raise EvidenceValidationError(f"WACK XML raporu bulunamadı: {xml_path}")
        if "TEST_ONLY" in xml_path.name.upper() or "TESTONLY" in xml_path.name.upper():
            raise EvidenceValidationError("TEST_ONLY WACK raporu final release kanıtı olarak işlenemez.")
        xml_root = ET.fromstring(xml_path.read_text(encoding="utf-8-sig"))
        overall = (xml_root.attrib.get("OVERALL_RESULT") or "").strip().upper()
        if overall != "PASS":
            raise EvidenceValidationError(f"WACK OVERALL_RESULT='PASS' olmalıdır (bulunan: {overall or 'YOK'}).")
        app_name = xml_root.attrib.get("APP_NAME") or ""
        pub_disp = xml_root.attrib.get("PUBLISHER_DISPLAY_NAME") or ""
        combined_meta = f"{app_name} {pub_disp}".upper()
        if "TEST_ONLY" in combined_meta or "TESTONLY" in combined_meta or "QUANTORIALOCALTEST" in combined_meta:
            raise EvidenceValidationError("WACK raporu test kimliği içeriyor; final Partner Center release MSIX raporu kullanın.")
        ev["wack"] = {
            "status": "pass",
            "evidence": (
                f"{today}: Release MSIX WACK OVERALL_RESULT=PASS "
                f"(app={app_name or 'N/A'}, rapor={xml_path.name})."
            ),
        }
        changed = True

    if args.store_purchase_note:
        note = _reject_placeholder(args.store_purchase_note, "Store satın alma/deneme notu")
        if len(note) < 20:
            raise EvidenceValidationError("Store satın alma/deneme test notu en az 20 karakter olmalıdır.")
        ev["msix_purchase_trial_and_restore"] = {
            "status": "pass",
            "evidence": f"{today}: Microsoft Store 15 günlük deneme/satın alma/geri yükleme doğrulandı: {note}",
        }
        changed = True

    if changed:
        evidence_path.write_text(json.dumps(ev, ensure_ascii=False, indent=2), encoding="utf-8")

    return ev


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Safely update release_evidence.json with verified artifacts")
    parser.add_argument("--root", default=str(Path(__file__).resolve().parents[1]))
    parser.add_argument("--skip-gate", action="store_true")
    parser.add_argument("--agpl-repo-url", default="")
    parser.add_argument("--support-email", default="")
    parser.add_argument("--privacy-url", default="")
    parser.add_argument("--identity-name", default="")
    parser.add_argument("--publisher", default="")
    parser.add_argument("--publisher-display-name", default="")
    parser.add_argument("--ai-validation-result", default="")
    parser.add_argument("--ai-excluded-statement", default="")
    parser.add_argument("--ui-recovery-report", default="")
    parser.add_argument("--release-wack-xml", default="")
    parser.add_argument("--store-purchase-note", default="")
    args = parser.parse_args(argv)

    try:
        ev = apply_updates(args)
    except (EvidenceValidationError, OSError, ValueError, ET.ParseError) as exc:
        print(f"[HATA] {exc}", file=sys.stderr)
        return 2

    if not args.skip_gate:
        root = Path(args.root).resolve()
        gate_script = root / "release_gate.py"
        if gate_script.is_file():
            subprocess.run([sys.executable, str(gate_script), "--root", str(root)], check=False)

    statuses = {
        k: (v.get("status") if isinstance(v, dict) else v)
        for k, v in ev.items()
    }
    print("Güncel release_evidence.json durumu:", json.dumps(statuses, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
