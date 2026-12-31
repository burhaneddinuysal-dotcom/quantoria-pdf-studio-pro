"""Modern Studio dialogs: Command Palette (Ctrl+Shift+P) and 1-Click Niche Playbooks."""
from __future__ import annotations

from pathlib import Path
import re

import fitz
from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtWidgets import (
    QDialog, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QMessageBox, QPushButton, QVBoxLayout,
)

from niche_workflows import NICHE_PROFILES, PLAYBOOKS, export_playbook_report, run_playbook
from tool_center import TOOLS
from ui_languages import tr
from ui_theme import DARK_STYLE, STYLE, command_icon


_TR_FOLD = str.maketrans({
    "ç": "c", "Ç": "c",
    "ğ": "g", "Ğ": "g",
    "ı": "i", "İ": "i", "I": "i",
    "ö": "o", "Ö": "o",
    "ş": "s", "Ş": "s",
    "ü": "u", "Ü": "u",
})


def _fold_tr(text: str) -> str:
    return text.translate(_TR_FOLD).casefold()


_TOOL_ALIASES: dict[str, str] = {
    "table_extractor": "apa apa7 tablo cikarici excel xlsx csv json akademik cizgili",
    "compress": "uyap 5mb mb kucult sikistir boyut compress space audit",
    "certificates": "imza dijital imza pades sertifika pfx p12 dogrula guven",
    "sign": "gorsel imza imzala png el yazisi",
    "document_translate": "cevir tercume translate dokuman belge 18 dil",
    "bilingual_pdf": "cevir tercume cift dilli bilingual ayna pdf",
    "pii_redact": "karart redaksiyon kvkk tckn iban telefon gizlilik pii",
    "redact": "karart redaksiyon kalici sil",
    "speech": "sesli oku tts seslendir dinle",
    "audio_briefing": "sesli ozet brifing mp3",
    "audiobook": "sesli kitap audiobook mp3 wav",
    "ocr": "ocr tara metin tanima taranmis",
    "merge": "birlestir merge ekle",
    "organize_pages": "sayfa duzenle sirala dondur sil organizator",
    "encrypt": "sifre parola kilitle aes koru",
    "security_center": "guvenlik izin parola kisitla",
    "case_room": "vaka odasi coklu pdf soru cevap",
    "ai_trace": "yapay zeka ai iz kontrol akademik",
    "highlight_ai": "yapay zeka ai sariya boya",
    "split_view": "bolunmus gorunum yan yana split",
    "preflight": "preflight pdf/a arsiv denetim",
    "sanitize_ship": "paylasima hazirla temizle kvkk metadata",
    "citation": "apa apa7 alinti kaynakca bibtex ris atif cite doi crossref reference",
    "workspaces": "calisma oturumu oturum sekme grubu tab group workspace tez dava proje",
}


