"""Original Quantoria duotone vector section badges. SPDX-License-Identifier: CC0-1.0."""
from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

# Each entry: (light_bg_top, light_bg_bot, light_ink, dark_bg_top, dark_bg_bot, dark_ink, svg_paths)
ART = {
    "folder": (
        "#fff6de", "#fde4a8", "#a8660c",
        "#382d16", "#29200e", "#fbbf24",
        '<path fill="currentColor" fill-opacity="0.18" d="M6 10.5V8.5a1.5 1.5 0 0 1 1.5-1.5h5.2l2.3 2.5H24.5A1.5 1.5 0 0 1 26 11v12.5a1.5 1.5 0 0 1-1.5 1.5h-17A1.5 1.5 0 0 1 6 23.5Z"/>'
        '<path d="M6 12.5h20"/>',
    ),
    "document": (
        "#eef3ff", "#dce7ff", "#3558b8",
        "#1a2847", "#141f38", "#93c5fd",
        '<path fill="currentColor" fill-opacity="0.16" d="M10 6h8.5L23 10.5V25a1 1 0 0 1-1 1H10a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1Z"/>'
        '<path d="M18.5 6v4.5H23M12.5 15.5h7M12.5 19.5h7M12.5 23h4.5"/>',
    ),
    "pages": (
        "#e6f8f3", "#c8efe4", "#157a65",
        "#13332d", "#0e2622", "#5eead4",
        '<rect x="7" y="10" width="13" height="16" rx="2" fill="currentColor" fill-opacity="0.14"/>'
        '<rect x="12" y="6" width="13" height="16" rx="2" fill="currentColor" fill-opacity="0.20"/>'
        '<path d="M15.5 11.5h6M15.5 15.5h6"/>',
    ),
    "edit": (
        "#f3ecff", "#e2d4ff", "#6d3ec2",
        "#291c45", "#1f1536", "#c4b5fd",
        '<path fill="currentColor" fill-opacity="0.20" d="m8 21.5 11.5-11.5 4.5 4.5L12.5 26H8Z"/>'
        '<path d="m17 12.5 4.5 4.5M8 26h16.5"/>',
    ),
    "forms": (
        "#eaf4ff", "#cfe6ff", "#1d5fb8",
        "#172a47", "#112038", "#7dd3fc",
        '<rect x="6.5" y="7" width="19" height="18" rx="2.5" fill="currentColor" fill-opacity="0.15"/>'
        '<path d="M10.5 12h11M10.5 16.5h6"/>'
        '<rect x="10.5" y="19.5" width="4" height="3" rx="0.8"/>'
        '<path d="m17.5 21 1.5 1.5 3-3"/>',
    ),
    "annotations": (
        "#fff2e6", "#ffe0c2", "#b85616",
        "#382314", "#2b1a0e", "#fdba74",
        '<path fill="currentColor" fill-opacity="0.20" d="m7.5 20.5 10.5-12 5 4.5-10.5 12H7.5Z"/>'
        '<path d="M15.5 11.5 20.5 16M6.5 25.5h19"/>',
    ),
    "review": (
        "#edf2ff", "#d8e4ff", "#2e52b2",
        "#1b2747", "#141d36", "#93c5fd",
        '<circle cx="14.5" cy="14.5" r="7.5" fill="currentColor" fill-opacity="0.16"/>'
        '<path d="m20 20 5.5 5.5M11 12.5h7M11 16h4.5"/>',
    ),
    "security": (
        "#e6f7ef", "#c9eedd", "#157a55",
        "#133326", "#0e261c", "#6ee7b7",
        '<path fill="currentColor" fill-opacity="0.18" d="m16 5.5 9.5 3.5v6.8c0 5.8-9.5 10.7-9.5 10.7S6.5 21.6 6.5 15.8V9Z"/>'
        '<path d="m12 16 2.8 2.8 5.4-5.8"/>',
    ),
    "tools": (
        "#eeecff", "#dad5ff", "#5241bd",
        "#231e47", "#1a1638", "#a5b4fc",
        '<rect x="6.5" y="6.5" width="8" height="8" rx="2" fill="currentColor" fill-opacity="0.22"/>'
        '<rect x="17.5" y="6.5" width="8" height="8" rx="2"/>'
        '<rect x="6.5" y="17.5" width="8" height="8" rx="2"/>'
        '<rect x="17.5" y="17.5" width="8" height="8" rx="2" fill="currentColor" fill-opacity="0.22"/>',
    ),
    "view": (
        "#e8f4fd", "#cce7fb", "#19679e",
        "#142b3d", "#0f212e", "#7dd3fc",
        '<path fill="currentColor" fill-opacity="0.16" d="M5.5 16s4-6.5 10.5-6.5S26.5 16 26.5 16s-4 6.5-10.5 6.5S5.5 16 5.5 16Z"/>'
        '<circle cx="16" cy="16" r="3"/>',
    ),
    "speech": (
        "#fff1e8", "#ffdec7", "#b5551c",
        "#382216", "#29180f", "#fdba74",
        '<path fill="currentColor" fill-opacity="0.20" d="M6.5 13h4.5l5.5-4.5v15L11 19H6.5Z"/>'
        '<path d="M20.5 12a5.5 5.5 0 0 1 0 8M23.5 9a9.5 9.5 0 0 1 0 14"/>',
    ),
    "language": (
        "#e6f5fb", "#c9ebfa", "#187096",
        "#132c38", "#0e222b", "#67e8f9",
        '<circle cx="16" cy="16" r="9.5" fill="currentColor" fill-opacity="0.14"/>'
        '<ellipse cx="16" cy="16" rx="4.2" ry="9.5"/>'
        '<path d="M6.5 16h19M8.5 11.2h15M8.5 20.8h15"/>',
    ),
    "guide": (
        "#eaf3ff", "#cfe3ff", "#2762a6",
        "#172940", "#111f30", "#93c5fd",
        '<path fill="currentColor" fill-opacity="0.16" d="M16 9.5c-3-2-6.5-2-9.5-1v14c3-1 6.5-1 9.5 1 3-2 6.5-2 9.5-1v-14c-3-1-6.5-1-9.5 1Z"/>'
        '<path d="M16 9.5v14M9.5 13l3.5.7M9.5 17l3.5.7M19 13.7l3.5-.7M19 17.7l3.5-.7"/>',
    ),
    "settings": (
        "#eef1f7", "#dce2ee", "#495978",
        "#1e2636", "#161d29", "#cbd5e1",
        '<path d="M7 10.5h18M7 16h18M7 21.5h18"/>'
        '<circle cx="12" cy="10.5" r="2.3" fill="currentColor" fill-opacity="0.25"/>'
        '<circle cx="20.5" cy="16" r="2.3" fill="currentColor" fill-opacity="0.25"/>'
        '<circle cx="14" cy="21.5" r="2.3" fill="currentColor" fill-opacity="0.25"/>',
    ),
    "fullscreen": (
        "#edf2ff", "#d8e4ff", "#3558b8",
        "#1a2745", "#131d33", "#93c5fd",
        '<rect x="6.5" y="8" width="19" height="16" rx="2.5" fill="currentColor" fill-opacity="0.14"/>'
        '<path d="M10 13v-2.5h3M22 13v-2.5h-3M10 19v2.5h3M22 19v2.5h-3"/>',
    ),
    "identity": (
        "#f7ecfc", "#ecd4fa", "#7d3ca3",
        "#2e1b3b", "#22142b", "#d8b4fe",
        '<circle cx="16" cy="11.5" r="4.2" fill="currentColor" fill-opacity="0.20"/>'
        '<path fill="currentColor" fill-opacity="0.14" d="M8 25.5v-2a8 8 0 0 1 16 0v2Z"/>',
    ),
    "ai": (
        "#f2ecff", "#dfd1ff", "#6435c9",
        "#271b45", "#1d1433", "#c4b5fd",
        '<path fill="currentColor" fill-opacity="0.22" d="m14 6.5 1.8 4.8 4.7 1.7-4.7 1.7L14 19.5l-1.8-4.8L7.5 13l4.7-1.7Z"/>'
        '<path d="m22 17.5.9 2.3 2.3.9-2.3.9-.9 2.3-.9-2.3-2.3-.9 2.3-.9Z"/>',
    ),
    "compress": (
        "#e6f6fa", "#c6ecf7", "#14728f",
        "#132e38", "#0e2229", "#67e8f9",
        '<path d="M7 18h5v5M25 14h-5V9M12 18l-5.5 5.5M20 14l5.5-5.5"/>'
        '<rect x="13" y="13" width="6" height="6" rx="1.2" fill="currentColor" fill-opacity="0.22"/>',
    ),
    "compare": (
        "#edf2ff", "#d4e1ff", "#2b52b8",
        "#192747", "#131d36", "#93c5fd",
        '<rect x="6.5" y="7" width="8" height="18" rx="1.5" fill="currentColor" fill-opacity="0.16"/>'
        '<rect x="17.5" y="7" width="8" height="18" rx="1.5" fill="currentColor" fill-opacity="0.16"/>'
        '<path d="M9.5 12h2M9.5 16h2M20.5 12h2M20.5 19h2"/>',
    ),
    "ocr": (
        "#e8f8f5", "#c8efe7", "#137a67",
        "#12332c", "#0d2621", "#5eead4",
        '<path d="M6.5 11V7.5h3.5M22 7.5h3.5V11M6.5 21v3.5h3.5M22 24.5h3.5V21"/>'
        '<rect x="10.5" y="10.5" width="11" height="11" rx="1.5" fill="currentColor" fill-opacity="0.16"/>'
        '<path d="M12.5 14.5h7M12.5 18h5"/>',
    ),
    "measure": (
        "#e6f7f5", "#c7efe9", "#0f786c",
        "#12322f", "#0d2523", "#5eead4",
        '<path fill="currentColor" fill-opacity="0.16" d="M7 9.5h18v5H12v10H7Z"/>'
        '<path d="M12 9.5v2.5M16.5 9.5v2.5M21 9.5v2.5M7 18.5h2.5M7 22h2.5"/>',
    ),
    "table": (
        "#eaf7ed", "#cdeed6", "#187a3d",
        "#143320", "#0f2617", "#6ee7b7",
        '<rect x="6.5" y="8" width="19" height="16" rx="2" fill="currentColor" fill-opacity="0.15"/>'
        '<path d="M6.5 13h19M6.5 18.5h19M12.5 8v16M19 8v16"/>',
    ),
    "translate": (
        "#ebf3ff", "#d1e3ff", "#2557bd",
        "#172847", "#111f38", "#93c5fd",
        '<path d="M7.5 10.5h9M12 8.5v2M9.5 10.5c0 4 2.5 6.8 5.5 8M14.5 10.5c-.8 3.2-2.6 5.8-5.5 7.5"/>'
        '<path fill="currentColor" fill-opacity="0.18" d="m17.5 23.5 3.3-9 3.2 9Z"/>'
        '<path d="M18.5 21h4.6"/>',
    ),
    "certificate": (
        "#eef8f0", "#cff0d7", "#1c7842",
        "#143320", "#0f2618", "#86efac",
        '<circle cx="16" cy="13.5" r="6" fill="currentColor" fill-opacity="0.18"/>'
        '<path d="m13 18.5-1.5 7 4.5-2.2 4.5 2.2-1.5-7M13.5 13.5l1.7 1.7 3.3-3.5"/>',
    ),
    "watch": (
        "#eef0ff", "#d8deff", "#3c4bbd",
        "#1b2147", "#141936", "#a5b4fc",
        '<circle cx="16" cy="16" r="8.5" fill="currentColor" fill-opacity="0.15"/>'
        '<path d="M16 11.5v4.8l3.2 2M19.5 7.5l2.5 2M12.5 7.5 10 9.5"/>',
    ),
}

