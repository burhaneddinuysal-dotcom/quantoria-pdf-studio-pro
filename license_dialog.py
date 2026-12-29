"""Microsoft Store purchase UI. Card details never enter the application."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QVBoxLayout, QLabel, QPushButton, QHBoxLayout
from ui_languages import tr
from ui_theme import DARK_STYLE, STYLE


class LicenseDialog(QDialog):
    def __init__(self, store, parent=None, *, auto_close_on_unlock: bool = False):
        super().__init__(parent)
        self.store = store
        self._auto_close_on_unlock = bool(auto_close_on_unlock)
        self.controller = getattr(parent, "store_controller", None)
        self.setWindowTitle("Microsoft Store • Pro")
        self.setStyleSheet(DARK_STYLE if getattr(parent, "dark_mode", False) else STYLE)
        self.resize(700, 450)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(16)
        title = QLabel("Quantoria PDF Studio Pro")
        title.setObjectName("brand")
        title.setWordWrap(True)
        layout.addWidget(title)
        self.status = QLabel()
        self.status.setTextFormat(Qt.PlainText)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.description = QLabel(tr("PDF düzenleme, OCR, dönüştürme, formlar ve diğer yerel araçlar. Microsoft Store üzerinden tek seferlik satın alma; abonelik gerekmez."))
        self.description.setWordWrap(True)
        layout.addWidget(self.description)
        self.terms_label = QLabel()
        self.terms_label.setWordWrap(True)
        self.terms_label.setObjectName("muted")
        self.terms_label.hide()
        layout.addWidget(self.terms_label)
        self.price = QLabel()
        self.price.setObjectName("section")
        self.price.setWordWrap(True)
        layout.addWidget(self.price)
        self.sale = QLabel()
        self.sale.setWordWrap(True)
        layout.addWidget(self.sale)
        layout.addStretch()
        self.buy = QPushButton(tr("Microsoft Store'dan satın al"))
        self.buy.clicked.connect(self.purchase)
        layout.addWidget(self.buy)
        row = QHBoxLayout()
        self.restore = QPushButton(tr("Satın almayı / lisansı yenile"))
        self.restore.setObjectName("secondary")
        self.restore.clicked.connect(self.refresh_store)
        row.addWidget(self.restore)
        close = QPushButton(tr("Kapat"))
        close.setObjectName("secondary")
        close.clicked.connect(self.close)
        row.addWidget(close)
        layout.addLayout(row)
        if self.controller:
            self.controller.changed.connect(self.refresh)
            self.controller.message.connect(self.show_message)
        self.refresh()

    def show_message(self, message):
        self.sale.setText(tr(message))

    def refresh(self):
        if getattr(self.store, "free_edition", False):
            self.setWindowTitle(tr("Quantoria PDF Studio Pro — Lisans"))
            self.status.setText(tr("GNU AGPL-3.0-or-later • Tüm özellikler ücretsiz ve açık"))
            self.description.setText(tr("Quantoria PDF Studio Pro özgür ve açık kaynaklı bir yazılımdır (GNU AGPL-3.0-or-later). Tüm PDF düzenleme, OCR, dönüştürme, form ve yerel araçlar herhangi bir ücret, deneme süresi veya lisans kilidi olmadan kullanılabilir."))
            self.terms_label.setText(
                "• " + tr("Fiyat: Ücretsiz (0 TL) — abonelik, reklam veya gizli ücret yoktur.") + "\n"
                "• " + tr("Lisans: GNU AGPL-3.0-or-later — kaynak kodunu inceleyebilir, değiştirebilir ve aynı lisansla dağıtabilirsiniz; garanti verilmez.") + "\n"
                "• " + tr("Veri İşleme: Temel PDF, OCR, tablo, atıf ve AI özet araçları %100 yerel çalışır; çevrimiçi araçlar yalnızca açık onayınızla veri gönderir.")
            )
            self.terms_label.setVisible(True)
            self.price.setVisible(False)
            self.sale.setVisible(False)
            self.buy.setVisible(False)
            self.restore.setVisible(False)
            return
        self.terms_label.setVisible(False)
        self.price.setVisible(True)
        self.sale.setVisible(True)
        self.buy.setVisible(True)
        self.restore.setVisible(True)
        if self.store.development:
            self.status.setText(tr("Geliştirme • Tüm özellikler açık") + "\n" +
                                tr("Bu çalışma modunda deneme süresi ve lisans kilidi uygulanmaz."))
        elif self.store.current().pro:
            self.status.setText(tr("Microsoft Store • Tam sürüm etkin"))
        else:
            access = self.store.access()
            if access.allowed and access.expires_at:
                self.status.setText(tr("Microsoft Store denemesi") + f" • {access.days_left} " + tr("gün kaldı") +
                                    "\n" + tr("Bitiş tarihi") + ": " +
                                    access.expires_at.astimezone().strftime("%d.%m.%Y %H:%M"))
            else:
                self.status.setText(tr(access.reason))
        controller = self.controller
        self.price.setText(controller.price if controller and controller.price else tr("Fiyat Microsoft Store'dan alınır."))
        self.buy.setEnabled(bool(controller and controller.can_purchase and not self.store.current().pro))
        self.restore.setEnabled(bool(controller and controller.available and not controller.busy))
        if controller and controller.busy:
            self.sale.setText(tr("Microsoft Store işlemi sürüyor…"))
        elif controller and controller.error:
            self.sale.setText(tr(controller.error))
        elif controller and controller.notice:
            self.sale.setText(tr(controller.notice))
        elif not controller:
            self.sale.setText(tr("Ödeme için Microsoft Store'dan kurulmuş uygulama gerekir. Geliştirme sürümünde gerçek satın alma yapılmaz."))
        elif self.store.current().pro:
            self.sale.setText(tr("Tam sürüm etkin — ek ödeme veya abonelik gerekmez."))
        else:
            self.sale.setText(tr("Ödeme Microsoft Store'un güvenli ekranında yapılır. Lisans dosyası yüklemeniz gerekmez."))
        if self._auto_close_on_unlock and self.store.access().allowed and self.isVisible():
            self.accept()

    def purchase(self):
        if self.controller:
            self.controller.purchase()

    def refresh_store(self):
        if self.controller:
            self.controller.notice = ""
            self.controller.refresh()
