import ast
import os
from pathlib import Path

import release_gate


def test_scan_prunes_virtual_environment_directories(tmp_path, monkeypatch):
    ignored = tmp_path / ".venv-cache"
    ignored.mkdir()
    (ignored / "unreadable.py").write_text("not valid python", encoding="utf-8")
    (tmp_path / "main.py").write_text("import fitz\n", encoding="utf-8")
    original_scandir = os.scandir

    def guarded_scandir(path):
        if Path(path) == ignored:
            raise AssertionError("excluded environments must not be traversed")
        return original_scandir(path)

    monkeypatch.setattr(release_gate.os, "scandir", guarded_scandir)
    imports, errors = release_gate.scan(tmp_path)

    assert imports == ["main.py"]
    assert errors == []


def test_pyinstaller_spec_excludes_agpl_optional_translation_packages():
    spec_path = Path(__file__).resolve().parents[1] / "QuantoriaPDFStudio.spec"
    tree = ast.parse(spec_path.read_text(encoding="utf-8"))
    excludes = None
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "Analysis":
            for kw in node.keywords:
                if kw.arg == "excludes":
                    excludes = ast.literal_eval(kw.value)
                    break
    assert isinstance(excludes, list)
    for pkg in ("argostranslate", "minisbd", "torch"):
        assert pkg in excludes, f"{pkg} must be excluded from commercial PyInstaller bundle"


def test_exe_manifest_declares_per_monitor_v2_dpi_and_as_invoker():
    import xml.etree.ElementTree as ET

    root_dir = Path(__file__).resolve().parents[1]
    manifest_path = root_dir / "assets" / "QuantoriaPDFStudio.exe.manifest"
    assert manifest_path.is_file()
    xml_root = ET.fromstring(manifest_path.read_text(encoding="utf-8"))
    exec_lvl = xml_root.find(".//{urn:schemas-microsoft-com:asm.v3}requestedExecutionLevel")
    assert exec_lvl is not None and exec_lvl.attrib.get("level") == "asInvoker"
    dpi = xml_root.find(".//{http://schemas.microsoft.com/SMI/2016/WindowsSettings}dpiAwareness")
    assert dpi is not None and "PerMonitorV2" in (dpi.text or "")

    spec_text = (root_dir / "QuantoriaPDFStudio.spec").read_text(encoding="utf-8")
    tree = ast.parse(spec_text)
    manifest_arg = None
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "EXE":
            for kw in node.keywords:
                if kw.arg == "manifest":
                    manifest_arg = ast.literal_eval(kw.value)
                    break
    assert manifest_arg == "assets/QuantoriaPDFStudio.exe.manifest"


