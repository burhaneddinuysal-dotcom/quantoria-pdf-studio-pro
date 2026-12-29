"""Citation & Bibliography Studio dialog (APA 7, BibTeX, RIS, and in-page quoted citation)."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QMimeData, Qt
from PySide6.QtWidgets import (
    QApplication, QComboBox, QDialog, QFileDialog, QFormLayout, QGridLayout,
    QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QPushButton,
    QTabWidget, QVBoxLayout, QWidget,
)

from citation_tools import (
    authors_to_text, extract_reference_metadata, fetch_crossref_metadata,
    format_apa7, format_bibtex, format_quote, format_ris,
    merge_crossref, missing_fields, save_overrides, text_to_authors,
)
from ui_languages import tr
from ui_theme import DARK_STYLE, STYLE, command_icon


class CitationDialog(QDialog):
    """Edit article bibliographic metadata and copy 1-click APA 7 / BibTeX / RIS / Quotes."""

    def __init__(
        self,
        pdf_path: str | Path,
        password: str | None = None,
        settings=None,
        *,
        selected_text: str = "",
        selected_pages=None,
        crossref_fetcher=None,
        parent=None,
    ):
        super().__init__(parent)
        self._pdf_path = Path(pdf_path)
        self._password = password
        self._settings = settings
        self._selected_text = selected_text or ""
        self._selected_pages = selected_pages
        self._crossref_fetcher = crossref_fetcher or fetch_crossref_metadata
        self._syncing = False

        self.setWindowTitle(tr("Quantoria • Kaynakça ve Alıntı (APA 7 / BibTeX / RIS)"))
        is_dark = bool(getattr(parent, "dark_mode", False))
        self.setStyleSheet(DARK_STYLE if is_dark else STYLE)
        self.resize(860, 700)

        self._meta = extract_reference_metadata(str(self._pdf_path), password=password, settings=settings)

        root = QVBoxLayout(self)
        root.setSpacing(10)

        head = QHBoxLayout()
        self.status_badge = QLabel()
        self.status_badge.setObjectName("inspectorBadge")
        head.addWidget(self.status_badge, 1)

        self.btn_crossref = QPushButton(tr("DOI'den Crossref ile Doldur"))
        self.btn_crossref.setIcon(command_icon("source_check"))
        self.btn_crossref.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_crossref.clicked.connect(self.enrich_from_crossref)
        head.addWidget(self.btn_crossref)
        root.addLayout(head)

        form_grid = QGridLayout()
        form_grid.setSpacing(8)

        self.authors_edit = QPlainTextEdit()
        self.authors_edit.setFixedHeight(64)
        self.authors_edit.setPlaceholderText(tr("Her satıra bir yazar (Soyad, Ad)"))
        self.authors_edit.textChanged.connect(self._on_form_edited)

        self.title_edit = QLineEdit()
        self.year_edit = QLineEdit()
        self.journal_edit = QLineEdit()
        self.volume_edit = QLineEdit()
        self.issue_edit = QLineEdit()
        self.pages_edit = QLineEdit()
        self.doi_edit = QLineEdit()
        self.url_edit = QLineEdit()
        self.publisher_edit = QLineEdit()

        self.lang_combo = QComboBox()
        self.lang_combo.setProperty("interfaceUserItems", True)
        self.lang_combo.addItem("Türkçe (tr)", "tr")
        self.lang_combo.addItem("English (en)", "en")
        self.lang_combo.currentIndexChanged.connect(self._on_form_edited)

        for ed in (
            self.title_edit, self.year_edit, self.journal_edit, self.volume_edit,
            self.issue_edit, self.pages_edit, self.doi_edit, self.url_edit, self.publisher_edit,
        ):
            ed.textChanged.connect(self._on_form_edited)

        form_grid.addWidget(QLabel(tr("Yazarlar:")), 0, 0)
        form_grid.addWidget(self.authors_edit, 0, 1, 1, 5)

        form_grid.addWidget(QLabel(tr("Başlık:")), 1, 0)
        form_grid.addWidget(self.title_edit, 1, 1, 1, 5)

        form_grid.addWidget(QLabel(tr("Dergi / Kaynak:")), 2, 0)
        form_grid.addWidget(self.journal_edit, 2, 1, 1, 3)
        form_grid.addWidget(QLabel(tr("Yıl:")), 2, 4)
        form_grid.addWidget(self.year_edit, 2, 5)

        form_grid.addWidget(QLabel(tr("Cilt:")), 3, 0)
        form_grid.addWidget(self.volume_edit, 3, 1)
        form_grid.addWidget(QLabel(tr("Sayı:")), 3, 2)
        form_grid.addWidget(self.issue_edit, 3, 3)
        form_grid.addWidget(QLabel(tr("Sayfalar:")), 3, 4)
        form_grid.addWidget(self.pages_edit, 3, 5)

        form_grid.addWidget(QLabel("DOI:"), 4, 0)
        form_grid.addWidget(self.doi_edit, 4, 1, 1, 3)
        form_grid.addWidget(QLabel(tr("Biçim Dili:")), 4, 4)
        form_grid.addWidget(self.lang_combo, 4, 5)

        form_grid.addWidget(QLabel(tr("Yayınevi:")), 5, 0)
        form_grid.addWidget(self.publisher_edit, 5, 1, 1, 2)
        form_grid.addWidget(QLabel("URL:"), 5, 3)
        form_grid.addWidget(self.url_edit, 5, 4, 1, 2)
        root.addLayout(form_grid)

        self.preview_tabs = QTabWidget()
        self.apa_view = QPlainTextEdit()
        self.apa_view.setReadOnly(True)
        self.bib_view = QPlainTextEdit()
        self.bib_view.setReadOnly(True)
        self.ris_view = QPlainTextEdit()
        self.ris_view.setReadOnly(True)
        self.quote_view = QPlainTextEdit()
        self.quote_view.setReadOnly(True)

        self.preview_tabs.addTab(self.apa_view, "APA 7")
        self.preview_tabs.addTab(self.bib_view, "BibTeX")
        self.preview_tabs.addTab(self.ris_view, "RIS")
        if self._selected_text.strip():
            self.preview_tabs.addTab(self.quote_view, tr("Alıntı (Metin İçi)"))
        root.addWidget(self.preview_tabs, 1)

        btns = QHBoxLayout()
        self.btn_copy_apa = QPushButton(tr("APA 7 Kopyala"))
        self.btn_copy_apa.setIcon(command_icon("copy", color="#ffffff"))
        self.btn_copy_apa.clicked.connect(self.copy_apa7)
        btns.addWidget(self.btn_copy_apa)

        self.btn_copy_bib = QPushButton(tr("BibTeX Kopyala"))
        self.btn_copy_bib.setObjectName("secondary")
        self.btn_copy_bib.clicked.connect(self.copy_bibtex)
        btns.addWidget(self.btn_copy_bib)

        self.btn_copy_ris = QPushButton(tr("RIS Kopyala"))
        self.btn_copy_ris.setObjectName("secondary")
        self.btn_copy_ris.clicked.connect(self.copy_ris)
        btns.addWidget(self.btn_copy_ris)

        self.btn_copy_quote = QPushButton(tr("Alıntıyı Kopyala"))
        self.btn_copy_quote.setObjectName("secondary")
        self.btn_copy_quote.setEnabled(bool(self._selected_text.strip()))
        self.btn_copy_quote.clicked.connect(self.copy_quote)
        btns.addWidget(self.btn_copy_quote)

        self.btn_export = QPushButton(tr(".bib / .ris Kaydet…"))
        self.btn_export.setObjectName("secondary")
        self.btn_export.clicked.connect(self.export_citation_file)
        btns.addWidget(self.btn_export)

        btns.addStretch(1)
        self.btn_save = QPushButton(tr("Bilgileri Kaydet"))
        self.btn_save.setObjectName("secondary")
        self.btn_save.clicked.connect(self.save_metadata_overrides)
        btns.addWidget(self.btn_save)

        close_btn = QPushButton(tr("Kapat"))
        close_btn.setObjectName("secondary")
        close_btn.clicked.connect(self.accept)
        btns.addWidget(close_btn)
        root.addLayout(btns)

        self._load_meta_to_form()
        self._refresh_previews()

    def _load_meta_to_form(self):
        self._syncing = True
        try:
            self.authors_edit.setPlainText(authors_to_text(self._meta.get("authors", [])))
            self.title_edit.setText(str(self._meta.get("title") or ""))
            self.year_edit.setText(str(self._meta.get("year") or ""))
            self.journal_edit.setText(str(self._meta.get("journal") or ""))
            self.volume_edit.setText(str(self._meta.get("volume") or ""))
            self.issue_edit.setText(str(self._meta.get("issue") or ""))
            self.pages_edit.setText(str(self._meta.get("pages") or ""))
            self.doi_edit.setText(str(self._meta.get("doi") or ""))
            self.url_edit.setText(str(self._meta.get("url") or ""))
            self.publisher_edit.setText(str(self._meta.get("publisher") or ""))
            lang_idx = max(0, self.lang_combo.findData("tr" if self._meta.get("lang") == "tr" else "en"))
            self.lang_combo.setCurrentIndex(lang_idx)
        finally:
            self._syncing = False

    def current_meta(self) -> dict:
        meta = dict(self._meta)
        meta["authors"] = text_to_authors(self.authors_edit.toPlainText())
        meta["title"] = self.title_edit.text().strip()
        meta["year"] = self.year_edit.text().strip()
        meta["journal"] = self.journal_edit.text().strip()
        meta["volume"] = self.volume_edit.text().strip()
        meta["issue"] = self.issue_edit.text().strip()
        meta["pages"] = self.pages_edit.text().strip()
        meta["doi"] = self.doi_edit.text().strip()
        meta["url"] = self.url_edit.text().strip()
        meta["publisher"] = self.publisher_edit.text().strip()
        meta["lang"] = str(self.lang_combo.currentData() or "en")
        return meta

    def _on_form_edited(self):
        if self._syncing:
            return
        self._meta = self.current_meta()
        self._refresh_previews()

    def _refresh_previews(self):
        meta = self._meta
        self.apa_view.setPlainText(format_apa7(meta, html=False))
        self.bib_view.setPlainText(format_bibtex(meta))
        self.ris_view.setPlainText(format_ris(meta))
        if self._selected_text.strip():
            self.quote_view.setPlainText(format_quote(self._selected_text, meta, self._selected_pages))
        missing = missing_fields(meta)
        src_lbl = (
            tr("Veri İşleme: Crossref (Çevrimiçi DOI)")
            if meta.get("source") == "crossref"
            else tr("Veri İşleme: Yerel PDF (Çevrimdışı)")
        )
        if missing:
            self.status_badge.setText(f"{src_lbl}  •  {tr('Eksik alan:')} {', '.join(missing)}")
        else:
            self.status_badge.setText(f"{src_lbl}  •  {tr('Künye hazır')}")
        self.btn_crossref.setEnabled(bool((meta.get("doi") or "").strip()))

    def enrich_from_crossref(self):
        doi = self.doi_edit.text().strip()
        if not doi:
            QMessageBox.information(self, tr("Crossref"), tr("Önce geçerli bir DOI girin."))
            return
        ans = QMessageBox.question(
            self,
            tr("Crossref sorgusu"),
            tr(f"DOI ({doi}) Crossref sunucusundan sorgulanacak. Devam edilsin mi?"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        try:
            cr = self._crossref_fetcher(doi)
            self._meta = merge_crossref(self.current_meta(), cr)
            self._load_meta_to_form()
            self._refresh_previews()
            if self._settings is not None:
                save_overrides(self._settings, str(self._pdf_path), self._meta)
        except Exception as exc:
            QMessageBox.warning(self, tr("Crossref hatası"), str(exc))

    def copy_apa7(self):
        meta = self.current_meta()
        plain = format_apa7(meta, html=False)
        html = format_apa7(meta, html=True)
        mime = QMimeData()
        mime.setText(plain)
        mime.setHtml(f"<html><body><p>{html}</p></body></html>")
        QApplication.clipboard().setMimeData(mime)
        self.status_badge.setText(tr("APA 7 kaynakça panoya kopyalandı"))

    def copy_bibtex(self):
        QApplication.clipboard().setText(format_bibtex(self.current_meta()))
        self.status_badge.setText(tr("BibTeX kaydı panoya kopyalandı"))

    def copy_ris(self):
        QApplication.clipboard().setText(format_ris(self.current_meta()))
        self.status_badge.setText(tr("RIS kaydı panoya kopyalandı"))

    def copy_quote(self):
        if not self._selected_text.strip():
            return
        QApplication.clipboard().setText(
            format_quote(self._selected_text, self.current_meta(), self._selected_pages)
        )
        self.status_badge.setText(tr("Metin içi alıntı panoya kopyalandı"))

    def export_citation_file(self):
        meta = self.current_meta()
        tab_idx = self.preview_tabs.currentIndex()
        is_ris = tab_idx == 2
        ext = "ris" if is_ris else "bib"
        suggested = str(self._pdf_path.with_name(f"{self._pdf_path.stem}.{ext}"))
        out, _ = QFileDialog.getSaveFileName(
            self,
            tr("Kaynakça Dosyasını Kaydet"),
            suggested,
            "BibTeX (*.bib);;RIS (*.ris)",
        )
        if not out:
            return
        out_path = Path(out)
        content = format_ris(meta) if out_path.suffix.lower() == ".ris" else format_bibtex(meta)
        out_path.write_text(content, encoding="utf-8")
        self.status_badge.setText(tr("Dosya oluşturuldu: ") + out_path.name)

    def save_metadata_overrides(self):
        self._meta = self.current_meta()
        if self._settings is not None:
            save_overrides(self._settings, str(self._pdf_path), self._meta)
        self._refresh_previews()
        self.status_badge.setText(tr("Künye bilgileri bu PDF için kaydedildi"))
