"""Automated IP / trademark cleanliness & AGPL Phase 1 regression tests."""
from __future__ import annotations

import ast
from pathlib import Path
import re

import pytest

ROOT = Path(__file__).resolve().parent.parent

BANNED_BRAND_RE = re.compile(
    r"\b(adobe|acrobat|aatl|action\s+wizard|prepare\s+form)\b",
    re.IGNORECASE,
)

SHIPPED_CODE_AND_DOCS = [
    "main.py",
    "ui_document_tab.py",
    "ui_home.py",
    "ui_languages.py",
    "ui_theme.py",
    "original_icons.py",
    "tool_center.py",
    "niche_workflows.py",
    "help_center.py",
    "help_content.py",
    "help_english.py",
    "certificate_dialog.py",
    "action_wizard.py",
    "form_dialog.py",
    "page_placement.py",
    "pro_workspace_dialogs.py",
    "organize_pages_dialog.py",
    "studio_preferences.py",
    "preferences_dialog.py",
    "print_dialog.py",
    "studio_language_catalog.py",
    "language_catalog_extra.py",
    "language_catalog_global.py",
    "signature_vault.py",
    "workspace_tools_dialogs.py",
    "visual_diff.py",
    "document_insights.py",
    "README.md",
    "OZELLIK_KAPSAMI.md",
    "GLOBAL_GO_TO_MARKET.md",
    "store/STORE_METINLERI_TR.md",
    "demo_paket/SUNUM_REHBERI.md",
]

AGPL_FREE_PHASE1_MODULES = [
    "visual_diff.py",
    "document_insights.py",
    "page_placement.py",
    "signature_vault.py",
    "workspace_tools_dialogs.py",
]


def test_no_third_party_adobe_trademarks_in_shipped_files():
    violations = []
    for rel in SHIPPED_CODE_AND_DOCS:
        p = ROOT / rel
        assert p.is_file(), f"Missing expected file: {rel}"
        text = p.read_text(encoding="utf-8")
        for idx, line in enumerate(text.splitlines(), 1):
            if BANNED_BRAND_RE.search(line):
                violations.append(f"{rel}:{idx}: {line.strip()}")
    assert not violations, "Banned third-party brand references found:\n" + "\n".join(violations)
    assert not (ROOT / "ADOBE_OZELLIK_KAPSAMI.md").exists()


def test_iso_technical_xmp_and_forensic_detector_intact():
    ent = (ROOT / "enterprise_tools.py").read_text(encoding="utf-8")
    assert 'xmlns:x="adobe:ns:meta/"' in ent
    det = (ROOT / "ai_detector.py").read_text(encoding="utf-8")
    assert r"adobe\s*firefly" in det


def test_no_acroform_brand_term_in_user_facing_catalogs():
    ui_files = [
        "tool_center.py",
        "niche_workflows.py",
        "language_catalog_global.py",
        "language_catalog_extra.py",
        "form_dialog.py",
        "OZELLIK_KAPSAMI.md",
    ]
    hits = []
    for rel in ui_files:
        text = (ROOT / rel).read_text(encoding="utf-8")
        for idx, line in enumerate(text.splitlines(), 1):
            if "acroform" in line.lower():
                hits.append(f"{rel}:{idx}: {line.strip()}")
    assert not hits, "User-facing AcroForm references remain:\n" + "\n".join(hits)


def test_help_center_contains_independence_and_trademark_article():
    from help_content import ARTICLES
    from help_english import ARTICLES_EN

    tr_keys = {a.key: a for a in ARTICLES}
    assert "legal" in tr_keys
    assert "ISO 32000" in tr_keys["legal"].body
    assert "legal" in ARTICLES_EN
    assert "ISO 32000" in ARTICLES_EN["legal"][1]


@pytest.mark.parametrize("rel", AGPL_FREE_PHASE1_MODULES)
def test_agpl_phase1_modules_do_not_import_fitz(rel: str):
    tree = ast.parse((ROOT / rel).read_text(encoding="utf-8"))
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    assert "fitz" not in imported and "pymupdf" not in imported


def test_licensing_notices_spec_bundling_and_dead_modules_cleaned():
    agpl_license = ROOT / "LICENSE"
    notices = ROOT / "THIRD_PARTY_NOTICES.txt"
    icons_lic = ROOT / "ICONS_LICENSE.md"
    assert agpl_license.is_file() and "GNU AFFERO GENERAL PUBLIC LICENSE" in agpl_license.read_text(encoding="utf-8")
    assert notices.is_file() and "LGPL-3.0" in notices.read_text(encoding="utf-8") and "AGPL-3.0" in notices.read_text(encoding="utf-8")
    assert icons_lic.is_file() and "ui_theme.py" in icons_lic.read_text(encoding="utf-8")

    spec_txt = (ROOT / "QuantoriaPDFStudio.spec").read_text(encoding="utf-8")
    assert "LICENSE" in spec_txt
    assert "THIRD_PARTY_NOTICES.txt" in spec_txt
    assert "ICONS_LICENSE.md" in spec_txt
    assert "signature_vault" in spec_txt
    assert "workspace_tools_dialogs" in spec_txt

    assert not (ROOT / "modules").exists()
    form_eng = (ROOT / "form_engine.py").read_text(encoding="utf-8")
    assert "acroform" not in form_eng.lower()
