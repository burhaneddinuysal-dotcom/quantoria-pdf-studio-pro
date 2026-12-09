"""Live Windows desktop UI & crash-recovery verification harness for Quantoria PDF Studio Pro."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import platform
import subprocess
import sys
import tempfile


INTERACTIVE_CHECKLIST = [
    ("multi_page_view_and_copy", "Çok sayfalı PDF açma, kaydırma, yakınlaştırma ve metin seçimi/kopyalama"),
    ("edit_highlight_and_redact", "Tek satır metin düzenleme / vurgu ve kalıcı karartma (redaksiyon)"),
    ("encrypt_or_sign_save", "AES-256 şifreleme veya PFX/P12 imzalama ve kaydetme"),
    ("tts_and_language_switch", "Yerel sesli okuma (TTS) ve TR <-> EN arayüz dil geçişi (donma olmadan)"),
    ("session_restore_reopen", "Uygulamayı kapatıp yeniden açmada son oturum (sekme) geri yükleme"),
    ("reopen_saved_no_crash", "Değişiklik kaydı sonrası dosyanın hatasız açılması ve çökme olmaması"),
]


def _ensure_root_on_sys_path(root: Path) -> None:
    root_str = str(root.resolve())
    if root_str not in sys.path:
        sys.path.insert(0, root_str)


def _create_sample_pdf(path: Path, pages: int = 2, title: str = "Quantoria Dogrulama") -> None:
    try:
        from reportlab.pdfgen import canvas

        c = canvas.Canvas(str(path), pagesize=(595, 842))
        for idx in range(1, pages + 1):
            c.setFont("Helvetica-Bold", 14)
            c.drawString(56, 770, f"{title} - Page {idx}/{pages}")
            c.setFont("Helvetica", 11)
            c.drawString(56, 740, "Quantoria PDF Studio Pro live UI, highlight, redaction and recovery check.")
            c.drawString(56, 720, "Cok sayfali goruntuleme, sesli okuma ve oturum kurtarma ornek belgesi.")
            c.showPage()
        c.save()
        return
    except Exception:
        from pypdf import PdfWriter

        writer = PdfWriter()
        for _ in range(pages):
            writer.add_blank_page(width=595, height=842)
        with path.open("wb") as handle:
            writer.write(handle)


def _extract_embedded_manifest(exe_path: Path) -> str:
    try:
        import pefile
    except ImportError:
        return ""
    pe = pefile.PE(str(exe_path), fast_load=False)
    try:
        pe.parse_data_directories(
            directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_RESOURCE"]]
        )
        if not hasattr(pe, "DIRECTORY_ENTRY_RESOURCE"):
            return ""
        for entry in pe.DIRECTORY_ENTRY_RESOURCE.entries:
            if entry.id == 24 and hasattr(entry, "directory"):  # RT_MANIFEST = 24
                for sub in entry.directory.entries:
                    if hasattr(sub, "directory"):
                        for lang_entry in sub.directory.entries:
                            data_rva = lang_entry.data.struct.OffsetToData
                            size = lang_entry.data.struct.Size
                            raw = pe.get_memory_mapped_image()[data_rva : data_rva + size]
                            return raw.decode("utf-8", errors="replace")
    finally:
        pe.close()
    return ""


def run_automated_checks(root: Path, exe_path: Path | None = None) -> dict:
    """Run deterministic crash-recovery, session-persistence, and EXE manifest checks in isolation."""
    root = Path(root).resolve()
    _ensure_root_on_sys_path(root)

    from PySide6.QtCore import QSettings
    from pypdf import PdfReader
    import production_recovery
    import studio_preferences

    checks: dict[str, dict] = {}
    all_required_passed = True

    with tempfile.TemporaryDirectory(prefix="quantoria-live-check-") as tmp_dir:
        tmp = Path(tmp_dir)
        sample_a = tmp / "sample_a.pdf"
        sample_b = tmp / "sample_b.pdf"
        _create_sample_pdf(sample_a, pages=2, title="Quantoria Kurtarma Testi A")
        _create_sample_pdf(sample_b, pages=2, title="Quantoria Kurtarma Testi B")

        # 1. Crash recovery on simulated failure
        orig_digest = production_recovery.digest(sample_a)
        crash_err = None
        try:
            def _failing_replace():
                raise RuntimeError("simulated crash during save")

            production_recovery.protected_replace(sample_a, _failing_replace)
        except RuntimeError as exc:
            crash_err = str(exc)

        backups = list(tmp.glob(f".{sample_a.name}.quantoria-recovery-*.pdf"))
        crash_ok = (
            crash_err == "simulated crash during save"
            and production_recovery.digest(sample_a) == orig_digest
            and len(backups) == 1
            and production_recovery.digest(backups[0]) == orig_digest
        )
        for bkp in backups:
            bkp.unlink(missing_ok=True)
        checks["protected_replace_crash_recovery"] = {
            "status": "pass" if crash_ok else "fail",
            "details": "Orijinal SHA-256 korundu ve .quantoria-recovery yedegi birakildi." if crash_ok else "Kurtarma yedegi veya SHA-256 dogrulamasi basarisiz.",
        }
        all_required_passed = all_required_passed and crash_ok

        # 2. Successful replace cleans backup and produces readable PDF
        updated_src = tmp / "sample_a_updated.pdf"
        _create_sample_pdf(updated_src, pages=3, title="Quantoria Guncel PDF")

        def _good_replace():
            updated_src.replace(sample_a)
            return True

        res = production_recovery.protected_replace(sample_a, _good_replace)
        leftover_backups = list(tmp.glob(f".{sample_a.name}.quantoria-recovery-*.pdf"))
        new_digest = production_recovery.digest(sample_a)
        reader = PdfReader(str(sample_a))
        success_ok = (
            res is True
            and new_digest != orig_digest
            and len(reader.pages) == 3
            and len(leftover_backups) == 0
        )
        checks["protected_replace_success_cleanup"] = {
            "status": "pass" if success_ok else "fail",
            "details": "Basarili kayit sonrasi kurtarma kopyasi temizlendi ve 3 sayfa dogrulandi." if success_ok else "Basarili kayit sonrasi temizlik/okuma hatasi.",
        }
        all_required_passed = all_required_passed and success_ok

        # 3. Session persistence in isolated INI QSettings without storing passwords
        ini_path = tmp / "isolated_prefs.ini"
        qsettings = QSettings(str(ini_path), QSettings.Format.IniFormat)
        store = studio_preferences.PreferenceStore(settings=qsettings)
        store.save_session(
            [
                {"path": str(sample_a), "page": 1, "zoom": 1.25, "password": "SecretPassword123!"},
                {"path": str(sample_b), "page": 0, "zoom": 1.0},
            ],
            active_index=1,
        )
        loaded_tabs, loaded_active = store.load_session()
        ini_text = ini_path.read_text(encoding="utf-8", errors="replace") if ini_path.is_file() else ""
        session_ok = (
            len(loaded_tabs) == 2
            and loaded_active == 1
            and loaded_tabs[0]["page"] == 1
            and all("password" not in item for item in loaded_tabs)
            and "SecretPassword123!" not in ini_text
        )
        checks["session_persistence_without_passwords"] = {
            "status": "pass" if session_ok else "fail",
            "details": "2 sekme ve aktif indeks izole ayarlara parolasiz kaydedildi/yuklendi." if session_ok else "Oturum geri yukleme veya parola dislama basarisiz.",
        }
        all_required_passed = all_required_passed and session_ok

    # 4. Packaged EXE and PerMonitorV2 manifest verification (skipped if EXE missing)
    resolved_exe = Path(exe_path) if exe_path is not None else (root / "dist" / "QuantoriaPDFStudio" / "QuantoriaPDFStudio.exe")
    if resolved_exe.is_file():
        size_bytes = resolved_exe.stat().st_size
        manifest_text = _extract_embedded_manifest(resolved_exe)
        if manifest_text:
            manifest_ok = (
                size_bytes > 0
                and "PerMonitorV2" in manifest_text
                and "asInvoker" in manifest_text
            )
            checks["packaged_exe_and_manifest"] = {
                "status": "pass" if manifest_ok else "fail",
                "details": f"EXE ({size_bytes} B) gomulu PerMonitorV2 + asInvoker manifesti dogrulandi." if manifest_ok else "EXE manifestinde PerMonitorV2 veya asInvoker eksik.",
            }
            all_required_passed = all_required_passed and manifest_ok
        else:
            exe_ok = size_bytes > 0
            checks["packaged_exe_and_manifest"] = {
                "status": "pass" if exe_ok else "fail",
                "details": f"EXE mevcut ({size_bytes} B); pefile olmadan yapisal manifest okunamadi.",
            }
            all_required_passed = all_required_passed and exe_ok
    else:
        checks["packaged_exe_and_manifest"] = {
            "status": "skipped",
            "details": f"Paketlenmis EXE bulunamadi: {resolved_exe}",
        }

    return {
        "automated_checks": checks,
        "automated_passed": bool(all_required_passed),
    }


def _prompt_interactive_checklist(sample_pdf: Path, exe_path: Path) -> tuple[list[dict], bool]:
    print("\n=== Canlı Windows Masaüstü UI ve Kurtarma Kontrolü ===")
    print(f"Örnek PDF: {sample_pdf}")
    if exe_path.is_file():
        print(f"Başlatılıyor: {exe_path}")
        try:
            subprocess.Popen([str(exe_path), str(sample_pdf)], cwd=str(exe_path.parent))
        except OSError as exc:
            print(f"[UYARI] EXE otomatik başlatılamadı ({exc}). Lütfen uygulamayı elle açın.")
    else:
        print(f"[BİLGİ] EXE bulunamadı ({exe_path}). Kaynak sürümü BASLAT.bat ile açıp örnek PDF'i yükleyin.")

    print("\nLütfen pencerede aşağıdaki adımları sırayla test edip her biri için E (Evet/Geçti) veya H (Hayır/Sorunlu) yazın:\n")
    items: list[dict] = []
    all_passed = True
    for idx, (key, label) in enumerate(INTERACTIVE_CHECKLIST, 1):
        while True:
            ans = input(f"  [{idx}/{len(INTERACTIVE_CHECKLIST)}] {label} [E/H]: ").strip().lower()
            if ans in {"e", "evet", "y", "yes"}:
                items.append({"key": key, "label": label, "status": "pass"})
                break
            if ans in {"h", "hayir", "hayır", "n", "no"}:
                note = input("      Sorun notu (isteğe bağlı): ").strip()
                items.append({"key": key, "label": label, "status": "fail", "note": note})
                all_passed = False
                break
            print("      Lütfen 'E' veya 'H' girin.")
    return items, all_passed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Quantoria live Windows desktop UI & recovery check")
    parser.add_argument("--root", default=str(Path(__file__).resolve().parents[1]))
    parser.add_argument("--automated-only", action="store_true")
    parser.add_argument("--output", default="")
    parser.add_argument("--exe", default="")
    args = parser.parse_args(argv)

    root = Path(args.root).resolve()
    exe_path = Path(args.exe).resolve() if args.exe else (root / "dist" / "QuantoriaPDFStudio" / "QuantoriaPDFStudio.exe")
    output_path = Path(args.output).resolve() if args.output else (root / "store" / "live_ui_recovery_report.json")

    auto_result = run_automated_checks(root, exe_path=exe_path)
    interactive_items: list[dict] = []
    interactive_passed = False

    if not args.automated_only:
        sample_pdf = Path(tempfile.gettempdir()) / "quantoria_live_check_sample.pdf"
        _create_sample_pdf(sample_pdf, pages=3, title="Quantoria Canlı Masaüstü Doğrulama")
        interactive_items, interactive_passed = _prompt_interactive_checklist(sample_pdf, exe_path)

    overall_passed = bool(auto_result["automated_passed"]) and (
        True if args.automated_only else bool(interactive_passed)
    )
    report = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "platform": platform.platform(),
        "mode": "automated_only" if args.automated_only else "live_interactive",
        "exe_path": str(exe_path),
        "automated_checks": auto_result["automated_checks"],
        "automated_passed": auto_result["automated_passed"],
        "interactive_checks": interactive_items,
        "interactive_passed": interactive_passed,
        "overall_passed": overall_passed,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nRapor yazıldı: {output_path}")
    print(f"automated_passed={report['automated_passed']} interactive_passed={report['interactive_passed']} overall_passed={report['overall_passed']}")

    if not args.automated_only and report["automated_passed"] and report["interactive_passed"]:
        print("\nCanlı doğrulama tamam! release_evidence.json dosyasını güncellemek için:")
        print(f'  store\\UPDATE_RELEASE_EVIDENCE.bat --ui-recovery-report "{output_path}"')

    return 0 if report["overall_passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
