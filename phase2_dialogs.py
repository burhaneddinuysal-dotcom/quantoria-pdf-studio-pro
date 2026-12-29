"""Phase 2 flagship dialogs: Multi-PDF Case Room, Bilingual Mirror PDF Translator, Audio Executive Briefing."""
from __future__ import annotations

from pathlib import Path
import threading

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout, QHBoxLayout,
    QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox,
    QPlainTextEdit, QProgressBar, QPushButton, QSpinBox, QTabWidget,
    QVBoxLayout, QWidget,
)

from audio_briefing import build_audio_briefing, export_audio_briefing
from bilingual_pdf import create_bilingual_pdf
from case_room import analyze_case_room, ask_case_room, export_case_room_markdown
from speech_studio_ui import parse_pages
from studio_preferences import Preferences
from translation_engine import LANGUAGE_LABELS
from ui_languages import tr
from ui_theme import DARK_STYLE, STYLE, command_icon


def _dialog_style(owner) -> str:
    return DARK_STYLE if getattr(owner, "dark_mode", False) else STYLE


class CaseRoomDialog(QDialog):
    """Multi-PDF Case & Research Room for cross-document comparison and cited offline Q&A."""

    def __init__(self, owner, initial_paths: list[str] | None = None, parent=None):
        super().__init__(parent or owner)
        self.owner = owner
        self._paths: list[str] = []
        self._last_analysis: dict | None = None
        self.setWindowTitle(tr("Quantoria • Çoklu PDF Vaka ve Araştırma Odası"))
        self.setStyleSheet(_dialog_style(owner))
        self.resize(900, 660)

        root = QVBoxLayout(self)
        root.setSpacing(10)

        top_lbl = QLabel(tr("Birden fazla PDF belgesini tek çalışma odasında karşılaştırın ve kanıtlı soru sorun."))
        top_lbl.setObjectName("muted")
        top_lbl.setWordWrap(True)
        root.addWidget(top_lbl)

        self.processing_badge = QLabel(tr("Veri İşleme: %100 Yerel / Çevrimdışı (veriler cihazdan çıkmaz)"))
        self.processing_badge.setObjectName("inspectorBadge")
        self.processing_badge.setWordWrap(True)
        root.addWidget(self.processing_badge)

        btn_row = QHBoxLayout()
        for label, cb, sec in (
            ("PDF Ekle…", self._pick_pdfs, True),
            ("Açık Sekmeleri Ekle", self._add_open_tabs, True),
            ("Seçiliyi Kaldır", self._remove_selected, True),
            ("Odayı Analiz Et", self.run_analysis, False),
            ("Markdown Rapor Kaydet…", self._save_markdown, True),
        ):
            btn = QPushButton(tr(label))
            if sec:
                btn.setObjectName("secondary")
            btn.clicked.connect(cb)
            btn_row.addWidget(btn)
        root.addLayout(btn_row)

        self.docs_list = QListWidget()
        self.docs_list.setProperty("interfaceUserItems", True)
        self.docs_list.setMaximumHeight(115)
        root.addWidget(self.docs_list)

        self.tabs = QTabWidget()
        root.addWidget(self.tabs, 1)

        # Tab 0: Karşılaştırma & Risk Matrisi
        cmp_w = QWidget()
        cmp_lay = QVBoxLayout(cmp_w)
        self.kpi_lbl = QLabel(tr("Analiz için en az bir PDF ekleyin ve 'Odayı Analiz Et' düğmesine basın."))
        self.kpi_lbl.setObjectName("inspectorBadge")
        self.kpi_lbl.setWordWrap(True)
        cmp_lay.addWidget(self.kpi_lbl)

        self.compare_text = QPlainTextEdit()
        self.compare_text.setReadOnly(True)
        self.compare_text.setMaximumHeight(165)
        cmp_lay.addWidget(self.compare_text)

        self.risk_list = QListWidget()
        self.risk_list.setProperty("interfaceUserItems", True)
        self.risk_list.setWordWrap(True)
        self.risk_list.itemClicked.connect(self._jump_to_evidence)
        cmp_lay.addWidget(self.risk_list, 1)
        self.tabs.addTab(cmp_w, tr("Karşılaştırma & Risk Matrisi"))

        # Tab 1: Çapraz Belge Soru-Cevap
        qa_w = QWidget()
        qa_lay = QVBoxLayout(qa_w)
        q_row = QHBoxLayout()
        self.question_edit = QLineEdit()
        self.question_edit.setPlaceholderText(tr("Tüm belgelerde ara: örn. cezai şart, teslim tarihi, ödeme…"))
        self.question_edit.returnPressed.connect(lambda: self.run_question())
        q_row.addWidget(self.question_edit, 1)
        ask_btn = QPushButton(tr("Sor"))
        ask_btn.clicked.connect(lambda: self.run_question())
        q_row.addWidget(ask_btn)
        qa_lay.addLayout(q_row)

        self.qa_list = QListWidget()
        self.qa_list.setProperty("interfaceUserItems", True)
        self.qa_list.setWordWrap(True)
        self.qa_list.itemClicked.connect(self._jump_to_evidence)
        qa_lay.addWidget(self.qa_list, 1)
        self.tabs.addTab(qa_w, tr("Çapraz Belge Soru-Cevap"))

        foot = QHBoxLayout()
        foot.addStretch(1)
        close_btn = QPushButton(tr("Kapat"))
        close_btn.setObjectName("secondary")
        close_btn.clicked.connect(self.accept)
        foot.addWidget(close_btn)
        root.addLayout(foot)

        self.add_paths(initial_paths or [])

    def add_paths(self, paths: list[str]) -> int:
        existing = {p.casefold() for p in self._paths}
        added = 0
        for raw in paths:
            if not raw:
                continue
            p = str(Path(raw).expanduser().resolve())
            if p.casefold() not in existing and Path(p).is_file():
                existing.add(p.casefold())
                self._paths.append(p)
                it = QListWidgetItem(f"{Path(p).name}   —   {Path(p).parent}")
                it.setData(Qt.ItemDataRole.UserRole, p)
                self.docs_list.addItem(it)
                added += 1
        return added

    def _pick_pdfs(self):
        files, _ = QFileDialog.getOpenFileNames(self, tr("Vaka Odasına PDF Ekle"), "", "PDF (*.pdf)")
        if files:
            self.add_paths(files)

    def _add_open_tabs(self):
        if hasattr(self.owner, "tabs"):
            paths = []
            for i in range(self.owner.tabs.count()):
                w = self.owner.tabs.widget(i)
                if getattr(w, "path", None):
                    paths.append(w.path)
            self.add_paths(paths)

    def _remove_selected(self):
        row = self.docs_list.currentRow()
        if 0 <= row < len(self._paths):
            self._paths.pop(row)
            self.docs_list.takeItem(row)

    def _jump_to_evidence(self, item: QListWidgetItem):
        data = item.data(Qt.ItemDataRole.UserRole)
        if not isinstance(data, dict):
            return
        path = data.get("path")
        page = max(0, int(data.get("page", 1)) - 1)
        if path and hasattr(self.owner, "open_path"):
            tab = self.owner.open_path(path)
            if tab is not None:
                quote = str(data.get("quote") or "")
                if quote and hasattr(tab, "jump_to_quote"):
                    tab.jump_to_quote(page, quote)
                elif hasattr(tab, "goto"):
                    tab.goto(page)
                if hasattr(self.owner, "refresh"):
                    self.owner.refresh()

    def run_analysis(self) -> dict | None:
        if not self._paths:
            QMessageBox.information(self, tr("Vaka Odası"), tr("Analiz edilecek en az bir PDF seçin."))
            return None
        try:
            res = analyze_case_room(self._paths)
        except Exception as exc:
            QMessageBox.warning(self, tr("Vaka Odası"), str(exc))
            return None
        self._last_analysis = res
        self.kpi_lbl.setText(
            f"{res['document_count']} PDF  •  {res['total_pages']} {tr('sayfa')}  •  "
            f"{len(res['shared_keywords'])} {tr('ortak kavram')}"
        )
        lines = []
        for d in res["documents"]:
            amts = ", ".join(d["amounts"][:3]) or "-"
            lines.append(f"• {d['name']} ({d['pages']} s.) — Risk: {d['risk_score']}/100 — {amts}")
        if res["shared_keywords"]:
            lines.append("\n" + tr("Ortak Kavramlar") + ": " + ", ".join(res["shared_keywords"]))
        if res["divergences"]:
            lines.append("\n" + tr("Ayrışmalar") + ":")
            lines.extend(f"  - {dv}" for dv in res["divergences"])
        self.compare_text.setPlainText("\n".join(lines))

        self.risk_list.clear()
        for cat, items in res["risk_matrix"].items():
            for it in items:
                row = QListWidgetItem(
                    f"[{cat}] {it['file']} (S.{it['page']}, {it['severity'].upper()}): {it['excerpt']}"
                )
                row.setData(
                    Qt.ItemDataRole.UserRole,
                    {"path": it["path"], "page": it["page"], "quote": it["excerpt"]},
                )
                self.risk_list.addItem(row)
        if self.risk_list.count() == 0:
            empty = QListWidgetItem(tr("Risk bulunamadı."))
            empty.setFlags(Qt.ItemFlag.NoItemFlags)
            self.risk_list.addItem(empty)
        return res

    def run_question(self, query: str | None = None) -> list[dict]:
        q = (self.question_edit.text() if query is None else query).strip()
        if query is not None:
            self.question_edit.setText(q)
        if not self._paths or not q:
            return []
        self.qa_list.clear()
        try:
            hits = ask_case_room(self._paths, q, top_k=10)
        except Exception as exc:
            QMessageBox.warning(self, tr("Vaka Odası"), str(exc))
            return []
        for h in hits:
            quote = str(h.get("quote") or h["excerpt"][:200])
            row = QListWidgetItem(
                f"{h['file']} — S.{h['page']} (Skor {h['score']})\n“{quote}”"
            )
            row.setData(
                Qt.ItemDataRole.UserRole,
                {"path": h["path"], "page": h["page"], "quote": quote},
            )
            self.qa_list.addItem(row)
        if not hits:
            empty = QListWidgetItem(tr("Bu soruya uyan pasaj bulunamadı."))
            empty.setFlags(Qt.ItemFlag.NoItemFlags)
            self.qa_list.addItem(empty)
        self.tabs.setCurrentIndex(1)
        return hits

    def _save_markdown(self):
        if self._last_analysis is None:
            if self.run_analysis() is None:
                return
        out, _ = QFileDialog.getSaveFileName(self, tr("Vaka Odası Raporunu Kaydet"), "vaka_odasi_raporu.md", "Markdown (*.md)")
        if not out:
            return
        saved = export_case_room_markdown(self._last_analysis, out)
        QMessageBox.information(self, tr("Vaka Odası"), tr("Rapor oluşturuldu:\n") + saved)


