"""Preferences expose only implemented settings."""
from dataclasses import asdict

from PySide6.QtCore import QSize, QUrl
from PySide6.QtGui import QDesktopServices
from original_icons import section_icon
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout,
    QLabel, QLineEdit, QListWidget, QPushButton, QSpinBox, QStackedWidget,
    QVBoxLayout, QWidget,
)
from studio_preferences import Preferences, validated
from ui_languages import LANGUAGE_CHOICES, install_languages
from ui_theme import DARK_STYLE, STYLE


class PreferencesDialog(QDialog):
    def __init__(self, preferences, voices=(), parent=None):
        super().__init__(parent)
        self.setWindowTitle("Quantoria • Tercihler")
        is_dark = bool(getattr(parent, "dark_mode", False))
        self.setStyleSheet(DARK_STYLE if is_dark else (STYLE + "QDialog { background:#f3f5fa; }"))
        self.resize(820, 570)
        self.original = preferences
        self.fields = {}
        layout = QVBoxLayout(self)
        row = QHBoxLayout()
        self.categories = QListWidget()
        self.categories.setFixedWidth(210)
        self.categories.setIconSize(QSize(26, 26))
        self.categories.setStyleSheet("QListWidget::item { padding: 9px 7px; }")
        self.pages = QStackedWidget()
        row.addWidget(self.categories)
        row.addWidget(self.pages, 1)
        layout.addLayout(row, 1)

        def page(title):
            self.categories.addItem(title)
            self.categories.item(self.categories.count() - 1).setIcon(section_icon(title))
            widget = QWidget()
            form = QFormLayout(widget)
            form.setContentsMargins(20, 15, 10, 15)
            form.setSpacing(16)
            form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
            self.pages.addWidget(widget)
            return form

        def check(form, key, label):
            control = QCheckBox(label)
            control.setChecked(getattr(preferences, key))
            self.fields[key] = control
            form.addRow(control)

        def number(form, key, label, low, high):
            control = QSpinBox()
            control.setRange(low, high)
            control.setValue(getattr(preferences, key))
            self.fields[key] = control
            form.addRow(label, control)

        def combo(form, key, label, values):
            control = QComboBox()
            for text, value in values:
                control.addItem(text, value)
            index = control.findData(getattr(preferences, key))
            control.setCurrentIndex(max(0, index))
            self.fields[key] = control
            form.addRow(label, control)

        form = page("Belgeler ve genel")
        check(form, "restore_view", "Son sayfa ve yakınlaştırmayı hatırla")
        check(form, "restore_session", "Açık sekmeleri ve oturumu yeniden açılışta geri yükle")
        check(form, "confirm_close", "Birden çok PDF kapatılmadan önce sor")
        number(form, "recent_limit", "Son kullanılan belge sayısı", 0, 100)
        info = QLabel("Düzenlemeler varsayılan olarak güvenli kopya seçeneğiyle korunur; Ctrl+S ile anında kaydedebilirsiniz. Geri alma geçmişi yalnızca bu oturumda tutulur.")
        info.setWordWrap(True)
        form.addRow(info)
        self.clear_history = QPushButton("Son kullanılanları ve görünüm geçmişini temizle")
        form.addRow(self.clear_history)

        form = page("Sayfa görüntüleme")
        combo(form, "default_zoom", "Varsayılan yakınlaştırma",
              [("Genişliğe sığdır", "fit_width"), ("Sayfaya sığdır", "fit_page")] +
              [(str(value) + "%", str(value)) for value in (50, 75, 100, 115, 125, 150, 200)])
        combo(form, "render_quality", "Görüntü kalitesi", [("Standart", 1), ("Yüksek (2×)", 2)])
        combo(form, "appearance", "Sayfa renkleri", [("Özgün renkler", "normal"), ("Gece görünümü", "night"), ("Sepya", "sepia")])
        check(form, "smart_column_selection", "İkili ve çok sütunlu sayfalarda sütun düzenine göre metin seç")
        number(form, "font_size", "Arayüz yazı boyutu", 8, 18)
        info = QLabel("Renk ve kalite ayarları yalnızca ekrandaki görünümü değiştirir; PDF içeriğine uygulanmaz.")
        info.setWordWrap(True)
        form.addRow(info)

        form = page("Tam ekran")
        number(form, "fullscreen_seconds", "Otomatik ilerleme (saniye; 0 = kapalı)", 0, 300)
        check(form, "fullscreen_loop", "Son sayfadan sonra başa dön")
        check(form, "fullscreen_sidebar", "Tam ekranda sayfa panelini göster")
        form.addRow(QLabel("F11: Tam ekran • Esc: Çıkış • PgUp / PgDown: Sayfa değiştir"))

        form = page("Sesli okuma")
        from speech_languages import all_speech_language_choices, featured_neural_voices, neural_voices_for_language

        self._local_voices = list(voices)
        combo(form, "speech_engine", "Seslendirme motoru", [
            ("Yerel Windows TTS (Çevrimdışı)", "local"),
            ("Microsoft Neural TTS (Çevrimiçi stüdyo)", "neural"),
        ])
        combo(form, "speech_language", "Konuşma dili", all_speech_language_choices())
        info = QLabel("Otomatik mod metnin diline uygun sesi seçer. Yerel mod tamamen çevrimdışıdır; Neural TTS seçildiğinde yalnız okunan cümleler çevrimiçi Microsoft Neural TTS'e gönderilir.")
        info.setWordWrap(True)
        form.addRow(info)
        check(form, "speech_skip_citations", "Cümle sonundaki kaynak atıflarını okuma")
        check(form, "speech_skip_headers_footers", "Sayfa üstbilgi, altbilgi ve menülerini okuma")
        check(form, "speech_natural_pacing", "Doğal cümle ve paragraf duraklarını kullan")
        number(form, "speech_rate", "Konuşma hızı (−100 / +100)", -100, 100)
        number(form, "speech_pitch", "Ses tonu (−50 / +50)", -50, 50)
        number(form, "speech_volume", "Ses düzeyi (%)", 0, 100)
        combo(form, "speech_voice", "Ses", [("Sistem varsayılanı", "")])
        voice_combo = self.fields["speech_voice"]

        def _refresh_speech_voices(preferred=None):
            engine = self.fields["speech_engine"].currentData()
            lang = self.fields["speech_language"].currentData()
            keep = voice_combo.currentData() if preferred is None else preferred
            voice_combo.blockSignals(True)
            voice_combo.clear()
            voice_combo.addItem("Sistem varsayılanı", "")
            if engine == "neural":
                if lang == "auto":
                    items = featured_neural_voices()
                else:
                    items = [(label, vid) for vid, label in neural_voices_for_language(lang)]
                for label, vid in items:
                    voice_combo.addItem(label, vid)
            else:
                for name in self._local_voices:
                    voice_combo.addItem(name, name)
            idx = voice_combo.findData(keep)
            voice_combo.setCurrentIndex(idx if idx >= 0 else 0)
            voice_combo.blockSignals(False)

        _refresh_speech_voices(preferences.speech_voice)
        self.fields["speech_engine"].currentIndexChanged.connect(lambda: _refresh_speech_voices())
        self.fields["speech_language"].currentIndexChanged.connect(lambda: _refresh_speech_voices())

        info = QLabel("Çevrimdışı mod yerel Windows seslerini kullanır; eksik diller için aşağıdaki düğmeden Windows ses paketlerini ekleyebilirsiniz. Taranmış sayfalar önce OCR gerektirir.")
        info.setWordWrap(True)
        form.addRow(info)

        self.manage_speech_voices = QPushButton("Çevrimdışı ses dillerini yönet")
        self.manage_speech_voices.setObjectName("secondary")
        self.manage_speech_voices.clicked.connect(lambda: QDesktopServices.openUrl(QUrl("ms-settings:speech")))
        form.addRow(self.manage_speech_voices)
        voice_note = QLabel("Ses paketleri Windows ayarlarından bir kez indirilir. Kurulduktan sonra çevrimdışı çalışır. Yeni sesler için uygulamayı yeniden açın.")
        voice_note.setWordWrap(True)
        form.addRow(voice_note)

        form = page("Yorum kimliği")
        self.author = QLineEdit(preferences.comment_author)
        self.author.setMaxLength(100)
        self.fields["comment_author"] = self.author
        form.addRow("Yorum yazarı", self.author)
        info = QLabel("Adınız yeni oluşturulan yorum ve damgalarda kullanılır. Bir dijital imza sertifikası değildir.")
        info.setWordWrap(True)
        form.addRow(info)

        form = page("Dil")
        self.language = QComboBox()
        for code, name in LANGUAGE_CHOICES.items():
            self.language.addItem(name, code)
        self.language.setCurrentIndex(self.language.findData(install_languages().preference))
        form.addRow("Varsayılan uygulama dili", self.language)
        info = QLabel("Seçiminiz hemen uygulanır ve sonraki açılışlarda kullanılır. Sistem dili desteklenmiyorsa İngilizce açılır. PDF metni ve sesli okuma dili değişmez.")
        info.setWordWrap(True)
        form.addRow(info)

        self.categories.currentRowChanged.connect(self.pages.setCurrentIndex)
        self.categories.setCurrentRow(0)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Tamam")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Vazgeç")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def values(self):
        values = asdict(self.original)
        for key, control in self.fields.items():
            if isinstance(control, QCheckBox):
                values[key] = control.isChecked()
            elif isinstance(control, QComboBox):
                values[key] = control.currentData()
            elif isinstance(control, QLineEdit):
                values[key] = control.text()
            else:
                values[key] = control.value()
        return validated(values)
