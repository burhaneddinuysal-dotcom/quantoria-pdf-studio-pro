"""1-click floating Instant Translation Popover anchored near active PDF text selections."""
from __future__ import annotations

from PySide6.QtCore import QRect, Qt, QThread, Signal
from PySide6.QtWidgets import (
    QApplication, QComboBox, QFrame, QHBoxLayout, QLabel,
    QPlainTextEdit, QPushButton, QToolButton, QVBoxLayout,
)

from speech_languages import detect_speech_language
from translation_engine import (
    LANGUAGE_LABELS,
    default_translation_provider,
    translate,
)
from ui_languages import tr


class _PopoverTranslateWorker(QThread):
    """Background translation worker keeping the PDF canvas responsive."""

    finished_ok = Signal(int, str, str, str)
    failed = Signal(int, str)

    def __init__(
        self,
        request_id: int,
        text: str,
        source_code: str,
        target_code: str,
        provider: str,
        translator_fn=None,
        parent=None,
    ):
        super().__init__(parent)
        self.request_id = int(request_id)
        self._text = text
        self._source = source_code
        self._target = target_code
        self._provider = provider
        self._translator_fn = translator_fn

    def run(self):
        try:
            fn = self._translator_fn or translate
            out = fn(self._text, self._source, self._target, self._provider)
            self.finished_ok.emit(self.request_id, out, self._source, self._provider)
        except Exception as exc:
            self.failed.emit(self.request_id, str(exc))