def _copy_minimal_store_root(tmp_path: Path) -> Path:
    root_dir = Path(__file__).resolve().parents[1]
    store_dir = tmp_path / "store"
    store_dir.mkdir(parents=True, exist_ok=True)
    for fname in ("release_evidence.json",):
        (tmp_path / fname).write_text((root_dir / fname).read_text(encoding="utf-8"), encoding="utf-8")
    (store_dir / "privacy-policy.html").write_text(
        (root_dir / "store" / "privacy-policy.html").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    return tmp_path


def test_live_ui_recovery_automated_checks_pass_in_isolation(tmp_path):
    from store import live_ui_recovery_check

    result = live_ui_recovery_check.run_automated_checks(
        Path(__file__).resolve().parents[1],
        exe_path=tmp_path / "nonexistent.exe",
    )
    assert result["automated_passed"] is True
    checks = result["automated_checks"]
    assert checks["protected_replace_crash_recovery"]["status"] == "pass"
    assert checks["protected_replace_success_cleanup"]["status"] == "pass"
    assert checks["session_persistence_without_passwords"]["status"] == "pass"
    assert checks["packaged_exe_and_manifest"]["status"] == "skipped"


def test_update_release_evidence_rejects_placeholders_and_invalid_inputs(tmp_path):
    import json
    from store import update_release_evidence as ure

    sandbox = _copy_minimal_store_root(tmp_path)

    # 1. Invalid / missing-LICENSE AGPL repo URLs rejected
    assert ure.main(["--root", str(sandbox), "--skip-gate", "--agpl-repo-url", "TODO_URL"]) != 0
    assert ure.main(["--root", str(sandbox), "--skip-gate", "--agpl-repo-url", "http://github.com/example/repo"]) != 0
    assert ure.main(["--root", str(sandbox), "--skip-gate", "--agpl-repo-url", "https://github.com/quantoria/repo"]) != 0  # Missing LICENSE

    # 2. Non-HTTPS privacy URL rejected
    assert ure.main(["--root", str(sandbox), "--skip-gate", "--privacy-url", "http://quantoria.example.org/privacy"]) != 0

    # 3. Privacy URL rejected while placeholder remains in HTML
    html_file = sandbox / "store" / "privacy-policy.html"
    html_file.write_text(
        html_file.read_text(encoding="utf-8") + "\n<p>[REPLACE_WITH_PUBLISHER_SUPPORT_EMAIL]</p>",
        encoding="utf-8",
    )
    assert ure.main(["--root", str(sandbox), "--skip-gate", "--privacy-url", "https://quantoria.app/privacy"]) != 0

    # 4. Automated-only UI recovery report rejected
    auto_rep = sandbox / "auto_ui.json"
    auto_rep.write_text(json.dumps({"automated_passed": True, "interactive_passed": False}), encoding="utf-8")
    assert ure.main(["--root", str(sandbox), "--skip-gate", "--ui-recovery-report", str(auto_rep)]) != 0

    # 5. TEST_ONLY WACK XML rejected
    test_wack = sandbox / "wack_TEST_ONLY.xml"
    test_wack.write_text('<REPORT OVERALL_RESULT="PASS" APP_NAME="Quantoria.TestOnly" />', encoding="utf-8")
    assert ure.main(["--root", str(sandbox), "--skip-gate", "--release-wack-xml", str(test_wack)]) != 0

    meta_test_wack = sandbox / "release_wack.xml"
    meta_test_wack.write_text('<REPORT OVERALL_RESULT="PASS" APP_NAME="Quantoria.TestOnly" />', encoding="utf-8")
    assert ure.main(["--root", str(sandbox), "--skip-gate", "--release-wack-xml", str(meta_test_wack)]) != 0


def test_update_release_evidence_accepts_valid_agpl_and_store_inputs(tmp_path):
    import json
    from store import update_release_evidence as ure

    sandbox = _copy_minimal_store_root(tmp_path)
    (sandbox / "LICENSE").write_text(
        (Path(__file__).resolve().parents[1] / "LICENSE").read_text(encoding="utf-8"),
        encoding="utf-8",
    )

    # AGPL-3.0-or-later public source repo URL
    assert ure.main([
        "--root", str(sandbox), "--skip-gate",
        "--agpl-repo-url", "https://github.com/quantorialabs/quantoria-pdf-studio-pro",
    ]) == 0

    # Support email + HTTPS privacy policy URL
    assert ure.main([
        "--root", str(sandbox), "--skip-gate",
        "--support-email", "support@quantoria.app",
        "--privacy-url", "https://quantoria.app/privacy-policy.html",
    ]) == 0
    updated_html = (sandbox / "store" / "privacy-policy.html").read_text(encoding="utf-8")
    assert "[REPLACE_WITH_PUBLISHER_SUPPORT_EMAIL]" not in updated_html
    assert 'class="warn"' not in updated_html
    assert "support@quantoria.app" in updated_html

    # Partner Center Identity + Store purchase note
    assert ure.main([
        "--root", str(sandbox), "--skip-gate",
        "--identity-name", "Quantoria.PDFStudioPro",
        "--publisher", "CN=12345678-ABCD-1234-ABCD-1234567890AB",
        "--publisher-display-name", "Quantoria Yazilim",
        "--store-purchase-note", "Microsoft Store gizli test dagitiminda 15 gunluk deneme ve tam surum alimi dogrulandi.",
    ]) == 0

    # AI validation result path + heuristic excluded statement path
    ai_res = sandbox / "ai_res.json"
    ai_res.write_text(json.dumps({
        "threshold": 68,
        "groups": 6,
        "metrics": {"n": 20, "tp": 8, "fn": 2, "tn": 9, "fp": 1, "sensitivity": 0.8, "specificity": 0.9, "false_positive_rate": 0.1},
    }), encoding="utf-8")
    assert ure.main(["--root", str(sandbox), "--skip-gate", "--ai-validation-result", str(ai_res)]) == 0
    assert ure.main([
        "--root", str(sandbox), "--skip-gate",
        "--ai-excluded-statement", "v1.0 surumunde AI iz analizi yalnizca yerel sezgisel on inceleme aracidir.",
    ]) == 0

    # Live UI + recovery report (both automated and interactive true)
    ui_rep = sandbox / "live_ui.json"
    ui_rep.write_text(json.dumps({"automated_passed": True, "interactive_passed": True, "platform": "Windows-11"}), encoding="utf-8")
    assert ure.main(["--root", str(sandbox), "--skip-gate", "--ui-recovery-report", str(ui_rep)]) == 0

    # Release WACK XML (non-TEST_ONLY, OVERALL_RESULT="PASS")
    rel_wack = sandbox / "wack_release.xml"
    rel_wack.write_text('<REPORT OVERALL_RESULT="PASS" APP_NAME="Quantoria.PDFStudioPro" PUBLISHER_DISPLAY_NAME="Quantoria Yazilim" />', encoding="utf-8")
    assert ure.main(["--root", str(sandbox), "--skip-gate", "--release-wack-xml", str(rel_wack)]) == 0

    final_ev = json.loads((sandbox / "release_evidence.json").read_text(encoding="utf-8"))
    assert final_ev["chosen_distribution_strategy"] == "agpl_open_source"
    assert final_ev["pymupdf_distribution_basis"] == "agpl_compliant_distribution"
    assert "quantoria-pdf-studio-pro" in final_ev["dependency_license_review"]["evidence"]
    for key in (
        "dependency_license_review",
        "privacy_review",
        "partner_center_identity_and_privacy_url",
        "ai_validation_or_excluded",
        "windows_ui_and_recovery",
        "msix_purchase_trial_and_restore",
        "wack",
    ):
        assert final_ev[key]["status"] == "pass", f"{key} should be pass"


def test_new_store_release_guides_exist_and_clean_ip():
    import re

    root_dir = Path(__file__).resolve().parents[1]
    banned = re.compile(r"\b(adobe|acrobat|aatl|action\s+wizard|prepare\s+form)\b", re.IGNORECASE)
    for rel in (
        "LICENSE",
        "README.md",
        "store/GIZLILIK_YAYIN_REHBERI.md",
        "store/GIZLILIK_POLITIKASI_GOOGLE_SITES.md",
        "store/PARTNER_CENTER_SERTIFIKASYON_NOTLARI.md",
        "store/PARTNER_CENTER_GONDERIM_PAKETI.md",
        "store/AI_DOGRULAMA_REHBERI.md",
        "store/ai_validation_manifest_template.csv",
        "store/privacy-policy.html",
    ):
        p = root_dir / rel
        assert p.is_file(), f"Missing kit file: {rel}"
        assert not banned.search(p.read_text(encoding="utf-8")), f"Banned trademark term found in {rel}"


def test_privacy_policy_covers_all_8_app_languages():
    root_dir = Path(__file__).resolve().parents[1]
    html_text = (root_dir / "store" / "privacy-policy.html").read_text(encoding="utf-8")
    for tag in (
        'lang="en"',
        'lang="tr"',
        'lang="fr"',
        'lang="es"',
        'lang="zh-CN"',
        'lang="ja"',
        'lang="pt"',
        'lang="ar" dir="rtl"',
    ):
        assert tag in html_text, f"Missing privacy policy language section: {tag}"
    assert html_text.count("quantorialabs@gmail.com") == 8
    assert "[REPLACE_WITH_PUBLISHER_SUPPORT_EMAIL]" not in html_text

    gs_text = (root_dir / "store" / "GIZLILIK_POLITIKASI_GOOGLE_SITES.md").read_text(encoding="utf-8")
    assert gs_text.count("quantorialabs@gmail.com") >= 8
