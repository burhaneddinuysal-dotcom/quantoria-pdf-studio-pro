"""Certificate & PAdES-B / PAdES-T UI: explicit local PFX selection, optional visible stamp, no persisted passwords."""
from pathlib import Path

import fitz
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
    QGroupBox, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton,
    QSpinBox, QTextEdit, QVBoxLayout,
)

from certificate_tools import export_signature_report, verify_signatures
from pades_timestamp import sign_pades
from ui_languages import tr
from ui_theme import STYLE


class CertificateDialog(QDialog):
    def __init__(self, source, parent=None):
        super().__init__(parent)
        self.source = source
        self.roots = []
        self.crls = []
        self._last_reports = []
        self.setWindowTitle("Sertifikalar ve dijital imza")
        self.setStyleSheet(STYLE + "QDialog { background:#f3f5fa; }")
        self.resize(860, 720)

        page_count = 1
        try:
            with fitz.open(source) as doc:
                if not doc.needs_pass:
                    page_count = max(1, len(doc))
        except Exception:
            pass

        layout = QVBoxLayout(self)
        label = QLabel(
            "PFX/P12 sertifikanızla PAdES-B veya RFC 3161 zaman damgalı PAdES-T dijital imzalı "
            "yeni bir PDF kopyası oluşturun. Parola hiçbir yere kaydedilmez. "
            + tr("Bu araç kriptografik sertifikalı dijital imza (PAdES) üretir ve doğrular; görsel PNG/JPEG imza kriptografik değildir.")
        )
        label.setWordWrap(True)
        layout.addWidget(label)

        form = QFormLayout()
        self.pfx = QLineEdit()
        self.pfx.setReadOnly(True)
        pfx_row = QHBoxLayout()
        pfx_row.addWidget(self.pfx, 1)
        choose = QPushButton("Sertifika seç…")
        choose.clicked.connect(self.choose_pfx)
        pfx_row.addWidget(choose)
        form.addRow("PFX/P12 Sertifika:", pfx_row)

        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.password.setPlaceholderText("Sertifika parolası (saklanmaz)")
        form.addRow("Parola:", self.password)

        self.reason = QLineEdit()
        self.reason.setPlaceholderText("İmzalama nedeni (isteğe bağlı)")
        form.addRow("Neden:", self.reason)

        self.location = QLineEdit()
        self.location.setPlaceholderText("Konum (ör. İstanbul, isteğe bağlı)")
        form.addRow("Konum:", self.location)

        self.certify_combo = QComboBox()
        self.certify_combo.addItem("Onay İmzası (Standart PAdES)", "approval")
        self.certify_combo.addItem("Sertifikalı: Yalnızca Form Doldurmaya İzin Ver", "form_fill")
        self.certify_combo.addItem("Sertifikalı: Belgede Değişikliğe İzin Verme", "no_changes")
        form.addRow("İmza Türü:", self.certify_combo)

        self.tsa_combo = QComboBox()
        self.tsa_combo.setEditable(True)
        self.tsa_combo.setProperty("interfaceUserItems", True)
        self.tsa_combo.addItem("", "")
        self.tsa_combo.addItem("https://timestamp.digicert.com", "https://timestamp.digicert.com")
        self.tsa_combo.addItem("https://timestamp.sectigo.com", "https://timestamp.sectigo.com")
        self.tsa_combo.addItem("https://tsa.starfieldtech.com", "https://tsa.starfieldtech.com")
        self.tsa_combo.setToolTip("Boş bırakılırsa çevrimdışı PAdES-B; TSA URL girilirse RFC 3161 PAdES-T uygulanır.")
        form.addRow("Zaman Damgası (TSA URL):", self.tsa_combo)
        layout.addLayout(form)

        vis_box = QGroupBox("Görünür İmza Damgası")
        vis_form = QFormLayout(vis_box)
        self.visible_chk = QCheckBox("Sayfaya görünür dijital imza kutusu yerleştir")
        vis_form.addRow("", self.visible_chk)

        vis_row = QHBoxLayout()
        self.page_spin = QSpinBox()
        self.page_spin.setRange(1, page_count)
        self.pos_combo = QComboBox()
        for lbl, key in [
            ("Sağ Alt", "bottom_right"),
            ("Sol Alt", "bottom_left"),
            ("Sağ Üst", "top_right"),
            ("Sol Üst", "top_left"),
        ]:
            self.pos_combo.addItem(lbl, key)
        vis_row.addWidget(QLabel("Sayfa:"))
        vis_row.addWidget(self.page_spin)
        vis_row.addWidget(QLabel("Konum:"))
        vis_row.addWidget(self.pos_combo)
        vis_row.addStretch()
        vis_form.addRow("Yerleşim:", vis_row)

        img_row = QHBoxLayout()
        self.stamp_img = QLineEdit()
        self.stamp_img.setPlaceholderText("İsteğe bağlı PNG/JPEG imza görseli…")
        self.stamp_img.setReadOnly(True)
        img_btn = QPushButton("Görsel Seç…")
        img_btn.setObjectName("secondary")
        img_btn.clicked.connect(self.choose_stamp_image)
        clear_img = QPushButton("Temizle")
        clear_img.setObjectName("secondary")
        clear_img.clicked.connect(self.stamp_img.clear)
        img_row.addWidget(self.stamp_img, 1)
        img_row.addWidget(img_btn)
        img_row.addWidget(clear_img)
        vis_form.addRow("İmza Görseli:", img_row)

        def _toggle_vis(checked: bool):
            for w in (self.page_spin, self.pos_combo, self.stamp_img, img_btn, clear_img):
                w.setEnabled(checked)

        self.visible_chk.toggled.connect(_toggle_vis)
        _toggle_vis(False)
        layout.addWidget(vis_box)

        sign = QPushButton("Yeni kopyayı dijital imzala…")
        sign.clicked.connect(self.sign)
        layout.addWidget(sign)

        row = QHBoxLayout()
        root = QPushButton("Güven kökü seç…")
        root.setObjectName("secondary")
        root.clicked.connect(self.choose_roots)
        row.addWidget(root)
        crl_btn = QPushButton(tr("CRL seç (çevrimdışı)…"))
        crl_btn.setObjectName("secondary")
        crl_btn.clicked.connect(self.choose_crls)
        row.addWidget(crl_btn)
        verify = QPushButton("Belgedeki imzaları doğrula")
        verify.clicked.connect(self.verify)
        row.addWidget(verify)
        self.export_btn = QPushButton("Raporu Dışa Aktar (JSON/TXT)…")
        self.export_btn.setObjectName("secondary")
        self.export_btn.setEnabled(False)
        self.export_btn.clicked.connect(self.export_report)
        row.addWidget(self.export_btn)
        layout.addLayout(row)

        self.root_label = QLabel("Güven kökü seçilmedi.")
        layout.addWidget(self.root_label)
        self.crl_label = QLabel(tr("CRL seçilmedi (çevrimdışı iptal kontrolü için yerel CRL ekleyebilirsiniz)."))
        layout.addWidget(self.crl_label)
        note = QLabel(
            "Doğrulama çevrimdışıdır. İnternet üzerinden iptal durumu (OCSP/CRL) ve harici güven listesi kontrolü yapılmaz. "
            "Bütünlük ve sertifika güveni ayrı raporlanır."
        )
        note.setWordWrap(True)
        layout.addWidget(note)

        self.report = QTextEdit()
        self.report.setReadOnly(True)
        self.report.setPlaceholderText(tr("İmza doğrulama sonuçları burada gösterilir."))
        layout.addWidget(self.report, 1)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.button(QDialogButtonBox.StandardButton.Close).setText(tr("Kapat"))
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        for button in self.findChildren(QPushButton):
            button.setAutoDefault(False)

    def choose_pfx(self):
        path, _ = QFileDialog.getOpenFileName(self, "Sertifika seç", "", "PKCS#12 (*.pfx *.p12)")
        if path:
            self.pfx.setText(path)
            self.password.clear()

    def choose_stamp_image(self):
        path, _ = QFileDialog.getOpenFileName(self, "İmza görseli seç", "", "Görsel (*.png *.jpg *.jpeg)")
        if path:
            self.stamp_img.setText(path)

    def choose_roots(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Güvenilen kök sertifikalar", "", "Sertifika (*.pem *.der *.cer *.crt)"
        )
        if paths:
            self.roots = paths
            self.root_label.setText("; ".join(Path(p).name for p in paths))

    def choose_crls(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, tr("Yerel CRL dosyaları"), "", "CRL (*.crl *.pem *.der)"
        )
        if paths:
            self.crls = paths
            self.crl_label.setText("; ".join(Path(p).name for p in paths))

    def sign(self):
        if not self.pfx.text():
            self.report.setPlainText("Önce sertifika seçin.")
            return
        output, _ = QFileDialog.getSaveFileName(
            self,
            "İmzalı yeni PDF",
            str(Path(self.source).with_name(Path(self.source).stem + "_imzali.pdf")),
            "PDF (*.pdf)",
        )
        if not output:
            return
        try:
            tsa_url = self.tsa_combo.currentText().strip()
            res = sign_pades(
                self.source,
                output,
                self.pfx.text(),
                self.password.text(),
                reason=self.reason.text(),
                location=self.location.text(),
                tsa_url=tsa_url,
                visible=self.visible_chk.isChecked(),
                page_index=self.page_spin.value() - 1,
                position=self.pos_combo.currentData(),
                stamp_image=self.stamp_img.text().strip() or None,
                certify_level=self.certify_combo.currentData(),
            )
            self.report.setPlainText(
                f"İmzalı kopya oluşturuldu: {res['output']}\n"
                f"Profil: {res['profile']}\n"
                f"Alan: {res['field_name']} ({'Görünür' if res['visible'] else 'Görünmez'})"
            )
        except Exception as exc:
            QMessageBox.warning(self, "Dijital imza", str(exc))
        finally:
            self.password.clear()

    def verify(self):
        trust_labels = {
            "trusted": tr("Güvenilir (seçilen köklerle doğrulandı)"),
            "revoked": tr("İPTAL EDİLMİŞ SERTİFİKA"),
            "unverifiable_no_roots": tr("Doğrulanamadı (güven kökü seçilmedi)"),
            "untrusted": tr("Güvenilmiyor (seçilen köklerle eşleşmedi veya süresi dolmuş)"),
        }
        rev_labels = {
            "revoked": tr("İPTAL EDİLMİŞ (yerel/DSS CRL)"),
            "checked_good": tr("İptal edilmemiş (çevrimdışı CRL/DSS doğrulandı)"),
            "not_checked_offline": tr("Doğrulanamadı (çevrimdışı; OCSP/CRL verisi yok)"),
        }
        mod_labels = {
            "none": tr("Değişiklik yok"),
            "allowed_changes": tr("İzin verilen ekleme (ör. form doldurma)"),
            "disallowed_changes": tr("İzin verilmeyen imza sonrası değişiklik (DocMDP ihlali)"),
            "tampered": tr("BOZULMUŞ — belge imzadan sonra değiştirilmiş"),
        }
        try:
            reports = verify_signatures(self.source, self.roots, crls=self.crls)
            self._last_reports = reports
            self.export_btn.setEnabled(True)
            blocks = []
            for report in reports:
                ts_text = "Var" if report.has_timestamp else "Yok"
                if report.timestamp_time:
                    ts_text += f" ({report.timestamp_time})"
                if report.has_timestamp:
                    ts_text += " — " + (
                        tr("Güvenilir TSA") if report.timestamp_trusted else tr("TSA güveni doğrulanamadı")
                    )
                ltv_text = report.dss_summary or ("Mevcut" if report.ltv_dss_present else "Yok")
                blocks.append(
                    f"Alan: {report.field}\n"
                    f"Sertifika: {report.subject}\n"
                    f"SHA-256: {report.fingerprint}\n"
                    f"SubFilter: {report.subfilter or '-'}\n"
                    f"Belge bütünlüğü: {report.intact}\n"
                    f"Kriptografik imza: {report.valid}\n"
                    f"Seçilen köklere güven: {report.trusted}\n"
                    f"Güven durumu: {trust_labels.get(report.trust_status, report.trust_status)}\n"
                    f"İptal durumu (OCSP/CRL): {rev_labels.get(report.revocation_status, report.revocation_status)}\n"
                    f"Zaman Damgası (RFC 3161): {ts_text}\n"
                    f"LTV / DSS: {ltv_text}\n"
                    f"DocMDP: {report.docmdp_ok}\n"
                    f"İmza sonrası değişiklik: {mod_labels.get(report.modification_status, report.modification_status)}\n"
                    f"Kapsama: {report.coverage}\n"
                    f"Değişiklik: {report.modification}\n\n"
                    f"{report.details}"
                )
            self.report.setPlainText("\n\n".join(blocks) or "Belgede dijital imza yok.")
        except Exception as exc:
            self._last_reports = []
            self.export_btn.setEnabled(False)
            self.report.setPlainText(str(exc))

    def export_report(self):
        default_path = str(Path(self.source).with_suffix(".imza_raporu.json"))
        out, selected_filter = QFileDialog.getSaveFileName(
            self,
            "İmza ve LTV Raporunu Dışa Aktar",
            default_path,
            "JSON (*.json);;Metin (*.txt)",
        )
        if not out:
            return
        suf = Path(out).suffix.lower()
        fmt = "txt" if (suf == ".txt" or (not suf and "Metin" in (selected_filter or ""))) else "json"
        try:
            saved = export_signature_report(self.source, self._last_reports, out, fmt=fmt)
            self.report.append(f"\nRapor dışa aktarıldı: {saved}")
        except Exception as exc:
            QMessageBox.warning(self, "Rapor Hatası", str(exc))

    def done(self, result):
        self.password.clear()
        super().done(result)