class TranslationPopover(QFrame):
    """Compact floating translation card anchored to selected PDF text."""

    add_note_requested = Signal(str)
    preferences_changed = Signal(str, str, str)

    _POP_W = 430
    _POP_MAX_H = 290

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("translationPopover")
        self.setFixedWidth(self._POP_W)
        self.setMaximumHeight(self._POP_MAX_H)
        self.consent_checker = None
        self._source_text = ""
        self._translated_text = ""
        self._request_id = 0
        self._worker: _PopoverTranslateWorker | None = None
        self._translator_fn = None
        self._syncing = False

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 10, 12, 10)
        root.setSpacing(8)

        ordered_codes = ["en", "tr"] + [c for c in LANGUAGE_LABELS if c not in ("en", "tr")]

        top = QHBoxLayout()
        top.setSpacing(5)
        self.source_combo = QComboBox()
        self.source_combo.setProperty("interfaceUserItems", True)
        self.source_combo.addItem(tr("Otomatik Algıla"), "auto")
        for code in ordered_codes:
            self.source_combo.addItem(LANGUAGE_LABELS[code], code)
        self.source_combo.setMinimumWidth(98)
        top.addWidget(self.source_combo, 1)

        self.swap_btn = QToolButton()
        self.swap_btn.setText("⇄")
        self.swap_btn.setToolTip(tr("Dilleri değiştir"))
        self.swap_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.swap_btn.clicked.connect(self._swap_languages)
        top.addWidget(self.swap_btn)

        self.target_combo = QComboBox()
        self.target_combo.setProperty("interfaceUserItems", True)
        for code in ordered_codes:
            self.target_combo.addItem(LANGUAGE_LABELS[code], code)
        self.target_combo.setMinimumWidth(98)
        top.addWidget(self.target_combo, 1)

        self.provider_combo = QComboBox()
        self.provider_combo.setProperty("interfaceUserItems", True)
        self.provider_combo.addItem(tr("Otomatik"), "auto")
        self.provider_combo.addItem("Google", "google")
        self.provider_combo.addItem("MyMemory", "mymemory")
        self.provider_combo.addItem(tr("Çevrim dışı"), "offline")
        self.provider_combo.setMaximumWidth(100)
        top.addWidget(self.provider_combo)

        self.close_btn = QToolButton()
        self.close_btn.setText("×")
        self.close_btn.setToolTip(tr("Kapat"))
        self.close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_btn.clicked.connect(self.hide)
        top.addWidget(self.close_btn)
        root.addLayout(top)

        self.status_lbl = QLabel(tr("Hazır"))
        self.status_lbl.setObjectName("muted")
        self.status_lbl.setWordWrap(True)
        root.addWidget(self.status_lbl)

        self.result_view = QPlainTextEdit()
        self.result_view.setReadOnly(True)
        self.result_view.setFixedHeight(125)
        self.result_view.setPlaceholderText(tr("Çeviri burada görünecek…"))
        root.addWidget(self.result_view)

        actions = QHBoxLayout()
        actions.setSpacing(6)
        self.copy_btn = QPushButton(tr("Kopyala"))
        self.copy_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.copy_btn.clicked.connect(self._copy_result)
        actions.addWidget(self.copy_btn)

        self.note_btn = QPushButton(tr("Not Olarak Ekle"))
        self.note_btn.setObjectName("secondary")
        self.note_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.note_btn.clicked.connect(self._emit_add_note)
        actions.addWidget(self.note_btn)

        actions.addStretch(1)
        self.retry_btn = QPushButton(tr("Yenile"))
        self.retry_btn.setObjectName("secondary")
        self.retry_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.retry_btn.clicked.connect(self._start_translation)
        actions.addWidget(self.retry_btn)
        root.addLayout(actions)

        self.source_combo.currentIndexChanged.connect(self._on_controls_changed)
        self.target_combo.currentIndexChanged.connect(self._on_controls_changed)
        self.provider_combo.currentIndexChanged.connect(self._on_controls_changed)
        self.hide()

    def _set_combo_data(self, combo: QComboBox, value: str):
        idx = combo.findData(value)
        if idx >= 0:
            combo.setCurrentIndex(idx)

    def _resolve_source(self) -> str:
        raw = self.source_combo.currentData() or "auto"
        if raw != "auto":
            return str(raw)
        detected = detect_speech_language(self._source_text)
        return detected if detected in LANGUAGE_LABELS else "en"

    def _resolve_provider(self, resolved_src: str, target: str) -> str:
        raw = self.provider_combo.currentData() or "auto"
        if raw == "auto":
            return default_translation_provider(resolved_src, target)
        return str(raw)

    def _position_near(self, anchor_rect: QRect | None):
        vp = self.parentWidget()
        self.adjustSize()
        pop_w = self.width() or self._POP_W
        pop_h = min(self._POP_MAX_H, max(self.sizeHint().height(), 235))
        if vp is None:
            self.move(16, 16)
            return
        vp_w = max(pop_w + 16, vp.width())
        vp_h = max(pop_h + 16, vp.height())
        if anchor_rect is None or anchor_rect.isNull():
            x = max(8, (vp_w - pop_w) // 2)
            y = max(8, min(vp_h - pop_h - 8, 48))
        else:
            x = max(8, min(vp_w - pop_w - 8, anchor_rect.center().x() - pop_w // 2))
            below_y = anchor_rect.bottom() + 10
            above_y = anchor_rect.top() - pop_h - 10
            if below_y + pop_h <= vp_h - 8:
                y = below_y
            elif above_y >= 8:
                y = above_y
            else:
                y = max(8, min(vp_h - pop_h - 8, below_y))
        self.move(x, y)

    def show_for_selection(
        self,
        text: str,
        anchor_rect_in_viewport: QRect | None = None,
        *,
        source: str = "auto",
        target: str = "tr",
        provider: str = "auto",
        translator_fn=None,
    ) -> bool:
        clean = (text or "").strip()
        if not clean:
            self.hide()
            return False

        self._source_text = text
        self._translator_fn = translator_fn
        self._translated_text = ""

        self._syncing = True
        try:
            self._set_combo_data(self.source_combo, source if source in ({"auto"} | set(LANGUAGE_LABELS)) else "auto")
            chosen_target = target if target in LANGUAGE_LABELS else "tr"
            resolved_src = self._resolve_source()
            if resolved_src == chosen_target:
                chosen_target = "tr" if resolved_src != "tr" else "en"
            self._set_combo_data(self.target_combo, chosen_target)
            self._set_combo_data(
                self.provider_combo,
                provider if provider in {"auto", "google", "mymemory", "offline"} else "auto",
            )
        finally:
            self._syncing = False

        self._position_near(anchor_rect_in_viewport)
        started = self._start_translation()
        if not started:
            self.hide()
            return False
        self.show()
        self.raise_()
        return True

    def _on_controls_changed(self):
        if self._syncing or not self._source_text.strip():
            return
        src_val = str(self.source_combo.currentData() or "auto")
        dst_val = str(self.target_combo.currentData() or "tr")
        prov_val = str(self.provider_combo.currentData() or "auto")
        self.preferences_changed.emit(src_val, dst_val, prov_val)
        self._start_translation()

    def _swap_languages(self):
        resolved_src = self._resolve_source()
        dst = str(self.target_combo.currentData() or "tr")
        if resolved_src == dst:
            return
        self._syncing = True
        try:
            self._set_combo_data(self.source_combo, dst)
            self._set_combo_data(self.target_combo, resolved_src)
        finally:
            self._syncing = False
        self._on_controls_changed()

    def _start_translation(self) -> bool:
        if not self._source_text.strip():
            return False
        resolved_src = self._resolve_source()
        target = str(self.target_combo.currentData() or "tr")
        used_provider = self._resolve_provider(resolved_src, target)

        if used_provider != "offline" and callable(self.consent_checker):
            if not self.consent_checker(used_provider):
                return False

        self._request_id += 1
        req_id = self._request_id
        self._translated_text = ""
        self.copy_btn.setEnabled(False)
        self.note_btn.setEnabled(False)
        self.result_view.clear()
        prov_label = {"google": "Google", "mymemory": "MyMemory", "offline": tr("Çevrim dışı")}.get(used_provider, used_provider)
        self.status_lbl.setText(f"{resolved_src} → {target} • {prov_label} • {tr('Çevriliyor…')}")

        self._stop_worker()
        worker = _PopoverTranslateWorker(
            req_id,
            self._source_text,
            resolved_src,
            target,
            used_provider,
            translator_fn=self._translator_fn,
            parent=self,
        )
        worker.finished_ok.connect(self._on_worker_ok)
        worker.failed.connect(self._on_worker_failed)
        self._worker = worker
        worker.start()
        return True

    def _stop_worker(self):
        w = self._worker
        if w is not None:
            try:
                w.finished_ok.disconnect(self._on_worker_ok)
                w.failed.disconnect(self._on_worker_failed)
            except Exception:
                pass
            if w.isRunning():
                w.quit()
                w.wait(2500)
            self._worker = None

    def _on_worker_ok(self, request_id: int, translated: str, resolved_src: str, used_provider: str):
        if request_id != self._request_id:
            return
        self._translated_text = translated
        self.result_view.setPlainText(translated)
        self.copy_btn.setEnabled(bool(translated.strip()))
        self.note_btn.setEnabled(bool(translated.strip()))
        target = str(self.target_combo.currentData() or "tr")
        prov_label = {"google": "Google", "mymemory": "MyMemory", "offline": tr("Çevrim dışı")}.get(used_provider, used_provider)
        self.status_lbl.setText(f"{resolved_src} → {target} ({prov_label})")

    def _on_worker_failed(self, request_id: int, error_msg: str):
        if request_id != self._request_id:
            return
        self._translated_text = ""
        self.copy_btn.setEnabled(False)
        self.note_btn.setEnabled(False)
        self.status_lbl.setText(error_msg or tr("Çeviri tamamlanamadı"))

    def _copy_result(self):
        txt = self.result_view.toPlainText().strip()
        if not txt:
            return
        QApplication.clipboard().setText(txt)
        self.status_lbl.setText(tr("Kopyalandı"))

    def _emit_add_note(self):
        txt = self.result_view.toPlainText().strip()
        if txt:
            self.add_note_requested.emit(txt)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.hide()
            event.accept()
            return
        super().keyPressEvent(event)

    def shutdown(self):
        self._request_id += 1
        self._stop_worker()
        self.hide()