ALIASES = {
    # Menus, workspace tabs, preferences categories, tool categories
    "Dosya": "folder", "Belgeler ve genel": "folder",
    "Düzenle": "edit",
    "Sayfalar": "pages", "Sayfa görüntüleme": "pages",
    "Formlar ve imzalar": "forms", "Formlar": "forms",
    "Açıklamalar": "annotations",
    "İncele": "review",
    "Güvenlik": "security",
    "Araçlar": "tools",
    "Görünüm": "view",
    "Seslendirme": "speech", "Sesli okuma": "speech",
    "Dil": "language", "Dil / Language": "language",
    "Yardım": "guide",
    "Tam ekran": "fullscreen",
    "Yorum kimliği": "identity",
    "Tercihler": "settings",
    "Otomasyon": "watch",
    "Çeviri": "translate",
    # Methods used in Home Bento tiles, Tool Center & Inspector
    "open_file": "folder", "save_as": "folder",
    "create_pdf_dialog": "document", "create_from_images": "document", "export_txt": "document",
    "merge_files": "pages", "extract_selected": "pages", "split_document": "pages",
    "number_document": "pages", "organize_pages_dialog": "pages", "bates_headers_dialog": "pages",
    "page_engineering_dialog": "measure", "area_measure_dialog": "measure",
    "edit_word": "edit", "edit_text_block": "edit", "watermark_document": "edit",
    "add_vector_shape": "annotations", "insert_note": "annotations", "highlight_selection": "annotations",
    "audit_active": "security", "protect": "security", "security_center_dialog": "security",
    "sanitize_document_dialog": "security", "auto_redact_pii_dialog": "security", "redact_selection": "security",
    "show_certificates": "certificate", "preflight_pdfa_dialog": "certificate", "show_license": "certificate",
    "ai_assistant_dialog": "ai", "ai_trace_dialog": "ai",
    "compress_pdf_dialog": "compress",
    "compare_two": "compare",
    "ocr_document": "ocr",
    "auto_detect_forms_dialog": "forms", "fill_pdf_form": "forms", "batch_forms_dialog": "forms",
    "case_room_dialog": "review", "inspect_active": "review", "batch_search": "review",
    "document_translator_dialog": "translate", "bilingual_translate_dialog": "translate",
    "audio_briefing_dialog": "speech", "export_audiobook_dialog": "speech", "toggle_speech_bar": "speech",
    "table_extractor_dialog": "table",
    "watch_folder_dialog": "watch", "show_catalog": "watch",
    "show_action_wizard": "tools",
    "show_preferences": "settings",
    "show_help": "guide",
    "toggle_fullscreen": "fullscreen",
}