class CommandPaletteDialog(QDialog):
    """Spotlight-style quick command launcher across tools, playbooks, niche modes, recent PDFs, and bookmarks."""

    _RECENT_TITLES: list[str] = []

    def __init__(self, owner, parent=None):
        super().__init__(parent or owner)
        self.owner = owner
        self.setObjectName("commandPalette")
        self.setWindowTitle("Quantoria • Komut Paleti")
        is_dark = bool(getattr(owner, "dark_mode", False))
        self.setStyleSheet(DARK_STYLE if is_dark else STYLE)
        self.resize(680, 500)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 14)
        layout.setSpacing(10)

        self.search_input = QLineEdit()
        self.search_input.setObjectName("paletteInput")
        self.search_input.setPlaceholderText(
            tr("Komut, araç, iş akışı veya belge ara… (apa, tablo, çevir, uyap, imza) • Esc: Kapat")
        )
        self.search_input.setClearButtonEnabled(True)
        self.search_input.installEventFilter(self)
        self.search_input.textChanged.connect(self.filter_items)
        layout.addWidget(self.search_input)

        self.list_widget = QListWidget()
        self.list_widget.setObjectName("paletteList")
        self.list_widget.setProperty("interfaceUserItems", True)
        self.list_widget.setWordWrap(True)
        self.list_widget.itemActivated.connect(lambda _it: self.execute_selected())
        layout.addWidget(self.list_widget, 1)

        footer = QHBoxLayout()
        self.status_lbl = QLabel()
        self.status_lbl.setObjectName("muted")
        footer.addWidget(self.status_lbl)
        footer.addStretch()
        hint_lbl = QLabel("↑↓ Seç  •  Enter Çalıştır  •  Esc Kapat")
        hint_lbl.setObjectName("muted")
        footer.addWidget(hint_lbl)
        layout.addLayout(footer)

        self.entries: list[dict] = []
        self._build_entries()
        self.filter_items("")
        self.search_input.setFocus()

    def _build_entries(self):
        current_tab = self.owner.current() if hasattr(self.owner, "current") else None

        # 0. Quick Workspace Actions
        if hasattr(self.owner, "toggle_dark_theme"):
            self._add_entry(
                title=f"[{tr('Hızlı Eylem')}]  {tr('Karanlık / Açık Tema')}",
                subtitle=tr("Arayüz temasını anında değiştir"),
                icon_key="moon" if not getattr(self.owner, "dark_mode", False) else "sun",
                raw_title="Karanlık Açık Tema",
                aliases="karanlik acik dark light tema gece gunduz gorunum",
                extra_terms="theme mode",
                callback=lambda: self.owner.toggle_dark_theme(),
            )
        if hasattr(self.owner, "toggle_facing_mode"):
            self._add_entry(
                title=f"[{tr('Hızlı Eylem')}]  {tr('Yan Yana (2 Sayfa) Görünüm')}",
                subtitle=tr("Belgeleri çift sayfa kitap görünümünde aç / kapat"),
                icon_key="view",
                raw_title="Yan Yana 2 Sayfa Görünüm",
                aliases="facing yan yana iki sayfa kitap gorunum",
                extra_terms="two page spread",
                callback=lambda: self.owner.toggle_facing_mode(),
            )
        if hasattr(self.owner, "toggle_smart_column_selection"):
            self._add_entry(
                title=f"[{tr('Hızlı Eylem')}]  {tr('Sütun düzenine göre metin seç')}",
                subtitle=tr("İkili ve çok sütunlu PDF sayfalarında metni sütun okuma sırasına göre seçin"),
                icon_key="text",
                raw_title="Sütun düzenine göre metin seç",
                aliases="sutun kolon ikili cok sutunlu metin sec column",
                extra_terms="smart column selection",
                callback=lambda: self.owner.toggle_smart_column_selection(),
            )
        if hasattr(self.owner, "toggle_focus_mode"):
            self._add_entry(
                title=f"[{tr('Hızlı Eylem')}]  {tr('Odak okuma modu')}",
                subtitle=tr("Üst araç çubuklarını gizleyerek yalnızca belgeye odaklanın (Ctrl+Shift+M)"),
                icon_key="fit_page",
                raw_title="Odak okuma modu",
                aliases="odak okuma modu focus reading zen sade",
                extra_terms="focus mode",
                callback=lambda: self.owner.toggle_focus_mode(),
            )
        if hasattr(self.owner, "prompt_command_dialog"):
            self._add_entry(
                title=f"[{tr('Hızlı Eylem')}]  {tr('Doğal Dil Komut Asistanı…')}",
                subtitle=tr("%100 Yerel • Buluta veri gönderilmez"),
                icon_key="sparkles",
                raw_title="Doğal Dil Komut Asistanı",
                aliases="dogal dil komut asistan prompt ai yerel ctrl+j",
                extra_terms="natural language command",
                callback=lambda: self.owner.prompt_command_dialog(),
            )
        if hasattr(self.owner, "toggle_ink_draw_mode"):
            self._add_entry(
                title=f"[{tr('Hızlı Eylem')}]  {tr('Serbest çizim kalemi')}",
                subtitle=tr("Sayfa üzerinde serbest elle çizim yapın (Ctrl+Shift+D)"),
                icon_key="edit",
                raw_title="Serbest çizim kalemi",
                aliases="serbest cizim kalem ink draw freehand",
                extra_terms="ink annotation",
                callback=lambda: self.owner.toggle_ink_draw_mode(),
            )
        if hasattr(self.owner, "colorize_pdf_dialog"):
            self._add_entry(
                title=f"[{tr('Hızlı Eylem')}]  {tr('Renk dönüşümü (Gri / Mürekkep Tasarrufu)…')}",
                subtitle=tr("Renkleri baskı veya arşiv için dönüştürür; orijinal dosya korunur."),
                icon_key="clean",
                raw_title="Renk dönüşümü Gri Mürekkep Tasarrufu",
                aliases="gri tonlama murekkep tasarruf renk siyah beyaz sepya grayscale ink saver",
                extra_terms="colorize pdf",
                callback=lambda: self.owner.colorize_pdf_dialog(),
            )
        if hasattr(self.owner, "qr_stamp_dialog"):
            self._add_entry(
                title=f"[{tr('Hızlı Eylem')}]  {tr('QR kod / Doğrulama damgası ekle…')}",
                subtitle=tr("SHA-256 Doğrulama Kodu Üret"),
                icon_key="stamp",
                raw_title="QR kod Doğrulama damgası",
                aliases="qr karekod sha256 dogrulama damga stamp",
                extra_terms="qr verification stamp",
                callback=lambda: self.owner.qr_stamp_dialog(),
            )
        if hasattr(self.owner, "accessibility_audit_dialog"):
            self._add_entry(
                title=f"[{tr('Hızlı Eylem')}]  {tr('Erişilebilirlik denetimi (PDF/UA)…')}",
                subtitle=tr("Güvenli Kopyada Otomatik İyileştirme"),
                icon_key="check_badge",
                raw_title="Erişilebilirlik denetimi PDF/UA",
                aliases="erisilebilirlik pdf/ua wcag ekran okuyucu accessibility",
                extra_terms="accessibility audit",
                callback=lambda: self.owner.accessibility_audit_dialog(),
            )
        if hasattr(self.owner, "quick_translate_selection"):
            self._add_entry(
                title=f"[{tr('Hızlı Eylem')}]  {tr('Seçili Metni Anında Çevir')}",
                subtitle=tr("Seçilen metni hızlı çeviri kartında aç (18 dil)"),
                icon_key="text",
                raw_title="Seçili Metni Anında Çevir",
                aliases="cevir translate anlik hizli secim popover tercume",
                extra_terms="instant translation",
                callback=lambda: self.owner.quick_translate_selection(),
            )
        if hasattr(self.owner, "copy_selection_as_quote"):
            self._add_entry(
                title=f"[{tr('Hızlı Eylem')}]  {tr('Alıntı Olarak Kopyala (APA 7)')}",
                subtitle=tr('Seçili metni "..." (Yazar, Yıl, s. X) biçiminde kopyala'),
                icon_key="quote",
                raw_title="Alıntı Olarak Kopyala (APA 7)",
                aliases="alinti quote apa apa7 atif kopyala cite sayfa",
                extra_terms="in-text citation",
                callback=lambda: self.owner.copy_selection_as_quote(),
            )
        if hasattr(self.owner, "save_workspace_dialog"):
            self._add_entry(
                title=f"[{tr('Hızlı Eylem')}]  {tr('Çalışma Oturumu Olarak Kaydet')}",
                subtitle=tr("Açık tüm PDF sekmelerini kaldığı sayfalarla grupla ve kaydet"),
                icon_key="workspaces",
                raw_title="Çalışma Oturumu Olarak Kaydet",
                aliases="calisma oturumu kaydet sekme grubu workspace tez dava proje",
                extra_terms="save tab group",
                callback=lambda: self.owner.save_workspace_dialog(),
            )
        if current_tab is not None and hasattr(current_tab, "fit_width"):
            self._add_entry(
                title=f"[{tr('Hızlı Eylem')}]  {tr('Genişliğe Sığdır')}",
                subtitle=tr("Aktif PDF sayfasını pencere genişliğine sığdır"),
                icon_key="view",
                raw_title="Genişliğe Sığdır",
                aliases="genislige sigdir fit width zoom yakinlastir",
                extra_terms="",
                callback=lambda tab=current_tab: (tab.fit_width(), self.owner.refresh()),
            )
            self._add_entry(
                title=f"[{tr('Hızlı Eylem')}]  {tr('Sayfaya Sığdır')}",
                subtitle=tr("Aktif PDF sayfasının tamamını ekrana sığdır"),
                icon_key="view",
                raw_title="Sayfaya Sığdır",
                aliases="sayfaya sigdir fit page zoom tam sayfa",
                extra_terms="",
                callback=lambda tab=current_tab: (tab.fit_page(), self.owner.refresh()),
            )

        # 1. Playbooks
        if hasattr(self.owner, "set_page_appearance"):
            for key, label, alias in (
                ("normal", "Okuma Modu: Normal Sayfa", "okuma modu normal beyaz sayfa"),
                ("sepia", "Okuma Modu: Sepya (Sıcak Kağıt)", "okuma modu sepya sepia sicak kagit goz"),
                ("night", "Okuma Modu: Akıllı Gece Okuma", "okuma modu gece night karanlik sayfa goz"),
            ):
                self._add_entry(
                    title=f"[{tr('Hızlı Eylem')}]  {tr(label)}",
                    subtitle=tr("PDF kağıdının kendisini göz yormayan renklere çevir"),
                    icon_key="view",
                    raw_title=label,
                    aliases=alias,
                    extra_terms="reading mode",
                    callback=lambda k=key: self.owner.set_page_appearance(k),
                )
        if hasattr(self.owner, "toggle_split_orientation"):
            for label, sub, alias, method in (
                ("Bölünmüş Görünüm: Yan Yana / Alt Alta", "Bölmeleri yatay veya dikey diz", "bolunmus split yan yana alt alta dikey yatay", "toggle_split_orientation"),
                ("Bölünmüş Görünüm: Kaydırmayı Eşitle", "İki bölmeyi birlikte kaydır", "bolunmus split kaydirma esitle senkron sync", "toggle_split_sync"),
                ("Bölünmüş Görünüm: Başka PDF Aç", "Yan bölmede farklı bir PDF aç", "bolunmus split baska pdf iki belge", "open_split_with_file"),
            ):
                self._add_entry(
                    title=f"[{tr('Hızlı Eylem')}]  {tr(label)}",
                    subtitle=tr(sub),
                    icon_key="split_view",
                    raw_title=label,
                    aliases=alias,
                    extra_terms="",
                    callback=lambda m=method: getattr(self.owner, m)(),
                )

        # 1. Playbooks
        for pb in PLAYBOOKS.values():
            title = f"[{tr('İş Akışı')}]  {tr(pb.title)}"
            sub = tr(pb.description)
            self._add_entry(
                title=title,
                subtitle=sub,
                icon_key="workflow",
                raw_title=tr(pb.title),
                aliases=f"{pb.key} playbook akis workflow",
                extra_terms=f"{pb.title} {pb.description}",
                callback=lambda k=pb.key: self.owner.open_playbook_dialog(playbook_key=k),
            )

        # 2. Niche Profiles
        niche_icons = {
            "general": "show_tool_center",
            "legal": "niche_legal",
            "academic": "niche_academic",
            "technical": "niche_technical",
        }
        for prof in NICHE_PROFILES.values():
            title = f"[{tr('Uzmanlık Modu')}]  {tr(prof.label)}"
            sub = tr(prof.subtitle)
            self._add_entry(
                title=title,
                subtitle=sub,
                icon_key=niche_icons.get(prof.key, "command"),
                raw_title=tr(prof.label),
                aliases=f"{prof.key} profil mod niche uzmanlik",
                extra_terms=f"{prof.label} {prof.subtitle}",
                callback=lambda k=prof.key: self.owner.set_niche_profile(k),
            )

        # 3. All Tool Center tools
        for tool in TOOLS:
            t_title = tr(tool.title)
            t_desc = tr(tool.description)
            t_cat = tr(tool.category)
            aliases = _TOOL_ALIASES.get(tool.key, "")
            self._add_entry(
                title=f"[{tr('Araç')}]  {t_title}",
                subtitle=f"{t_cat} — {t_desc}",
                icon_key=tool.method,
                raw_title=t_title,
                aliases=f"{tool.key} {aliases}",
                extra_terms=f"{tool.title} {tool.description} {tool.category}",
                callback=lambda m=tool.method, a=tool.args: getattr(self.owner, m)(*a),
            )

        # 4. Recent PDFs
        store = getattr(self.owner, "preference_store", None)
        if store is not None:
            for path in store.recent_files()[:10]:
                p = Path(path)
                prog = store.reading_progress(path) if hasattr(store, "reading_progress") else None
                prog_str = (
                    f"  •  S.{prog['page'] + 1}/{prog['page_count']} (%{prog['percent']})"
                    if prog is not None else ""
                )
                self._add_entry(
                    title=f"[{tr('Son Belge')}]  {p.name}",
                    subtitle=f"{p.parent}{prog_str}",
                    icon_key="open_file",
                    raw_title=p.name,
                    aliases="recent son dosya belge",
                    extra_terms=f"{p.name} {prog_str}",
                    callback=lambda target=path: self.owner.open_path(target),
                )

        # 4.5 Saved Workspaces (Tab Groups)
        if store is not None and hasattr(store, "list_workspaces") and hasattr(self.owner, "open_workspace"):
            for ws in store.list_workspaces()[:12]:
                self._add_entry(
                    title=f"[{tr('Çalışma Oturumu')}]  {ws['name']}",
                    subtitle=f"{len(ws['tabs'])} PDF — " + ", ".join(Path(t["path"]).name for t in ws["tabs"][:3]),
                    icon_key="workspaces",
                    raw_title=ws["name"],
                    aliases="calisma oturumu sekme grubu workspace tab group",
                    extra_terms=ws["name"],
                    callback=lambda wid=ws["id"]: self.owner.open_workspace(wid),
                )

        # 5. Active document bookmarks
        if current_tab is not None and getattr(current_tab, "path", None):
            try:
                with fitz.open(current_tab.path) as doc:
                    if doc.needs_pass and getattr(current_tab, "password", None):
                        doc.authenticate(current_tab.password)
                    for _lvl, bm_title, page in doc.get_toc(simple=True)[:30]:
                        if page >= 1:
                            self._add_entry(
                                title=f"[{tr('Yer İmi')}]  {bm_title}  ({page})",
                                subtitle=f"{Path(current_tab.path).name} — {tr(f'Sayfa {page}')}",
                                icon_key="edit_bookmarks_dialog",
                                raw_title=bm_title,
                                aliases=f"yer imi bookmark sayfa {page}",
                                extra_terms=f"{bm_title}",
                                callback=lambda tab=current_tab, pg=int(page) - 1: (
                                    self.owner.tabs.setCurrentWidget(tab),
                                    tab.goto(pg),
                                ),
                            )
            except Exception:
                pass

    def _add_entry(
        self,
        *,
        title: str,
        subtitle: str,
        icon_key: str,
        extra_terms: str,
        callback,
        raw_title: str = "",
        aliases: str = "",
    ):
        folded_raw = _fold_tr(raw_title or title)
        folded_aliases = _fold_tr(aliases)
        raw_tokens = re.findall(r"[a-z0-9]+", folded_raw)
        alias_tokens = re.findall(r"[a-z0-9]+", folded_aliases)
        search_blob = _fold_tr(f"{title} {subtitle} {aliases} {extra_terms}")
        self.entries.append({
            "title": title,
            "subtitle": subtitle,
            "icon_key": icon_key,
            "folded_raw": folded_raw,
            "folded_aliases": folded_aliases,
            "raw_tokens": raw_tokens,
            "alias_tokens": alias_tokens,
            "search_text": search_blob,
            "callback": callback,
        })

    def filter_items(self, query: str) -> int:
        self.list_widget.clear()
        folded_q = _fold_tr(query).strip()
        terms = [t for t in folded_q.split() if t]
        matches: list[tuple[tuple[int, int, int], dict]] = []
        for idx, e in enumerate(self.entries):
            if not all(term in e["search_text"] for term in terms):
                continue
            raw_t = e["folded_raw"]
            al_t = e["folded_aliases"]
            raw_toks = e["raw_tokens"]
            al_toks = e["alias_tokens"]
            if not terms:
                rank = 4
            elif raw_t.startswith(folded_q) or (raw_toks and raw_toks[0].startswith(terms[0])):
                rank = 0
            elif all(any(tok.startswith(term) for tok in raw_toks) for term in terms):
                rank = 1
            elif all(any(tok.startswith(term) for tok in (raw_toks + al_toks)) for term in terms):
                rank = 2
            elif all(term in raw_t for term in terms) or all(term in al_t for term in terms):
                rank = 3
            else:
                rank = 4
            try:
                mru = self._RECENT_TITLES.index(e["title"])
            except ValueError:
                mru = 999
            matches.append(((rank, mru, idx), e))

        matches.sort(key=lambda pair: pair[0])
        for _score, entry in matches:
            item = QListWidgetItem(command_icon(entry["icon_key"]), f"{entry['title']}\n{entry['subtitle']}")
            item.setData(Qt.ItemDataRole.UserRole, entry["callback"])
            item.setData(Qt.ItemDataRole.UserRole + 1, entry["title"])
            self.list_widget.addItem(item)
        if matches:
            self.list_widget.setCurrentRow(0)
        self.status_lbl.setText(tr(f"{len(matches)} komut bulundu"))
        return len(matches)

    def trigger_row(self, row: int) -> bool:
        if not 0 <= row < self.list_widget.count():
            return False
        item = self.list_widget.item(row)
        cb = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
        if not callable(cb):
            return False
        title = item.data(Qt.ItemDataRole.UserRole + 1)
        if isinstance(title, str) and title:
            recent = [title] + [t for t in self._RECENT_TITLES if t != title]
            CommandPaletteDialog._RECENT_TITLES = recent[:12]
        self.accept()
        QTimer.singleShot(0, cb)
        return True

    def execute_selected(self) -> bool:
        return self.trigger_row(self.list_widget.currentRow())

    def eventFilter(self, obj, event):
        if obj is self.search_input and event.type() == QEvent.Type.KeyPress:
            key = event.key()
            if key == Qt.Key.Key_Down:
                row = min(self.list_widget.count() - 1, self.list_widget.currentRow() + 1)
                if row >= 0:
                    self.list_widget.setCurrentRow(row)
                return True
            if key == Qt.Key.Key_Up:
                row = max(0, self.list_widget.currentRow() - 1)
                if self.list_widget.count() > 0:
                    self.list_widget.setCurrentRow(row)
                return True
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self.execute_selected()
                return True
        return super().eventFilter(obj, event)


