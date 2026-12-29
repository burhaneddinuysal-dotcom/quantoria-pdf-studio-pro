"""Quantoria Pro workspace dialogs: Compression, Security Center, Sanitize & Ship, Multi-format PDF Creator."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QFileDialog, QFormLayout, QGroupBox,
    QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QPushButton,
    QSpinBox, QTabWidget, QVBoxLayout, QWidget,
)

from enterprise_tools import preview_pii_matches
from page_engineering import PAGE_SIZES_PT
from pdf_compressor import COMPRESSION_PROFILES, analyze_pdf_size
from security_tools import inspect_security
from ui_theme import STYLE


def _fmt_bytes(n: int) -> str:
    if n < 1024:
        return f"{n} B"
    if n < 1024 * 1024:
        return f"{n / 1024:.1f} KB"
    return f"{n / (1024 * 1024):.2f} MB"


class CompressPdfDialog(QDialog):
    """Space audit breakdown + real PDF image downsampling & recompression options."""

    def __init__(self, source: str, password: str | None = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Quantoria • PDF Sıkıştırma ve Alan Denetimi")
        self.setStyleSheet(STYLE + "QDialog { background:#f3f5fa; }")
        self.resize(620, 500)

        layout = QVBoxLayout(self)

        audit_box = QGroupBox("Belge Alan Dağılımı (Space Audit)")
        audit_l = QVBoxLayout(audit_box)
        self.audit_label = QLabel()
        self.audit_label.setWordWrap(True)
        try:
            info = analyze_pdf_size(source, password=password)
            total = max(1, info["total_bytes"])
            img_pct = round(info["images_bytes"] / total * 100.0, 1)
            self.audit_label.setText(
                f"Toplam Dosya Boyutu: {_fmt_bytes(info['total_bytes'])} ({info['pages']} sayfa)\n"
                f"Görseller: {_fmt_bytes(info['images_bytes'])} (%{img_pct} · {info['image_count']} benzersiz görsel)\n"
                f"Yazı Tipleri: {info['font_count']} adet  •  "
                f"Ek Dosyalar: {info['attachments_count']} ({_fmt_bytes(info['attachments_bytes'])})\n"
                f"Açıklamalar: {info['annotations_count']}  •  Form Alanları: {info['widgets_count']}"
            )
        except Exception as exc:
            self.audit_label.setText(f"Boyut analizi okunamadı: {exc}")
        audit_l.addWidget(self.audit_label)
        layout.addWidget(audit_box)

        form_box = QGroupBox("Sıkıştırma Profili ve Gelişmiş Ayarlar")
        form = QFormLayout(form_box)

        self.target_size_chk = QCheckBox("Hedef Boyuta Sığdır (UYAP / E-posta)")
        form.addRow("", self.target_size_chk)

        target_row = QHBoxLayout()
        self.target_mb_spin = QDoubleSpinBox()
        self.target_mb_spin.setRange(0.1, 500.0)
        self.target_mb_spin.setDecimals(1)
        self.target_mb_spin.setSingleStep(0.5)
        self.target_mb_spin.setValue(5.0)
        self.target_mb_spin.setSuffix(" MB")
        target_row.addWidget(self.target_mb_spin)
        for preset_label, preset_mb in (("1 MB", 1.0), ("2 MB", 2.0), ("5 MB (UYAP)", 5.0), ("10 MB", 10.0)):
            preset_btn = QPushButton(preset_label)
            preset_btn.setObjectName("secondary")
            preset_btn.clicked.connect(lambda _c=False, mb=preset_mb: self._apply_target_preset(mb))
            target_row.addWidget(preset_btn)
        form.addRow("Hedef Boyut:", target_row)

        self.profile_box = QComboBox()
        for key in ("balanced", "web", "print", "grayscale"):
            self.profile_box.addItem(COMPRESSION_PROFILES[key]["label"], key)
        form.addRow("Profil:", self.profile_box)

        self.dpi_spin = QSpinBox()
        self.dpi_spin.setRange(50, 600)
        self.dpi_spin.setSuffix(" DPI")
        form.addRow("Maksimum Görsel DPI:", self.dpi_spin)

        self.quality_spin = QSpinBox()
        self.quality_spin.setRange(20, 98)
        self.quality_spin.setSuffix(" / 100")
        form.addRow("JPEG Kalitesi:", self.quality_spin)

        self.gray_chk = QCheckBox("Görselleri gri tonlamaya (Grayscale) dönüştür")
        self.meta_chk = QCheckBox("Belge üstverisini (Metadata / XMP) temizle")
        self.flatten_chk = QCheckBox("Etkileşimli form alanlarını düzleştir")
        form.addRow("", self.gray_chk)
        form.addRow("", self.meta_chk)
        form.addRow("", self.flatten_chk)
        layout.addWidget(form_box)

        note = QLabel("Çıktı doğrulandıktan sonra değişiklik aynı dosya üzerinde güncellenir (Ctrl+Z ile geri alınabilir).")
        note.setObjectName("muted")
        note.setWordWrap(True)
        layout.addWidget(note)

        btns = QHBoxLayout()
        btns.addStretch()
        cancel = QPushButton("İptal")
        cancel.setObjectName("secondary")
        cancel.clicked.connect(self.reject)
        ok = QPushButton("Sıkıştır ve Kaydet")
        ok.clicked.connect(self.accept)
        btns.addWidget(cancel)
        btns.addWidget(ok)
        layout.addLayout(btns)

        self.profile_box.currentIndexChanged.connect(self._sync_profile)
        self.target_size_chk.toggled.connect(self._sync_target_mode)
        self._sync_profile()
        self._sync_target_mode(False)

    def _apply_target_preset(self, mb: float):
        self.target_size_chk.setChecked(True)
        self.target_mb_spin.setValue(mb)

    def _sync_target_mode(self, checked: bool):
        self.target_mb_spin.setEnabled(bool(checked))
        self.profile_box.setEnabled(not checked)
        self.dpi_spin.setEnabled(not checked)
        self.quality_spin.setEnabled(not checked)

    def _sync_profile(self):
        cfg = COMPRESSION_PROFILES[self.profile_box.currentData()]
        self.dpi_spin.setValue(cfg["max_dpi"])
        self.quality_spin.setValue(cfg["jpeg_quality"])
        self.gray_chk.setChecked(cfg["grayscale"])
        self.meta_chk.setChecked(cfg["strip_metadata"])

    def options(self) -> dict:
        return {
            "profile": self.profile_box.currentData(),
            "max_dpi": self.dpi_spin.value(),
            "jpeg_quality": self.quality_spin.value(),
            "grayscale": self.gray_chk.isChecked(),
            "strip_metadata": self.meta_chk.isChecked(),
            "flatten_forms": self.flatten_chk.isChecked(),
            "target_mb": self.target_mb_spin.value() if self.target_size_chk.isChecked() else None,
        }


class SecurityDialog(QDialog):
    """Granular AES-256 encryption, permission controls, and password removal center."""

    def __init__(self, source: str, password: str | None = None, parent=None):
        super().__init__(parent)
        self.mode = "encrypt"
        self.setWindowTitle("Quantoria • Güvenlik ve İzin Merkezi (AES-256)")
        self.setStyleSheet(STYLE + "QDialog { background:#f3f5fa; }")
        self.resize(600, 520)

        layout = QVBoxLayout(self)

        status_box = QGroupBox("Mevcut Belge Güvenlik Durumu")
        sl = QVBoxLayout(status_box)
        lbl = QLabel()
        lbl.setWordWrap(True)
        try:
            sec = inspect_security(source, password=password)
            p = sec["permissions"]
            lbl.setText(
                f"Şifreleme: {'Etkin (Parolalı)' if sec['encrypted'] else 'Şifresiz'}\n"
                f"İzinler — Yazdırma: {'Açık' if p['print'] else 'Kapalı'}  •  "
                f"Kopyalama: {'Açık' if p['copy'] else 'Kapalı'}  •  "
                f"Düzenleme: {'Açık' if p['modify'] else 'Kapalı'}  •  "
                f"Açıklama: {'Açık' if p['annotate'] else 'Kapalı'}  •  "
                f"Form: {'Açık' if p.get('form', p['annotate']) else 'Kapalı'}"
            )
        except Exception as exc:
            lbl.setText(f"Güvenlik durumu okunamadı: {exc}")
        sl.addWidget(lbl)
        layout.addWidget(status_box)

        self.tabs = QTabWidget()

        # Tab 0: Encrypt + Permissions
        enc_w = QWidget()
        ef = QFormLayout(enc_w)
        self.user_pw = QLineEdit()
        self.user_pw.setEchoMode(QLineEdit.EchoMode.Password)
        self.user_pw.setPlaceholderText("Belgeyi açmak için parola (isteğe bağlı)")
        self.user_confirm = QLineEdit()
        self.user_confirm.setEchoMode(QLineEdit.EchoMode.Password)
        self.owner_pw = QLineEdit()
        self.owner_pw.setEchoMode(QLineEdit.EchoMode.Password)
        self.owner_pw.setPlaceholderText("İzinleri ve düzenlemeyi kilitlemek için parola")
        self.owner_confirm = QLineEdit()
        self.owner_confirm.setEchoMode(QLineEdit.EchoMode.Password)

        self.print_combo = QComboBox()
        self.print_combo.addItem("Yüksek Çözünürlüklü Yazdırma İzinli", "high")
        self.print_combo.addItem("Yalnızca Düşük Çözünürlüklü Yazdırma", "low")
        self.print_combo.addItem("Yazdırma Yasak", "none")

        self.copy_chk = QCheckBox("Metin ve görsel kopyalamaya izin ver")
        self.copy_chk.setChecked(True)
        self.modify_chk = QCheckBox("Sayfa ekleme/silme ve belge düzenlemeye izin ver")
        self.modify_chk.setChecked(True)
        self.annot_chk = QCheckBox("Yorum ve form doldurmaya izin ver")
        self.annot_chk.setChecked(True)
        self.access_chk = QCheckBox("Ekran okuyucu / erişilebilirlik erişimine izin ver")
        self.access_chk.setChecked(True)
        self.flatten_forms_chk = QCheckBox("Etkileşimli form alanlarını düzleştir (tarayıcı uyumluluğu)")
        self.flatten_forms_chk.setChecked(False)
        self.flatten_forms_chk.setToolTip(
            "Açılış parolalı PDF'lerde bazı tarayıcı görüntüleyicileri etkileşimli form katmanını gizleyebilir; düzleştirme değerleri sayfaya kalıcı olarak gömer."
        )

        ef.addRow("Açılış Parolası (User):", self.user_pw)
        ef.addRow("Açılış Parolası (Tekrar):", self.user_confirm)
        ef.addRow("Sahip Parolası (Owner):", self.owner_pw)
        ef.addRow("Sahip Parolası (Tekrar):", self.owner_confirm)
        ef.addRow("Yazdırma İzni:", self.print_combo)
        ef.addRow("", self.copy_chk)
        ef.addRow("", self.modify_chk)
        ef.addRow("", self.annot_chk)
        ef.addRow("", self.access_chk)
        ef.addRow("", self.flatten_forms_chk)
        self.tabs.addTab(enc_w, "AES-256 Şifrele ve Kısıtla")

        # Tab 1: Decrypt
        dec_w = QWidget()
        df = QFormLayout(dec_w)
        self.current_pw = QLineEdit()
        self.current_pw.setEchoMode(QLineEdit.EchoMode.Password)
        self.current_pw.setPlaceholderText("Mevcut açılış veya sahip parolası")
        df.addRow("Mevcut Parola:", self.current_pw)
        df.addRow(QLabel("Geçerli parolayla yeni, şifresiz bir PDF kopyası oluşturulur."))
        self.tabs.addTab(dec_w, "Parolayı Kaldır")

        layout.addWidget(self.tabs, 1)

        btns = QHBoxLayout()
        btns.addStretch()
        cancel = QPushButton("İptal")
        cancel.setObjectName("secondary")
        cancel.clicked.connect(self.reject)
        ok = QPushButton("Yeni Korumalı/Şifresiz PDF Oluştur…")
        ok.clicked.connect(self._validate_and_accept)
        btns.addWidget(cancel)
        btns.addWidget(ok)
        layout.addLayout(btns)

    def _validate_and_accept(self):
        if self.tabs.currentIndex() == 0:
            upw = self.user_pw.text()
            opw = self.owner_pw.text()
            if not upw and not opw:
                QMessageBox.warning(self, "Parola Gerekli", "En az bir açılış veya sahip parolası girin.")
                return
            if upw != self.user_confirm.text():
                QMessageBox.warning(self, "Parola", "Açılış parolaları eşleşmiyor.")
                return
            if opw != self.owner_confirm.text():
                QMessageBox.warning(self, "Parola", "Sahip parolaları eşleşmiyor.")
                return
            self.mode = "encrypt"
        else:
            self.mode = "decrypt"
        self.accept()

    def payload(self) -> dict:
        if self.mode == "decrypt":
            return {"mode": "decrypt", "password": self.current_pw.text()}
        return {
            "mode": "encrypt",
            "user_password": self.user_pw.text(),
            "owner_password": self.owner_pw.text(),
            "allow_print": self.print_combo.currentData(),
            "allow_copy": self.copy_chk.isChecked(),
            "allow_modify": self.modify_chk.isChecked(),
            "allow_annotate": self.annot_chk.isChecked(),
            "allow_accessibility": self.access_chk.isChecked(),
            "flatten_forms": self.flatten_forms_chk.isChecked(),
        }


class SanitizeDialog(QDialog):
    """One-click 'Sanitize & Ship' dialog combining PII redaction, cleanup, flattening, and compression."""

    def __init__(self, source: str, password: str | None = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Quantoria • Tek Tıkla Paylaşıma Hazırla")
        self.setStyleSheet(STYLE + "QDialog { background:#f3f5fa; }")
        self.resize(620, 560)

        layout = QVBoxLayout(self)
        intro = QLabel(
            "Dışa göndermeden önce belgeyi gizli verilerden, üstverilerden, eklerden ve etkin "
            "tehlikelerden tek adımda arındırın. Kaynak PDF korunur; güvenli bir kopya oluşturulur."
        )
        intro.setWordWrap(True)
        layout.addWidget(intro)

        preview_lbl = QLabel()
        preview_lbl.setWordWrap(True)
        try:
            prev = preview_pii_matches(source, password=password, validate_checksums=True)
            cats = ", ".join(f"{k.upper()}: {v}" for k, v in prev["by_category"].items() if v)
            preview_lbl.setText(
                f"Ön Tarama — Doğrulanmış PII Adayı: {prev['total']}" + (f" ({cats})" if cats else "")
            )
        except Exception:
            preview_lbl.setText("Ön tarama hazır.")
        preview_lbl.setObjectName("section")
        layout.addWidget(preview_lbl)

        self.clean_meta = QCheckBox("Belge üstverisini ve XMP verisini tamamen sil")
        self.clean_meta.setChecked(True)
        self.apply_pending = QCheckBox("Uygulanmayı bekleyen karartma işaretlerini kalıcı uygula")
        self.apply_pending.setChecked(True)
        self.remove_att = QCheckBox("Gömülü tüm dosya eklerini kaldır")
        self.remove_att.setChecked(True)
        self.unsafe_links = QCheckBox("Güvensiz dosya/komut bağlantılarını (Launch/GoToR) temizle")
        self.unsafe_links.setChecked(True)
        self.flatten_forms = QCheckBox("Form alanlarını düzleştir (salt görsel içerik yap)")
        self.flatten_forms.setChecked(True)
        self.flatten_annots = QCheckBox("Açıklama ve damgaları sayfaya göm (düzleştir)")
        self.flatten_annots.setChecked(True)
        self.strip_annots = QCheckBox("Tüm yorum ve açıklamaları tamamen sil (düzleştirme yerine)")
        self.strip_annots.setChecked(False)

        for cb in (
            self.clean_meta, self.apply_pending, self.remove_att,
            self.unsafe_links, self.flatten_forms, self.flatten_annots, self.strip_annots,
        ):
            layout.addWidget(cb)

        pii_box = QGroupBox("Akıllı PII Otomatik Kalıcı Karartma")
        pl = QVBoxLayout(pii_box)
        self.redact_pii = QCheckBox("Tespit edilen kişisel verileri içerik akışından kalıcı sil")
        self.redact_pii.setChecked(True)
        self.validate_chk = QCheckBox("Sahte sayıları elemek için TCKN / IBAN / Luhn sağlama doğrulaması kullan")
        self.validate_chk.setChecked(True)
        pl.addWidget(self.redact_pii)
        pl.addWidget(self.validate_chk)

        cat_row = QHBoxLayout()
        self.pii_checks = {}
        for key, label in [
            ("tckn", "TCKN"), ("iban", "IBAN"), ("email", "E-posta"), ("phone", "Telefon"), ("card", "Kart"),
        ]:
            cb = QCheckBox(label)
            cb.setChecked(True)
            self.pii_checks[key] = cb
            cat_row.addWidget(cb)
        pl.addLayout(cat_row)
        layout.addWidget(pii_box)

        comp_row = QFormLayout()
        self.compress_box = QComboBox()
        self.compress_box.addItem("Sıkıştırma uygulanmasın", None)
        self.compress_box.addItem("Dengeli Sıkıştırma (Önerilen)", "balanced")
        self.compress_box.addItem("Maksimum Sıkıştırma (Web / E-posta)", "web")
        self.compress_box.addItem("Taranmış Belge / Gri Tonlama", "grayscale")
        comp_row.addRow("Çıktı Sıkıştırma:", self.compress_box)
        layout.addLayout(comp_row)

        btns = QHBoxLayout()
        btns.addStretch()
        cancel = QPushButton("İptal")
        cancel.setObjectName("secondary")
        cancel.clicked.connect(self.reject)
        ok = QPushButton("Paylaşıma Hazır PDF Oluştur…")
        ok.clicked.connect(self.accept)
        btns.addWidget(cancel)
        btns.addWidget(ok)
        layout.addLayout(btns)

    def options(self) -> dict:
        return {
            "clean_meta": self.clean_meta.isChecked(),
            "redact_pii": self.redact_pii.isChecked(),
            "pii_categories": [k for k, cb in self.pii_checks.items() if cb.isChecked()],
            "validate_pii_checksums": self.validate_chk.isChecked(),
            "apply_pending_redactions": self.apply_pending.isChecked(),
            "remove_attachments": self.remove_att.isChecked(),
            "flatten_annotations": self.flatten_annots.isChecked(),
            "strip_annotations": self.strip_annots.isChecked(),
            "flatten_forms": self.flatten_forms.isChecked(),
            "remove_unsafe_links": self.unsafe_links.isChecked(),
            "compress_profile": self.compress_box.currentData(),
        }


class CreatePdfDialog(QDialog):
    """Multi-format PDF creation dialog: Text/Markdown, HTML, Word DOCX, and Page Templates."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Quantoria • Çoklu Biçimden PDF Oluştur")
        self.setStyleSheet(STYLE + "QDialog { background:#f3f5fa; }")
        self.resize(740, 560)

        layout = QVBoxLayout(self)
        self.tabs = QTabWidget()

        # Tab 0: Text / Markdown
        tw = QWidget()
        tl = QVBoxLayout(tw)
        top_row = QHBoxLayout()
        self.title_edit = QLineEdit()
        self.title_edit.setPlaceholderText("Belge başlığı (isteğe bağlı)")
        self.md_chk = QCheckBox("Markdown biçimlendirmesini uygula (# Başlık, **kalın**, - liste)")
        self.md_chk.setChecked(True)
        load_txt = QPushButton("Dosyadan Yükle…")
        load_txt.setObjectName("secondary")
        load_txt.clicked.connect(self._load_text_file)
        top_row.addWidget(self.title_edit, 1)
        top_row.addWidget(load_txt)
        tl.addLayout(top_row)
        tl.addWidget(self.md_chk)
        self.text_edit = QPlainTextEdit()
        self.text_edit.setPlaceholderText("# Başlık\n\nMetninizi veya Markdown içeriğinizi buraya yazın…")
        tl.addWidget(self.text_edit, 1)
        self.tabs.addTab(tw, "Metin / Markdown")

        # Tab 1: HTML
        hw = QWidget()
        hf = QFormLayout(hw)
        self.html_edit = QLineEdit()
        self.html_edit.setReadOnly(True)
        h_btn = QPushButton("HTML Seç…")
        h_btn.clicked.connect(self._pick_html)
        h_row = QHBoxLayout()
        h_row.addWidget(self.html_edit, 1)
        h_row.addWidget(h_btn)
        hf.addRow("Yerel HTML Dosyası:", h_row)
        hf.addRow(QLabel("Güvenlik için harici ağ bağlantıları ve betikler çalıştırılmaz."))
        self.tabs.addTab(hw, "HTML → PDF")

        # Tab 2: DOCX
        dw = QWidget()
        df = QFormLayout(dw)
        self.docx_edit = QLineEdit()
        self.docx_edit.setReadOnly(True)
        d_btn = QPushButton("Word (.docx) Seç…")
        d_btn.clicked.connect(self._pick_docx)
        d_row = QHBoxLayout()
        d_row.addWidget(self.docx_edit, 1)
        d_row.addWidget(d_btn)
        df.addRow("Word Belgesi (.docx):", d_row)
        df.addRow(QLabel("Microsoft Word yüklü olmadan yerel olarak PDF'ye dönüştürülür."))
        self.tabs.addTab(dw, "Word (.docx) → PDF")

        # Tab 3: Blank / Template
        bw = QWidget()
        bf = QFormLayout(bw)
        self.tpl_size = QComboBox()
        self.tpl_size.addItems(list(PAGE_SIZES_PT.keys()))
        self.tpl_pages = QSpinBox()
        self.tpl_pages.setRange(1, 200)
        self.tpl_pages.setValue(1)
        self.tpl_kind = QComboBox()
        for label, key in [
            ("Boş Sayfa", "blank"),
            ("Çizgili Defter", "lined"),
            ("Kareli Defter", "grid"),
            ("Noktalı Defter", "dot"),
        ]:
            self.tpl_kind.addItem(label, key)
        bf.addRow("Sayfa Boyutu:", self.tpl_size)
        bf.addRow("Sayfa Sayısı:", self.tpl_pages)
        bf.addRow("Şablon:", self.tpl_kind)
        self.tabs.addTab(bw, "Boş / Şablon PDF")

        layout.addWidget(self.tabs, 1)
        btns = QHBoxLayout()
        btns.addStretch()
        cancel = QPushButton("İptal")
        cancel.setObjectName("secondary")
        cancel.clicked.connect(self.reject)
        ok = QPushButton("PDF Oluştur…")
        ok.clicked.connect(self._validate_and_accept)
        btns.addWidget(cancel)
        btns.addWidget(ok)
        layout.addLayout(btns)

    def _load_text_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "Metin / Markdown Dosyası", "", "Metin / Markdown (*.txt *.md)")
        if path:
            self.text_edit.setPlainText(Path(path).read_text(encoding="utf-8", errors="replace"))
            if not self.title_edit.text().strip():
                self.title_edit.setText(Path(path).stem)

    def _pick_html(self):
        path, _ = QFileDialog.getOpenFileName(self, "HTML Dosyası Seç", "", "HTML (*.html *.htm)")
        if path:
            self.html_edit.setText(path)

    def _pick_docx(self):
        path, _ = QFileDialog.getOpenFileName(self, "Word Dosyası Seç", "", "Word (*.docx)")
        if path:
            self.docx_edit.setText(path)

    def _validate_and_accept(self):
        idx = self.tabs.currentIndex()
        if idx == 0 and not self.text_edit.toPlainText().strip():
            QMessageBox.information(self, "Metin Gerekli", "PDF oluşturmak için metin girin veya dosya yükleyin.")
            return
        if idx == 1 and not self.html_edit.text().strip():
            QMessageBox.information(self, "Dosya Gerekli", "Önce bir HTML dosyası seçin.")
            return
        if idx == 2 and not self.docx_edit.text().strip():
            QMessageBox.information(self, "Dosya Gerekli", "Önce bir Word (.docx) dosyası seçin.")
            return
        self.accept()

    def payload(self) -> dict:
        idx = self.tabs.currentIndex()
        if idx == 0:
            return {
                "kind": "text",
                "text": self.text_edit.toPlainText(),
                "title": self.title_edit.text().strip(),
                "is_markdown": self.md_chk.isChecked(),
            }
        if idx == 1:
            return {"kind": "html", "path": self.html_edit.text().strip()}
        if idx == 2:
            return {"kind": "docx", "path": self.docx_edit.text().strip()}
        return {
            "kind": "template",
            "page_size": self.tpl_size.currentText(),
            "pages": self.tpl_pages.value(),
            "template": self.tpl_kind.currentData(),
        }