_CACHE = {}
_DARK_MODE = False


def set_section_icon_theme(dark: bool):
    global _DARK_MODE
    _DARK_MODE = bool(dark)


def section_svg(name, disabled=False, dark=None):
    name = ALIASES.get(name, name)
    entry = ART.get(name, ART["tools"])
    use_dark = _DARK_MODE if dark is None else bool(dark)
    if disabled:
        if use_dark:
            bg_top, bg_bot, ink = "#1e293b", "#172033", "#64748b"
        else:
            bg_top, bg_bot, ink = "#f1f4f9", "#e5eaf2", "#8995a8"
        paths = entry[6]
    elif use_dark:
        bg_top, bg_bot, ink, paths = entry[3], entry[4], entry[5], entry[6]
    else:
        bg_top, bg_bot, ink, paths = entry[0], entry[1], entry[2], entry[6]
    border_opacity = "0.34" if use_dark else "0.22"
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="32" height="32" viewBox="0 0 32 32">'
        '<defs><linearGradient id="qg" x1="0" y1="0" x2="0" y2="1">'
        f'<stop offset="0%" stop-color="{bg_top}"/>'
        f'<stop offset="100%" stop-color="{bg_bot}"/>'
        '</linearGradient></defs>'
        f'<rect x="1.5" y="1.5" width="29" height="29" rx="8" fill="url(#qg)" '
        f'stroke="{ink}" stroke-opacity="{border_opacity}" stroke-width="1"/>'
        f'<g stroke="{ink}" color="{ink}" fill="none" stroke-width="1.7" '
        f'stroke-linecap="round" stroke-linejoin="round">{paths}</g>'
        '</svg>'
    )


def _icon_ratios():
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    screen = app.primaryScreen() if app is not None else None
    if screen is not None and screen.devicePixelRatio() > 2.0:
        return (1, 2, 3)
    return (1, 2)


def section_icon(name):
    resolved = ALIASES.get(name, name)
    if resolved not in ART:
        resolved = "tools"
    ratios = _icon_ratios()
    cache_key = (resolved, _DARK_MODE, ratios)
    if cache_key not in _CACHE:
        icon = QIcon()
        for mode, disabled in ((QIcon.Mode.Normal, False), (QIcon.Mode.Disabled, True)):
            renderer = QSvgRenderer(QByteArray(section_svg(resolved, disabled=disabled, dark=_DARK_MODE).encode("utf-8")))
            for ratio in ratios:
                pixmap = QPixmap(32 * ratio, 32 * ratio)
                pixmap.fill(Qt.GlobalColor.transparent)
                painter = QPainter(pixmap)
                renderer.render(painter)
                painter.end()
                pixmap.setDevicePixelRatio(ratio)
                icon.addPixmap(pixmap, mode)
        _CACHE[cache_key] = icon
    return _CACHE[cache_key]