class PlaybookDialog(QDialog):
    """Guided 1-click niche Playbook runner with KPI strip, findings, follow-up actions, and MD/JSON export."""

    _SEV_LABELS = {
        "high": "YÜKSEK",
        "medium": "ORTA",
        "low": "DÜŞÜK",
        "info": "BİLGİ",
    }

    def __init__(
        self,
        owner,
        initial_key: str | None = None,
        source: str | None = None,
        password: str | None = None,
        parent=None,
    ):
        super().__init__(parent or owner)
        self.owner = owner
        self.source = source
        self.password = password
        self.current_key = initial_key if initial_key in PLAYBOOKS else "contract_audit"
        self.last_result: dict | None = None

        self.setWindowTitle("Quantoria • Tek Tıkla Niş İş Akışları (Playbook)")
        is_dark = bool(getattr(owner, "dark_mode", False))
        self.setStyleSheet(DARK_STYLE if is_dark else STYLE)
        self.resize(960, 690)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)

        # Top Playbook selector row
        pb_row = QHBoxLayout()
        pb_row.setSpacing(8)
        self.playbook_buttons: dict[str, QPushButton] = {}
        for key, spec in PLAYBOOKS.items():
            btn = QPushButton(tr(spec.button_label))
            btn.setToolTip(tr(spec.description))
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _c=False, k=key: self.select_playbook(k))
            self.playbook_buttons[key] = btn
            pb_row.addWidget(btn)
        layout.addLayout(pb_row)

        # Active file bar
        file_bar = QHBoxLayout()
        self.file_lbl = QLabel()
        self.file_lbl.setObjectName("muted")
        file_bar.addWidget(self.file_lbl, 1)
        pick_btn = QPushButton("Belge Seç…")
        pick_btn.setObjectName("secondary")
        pick_btn.clicked.connect(self._choose_file)
        file_bar.addWidget(pick_btn)
        self.run_btn = QPushButton("Analizi Çalıştır")
        self.run_btn.setIcon(command_icon("workflow", color="#ffffff"))
        self.run_btn.clicked.connect(self.run_current)
        file_bar.addWidget(self.run_btn)
        layout.addLayout(file_bar)

        # 4-card KPI strip
        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(10)
        self.kpi_cards: list[tuple[QLabel, QLabel]] = []
        for _ in range(4):
            card = QFrame()
            card.setObjectName("kpiCard")
            cl = QVBoxLayout(card)
            cl.setContentsMargins(14, 12, 14, 12)
            cl.setSpacing(4)
            val_lbl = QLabel("—")
            val_lbl.setObjectName("kpiValue")
            cap_lbl = QLabel("—")
            cap_lbl.setObjectName("kpiLabel")
            cl.addWidget(val_lbl)
            cl.addWidget(cap_lbl)
            kpi_row.addWidget(card, 1)
            self.kpi_cards.append((val_lbl, cap_lbl))
        layout.addLayout(kpi_row)

        self.verdict_lbl = QLabel("Analiz için bir PDF seçip 'Analizi Çalıştır' düğmesine tıklayın.")
        self.verdict_lbl.setObjectName("section")
        self.verdict_lbl.setWordWrap(True)
        layout.addWidget(self.verdict_lbl)

        self.findings_list = QListWidget()
        self.findings_list.setProperty("interfaceUserItems", True)
        self.findings_list.setWordWrap(True)
        layout.addWidget(self.findings_list, 1)

        actions_hdr = QLabel("Önerilen Sonraki Adımlar")
        actions_hdr.setObjectName("muted")
        layout.addWidget(actions_hdr)

        self.actions_container = QHBoxLayout()
        self.actions_container.setSpacing(8)
        layout.addLayout(self.actions_container)

        bottom = QHBoxLayout()
        self.export_btn = QPushButton("Raporu Kaydet (MD/JSON)…")
        self.export_btn.setObjectName("secondary")
        self.export_btn.setEnabled(False)
        self.export_btn.clicked.connect(self._export_report)
        bottom.addWidget(self.export_btn)
        bottom.addStretch()
        close_btn = QPushButton("Kapat")
        close_btn.clicked.connect(self.accept)
        bottom.addWidget(close_btn)
        layout.addLayout(bottom)

        self._sync_header()
        if self.source:
            self.run_current()

    def _sync_header(self):
        for key, btn in self.playbook_buttons.items():
            btn.setObjectName("" if key == self.current_key else "secondary")
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        if self.source:
            self.file_lbl.setText(f"{tr('Hedef PDF: ')}{Path(self.source).name}   —   {tr(PLAYBOOKS[self.current_key].title)}")
        else:
            self.file_lbl.setText(f"{tr('Hedef PDF seçilmedi   —   ')}{tr(PLAYBOOKS[self.current_key].title)}")
        self.run_btn.setEnabled(bool(self.source))

    def select_playbook(self, key: str):
        if key not in PLAYBOOKS:
            return
        self.current_key = key
        self._sync_header()
        if self.source:
            self.run_current()

    def _choose_file(self):
        picked, _ = QFileDialog.getOpenFileName(self, "Analiz Edilecek PDF Seç", "", "PDF (*.pdf)")
        if picked:
            self.source = picked
            self.password = None
            self._sync_header()
            self.run_current()

    def _clear_recommended_actions(self):
        while self.actions_container.count():
            item = self.actions_container.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()

    def run_current(self) -> dict | None:
        if not self.source:
            return None
        try:
            res = run_playbook(self.current_key, self.source, password=self.password)
        except Exception as exc:
            QMessageBox.warning(self, "İş Akışı Hatası", str(exc))
            return None

        self.last_result = res
        self.export_btn.setEnabled(True)
        for idx, (val_lbl, cap_lbl) in enumerate(self.kpi_cards):
            if idx < len(res["kpis"]):
                val_lbl.setText(tr(str(res["kpis"][idx]["value"])))
                cap_lbl.setText(tr(res["kpis"][idx]["label"]))
            else:
                val_lbl.setText("—")
                cap_lbl.setText("—")

        self.verdict_lbl.setText(f"{tr(res['score_label'])}: {tr(str(res['score_value']))}  •  {tr(res['verdict'])}")

        self.findings_list.clear()
        for f in res["findings"]:
            sev = tr(self._SEV_LABELS.get(f.get("severity", "info"), "BİLGİ"))
            it = QListWidgetItem(f"[{sev}]  {tr(f['title'])}\n{tr(f['detail'])}")
            self.findings_list.addItem(it)

        self._clear_recommended_actions()
        for act in res["recommended_actions"]:
            btn = QPushButton(tr(act["label"]))
            btn.setObjectName("secondary")
            btn.setIcon(command_icon(act["method"]))
            btn.clicked.connect(
                lambda _c=False, m=act["method"], a=act.get("args", ()): self._launch_followup(m, a)
            )
            self.actions_container.addWidget(btn)
        self.actions_container.addStretch()
        return res

    def _launch_followup(self, method: str, args: tuple):
        fn = getattr(self.owner, method, None)
        if not callable(fn):
            return
        self.accept()
        QTimer.singleShot(0, lambda: fn(*args))

    def _export_report(self):
        if not self.last_result:
            return
        default_out = str(Path(self.source).with_suffix(f".{self.current_key}.md")) if self.source else f"{self.current_key}.md"
        out, selected_filter = QFileDialog.getSaveFileName(
            self,
            "Playbook Raporunu Kaydet",
            default_out,
            "Markdown Raporu (*.md);;JSON Raporu (*.json)",
        )
        if not out:
            return
        suf = Path(out).suffix.lower()
        fmt = "json" if (suf == ".json" or (not suf and "JSON" in (selected_filter or ""))) else "md"
        try:
            saved = export_playbook_report(self.last_result, out, fmt=fmt)
            QMessageBox.information(self, "Rapor Kaydedildi", f"Rapor oluşturuldu:\n{saved}")
        except Exception as exc:
            QMessageBox.warning(self, "Rapor Hatası", str(exc))