class _BilingualWorker(QThread):
    progressed = Signal(int, int)
    succeeded = Signal(dict)
    failed = Signal(str)

    def __init__(self, source, output, kwargs, translator=None):
        super().__init__()
        self._source = source
        self._output = output
        self._kwargs = dict(kwargs)
        self._translator = translator
        self._cancelled = threading.Event()

    def cancel(self):
        self._cancelled.set()

    def run(self):
        try:
            res = create_bilingual_pdf(
                self._source,
                self._output,
                translator=self._translator,
                progress_cb=lambda d, t: self.progressed.emit(d, t),
                cancel_check=self._cancelled.is_set,
                **self._kwargs,
            )
            self.succeeded.emit(res)
        except Exception as exc:
            self.failed.emit(str(exc) or exc.__class__.__name__)


class BilingualTranslateDialog(QDialog):
    """Export a layout-preserving bilingual mirror PDF or inline translated PDF."""

    def __init__(self, pdf_path: str | Path, page_count: int, password: str | None = None, parent=None, translator=None):
        super().__init__(parent)
        self._pdf_path = Path(pdf_path)
        self._page_count = max(1, int(page_count))
        self._password = password
        self._translator = translator
        self._worker: _BilingualWorker | None = None
        self.last_output: str = ""

        self.setWindowTitle(tr("Quantoria • Çift Dilli PDF Çevirisi"))
        self.setStyleSheet(_dialog_style(parent))
        self.resize(540, 360)

        root = QVBoxLayout(self)
        form = QFormLayout()
        root.addLayout(form)

        self.mode_combo = QComboBox()
        self.mode_combo.addItem(tr("Yan Yana Çift Dilli Ayna PDF (Sol: Orijinal / Sağ: Çeviri)"), "mirror")
        self.mode_combo.addItem(tr("Düzeni Koruyan Çevrilmiş PDF (Aynı Sayfa Üzerine)"), "overlay")
        form.addRow(tr("Düzen Modu:"), self.mode_combo)

        self.source_combo = QComboBox()
        self.target_combo = QComboBox()
        ordered_codes = ["en", "tr"] + [c for c in LANGUAGE_LABELS if c not in ("en", "tr")]
        for code in ordered_codes:
            label = LANGUAGE_LABELS[code]
            self.source_combo.addItem(label, code)
            self.target_combo.addItem(label, code)
        self.source_combo.setCurrentIndex(0)
        self.target_combo.setCurrentIndex(1)
        form.addRow(tr("Kaynak Dil:"), self.source_combo)
        form.addRow(tr("Hedef Dil:"), self.target_combo)

        self.provider_combo = QComboBox()
        self.provider_combo.addItem(tr("Argos Translate (Çevrimdışı)"), "offline")
        self.provider_combo.addItem(tr("MyMemory (Çevrimiçi)"), "mymemory")
        self.provider_combo.addItem(tr("Google Translate (Çevrimiçi)"), "google")
        self.provider_combo.setCurrentIndex(0)
        form.addRow(tr("Çeviri Sağlayıcısı:"), self.provider_combo)

        self.range_edit = QLineEdit(f"1-{self._page_count}")
        form.addRow(tr(f"Sayfa aralığı (1-{self._page_count}):"), self.range_edit)

        self.privacy_lbl = QLabel()
        self.privacy_lbl.setObjectName("muted")
        self.privacy_lbl.setWordWrap(True)
        root.addWidget(self.privacy_lbl)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setVisible(False)
        root.addWidget(self.progress_bar)

        self.status_lbl = QLabel(tr("Hazır"))
        self.status_lbl.setObjectName("muted")
        root.addWidget(self.status_lbl)

        btns = QHBoxLayout()
        btns.addStretch(1)
        self.btn_close = QPushButton(tr("Kapat"))
        self.btn_close.setObjectName("secondary")
        self.btn_close.clicked.connect(self._on_cancel)
        btns.addWidget(self.btn_close)
        self.btn_run = QPushButton(tr("Çift Dilli PDF Oluştur…"))
        self.btn_run.clicked.connect(self._start_clicked)
        btns.addWidget(self.btn_run)
        root.addLayout(btns)

        self.source_combo.currentIndexChanged.connect(self._sync_privacy)
        self.target_combo.currentIndexChanged.connect(self._sync_privacy)
        self.provider_combo.currentIndexChanged.connect(self._sync_privacy)
        self._sync_privacy()

    def _sync_privacy(self):
        prov = self.provider_combo.currentData()
        if prov == "offline":
            src = self.source_combo.currentData() or "en"
            dst = self.target_combo.currentData() or "tr"
            if self._translator is None:
                from translation_engine import has_offline_model
                if not has_offline_model(src, dst):
                    self.privacy_lbl.setText(
                        tr("Bu dil çifti için çevrimdışı model kurulu değil; tüm 18 dil için yukarıdan MyMemory veya Google Translate (Çevrimiçi) seçebilirsiniz.")
                    )
                    return
            self.privacy_lbl.setText(tr("Tamamen çevrimdışı: Belge metni cihaz dışına gönderilmez."))
        else:
            self.privacy_lbl.setText(tr("Çevrimiçi sağlayıcı: Seçilen sayfaların metin blokları çeviri servisine gönderilir."))

    def _start_clicked(self):
        try:
            pages = [p + 1 for p in parse_pages(self.range_edit.text(), self._page_count)]
        except Exception as exc:
            QMessageBox.warning(self, tr("Çift Dilli PDF Çevirisi"), str(exc))
            return
        suggested = str(self._pdf_path.with_name(f"{self._pdf_path.stem}_{self.target_combo.currentData()}.pdf"))
        out, _ = QFileDialog.getSaveFileName(self, tr("Çift Dilli PDF Kaydet"), suggested, "PDF (*.pdf)")
        if not out:
            return
        if self.provider_combo.currentData() == "offline" and self._translator is None:
            from translation_engine import has_offline_model
            src = self.source_combo.currentData() or "en"
            dst = self.target_combo.currentData() or "tr"
            if not has_offline_model(src, dst):
                switch_ok = QMessageBox.question(
                    self,
                    tr("Çevrim dışı dil modeli yok"),
                    tr("Seçilen dil çifti için çevrimdışı Argos modeli kurulu değil.\n\nTüm 18 dili destekleyen çevrimiçi Google Translate sağlayıcısına geçip devam etmek ister misiniz?"),
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                )
                if switch_ok != QMessageBox.StandardButton.Yes:
                    return
                idx = self.provider_combo.findData("google")
                if idx >= 0:
                    self.provider_combo.setCurrentIndex(idx)
                self.start_job(pages, out)
                return
        if self.provider_combo.currentData() != "offline":
            if QMessageBox.question(self, tr("Veri aktarımı"), tr("Seçilen PDF sayfalarının metni dış çeviri hizmetine gönderilecek. Gizli veri varsa devam etmeyin. Onaylıyor musunuz?"), QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
                return
        self.start_job(pages, out)

    def start_job(self, page_numbers: list[int], out_path: str | Path):
        self.btn_run.setEnabled(False)
        self.btn_close.setText(tr("İptal et"))
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)
        kwargs = {
            "source_lang": self.source_combo.currentData(),
            "target_lang": self.target_combo.currentData(),
            "provider": self.provider_combo.currentData(),
            "mode": self.mode_combo.currentData(),
            "page_numbers": list(page_numbers),
            "password": self._password,
        }
        self._worker = _BilingualWorker(str(self._pdf_path), str(out_path), kwargs, translator=self._translator)
        self._worker.progressed.connect(lambda d, t: self.progress_bar.setValue(int(round(d * 100 / max(1, t)))))
        self._worker.succeeded.connect(self._on_done)
        self._worker.failed.connect(self._on_err)
        self._worker.start()

    def _on_done(self, res: dict):
        self.last_output = res.get("output", "")
        self.btn_run.setEnabled(True)
        self.btn_close.setText(tr("Kapat"))
        self.progress_bar.setValue(100)
        self.status_lbl.setText(tr("Tamamlandı: ") + self.last_output)
        self.accept()

    def _on_err(self, msg: str):
        self.btn_run.setEnabled(True)
        self.btn_close.setText(tr("Kapat"))
        self.status_lbl.setText(tr("Hata: ") + msg)
        QMessageBox.warning(self, tr("Çift Dilli PDF Çevirisi"), msg)

    def _on_cancel(self):
        if self._worker is not None and self._worker.isRunning():
            self._worker.cancel()
            self._worker.wait(3000)
            return
        self.reject()

    def closeEvent(self, event):
        if self._worker is not None and self._worker.isRunning():
            self._worker.cancel()
            self._worker.wait(3000)
        super().closeEvent(event)


class _BriefingWorker(QThread):
    succeeded = Signal(dict)
    failed = Signal(str)

    def __init__(self, pdf_path, out_path, kwargs, exporter=None):
        super().__init__()
        self._pdf_path = str(pdf_path)
        self._out_path = str(out_path)
        self._kwargs = dict(kwargs)
        self._exporter = exporter

    def run(self):
        try:
            res = export_audio_briefing(
                self._pdf_path,
                self._out_path,
                synthesizer=self._exporter,
                **self._kwargs,
            )
            self.succeeded.emit(res)
        except Exception as exc:
            self.failed.emit(str(exc) or exc.__class__.__name__)


class AudioBriefingDialog(QDialog):
    """5-Minute Executive Audio Briefing preview, live playback, and MP3/WAV export dialog."""

    def __init__(
        self,
        owner,
        pdf_path: str | Path,
        preferences: Preferences,
        local_voices: list[str] = (),
        password: str | None = None,
        parent=None,
        exporter=None,
    ):
        super().__init__(parent or owner)
        self.owner = owner
        self._pdf_path = Path(pdf_path)
        self._preferences = preferences
        self._local_voices = list(local_voices)
        self._password = password
        self._exporter = exporter
        self._worker: _BriefingWorker | None = None
        self._briefing_lang = "tr"

        self.setWindowTitle(tr("Quantoria • Sesli Özet Brifing"))
        self.setStyleSheet(_dialog_style(owner))
        self.resize(620, 500)

        root = QVBoxLayout(self)
        opts_row = QHBoxLayout()
        opts_row.addWidget(QLabel(tr("Özet Cümle Sayısı:")))
        self.points_spin = QSpinBox()
        self.points_spin.setRange(3, 15)
        self.points_spin.setValue(8)
        opts_row.addWidget(self.points_spin)

        self.risks_chk = QCheckBox(tr("Risk Bulgularını Dahil Et"))
        self.risks_chk.setChecked(True)
        opts_row.addWidget(self.risks_chk)
        opts_row.addStretch(1)

        refresh_btn = QPushButton(tr("Brifingi Yenile"))
        refresh_btn.setObjectName("secondary")
        refresh_btn.clicked.connect(self.refresh_briefing)
        opts_row.addWidget(refresh_btn)
        root.addLayout(opts_row)

        self.duration_badge = QLabel()
        self.duration_badge.setObjectName("inspectorBadge")
        root.addWidget(self.duration_badge)

        self.script_edit = QPlainTextEdit()
        root.addWidget(self.script_edit, 1)

        form = QFormLayout()
        self.mode_combo = QComboBox()
        self.mode_combo.addItem(tr("MP3 — Microsoft Neural TTS (Çevrimiçi stüdyo)"), "neural_mp3")
        self.mode_combo.addItem(tr("WAV — Yerel Windows TTS (Çevrimdışı)"), "local_wav")
        default_mode = "neural_mp3" if getattr(preferences, "speech_engine", "local") == "neural" else "local_wav"
        self.mode_combo.setCurrentIndex(max(0, self.mode_combo.findData(default_mode)))
        form.addRow(tr("Dışa Aktarım Motoru:"), self.mode_combo)

        from speech_languages import all_speech_language_choices
        self.language_combo = QComboBox()
        for label, code in all_speech_language_choices():
            self.language_combo.addItem(label, code)
        pref_lang = getattr(preferences, "speech_language", "auto")
        lang_idx = self.language_combo.findData(pref_lang)
        self.language_combo.setCurrentIndex(lang_idx if lang_idx >= 0 else 0)
        self.language_combo.currentIndexChanged.connect(lambda: self.refresh_briefing())
        form.addRow(tr("Konuşma dili"), self.language_combo)
        root.addLayout(form)

        btns = QHBoxLayout()
        self.btn_listen = QPushButton(tr("Şimdi Dinle"))
        self.btn_listen.setIcon(command_icon("headphones", color="#ffffff"))
        self.btn_listen.clicked.connect(self._listen_now)
        btns.addWidget(self.btn_listen)

        self.btn_save = QPushButton(tr("Ses Dosyası Olarak Kaydet…"))
        self.btn_save.setObjectName("secondary")
        self.btn_save.clicked.connect(self._save_audio)
        btns.addWidget(self.btn_save)
        btns.addStretch(1)

        close_btn = QPushButton(tr("Kapat"))
        close_btn.setObjectName("secondary")
        close_btn.clicked.connect(self.accept)
        btns.addWidget(close_btn)
        root.addLayout(btns)

        self.refresh_briefing()

    def refresh_briefing(self):
        try:
            selected_lang = self.language_combo.currentData() or getattr(self._preferences, "speech_language", "auto")
            info = build_audio_briefing(
                str(self._pdf_path),
                password=self._password,
                max_points=self.points_spin.value(),
                include_risks=self.risks_chk.isChecked(),
                language=selected_lang,
            )
            self._briefing_lang = info["language"]
            self.script_edit.setPlainText(info["script"])
            mins, secs = divmod(info["estimated_seconds"], 60)
            self.duration_badge.setText(
                f"{info['word_count']} {tr('kelime')}  •  ~{mins}:{secs:02d}  •  "
                f"{info['points_count']} {tr('madde')}  •  {info['risk_count']} {tr('risk')}"
            )
        except Exception as exc:
            self.script_edit.setPlainText(str(exc))
            self.duration_badge.setText(tr("Brifing oluşturulamadı"))

    def _listen_now(self):
        script = self.script_edit.toPlainText().strip()
        if script and hasattr(self.owner, "play_briefing_text"):
            self.owner.play_briefing_text(script, self._briefing_lang)

    def _save_audio(self):
        mode = self.mode_combo.currentData()
        ext = "mp3" if mode == "neural_mp3" else "wav"
        suggested = str(self._pdf_path.with_name(f"{self._pdf_path.stem}_brifing.{ext}"))
        out, _ = QFileDialog.getSaveFileName(self, tr("Sesli Brifingi Kaydet"), suggested, f"Audio (*.{ext})")
        if out:
            if mode == "neural_mp3" and QMessageBox.question(self, tr("Veri aktarımı"), tr("Özet metni çevrimiçi Microsoft ses hizmetine gönderilecek. Onaylıyor musunuz?"), QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
                return
            self.start_export_job(out)

    def start_export_job(self, out_path: str | Path):
        self.btn_save.setEnabled(False)
        selected_lang = self.language_combo.currentData() or self._briefing_lang
        kwargs = {
            "mode": self.mode_combo.currentData(),
            "language": self._briefing_lang if selected_lang == "auto" else selected_lang,
            "voice": getattr(self._preferences, "speech_voice", ""),
            "rate": float(getattr(self._preferences, "speech_rate", 0)) / 100.0,
            "max_points": self.points_spin.value(),
            "include_risks": self.risks_chk.isChecked(),
            "password": self._password,
        }
        self._worker = _BriefingWorker(str(self._pdf_path), str(out_path), kwargs, exporter=self._exporter)
        self._worker.succeeded.connect(self._on_export_done)
        self._worker.failed.connect(self._on_export_err)
        self._worker.start()

    def _on_export_done(self, res: dict):
        self.btn_save.setEnabled(True)
        out = res.get("output", "")
        notify = getattr(self.owner, "notify", None)
        if callable(notify):
            notify(tr("Sesli brifing hazır"), Path(out).name if out else "", path=out)
        else:
            QMessageBox.information(self, tr("Sesli Özet Brifing"), tr("Dosya oluşturuldu:\n") + out)

    def _on_export_err(self, msg: str):
        self.btn_save.setEnabled(True)
        QMessageBox.warning(self, tr("Sesli Özet Brifing"), msg)

    def closeEvent(self, event):
        if self._worker is not None and self._worker.isRunning():
            self._worker.wait(3000)
        super().closeEvent(event)
