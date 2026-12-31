"""Quantoria PDF Studio — desktop UI, v0.2 developer preview."""
from __future__ import annotations

import sys
import os
import tempfile
import threading
import time
from pathlib import Path

import pypdfium2 as pdfium
from PySide6.QtCore import Qt, QSize, QTimer, Signal, QMimeData, QEvent, QEventLoop, QUrl
from PySide6.QtGui import QAction, QDesktopServices, QImage, QKeySequence, QPixmap, QIcon, QPainter, QColor, QPen, QFont, QFontDatabase
from PySide6.QtPrintSupport import QPrintDialog, QPrinter
from PySide6.QtWidgets import (
    QApplication, QDialog, QDockWidget, QFileDialog, QHBoxLayout, QInputDialog, QLabel,
    QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMessageBox, QProgressBar, QPushButton,
    QScrollArea, QSlider, QSpinBox, QSplitter, QTabWidget, QToolBar, QVBoxLayout, QWidget,
    QStatusBar, QMenu, QAbstractItemView, QFrame, QGridLayout, QPlainTextEdit, QComboBox, QTabBar, QSizePolicy, QAbstractSpinBox, QToolButton,
)

from zoom_control import ZoomPercentEdit, PageNumberEdit
from pdf_scroll_area import PdfScrollArea
from pdf_rendering import render_page_pixmap as _pixmap_from_page
from search_engine import search_document, search_document_detailed
from selection_gestures import select_word_at, select_line_at, select_paragraph_at
from undo_history import PdfUndoHistory
from page_tools import add_blank_pages, insert_pdf_pages, duplicate_pages, move_pages
from pro_tools import (
    annotate_selection, annotate_selection_pages, apply_colored_highlights, apply_ink_drawings, clean_metadata,
    compute_safe_redaction_rects, optimize_pdf, place_image, redact_area, redact_areas,
    verify_redaction_output,
)
from pdf_core import (
    merge, merge_advanced, extract, delete_pages, rotate, encrypt, metadata, parse_pages,
    reorder, split_every, add_note, export_text, images_to_pdf, pdf_to_images, add_text_box,
    update_text_box, delete_text_box, add_watermark, add_watermark_advanced, add_page_numbers,
    replace_text_at, find_word_at, search_words, words_on_page, selected_word_range, insert_text_at,
)

from ui_theme import STYLE, DARK_STYLE, command_icon, language_badge_icon, set_icon_theme
from original_icons import section_icon
from studio_preferences import PreferenceStore, Preferences
from licensing import LicenseStore, requires_pro
from preferences_dialog import PreferencesDialog
from reading_tools import available_local_voices
from speech_studio_ui import AudiobookExportDialog, SpeechStudioBar
from ui_languages import LANGUAGES, LANGUAGE_CHOICES, install_languages, source_text, tr


def _ui_font():
    base = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent))
    font_id = QFontDatabase.addApplicationFont(str(base / 'assets' / 'DejaVuSans.ttf'))
    bundled = QFontDatabase.applicationFontFamilies(font_id) if font_id >= 0 else []
    if os.name == 'nt':
        installed = set(QFontDatabase.families())
        for preferred in ('Segoe UI Variable Text', 'Segoe UI'):
            if preferred in installed:
                return QFont(preferred, 10)
    return QFont(bundled[0] if bundled else 'Segoe UI', 10)




from ui_home import HomePage
from ui_document_tab import ClickablePage, DocumentTab


def application_icon():
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return QIcon(str(base / "assets" / "quantoria-app-icon.ico"))


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowIcon(application_icon())
        self.setFont(_ui_font())
        self.preference_store = PreferenceStore(install_languages().settings)
        self.preferences = self.preference_store.load()
        from niche_workflows import get_niche_profile
        self.niche_profile = get_niche_profile(
            str(self.preference_store.settings.value('studio/niche_profile', 'general'))
        ).key
        self.license_store = LicenseStore(self.preference_store.settings, free_edition=True)
        self.speech_reader = None
        self._online_translate_session_approved: set[str] = set()
        self._split_vertical = False
        self._split_sync = False
        self._split_sync_busy = False
        from toast_notifications import ToastManager
        self.toasts = ToastManager(self)
        self._fullscreen_state = None
        self.focus_mode = False
        self._focus_prev_bars = None
        self.presentation_timer = QTimer(self)
        self.presentation_timer.timeout.connect(self._presentation_next)
        self._session_checkpoint_timer = QTimer(self)
        self._session_checkpoint_timer.setSingleShot(True)
        self._session_checkpoint_timer.setInterval(250)
        self._session_checkpoint_timer.timeout.connect(self._checkpoint_open_session)
        self._pending_inplace = {}
        self._pending_backups = {}
        self.undo_history = PdfUndoHistory(limit=20)
        self.setWindowTitle('Quantoria PDF Studio — ' + ('Pro Desktop' if self.license_store.current().pro else 'Free') + ' — Workspace 2.0')
        self.resize(1350, 850)
        self.dark_mode = bool(self.preference_store.settings.value('ui/dark_mode', False, type=bool))
        set_icon_theme(self.dark_mode)
        self.setStyleSheet(DARK_STYLE if self.dark_mode else STYLE)
        self.workspace_splitter = QSplitter(Qt.Orientation.Horizontal)
        self.split_pane = None
        self.tabs = QTabWidget()
        self.tabs.setTabsClosable(True)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        self.tabs.currentChanged.connect(self._on_main_tab_changed)
        self.tabs.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tabs.customContextMenuRequested.connect(self._on_tabs_widget_context_menu)
        self.tabs.tabBar().setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tabs.tabBar().customContextMenuRequested.connect(self._on_tab_bar_context_menu)
        self.workspace_splitter.addWidget(self.tabs)
        from studio_inspector import StudioInspectorPanel
        body_host = QWidget()
        body_lay = QHBoxLayout(body_host)
        body_lay.setContentsMargins(0, 0, 0, 0)
        body_lay.setSpacing(0)
        body_lay.addWidget(self.workspace_splitter, 1)
        self.inspector_panel = StudioInspectorPanel(self)
        self.inspector_panel.hide()
        self.inspector_panel.page_jump_requested.connect(self.goto)
        body_lay.addWidget(self.inspector_panel, 0)
        central_host = QWidget()
        central_layout = QVBoxLayout(central_host)
        central_layout.setContentsMargins(0, 0, 0, 0)
        central_layout.setSpacing(0)
        central_layout.addWidget(body_host, 1)
        self.speech_bar = SpeechStudioBar(self)
        self.speech_bar.hide()
        self.speech_bar.sync_from_preferences(self.preferences)
        self.speech_bar.play_pause_clicked.connect(self._speech_bar_play_pause)
        self.speech_bar.stop_clicked.connect(self.stop_reading)
        self.speech_bar.prev_clicked.connect(self.prev_speech_sentence)
        self.speech_bar.next_clicked.connect(self.next_speech_sentence)
        self.speech_bar.audiobook_clicked.connect(self.export_audiobook_dialog)
        self.speech_bar.settings_changed.connect(self._on_speech_bar_settings_changed)
        central_layout.addWidget(self.speech_bar)
        self.setCentralWidget(central_host)
        self.setStatusBar(QStatusBar())
        self._build_toolbar()
        self.setAcceptDrops(True)
        self.home = HomePage(self)
        self.tabs.addTab(self.home, command_icon('home'), 'Başlangıç')
        self.tabs.tabBar().setTabButton(0, QTabBar.ButtonPosition.RightSide, None)
        self.tabs.tabBar().setTabButton(0, QTabBar.ButtonPosition.LeftSide, None)
        self._build_menus()
        self.interface_languages = install_languages()
        self.interface_languages.changed.connect(self._sync_language_actions)
        self._sync_language_actions(self.interface_languages.code)
        font = self.font()
        font.setPointSize(self.preferences.font_size)
        self.setFont(font)
        self.interface_languages.schedule()
        self.statusBar().showMessage('Quantoria PDF Studio — tüm işlemler yerel bilgisayarınızda')
        self._license_dialog_active = False
        self._access_locked = False
        self._access_action_states = []
        self._access_disabled_dialogs = []
        self._pending_startup_paths: list[str] = []
        self._pending_session_restore: bool = False
        self._op_busy = False
        self._last_op_metrics = None
        self.op_progress = QProgressBar()
        self.op_progress.setRange(0, 0)
        self.op_progress.setFixedWidth(110)
        self.op_progress.setFixedHeight(14)
        self.op_progress.setTextVisible(False)
        self.op_progress.hide()
        self.statusBar().addPermanentWidget(self.op_progress)
        self.doc_stats_label = QLabel()
        self.doc_stats_label.setObjectName('navMuted')
        self.statusBar().addPermanentWidget(self.doc_stats_label)
        self._zoom_slider_timer = QTimer(self)
        self._zoom_slider_timer.setSingleShot(True)
        self._zoom_slider_timer.setInterval(55)
        self._zoom_slider_timer.timeout.connect(self._apply_slider_zoom)
        self._pending_slider_zoom = 100
        self.zoom_slider = QSlider(Qt.Orientation.Horizontal)
        self.zoom_slider.setRange(25, 400)
        self.zoom_slider.setValue(100)
        self.zoom_slider.setFixedWidth(100)
        self.zoom_slider.setEnabled(False)
        self.zoom_slider.setToolTip(tr('Yakınlaştırma yüzdesi'))
        self.zoom_slider.valueChanged.connect(self._on_zoom_slider_changed)
        self.zoom_slider.sliderReleased.connect(self._apply_slider_zoom)
        self.statusBar().addPermanentWidget(self.zoom_slider)
        self.license_status = QPushButton()
        self.license_status.setObjectName('secondary')
        self.license_status.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.license_status.clicked.connect(self.show_license)
        self.statusBar().addPermanentWidget(self.license_status)
        self.access_timer = QTimer(self)
        self.access_timer.setInterval(30000)
        self.access_timer.timeout.connect(self._check_access)
        self.access_timer.start()
        self._check_access()
        self.store_controller = None
        if self.license_store.store_mode and not self.license_store.development:
            from store_controller import StoreController
            self.store_controller = StoreController(self.license_store, self)
            self.store_controller.changed.connect(self._check_access)
            self.store_controller.message.connect(self.statusBar().showMessage)
            QTimer.singleShot(0, self.store_controller.start)
        should_restore = (
            self.preferences.restore_session
            and not any(Path(arg).suffix.lower() == '.pdf' for arg in sys.argv[1:])
            and not os.environ.get('PYTEST_CURRENT_TEST')
            and QApplication.platformName() != 'offscreen'
        )
        if should_restore:
            if self.store_controller is not None and not self.license_store.access().allowed:
                self._pending_session_restore = True
            else:
                QTimer.singleShot(0, self.restore_last_session)


    def _sync_language_actions(self, code):
        for value, action in self.language_actions.items():
            action.setChecked(value == self.interface_languages.preference)
        if hasattr(self, 'doc_stats_label') and self.current() is not None:
            self.refresh()

    def show_tool_center(self):
        from tool_center import ToolCenter
        dialog = ToolCenter(self, self.preference_store.settings)
        dialog.exec()
        dialog.deleteLater()

    def toggle_inspector_panel(self, _checked=False):
        if not hasattr(self, 'inspector_panel'):
            return
        if self.inspector_panel.isVisible():
            self.inspector_panel.hide()
            return
        tab = self.current()
        self.inspector_panel.set_document(
            tab.path if tab else None,
            tab.password if tab else None,
            len(tab.pdf) if tab else 0,
        )
        self.inspector_panel.refresh_doc_stats()
        self.inspector_panel.show()

    def case_room_dialog(self, _checked=False):
        from phase2_dialogs import CaseRoomDialog
        open_paths = []
        for i in range(self.tabs.count()):
            w = self.tabs.widget(i)
            if isinstance(w, DocumentTab) and getattr(w, 'path', None):
                open_paths.append(w.path)
        dlg = CaseRoomDialog(self, initial_paths=open_paths, parent=self)
        dlg.exec()
        dlg.deleteLater()

    @requires_pro
    def bilingual_translate_dialog(self, _checked=False):
        tab = self.require()
        if tab is None:
            return
        from phase2_dialogs import BilingualTranslateDialog
        dlg = BilingualTranslateDialog(tab.path, len(tab.pdf), password=tab.password, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted and dlg.last_output:
            if QMessageBox.question(
                self,
                tr('Çift Dilli PDF Çevirisi'),
                tr('Çift dilli PDF oluşturuldu. Yeni sekmede açılsın mı?'),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            ) == QMessageBox.StandardButton.Yes:
                self.open_path(dlg.last_output)
        dlg.deleteLater()

    @requires_pro
    def document_translator_dialog(self, _checked=False):
        tab = self.require()
        if tab is None:
            return
        from document_translator_ui import DocumentTranslatorDialog
        dlg = DocumentTranslatorDialog(tab.path, len(tab.pdf), password=tab.password, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted and dlg.last_output:
            if dlg.last_output.lower().endswith('.pdf'):
                if QMessageBox.question(
                    self,
                    tr('Doküman Çevirisi'),
                    tr('Çevrilen PDF oluşturuldu. Yeni sekmede açılsın mı?'),
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                ) == QMessageBox.StandardButton.Yes:
                    self.open_path(dlg.last_output)
            else:
                self.notify(tr('Doküman çevirisi tamamlandı'), Path(dlg.last_output).name, path=dlg.last_output)
        dlg.deleteLater()

    def audio_briefing_dialog(self, _checked=False):
        tab = self.require()
        if tab is None:
            return
        from phase2_dialogs import AudioBriefingDialog
        dlg = AudioBriefingDialog(
            self,
            tab.path,
            self.preferences,
            local_voices=self._local_speech_voices(),
            password=tab.password,
            parent=self,
        )
        dlg.exec()
        dlg.deleteLater()

    def play_briefing_text(self, script: str, language: str = "auto"):
        try:
            self._speech_tab = self.current()
            if hasattr(self, 'speech_bar'):
                self.speech_bar.sync_from_preferences(self.preferences, self._local_speech_voices())
                self.speech_bar.show()
            self._reader().read_text(script, language=language)
        except Exception as exc:
            QMessageBox.warning(self, tr('Sesli Özet Brifing'), str(exc))

    @requires_pro
    def table_extractor_dialog(self, _checked=False):
        tab = self.require()
        if tab is None:
            return
        from phase3_dialogs import TableExtractorDialog
        dlg = TableExtractorDialog(tab.path, len(tab.pdf), password=tab.password, parent=self)
        dlg.exec()
        dlg.deleteLater()

    @requires_pro
    def watch_folder_dialog(self, _checked=False):
        from phase3_dialogs import WatchFolderDialog
        dlg = WatchFolderDialog(self.preference_store.settings, parent=self)
        dlg.exec()
        dlg.deleteLater()

    def set_niche_profile(self, profile_key: str):
        from niche_workflows import get_niche_profile
        prof = get_niche_profile(profile_key)
        self.niche_profile = prof.key
        self.preference_store.settings.setValue('studio/niche_profile', prof.key)
        self.preference_store.settings.sync()
        if hasattr(self, 'niche_combo'):
            idx = self.niche_combo.findData(prof.key)
            if idx >= 0:
                self.niche_combo.blockSignals(True)
                self.niche_combo.setCurrentIndex(idx)
                self.niche_combo.blockSignals(False)
        if hasattr(self, 'home'):
            self.home.apply_niche_profile(prof.key)
        self.statusBar().showMessage(tr(f'Uzmanlık profili değiştirildi: {prof.label}'), 3000)

    def show_command_palette(self, _checked=False):
        from studio_shell_dialogs import CommandPaletteDialog
        dlg = CommandPaletteDialog(self, self)
        dlg.exec()
        dlg.deleteLater()

    def open_playbook_dialog(self, _checked=False, *, playbook_key: str | None = None):
        from niche_workflows import get_niche_profile
        from studio_shell_dialogs import PlaybookDialog
        tab = self.current()
        src = tab.path if tab is not None else None
        pw = tab.password if tab is not None else None
        default_pb = get_niche_profile(getattr(self, 'niche_profile', 'general')).playbooks[0]
        dlg = PlaybookDialog(self, initial_key=playbook_key or default_pb, source=src, password=pw, parent=self)
        dlg.exec()
        dlg.deleteLater()

    def _check_access(self):
        access = self.license_store.access()
        paid = self.license_store.current().pro
        if access.allowed and access.expires_at:
            remaining = (access.expires_at - self.license_store.trial.now()).total_seconds()
            self.access_timer.setInterval(max(100, min(30000, int(remaining * 1000))))
        else:
            self.access_timer.setInterval(30000)
        free_mode = bool(getattr(self.license_store, "free_edition", False))
        if free_mode:
            self.setWindowTitle("Quantoria PDF Studio Pro — Workspace 2.0")
            self.license_status.setVisible(False)
        else:
            state = tr("Geliştirme • Tüm özellikler açık") if self.license_store.development else (
                "Pro Desktop" if paid else (
                    tr("Pro denemesi") + f" • {access.days_left} " + tr("gün kaldı") if access.allowed else tr("Lisans gerekli")))
            self.setWindowTitle(f"Quantoria PDF Studio — {state} — Workspace 2.0")
            self.license_status.setVisible(True)
            self.license_status.setText(state + " • " + tr("Lisans"))
            self.license_status.setToolTip(tr(access.reason) if access.reason else state)
        locked = not access.allowed
        if locked:
            self.stop_reading()
            self.presentation_timer.stop()
            from license_dialog import LicenseDialog
            from help_center import HelpCenter
            for dialog in self.findChildren(QDialog):
                ancestor = dialog
                exempt = False
                while ancestor and ancestor is not self:
                    if isinstance(ancestor, (LicenseDialog, HelpCenter)):
                        exempt = True
                        break
                    ancestor = ancestor.parentWidget()
                if dialog.isVisible() and dialog.isEnabled() and not exempt:
                    dialog.setEnabled(False)
                    self._access_disabled_dialogs.append(dialog)
        if locked != self._access_locked:
            self._access_locked = locked
            self.tabs.setEnabled(not locked)
            for toolbar in self.findChildren(QToolBar):
                toolbar.setEnabled(not locked)
            for dock in self.findChildren(QDockWidget):
                dock.setEnabled(not locked)
            if locked:
                self._access_action_states = []
                for action in self.menuBar().actions():
                    allowed = source_text(action.text()) in {"Yardım", "Dil / Language"}
                    if not allowed:
                        self._access_action_states.append((action, action.isEnabled()))
                        action.setEnabled(False)
                        if action.menu():
                            for command in action.menu().actions():
                                self._access_action_states.append((command, command.isEnabled()))
                                command.setEnabled(False)
            else:
                for action, enabled in self._access_action_states:
                    try:
                        action.setEnabled(enabled)
                    except RuntimeError:
                        pass
                self._access_action_states.clear()
            if not locked:
                for dialog in self._access_disabled_dialogs:
                    try:
                        dialog.setEnabled(True)
                    except RuntimeError:
                        pass
                self._access_disabled_dialogs.clear()
            else:
                self.statusBar().showMessage(tr(access.reason))
        if access.allowed:
            self._flush_pending_startup()
        return access.allowed

    def queue_startup_path(self, path: str):
        if self.store_controller is not None and not self.license_store.access().allowed:
            self._pending_startup_paths.append(path)
            self._pending_session_restore = False
        else:
            self.open_path(path)

    def _open_startup_paths(self, paths):
        if not self.license_store.access().allowed:
            return
        for p in paths:
            self.open_path(p)

    def _flush_pending_startup(self):
        if self._pending_startup_paths:
            paths = list(self._pending_startup_paths)
            self._pending_startup_paths.clear()
            self._pending_session_restore = False
            QTimer.singleShot(0, lambda ps=paths: self._open_startup_paths(ps))
        elif self._pending_session_restore:
            self._pending_session_restore = False
            QTimer.singleShot(0, self.restore_last_session)

    def show_license(self, *, auto_close_on_unlock: bool | None = None):
        if self._license_dialog_active:
            return
        if auto_close_on_unlock is None:
            auto_close_on_unlock = bool(getattr(self, '_auto_close_next_license', False))
        self._auto_close_next_license = False
        from license_dialog import LicenseDialog
        self._license_dialog_active = True
        try:
            dialog = LicenseDialog(self.license_store, self, auto_close_on_unlock=auto_close_on_unlock)
            dialog.exec()
            dialog.deleteLater()
        finally:
            self._license_dialog_active = False
            self._check_access()

    def ensure_pro(self):
        if self._check_access():
            return True
        if self.store_controller is not None and self.store_controller.busy:
            return False
        self._auto_close_next_license = True
        try:
            self.show_license()
        finally:
            self._auto_close_next_license = False
        return self._check_access()

    @requires_pro
    def show_certificates(self):
        tab = self.require()
        if tab is None:
            return
        from certificate_dialog import CertificateDialog
        dialog = CertificateDialog(tab.path, self)
        dialog.exec()

    @requires_pro
    def show_catalog(self):
        from catalog_dialog import CatalogDialog
        dialog = CatalogDialog(self)
        dialog.exec()

    @requires_pro
    def show_action_wizard(self):
        from action_wizard import ActionWizard
        dialog = ActionWizard(self.preference_store.settings, self)
        dialog.exec()

    @requires_pro
    def ocr_document(self):
        tab = self.require()
        if tab is None:
            return
        from ocr_dialog import OcrDialog
        dialog = OcrDialog(tab.path, len(tab.pdf), tab.index, tab.password, self)
        dialog.exec()

    @requires_pro
    def fill_pdf_form(self):
        tab = self.require()
        if tab is None:
            return
        from form_dialog import FillFormDialog
        from advanced_pdf_tools import fill_form_fields
        try:
            dialog = FillFormDialog(tab.path, tab.password, self)
            if dialog.exec() == QDialog.DialogCode.Accepted:
                output = self._prepare_safe_save('Form doldurma', '_form')
                if output:
                    self._run_op('Form doldurma', fill_form_fields, tab.path, output,
                                 dialog.updates(), password=tab.password)
        except Exception as exc:
            QMessageBox.warning(self, tr('Form doldurma'), str(exc))

    @requires_pro
    def place_pdf_tool(self, mode):
        tab = self.require()
        if tab is None:
            return
        from page_placement import PlacementDialog
        from advanced_pdf_tools import create_form_field, add_stamp, add_image_signature, add_measurement
        try:
            dialog = PlacementDialog(tab.path, tab.index, tab.password, mode, self)
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return
            if mode == 'form':
                output = self._prepare_safe_save('Form alanı ekleme', '_form')
            else:
                output = self._edit_output(tab.path)
            if not output:
                return
            page = dialog.page.value()-1
            options = {'password': tab.password}
            if mode == 'form':
                kind = dialog.kind.currentData()
                if kind in {'signature', 'radio', 'date', 'number'}:
                    from form_engine import create_advanced_field
                    self._run_op(
                        'Form alanı ekleme',
                        create_advanced_field,
                        tab.path,
                        output,
                        page,
                        dialog.bounds(),
                        dialog.name.text(),
                        kind=kind,
                        group_value=dialog.group_value.text(),
                        **options,
                    )
                else:
                    choices = [value.strip() for value in dialog.choices.text().split(',') if value.strip()]
                    self._run_op('Form alanı ekleme', create_form_field, tab.path, output, page,
                                 dialog.bounds(), dialog.name.text(), kind, choices, **options)
            elif mode == 'signature':
                self._run_op('Görsel imza', add_image_signature, tab.path, output, page,
                             dialog.bounds(), dialog.image_path, **options)
            elif mode == 'stamp':
                from ui_languages import source_text
                stamp_meta = dialog.stamp.currentData() or {}
                self._run_op(
                    'Damga',
                    add_stamp,
                    tab.path,
                    output,
                    page,
                    dialog.bounds(),
                    source_text(dialog.stamp.currentText()),
                    author=self.preferences.comment_author,
                    color=stamp_meta.get('color', '#1d4ed8'),
                    **options,
                )
            else:
                first, last = dialog.canvas.selection
                self._run_op('2D ölçüm', add_measurement, tab.path, output, page, first, last,
                             dialog.unit.currentText(), dialog.ratio.value(),
                             author=self.preferences.comment_author, **options)
        except Exception as exc:
            QMessageBox.warning(self, tr('PDF aracı'), str(exc))

    def _restore_tab_view(self, tab, page):
        if self.tabs.indexOf(tab) >= 0 and getattr(tab.pdf, 'raw', None):
            tab.goto(page)
            total = len(tab.pdf)
            if page > 0 and total > 1:
                pct = max(1, min(100, int(round(((page + 1) / total) * 100))))
                self.statusBar().showMessage(
                    f"Kaldığınız yerden devam edildi: Sayfa {page + 1} / {total} (%{pct})",
                    5000,
                )

    def _on_main_tab_changed(self, index: int):
        if index == 0 and hasattr(self, 'home') and hasattr(self.home, 'refresh_recent'):
            self.home.refresh_recent()
        self._schedule_session_checkpoint()
        self.refresh()

    def _update_recent_menu(self):
        self.recent_menu.clear()
        for path in self.preference_store.recent_files():
            action = QAction(command_icon('file'), path, self)
            action.setProperty('_icon_key', 'file')
            action.triggered.connect(lambda checked=False, value=path: self.open_path(value))
            self.recent_menu.addAction(action)
        self.recent_menu.setEnabled(bool(self.recent_menu.actions()))
        if hasattr(self, 'home') and hasattr(self.home, 'refresh_recent'):
            self.home.refresh_recent()

    def _update_workspaces_menu(self):
        menu = getattr(self, 'workspaces_menu', None)
        if menu is None:
            return
        menu.clear()
        save_act = QAction(command_icon('save'), tr('Açık Sekmeleri Çalışma Oturumu Olarak Kaydet…'), menu)
        save_act.triggered.connect(self.save_workspace_dialog)
        menu.addAction(save_act)
        manage_act = QAction(command_icon('layers'), tr('Çalışma Oturumlarını Yönet…'), menu)
        manage_act.triggered.connect(self.workspaces_dialog)
        menu.addAction(manage_act)
        workspaces = self.preference_store.list_workspaces() if hasattr(self.preference_store, 'list_workspaces') else []
        if workspaces:
            menu.addSeparator()
            for ws in workspaces[:12]:
                act = QAction(command_icon('layers'), f"{ws['name']} ({len(ws['tabs'])})", menu)
                act.setProperty('interfaceUserItems', True)
                act.triggered.connect(lambda _c=False, wid=ws['id']: self.open_workspace(wid))
                menu.addAction(act)

    def _fit_preferred(self, tab):
        if self.tabs.indexOf(tab) < 0 or not getattr(tab.pdf, 'raw', None):
            return
        if self.preferences.default_zoom == 'fit_page':
            width, height = tab.page_sizes[tab.index]
            tab.zoom = max(.25, min(4, (tab.scroll.viewport().width()-68)/width,
                                        (tab.scroll.viewport().height()-40)/height))
            tab.render()
        else:
            tab.fit_width()
        self.refresh()

    def _local_speech_voices(self):
        if not hasattr(self, '_cached_local_voices'):
            try:
                reader = self.speech_reader
                eng = (getattr(reader, '_local_engine', None) or getattr(reader, 'engine', None)) if reader else None
                self._cached_local_voices = available_local_voices(eng)
            except Exception:
                self._cached_local_voices = []
        return self._cached_local_voices

    def _reader(self):
        if getattr(self.preferences, "speech_engine", "local") == "neural":
            answer = QMessageBox.question(self, tr("Veri aktarımı"), tr("Okunacak belge metni çevrimiçi Microsoft ses hizmetine gönderilecek. Gizli veri varsa yerel sesi seçin. Onaylıyor musunuz?"), QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
            if answer != QMessageBox.StandardButton.Yes:
                raise ValueError(tr("Çevrimiçi seslendirme iptal edildi."))
        if self.speech_reader is None:
            from reading_tools import SpeechReader
            self.speech_reader = SpeechReader(self)
            self.speech_reader.status.connect(self.statusBar().showMessage)
            self.speech_reader.failed.connect(lambda message: QMessageBox.warning(self, tr('Sesli okuma'), message))
            self.speech_reader.highlight.connect(self._on_speech_highlight)
            self.speech_reader.highlight_cleared.connect(self._on_speech_cleared)
            self.speech_reader.progress.connect(self._on_speech_progress)
            self.speech_reader.state_updated.connect(self._on_speech_state)
        self.speech_reader.configure(self.preferences)
        return self.speech_reader

    def _on_speech_progress(self, current, total, language, voice):
        if hasattr(self, 'speech_bar'):
            self.speech_bar.update_progress(current, total, language, voice)

    def _on_speech_state(self, state):
        if hasattr(self, 'speech_bar'):
            self.speech_bar.update_state(state)

    def _speech_bar_play_pause(self):
        if self.speech_reader is not None and self.speech_reader.active:
            self.speech_reader.pause_resume()
        else:
            self.read_aloud(True)

    def _on_speech_bar_settings_changed(self):
        if not hasattr(self, 'speech_bar'):
            return
        if self.speech_reader is not None and self.speech_reader.active:
            self.speech_reader.stop()
        self.preferences = self.preference_store.save(self.speech_bar.apply_to_preferences(self.preferences))
        if self.speech_reader is not None:
            self.speech_reader.configure(self.preferences)

    def _on_speech_highlight(self, page_index, rects):
        tab = getattr(self, '_speech_tab', None)
        if tab is not None and self.tabs.indexOf(tab) >= 0:
            tab.set_speech_highlight(page_index, rects)

    def _on_speech_cleared(self):
        tab = getattr(self, '_speech_tab', None)
        if tab is not None and self.tabs.indexOf(tab) >= 0:
            tab.clear_speech_highlight()

    def read_aloud(self, to_end=False):
        tab = self.require()
        if tab:
            try:
                self._speech_tab = tab
                if hasattr(self, 'speech_bar'):
                    self.speech_bar.sync_from_preferences(self.preferences, self._local_speech_voices())
                    self.speech_bar.show()
                self._reader().read(tab.path, tab.index, to_end, tab.password)
            except Exception as exc:
                QMessageBox.warning(self, tr('Sesli okuma'), str(exc))

    def read_from_context(self, tab, page, x, y):
        rect = None
        if tab.selection and tab.selection[0] == page:
            payload = tab.selection[2]
            if payload and payload[1]:
                rect = payload[1][0]
        try:
            self._speech_tab = tab
            if hasattr(self, 'speech_bar'):
                self.speech_bar.sync_from_preferences(self.preferences, self._local_speech_voices())
                self.speech_bar.show()
            self._reader().read(tab.path, page, True, tab.password,
                                start_point=None if rect is not None else (x, y),
                                start_rect=rect)
        except Exception as exc:
            QMessageBox.warning(self, tr("Sesli okuma"), str(exc))

    def pause_reading(self):
        if self.speech_reader is not None:
            self.speech_reader.pause_resume()

    def prev_speech_sentence(self):
        if self.speech_reader is not None:
            self.speech_reader.prev_sentence()

    def next_speech_sentence(self):
        if self.speech_reader is not None:
            self.speech_reader.next_sentence()

    def toggle_speech_bar(self):
        if not hasattr(self, 'speech_bar'):
            return
        if self.speech_bar.isVisible():
            self.speech_bar.hide()
        else:
            self.speech_bar.sync_from_preferences(self.preferences, self._local_speech_voices())
            self.speech_bar.show()

    def export_audiobook_dialog(self):
        tab = self.require()
        if not tab:
            return
        dlg = AudiobookExportDialog(
            tab.path,
            len(tab.doc),
            self.preferences,
            local_voices=self._local_speech_voices(),
            password=tab.password,
            parent=self,
        )
        dlg.exec()

    def notify(self, title, message='', *, path=None, kind='success', allow_open=True, timeout_ms=8000):
        """Show a non-blocking toast card, optionally with Open / Show-in-folder actions."""
        toasts = getattr(self, 'toasts', None)
        if toasts is None:
            return None
        actions = []
        if path and Path(str(path)).exists():
            target = str(path)
            if allow_open:
                if target.lower().endswith('.pdf'):
                    actions.append((tr('Aç'), lambda p=target: self.open_path(p)))
                else:
                    actions.append((tr('Aç'), lambda p=target: QDesktopServices.openUrl(QUrl.fromLocalFile(p))))
            actions.append((tr('Klasörde Göster'), lambda p=target: self._reveal_file_in_explorer(p)))
        return toasts.show_toast(tr(title), tr(message), actions, timeout_ms=timeout_ms, kind=kind)

    def stop_reading(self):
        if self.speech_reader is not None:
            self.speech_reader.stop()

    def show_preferences(self, *_):
        voices = self._local_speech_voices()
        dialog = PreferencesDialog(self.preferences, voices, self)
        dialog.clear_history.clicked.connect(self._clear_recent_history)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.preferences = self.preference_store.save(dialog.values())
            font = self.font()
            font.setPointSize(self.preferences.font_size)
            self.setFont(font)
            self.interface_languages.set_language(dialog.language.currentData())
            if hasattr(self, 'smart_columns_action'):
                self.smart_columns_action.blockSignals(True)
                self.smart_columns_action.setChecked(bool(self.preferences.smart_column_selection))
                self.smart_columns_action.blockSignals(False)
            for i in range(self.tabs.count()):
                tab = self.tabs.widget(i)
                if isinstance(tab, DocumentTab):
                    tab.preferences = self.preferences
                    if hasattr(tab, 'set_smart_column_selection'):
                        tab.set_smart_column_selection(bool(self.preferences.smart_column_selection))
                    tab.render()
            self._sync_reading_mode_menu()
            if self.speech_reader:
                self.speech_reader.configure(self.preferences)
            if hasattr(self, 'speech_bar'):
                self.speech_bar.sync_from_preferences(self.preferences, voices)
            self._update_recent_menu()

    def _clear_recent_history(self):
        self.preference_store.clear_history()
        self._update_recent_menu()

    def toggle_fullscreen(self):
        if self.isFullScreen():
            self.exit_fullscreen()
            return
        tab = self.require()
        if not tab:
            return
        bars = [self.menuBar(), self.statusBar(), self.tabs.tabBar()] + self.findChildren(QToolBar)
        self._fullscreen_state = ([(bar, bar.isVisible()) for bar in bars],
                                  tab, tab.sidebar.isVisible(), self.isMaximized())
        for bar in bars:
            bar.hide()
        tab.sidebar.setVisible(self.preferences.fullscreen_sidebar)
        self.showFullScreen()
        self.presentation_timer.setInterval(max(1, self.preferences.fullscreen_seconds) * 1000)
        if self.preferences.fullscreen_seconds:
            self.presentation_timer.start()

    def exit_fullscreen(self):
        self.presentation_timer.stop()
        if self._fullscreen_state is None:
            return
        bars, tab, sidebar, maximized = self._fullscreen_state
        self._fullscreen_state = None
        self.showMaximized() if maximized else self.showNormal()
        for bar, visible in bars:
            bar.setVisible(visible)
        if self.tabs.indexOf(tab) >= 0:
            tab.sidebar.setVisible(sidebar)

    def toggle_focus_mode(self, checked=None):
        """Hide top quick/ribbon toolbars for distraction-free reading while keeping nav/search."""
        if checked is None:
            checked = not self.focus_mode
        checked = bool(checked)
        if checked == self.focus_mode:
            return
        self.focus_mode = checked
        quick = getattr(self, 'quick_toolbar', None)
        ribbon = getattr(self, 'ribbon', None)
        if checked:
            self._focus_prev_bars = (
                bool(quick.isVisible()) if quick is not None else True,
                bool(ribbon.isVisible()) if ribbon is not None else True,
            )
            if quick is not None:
                quick.hide()
            if ribbon is not None:
                ribbon.hide()
            self.statusBar().showMessage(tr('Odak okuma modu etkin (Ctrl+Shift+M ile çık)'), 4000)
        else:
            q_vis, r_vis = self._focus_prev_bars or (True, True)
            self._focus_prev_bars = None
            if quick is not None:
                quick.setVisible(q_vis)
            if ribbon is not None:
                ribbon.setVisible(r_vis)
            self.statusBar().showMessage(tr('Odak okuma modu kapatıldı'), 3000)
        if hasattr(self, 'focus_mode_action'):
            self.focus_mode_action.blockSignals(True)
            self.focus_mode_action.setChecked(self.focus_mode)
            self.focus_mode_action.blockSignals(False)

    def _presentation_next(self):
        tab = self.current()
        if not self.isFullScreen() or tab is None:
            self.presentation_timer.stop()
            return
        if tab.index + 1 < len(tab.pdf):
            self.goto(tab.index + 1)
        elif self.preferences.fullscreen_loop:
            self.goto(0)
        else:
            self.presentation_timer.stop()

    def current(self) -> DocumentTab | None:
        tab = self.tabs.currentWidget()
        return tab if isinstance(tab, DocumentTab) else None

    def _action(self, bar, label, method, shortcut=None, icon_key=None):
        resolved_key = icon_key or getattr(method, '__name__', 'file')
        action = QAction(command_icon(resolved_key), label, self)
        action.setProperty('_icon_key', resolved_key)
        if shortcut:
            action.setShortcut(QKeySequence(shortcut))
        action.setToolTip(label + (f'  ({shortcut})' if shortcut else ''))
        action.setStatusTip(label)
        action.triggered.connect(method)
        bar.addAction(action)
        return action

    _RIBBON_BREAK_BEFORE = {
        'Dosya': {'merge', 'print'},
        'Düzenle': {'replace_sel', 'highlight', 'vector'},
        'Sayfalar': {'insert_blank', 'delete_pages', 'reorder', 'export_pages'},
        'İncele': {'inspect', 'compare'},
        'Güvenlik': {'security_center', 'redact', 'compress'},
    }

    def _make_capsule(self, name='navCapsule'):
        box = QFrame()
        box.setObjectName(name)
        lay = QHBoxLayout(box)
        lay.setContentsMargins(3, 2, 3, 2)
        lay.setSpacing(2)
        return box, lay

    def _capsule_btn(self, action, *, icon_only=False, icon_size=15):
        btn = QToolButton()
        btn.setDefaultAction(action)
        btn.setObjectName('capsuleIconBtn' if icon_only else 'capsuleBtn')
        btn.setIconSize(QSize(icon_size, icon_size))
        btn.setAutoRaise(True)
        btn.setToolButtonStyle(
            Qt.ToolButtonStyle.ToolButtonIconOnly if icon_only
            else Qt.ToolButtonStyle.ToolButtonTextBesideIcon
        )
        return btn

    def _capsule_divider(self):
        sep = QFrame()
        sep.setObjectName('capsuleDivider')
        sep.setFrameShape(QFrame.Shape.NoFrame)
        return sep

    def _build_toolbar(self):
        def _nav_action(label, method, shortcut=None, icon_key=None):
            resolved_key = icon_key or getattr(method, '__name__', 'file')
            act = QAction(command_icon(resolved_key), label, self)
            act.setProperty('_icon_key', resolved_key)
            if shortcut:
                act.setShortcut(QKeySequence(shortcut))
            act.setToolTip(label + (f'  ({shortcut})' if shortcut else ''))
            act.setStatusTip(label)
            act.triggered.connect(method)
            self.addAction(act)
            return act

        def _expanding_spacer():
            sp = QWidget()
            sp.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
            return sp

        quick = QToolBar('Hızlı erişim', self)
        self.quick_toolbar = quick
        quick.setObjectName('quickBar')
        quick.setMovable(False)
        quick.setIconSize(QSize(16, 16))
        quick.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        quick.layout().setSpacing(4)
        quick.layout().setContentsMargins(12, 4, 12, 4)
        self.addToolBar(quick)
        brand = QLabel('Quantoria PDF Studio Pro')
        brand.setObjectName('toolbarBrand')
        quick.addWidget(brand)
        home = self._action(quick, 'Başlangıç', lambda: self.tabs.setCurrentIndex(0), icon_key='home')
        quick.widgetForAction(home).setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        open_act = self._action(quick, 'PDF aç', self.open_file, 'Ctrl+O', icon_key='folder')
        quick.widgetForAction(open_act).setObjectName('quickPrimaryBtn')
        undo_cap, undo_lay = self._make_capsule('navCapsule')
        undo = _nav_action('Geri al', self.undo_edit, 'Ctrl+Z', icon_key='undo')
        redo = _nav_action('Yeniden yap', self.redo_edit, 'Ctrl+Y', icon_key='redo')
        undo_lay.addWidget(self._capsule_btn(undo, icon_only=True, icon_size=15))
        undo_lay.addWidget(self._capsule_btn(redo, icon_only=True, icon_size=15))
        quick.addWidget(undo_cap)
        quick.addWidget(_expanding_spacer())
        track = QFrame()
        track.setObjectName('workspaceTrack')
        track_lay = QHBoxLayout(track)
        track_lay.setContentsMargins(3, 3, 3, 3)
        track_lay.setSpacing(0)
        self.workspace_tabs = QTabBar()
        self.workspace_tabs.setObjectName('workspaceTabs')
        self.workspace_tabs.setDrawBase(False)
        self.workspace_tabs.setExpanding(False)
        self.workspace_tabs.setIconSize(QSize(18, 18))
        self.workspace_tabs.setAccessibleName('Çalışma alanları')
        for name in ['Dosya', 'Düzenle', 'Sayfalar', 'İncele', 'Güvenlik']:
            index = self.workspace_tabs.addTab(section_icon(name), name)
            self.workspace_tabs.setTabData(index, name)
        self.workspace_tabs.setToolTip('İhtiyacınız olan araç grubuna geçin')
        track_lay.addWidget(self.workspace_tabs)
        quick.addWidget(track)
        quick.addWidget(_expanding_spacer())
        from niche_workflows import NICHE_PROFILES
        self.niche_combo = QComboBox()
        self.niche_combo.setObjectName('nicheSelector')
        self.niche_combo.setToolTip('Çalışma uzmanlık profili seçin')
        for key, prof in NICHE_PROFILES.items():
            self.niche_combo.addItem(prof.label, key)
        niche_idx = max(0, self.niche_combo.findData(self.niche_profile))
        self.niche_combo.setCurrentIndex(niche_idx)
        self.niche_combo.currentIndexChanged.connect(
            lambda _i: self.set_niche_profile(self.niche_combo.currentData())
        )
        quick.addWidget(self.niche_combo)

        self.palette_btn = QPushButton('Komut Paleti  Ctrl+K')
        self.palette_btn.setObjectName('paletteTriggerBtn')
        self.palette_btn.setIcon(command_icon('command'))
        self.palette_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.palette_btn.setToolTip('Komut Paleti (Ctrl+K / Ctrl+Shift+P)')
        self.palette_btn.clicked.connect(self.show_command_palette)
        quick.addWidget(self.palette_btn)

        self.palette_shortcut_act = QAction(command_icon('command'), 'Komut Paleti…', self)
        self.palette_shortcut_act.setProperty('_icon_key', 'command')
        self.palette_shortcut_act.setShortcuts([QKeySequence('Ctrl+K'), QKeySequence('Ctrl+Shift+P')])
        self.palette_shortcut_act.triggered.connect(self.show_command_palette)
        self.addAction(self.palette_shortcut_act)

        self._action(quick, 'İş Akışları', self.open_playbook_dialog, icon_key='workflow')
        self._action(quick, 'Tüm Araçlar', self.show_tool_center, icon_key='show_tool_center')
        self.inspector_action = self._action(
            quick,
            'Stüdyo Paneli',
            self.toggle_inspector_panel,
            shortcut='Ctrl+Shift+I',
            icon_key='sidebar',
        )
        self.inspector_action.setToolTip(tr('Stüdyo panelini aç / kapat (Ctrl+Shift+I)'))
        self.theme_toggle_btn = QToolButton()
        self.theme_toggle_btn.setObjectName('capsuleIconBtn')
        self.theme_toggle_btn.setIconSize(QSize(16, 16))
        self.theme_toggle_btn.setIcon(command_icon('sun' if self.dark_mode else 'moon'))
        self.theme_toggle_btn.setToolTip('Açık temaya geç' if self.dark_mode else 'Karanlık temaya geç')
        self.theme_toggle_btn.clicked.connect(lambda _=False: self.toggle_dark_theme())
        quick.addWidget(self.theme_toggle_btn)

        self.reading_mode_btn = QToolButton()
        self.reading_mode_btn.setObjectName('capsuleIconBtn')
        self.reading_mode_btn.setIconSize(QSize(16, 16))
        self.reading_mode_btn.setIcon(command_icon('view'))
        self.reading_mode_btn.setToolTip('Okuma modu (Normal / Sepya / Gece)')
        self.reading_mode_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        reading_menu = QMenu(self.reading_mode_btn)
        self.reading_mode_actions = {}
        for key, label in (('normal', 'Normal sayfa'), ('sepia', 'Sepya (sıcak kağıt)'), ('night', 'Akıllı gece okuma')):
            act = reading_menu.addAction(label)
            act.setCheckable(True)
            act.setChecked(self.preferences.appearance == key)
            act.triggered.connect(lambda _c=False, k=key: self.set_page_appearance(k))
            self.reading_mode_actions[key] = act
        self.reading_mode_btn.setMenu(reading_menu)
        quick.addWidget(self.reading_mode_btn)

        self.ribbon = QToolBar('Çalışma alanı araçları', self)
        self.ribbon.setObjectName('ribbonBar')
        self.ribbon.setMovable(False)
        self.ribbon.setIconSize(QSize(15, 15))
        self.ribbon.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.ribbon.layout().setSpacing(1)
        self.ribbon.layout().setContentsMargins(10, 4, 10, 4)
        self.addToolBarBreak()
        self.addToolBar(self.ribbon)
        self.workspace_tabs.currentChanged.connect(
            lambda index: self._show_workspace(self.workspace_tabs.tabData(index)))
        self._show_workspace('Dosya')
        self.addToolBarBreak()

        nav = QToolBar('Gezinme ve arama', self)
        self.nav_toolbar = nav
        nav.setObjectName('navigationBar')
        nav.setMovable(False)
        nav.setIconSize(QSize(15, 15))
        nav.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        nav.layout().setSpacing(6)
        nav.layout().setContentsMargins(12, 4, 12, 4)
        self.addToolBar(nav)

        # 1. Page Navigation Capsule
        page_cap, page_lay = self._make_capsule('navCapsule')
        previous = _nav_action('Önceki sayfa', lambda: self.navigate(-1), 'PgUp', 'left')
        page_lay.addWidget(self._capsule_btn(previous, icon_only=True))
        self.page_box = PageNumberEdit()
        self.page_box.setAccessibleName('Sayfa numarası')
        self.page_box.setToolTip('Sayfa numarası yazıp Enter’a basın.')
        self.page_box.valueChanged.connect(lambda value: self.goto(value - 1))
        page_lay.addWidget(self.page_box)
        self.total_label = QLabel('/ 0')
        self.total_label.setObjectName('navMuted')
        page_lay.addWidget(self.total_label)
        following = _nav_action('Sonraki sayfa', lambda: self.navigate(1), 'PgDown', 'right')
        page_lay.addWidget(self._capsule_btn(following, icon_only=True))
        nav.addWidget(page_cap)

        # 2. Zoom & Fit Capsule
        zoom_cap, zoom_lay = self._make_capsule('navCapsule')
        smaller = _nav_action('Uzaklaştır', lambda: self.zoom(.8), 'Ctrl+-', 'minus')
        zoom_lay.addWidget(self._capsule_btn(smaller, icon_only=True))
        self.zoom_box = ZoomPercentEdit()
        self.zoom_box.setAccessibleName('Yakınlaştırma yüzdesi')
        self.zoom_box.setToolTip('25–400 arası yüzde yazın ve Enter’a basın.')
        self.zoom_box.setEnabled(False)
        self.zoom_box.valueChanged.connect(self.set_zoom_percent)
        zoom_lay.addWidget(self.zoom_box)
        larger = _nav_action('Yakınlaştır', lambda: self.zoom(1.25), 'Ctrl++', 'plus')
        larger.setShortcuts([QKeySequence('Ctrl++'), QKeySequence('Ctrl+=')])
        zoom_lay.addWidget(self._capsule_btn(larger, icon_only=True))
        self.reset_zoom_action = QAction(command_icon('fit_page'), 'Gerçek boyut (%100)', self)
        self.reset_zoom_action.setProperty('_icon_key', 'fit_page')
        self.reset_zoom_action.setShortcut(QKeySequence('Ctrl+0'))
        self.reset_zoom_action.setToolTip('Gerçek boyut (%100)  (Ctrl+0)')
        self.reset_zoom_action.triggered.connect(lambda _c=False: self.set_zoom_percent(100))
        self.addAction(self.reset_zoom_action)
        zoom_lay.addWidget(self._capsule_divider())
        fit_w = _nav_action('Genişliğe sığdır', self.fit_width, icon_key='fit')
        fit_p = _nav_action('Sayfaya sığdır', self.fit_page, icon_key='fit_page')
        zoom_lay.addWidget(self._capsule_btn(fit_w, icon_only=False))
        zoom_lay.addWidget(self._capsule_btn(fit_p, icon_only=False))
        nav.addWidget(zoom_cap)

        # 3. View Mode Capsule
        view_cap, view_lay = self._make_capsule('navCapsule')
        self.hand_action = QAction(command_icon('hand'), 'El Aracı', self)
        self.hand_action.setProperty('_icon_key', 'hand')
        self.hand_action.setCheckable(True)
        self.hand_action.setToolTip('Metin seçimi yerine sayfayı sürükleyerek kaydırın')
        self.hand_action.toggled.connect(self.toggle_hand_mode)
        self.facing_action = QAction(command_icon('compare'), 'Çift Sayfa', self)
        self.facing_action.setProperty('_icon_key', 'compare')
        self.facing_action.setCheckable(True)
        self.facing_action.setToolTip('İki sayfayı yan yana görüntüleyin')
        self.facing_action.toggled.connect(self.toggle_facing_mode)
        self.smart_columns_action = QAction(command_icon('text'), 'Sütun düzenine göre metin seç', self)
        self.smart_columns_action.setProperty('_icon_key', 'text')
        self.smart_columns_action.setCheckable(True)
        self.smart_columns_action.setChecked(bool(getattr(self.preferences, 'smart_column_selection', True)))
        self.smart_columns_action.setToolTip('İkili ve çok sütunlu PDF sayfalarında metni sütun okuma sırasına göre seçin')
        self.smart_columns_action.toggled.connect(self.toggle_smart_column_selection)
        self.sidebar_action = QAction(command_icon('sidebar'), 'Yan Panel', self)
        self.sidebar_action.setProperty('_icon_key', 'sidebar')
        self.sidebar_action.setShortcut(QKeySequence('F4'))
        self.sidebar_action.setToolTip('Sayfa, yer imi, yorum ve ek panelini aç/kapat (F4)')
        self.sidebar_action.triggered.connect(self.toggle_sidebar)
        self.addAction(self.sidebar_action)
        self.focus_mode_action = QAction(command_icon('fit_page'), 'Odak okuma modu', self)
        self.focus_mode_action.setProperty('_icon_key', 'fit_page')
        self.focus_mode_action.setCheckable(True)
        self.focus_mode_action.setChecked(False)
        self.focus_mode_action.setShortcut(QKeySequence('Ctrl+Shift+M'))
        self.focus_mode_action.setToolTip('Üst araç çubuklarını gizleyerek yalnızca belgeye odaklanın (Ctrl+Shift+M)')
        self.focus_mode_action.toggled.connect(self.toggle_focus_mode)
        self.addAction(self.focus_mode_action)
        view_lay.addWidget(self._capsule_btn(self.hand_action, icon_only=False))
        view_lay.addWidget(self._capsule_btn(self.facing_action, icon_only=False))
        view_lay.addWidget(self._capsule_btn(self.sidebar_action, icon_only=False))
        view_lay.addWidget(self._capsule_btn(self.focus_mode_action, icon_only=True))
        nav.addWidget(view_cap)

        nav.addWidget(_expanding_spacer())

        # 4. Unified Search Capsule
        search_cap, search_lay = self._make_capsule('searchCapsule')
        self.search_box = QLineEdit()
        self.search_box.setObjectName('navSearchBox')
        self.search_box.setMinimumWidth(180)
        self.search_box.setMaximumWidth(235)
        self.search_box.setPlaceholderText('Belgede ara…  Ctrl+F')
        self.search_box.setAccessibleName('PDF içinde ara')
        self._search_lead_action = self.search_box.addAction(command_icon('search'), QLineEdit.ActionPosition.LeadingPosition)
        self.search_box.setClearButtonEnabled(True)
        self.search_box.returnPressed.connect(self.find_text)
        self.search_box.textChanged.connect(self._on_search_text_changed)
        self.search_box.installEventFilter(self)
        search_lay.addWidget(self.search_box)
        find_act = _nav_action('Bul', self.find_text, icon_key='search')
        find_btn = self._capsule_btn(find_act, icon_only=False)
        find_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        search_lay.addWidget(find_btn)
        self.search_count_label = QLabel('')
        self.search_count_label.setObjectName('navMuted')
        self.search_count_label.setAccessibleName(tr('Arama sonuç sayısı'))
        self.search_count_label.setMinimumWidth(46)
        self.search_count_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        search_lay.addWidget(self.search_count_label)
        search_lay.addWidget(self._capsule_divider())
        focus_search = QAction(command_icon('search'), 'PDF içinde ara', self)
        focus_search.setProperty('_icon_key', 'search')
        focus_search.setShortcut(QKeySequence('Ctrl+F'))
        focus_search.triggered.connect(self.focus_search_box)
        self.addAction(focus_search)
        prev_m = _nav_action('Önceki', self.prev_match, 'Shift+F3', 'left')
        next_m = _nav_action('Sonraki', self.next_match, 'F3', 'right')
        search_lay.addWidget(self._capsule_btn(prev_m, icon_only=True))
        search_lay.addWidget(self._capsule_btn(next_m, icon_only=True))
        nav.addWidget(search_cap)

    def _ribbon_catalog(self):
        return {
            'open': ('PDF Aç', self.open_file),
            'create_pdf': ('Çoklu Biçimden PDF', self.create_pdf_dialog),
            'merge': ('Birleştir', self.merge_files),
            'from_images': ('Görsellerden PDF', self.create_from_images),
            'ocr': ('Tarama ve OCR', self.ocr_document),
            'print': ('Yazdır', self.print_file),
            'save_as': ('Farklı Kaydet', self.save_as),
            'copy': ('Kopyala', self.copy_selection),
            'cut': ('Kes', self.cut_selection),
            'paste': ('Yapıştır', self.paste_clipboard),
            'replace_sel': ('Metin Değiştir', self.replace_selection),
            'block_edit': ('Blok Metin Düzenle', self.edit_text_block),
            'bookmarks': ('Yer İmleri', self.edit_bookmarks_dialog),
            'text_box': ('Metin Ekle', self.insert_text_box),
            'highlight': ('Vurgula', self.highlight_selection),
            'underline': ('Altını Çiz', self.underline_selection),
            'vector': ('Vektör Çizim', self.add_vector_shape),
            'insert_image': ('Görsel Ekle', self.insert_image),
            'organize_pages': ('Görsel Organizatör', self.organize_pages_dialog),
            'insert_blank': ('Boş Sayfa', self.insert_blank),
            'insert_pdf': ('PDF’den Ekle', self.insert_from_pdf),
            'delete_pages': ('Sil', self.delete_selected),
            'dup_pages': ('Çoğalt', self.duplicate_selected),
            'move_pages': ('Taşı', self.move_selected),
            'reorder': ('Sırala', self.save_reordered),
            'rotate': ('Döndür', self.rotate_selected),
            'export_pages': ('Dışa Aktar', self.export_selected_pages),
            'page_eng': ('Sayfa Mühendisliği', self.page_engineering_dialog),
            'bates': ('Bates ve Üst/Altbilgi', self.bates_headers_dialog),
            'audit': ('Belge Otopsisi', self.audit_active),
            'sanitize_ship': ('Paylaşıma Hazırla', self.sanitize_document_dialog),
            'ai_assistant': ('AI Asistan', self.ai_assistant_dialog),
            'document_translate': ('Doküman Çevirisi', self.document_translator_dialog),
            'ai_trace': ('Yapay Zeka İzi', self.ai_trace_dialog),
            'highlight_ai': ('AI İzlerini Sarıya Boya', self.highlight_ai_traces),
            'inspect': ('Belge Analizi', self.inspect_active),
            'batch_search': ('Klasörde Toplu Ara', self.batch_search),
            'compare': ('Görsel Karşılaştır', self.compare_two),
            'split_view': ('Bölünmüş Görünüm', self.toggle_split_view),
            'find': ('PDF’de Ara', self.find_text),
            'metadata': ('Üstveri', self.show_metadata),
            'security_center': ('Güvenlik Merkezi', self.security_center_dialog),
            'protect': ('Şifrele', self.protect),
            'redact': ('Kalıcı Karart', self.redact_selection),
            'pii_redact': ('Akıllı PII Karart', self.auto_redact_pii_dialog),
            'clear_meta': ('Üstveri Temizle', self.clear_metadata),
            'compress': ('PDF Sıkıştır', self.compress_pdf_dialog),
            'optimize': ('Optimize Et', self.optimize_document),
            'preflight': ('Preflight & PDF/A', self.preflight_pdfa_dialog),
            'batch_forms': ('Toplu Form & Veri', self.batch_forms_dialog),
            'read_aloud': ('Yüksek Sesle Oku', lambda: self.read_aloud(True)),
            'action_wizard': ('Toplu İşlem Akışı', self.show_action_wizard),
            'playbook': ('Niş İş Akışı', self.open_playbook_dialog),
            'all_tools': ('Tüm Araçlar', self.show_tool_center),
        }

    def _ribbon_defaults(self):
        return {
            'Dosya': ['open', 'save_as', 'print', 'merge', 'ocr'],
            'Düzenle': ['text_box', 'block_edit', 'highlight', 'underline', 'insert_image', 'copy'],
            'Sayfalar': ['organize_pages', 'rotate', 'delete_pages', 'insert_blank', 'export_pages'],
            'İncele': ['find', 'split_view', 'compare', 'ai_assistant', 'audit'],
            'Güvenlik': ['redact', 'pii_redact', 'protect', 'sanitize_ship', 'security_center'],
        }

    def _ribbon_secondary_defaults(self):
        return {
            'Dosya': ['create_pdf', 'from_images'],
            'Düzenle': ['cut', 'paste', 'replace_sel', 'vector', 'bookmarks'],
            'Sayfalar': ['insert_pdf', 'dup_pages', 'move_pages', 'reorder', 'page_eng', 'bates'],
            'İncele': ['document_translate', 'ai_trace', 'highlight_ai', 'inspect', 'batch_search', 'metadata'],
            'Güvenlik': ['clear_meta', 'compress', 'optimize', 'preflight'],
        }

    def _ribbon_custom_map(self):
        import json
        try:
            raw = self.preference_store.settings.value('ribbon/custom_groups', '{}')
            data = json.loads(raw) if isinstance(raw, str) else {}
            return data if isinstance(data, dict) else {}
        except (TypeError, ValueError):
            return {}

    def _customize_ribbon(self, group):
        import json
        from studio_pro_dialogs import RibbonCustomizeDialog
        catalog = self._ribbon_catalog()
        defaults = self._ribbon_defaults().get(group, [])
        custom = self._ribbon_custom_map()
        current = custom.get(group, defaults)
        dlg = RibbonCustomizeDialog(group, catalog, current, defaults, self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        keys = dlg.selected_keys()
        if keys == defaults:
            custom.pop(group, None)
        else:
            custom[group] = keys
        self.preference_store.settings.setValue('ribbon/custom_groups', json.dumps(custom, ensure_ascii=False))
        self.preference_store.settings.sync()
        self._show_workspace(group)

    def _show_workspace(self, group):
        self._current_workspace = group
        self.ribbon.clear()
        caption = QLabel(group.upper())
        caption.setObjectName('workspaceCaption')
        self.ribbon.addWidget(caption)
        catalog = self._ribbon_catalog()
        defaults = self._ribbon_defaults().get(group, [])
        keys = self._ribbon_custom_map().get(group, defaults)
        breaks = self._RIBBON_BREAK_BEFORE.get(group, set())
        added = 0
        for key in keys:
            if key in catalog:
                if added > 0 and key in breaks:
                    self.ribbon.addSeparator()
                label, callback = catalog[key]
                act = self._action(self.ribbon, label, callback)
                btn = self.ribbon.widgetForAction(act)
                if btn is not None:
                    btn.setAccessibleName(tr(label))
                    btn.setToolTip(tr(label))
                added += 1
        primary_set = set(keys)
        secondary_candidates = list(
            dict.fromkeys(
                list(self._ribbon_defaults().get(group, []))
                + list(self._ribbon_secondary_defaults().get(group, []))
            )
        )
        secondary_keys = [
            sk for sk in secondary_candidates
            if sk in catalog and sk not in primary_set
        ]
        if secondary_keys:
            more_menu = QMenu(self.ribbon)
            for sk in secondary_keys:
                slabel, scb = catalog[sk]
                sact = more_menu.addAction(command_icon(sk), tr(slabel))
                sact.setData(sk)
                sact.triggered.connect(scb)
            more_btn = QToolButton(self.ribbon)
            more_btn.setObjectName('ribbonMoreBtn')
            more_btn.setText(tr('Diğer'))
            more_btn.setAccessibleName(tr('Diğer araçlar'))
            more_btn.setToolTip(tr('Diğer araçlar'))
            more_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
            more_btn.setMenu(more_menu)
            more_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
            self.ribbon.addWidget(more_btn)
        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.ribbon.addWidget(spacer)
        custom_btn = QPushButton(tr('+ Özelleştir'))
        custom_btn.setObjectName('ribbonCustomizeBtn')
        custom_btn.setToolTip(tr(f"'{group}' şeridine özellik ekleyin, çıkarın veya sıralayın"))
        custom_btn.clicked.connect(lambda checked=False, g=group: self._customize_ribbon(g))
        self.ribbon.addWidget(custom_btn)

    def audit_active(self):
        tab = self.require()
        if not tab:
            return
        from audit_dialog import AuditDialog
        dialog = AuditDialog(tab.path, tab.password, self)
        dialog.page_requested.connect(lambda page: tab.goto(page - 1))
        dialog.sanitize_requested.connect(self.sanitize_document_dialog)
        dialog.ai_trace_requested.connect(self.ai_trace_dialog)
        dialog.exec()

    def inspect_active(self):
        tab=self.require()
        if not tab:return
        try:
            from document_insights import inspect_document
            info=inspect_document(tab.path)
            result=(f"Dosya: {info['file']}\nSayfa sayısı: {info['pages']}\n"
                    f"Metin katmanlı sayfa: {info['text_pages']}\n"
                    f"Metinsiz sayfa: {info['image_only_pages']}\n"
                    f"Karakter: {info['characters']}\nResim sayısı: {info['images']}\n\n"
                    + ('Metinsiz sayfalarda OCR gerekebilir.' if info['needs_ocr'] else 'Metin katmanı mevcut.'))
            QMessageBox.information(self, 'Quantoria Belge Analizi', result)
        except Exception as exc:
            QMessageBox.warning(self, 'Analiz hatası', str(exc))

    @requires_pro
    def batch_search(self):
        folder=QFileDialog.getExistingDirectory(self,'PDF klasörünü seç')
        if not folder:return
        term,ok=QInputDialog.getText(self,'Toplu PDF araması','Aranacak ifade:')
        if not ok or not term.strip():return
        try:
            from document_insights import search_folder, export_search_csv
            self.statusBar().showMessage('PDF dosyalarında aranıyor…')
            QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
            try: results=search_folder(folder,term)
            finally: QApplication.restoreOverrideCursor()
            matches=sum(bool(r['match']) for r in results)
            errors=sum(bool(r['error']) for r in results)
            summary=f'{matches} eşleşme bulundu. Okunamayan PDF: {errors}.\nSonuçlar CSV olarak kaydedilsin mi?'
            if QMessageBox.question(self,'Toplu arama tamamlandı',summary)==QMessageBox.StandardButton.Yes:
                path,_=QFileDialog.getSaveFileName(self,'Arama raporunu kaydet',str(Path(folder)/'quantoria_arama_raporu.csv'),'CSV (*.csv)')
                if path: export_search_csv(results,path);self.statusBar().showMessage('CSV raporu: '+path)
            else:self.statusBar().showMessage(f'{matches} eşleşme bulundu.')
        except Exception as exc:
            QMessageBox.warning(self,'Toplu arama hatası',str(exc))

    @requires_pro
    def compare_two(self):
        paths,_=QFileDialog.getOpenFileNames(self,'Karşılaştırılacak iki PDF seçin','','PDF (*.pdf)')
        if len(paths)!=2:
            if paths:QMessageBox.information(self,'Karşılaştırma','Tam olarak iki PDF seçmelisiniz.')
            return
        try:
            from visual_diff import compare_visual
            from studio_pro_dialogs import VisualCompareDialog
            result = compare_visual(paths[0], paths[1])
            VisualCompareDialog(result, self).exec()
        except Exception as exc:
            QMessageBox.warning(self,'Karşılaştırma hatası',str(exc))

    def _attach_split_pane(self, pane):
        self.split_pane = pane
        self.workspace_splitter.addWidget(pane)
        self.workspace_splitter.setOrientation(
            Qt.Orientation.Vertical if self._split_vertical else Qt.Orientation.Horizontal)
        size = self.height() if self._split_vertical else self.width()
        self.workspace_splitter.setSizes([size // 2, size // 2])
        pane.scroll.verticalScrollBar().valueChanged.connect(
            lambda _v, p=pane: self._mirror_split_scroll(p))
        if not getattr(pane, '_thumb_signal_connected', False):
            pane.thumb_action_requested.connect(
                lambda action, page, pages, t=pane: self._handle_thumb_action(t, action, page, pages)
            )
            pane._thumb_signal_connected = True

    def _close_split_pane(self):
        if self.split_pane is None:
            return
        self.split_pane.close()
        self.split_pane.setParent(None)
        self.split_pane.deleteLater()
        self.split_pane = None

    def _mirror_split_scroll(self, source):
        if not self._split_sync or self._split_sync_busy or self.split_pane is None:
            return
        current = self.current()
        if source is self.split_pane:
            target = current
        elif source is current:
            target = self.split_pane
        else:
            return
        if not isinstance(target, DocumentTab) or not isinstance(source, DocumentTab):
            return
        s_bar = source.scroll.verticalScrollBar()
        t_bar = target.scroll.verticalScrollBar()
        ratio = s_bar.value() / max(1, s_bar.maximum())
        self._split_sync_busy = True
        try:
            t_bar.setValue(int(round(ratio * t_bar.maximum())))
        finally:
            self._split_sync_busy = False

    def toggle_split_orientation(self):
        """Switch split view between side-by-side and stacked (top/bottom)."""
        self._split_vertical = not self._split_vertical
        if self.split_pane is not None:
            self.workspace_splitter.setOrientation(
                Qt.Orientation.Vertical if self._split_vertical else Qt.Orientation.Horizontal)
            size = self.height() if self._split_vertical else self.width()
            self.workspace_splitter.setSizes([size // 2, size // 2])
        self.statusBar().showMessage(
            'Bölünmüş görünüm: alt alta' if self._split_vertical else 'Bölünmüş görünüm: yan yana', 3000)

    def toggle_split_sync(self):
        """Scroll both split panes together (compare translations / follow references)."""
        self._split_sync = not self._split_sync
        self.statusBar().showMessage(
            'Bölünmüş görünümde kaydırma eşitlendi' if self._split_sync else 'Kaydırma eşitleme kapalı', 3000)

    def open_split_with_file(self):
        """Open another PDF in the split pane next to the current document."""
        picked, _ = QFileDialog.getOpenFileName(self, 'Bölmede açılacak PDF', '', 'PDF (*.pdf)')
        if not picked:
            return
        try:
            pane = DocumentTab(picked, None, self, self.preferences)
        except Exception as exc:
            QMessageBox.warning(self, 'Bölünmüş görünüm', str(exc))
            return
        self._close_split_pane()
        self._attach_split_pane(pane)

    def toggle_split_view(self):
        if self.split_pane is not None:
            self._close_split_pane()
            self.statusBar().showMessage('Bölünmüş görünüm kapatıldı.', 3000)
            return
        tab = self.current()
        path = tab.path if tab else None
        password = tab.password if tab else None
        if not path:
            picked, _ = QFileDialog.getOpenFileName(self, 'Sağ bölmede açılacak PDF', '', 'PDF (*.pdf)')
            if not picked:
                return
            path = picked
        try:
            pane = DocumentTab(path, password, self, self.preferences)
            if tab and len(pane.page_sizes) > 1 and tab.index + 1 < len(pane.page_sizes):
                pane.goto(tab.index + 1)
            self._attach_split_pane(pane)
            self.statusBar().showMessage('Bölünmüş görünüm açıldı.', 3000)
        except Exception as exc:
            QMessageBox.warning(self, 'Bölünmüş görünüm', str(exc))

    def edit_text_block(self, _checked=False, *, page_index: int | None = None, click_point=None):
        tab = self.require()
        if tab is None:
            return
        from studio_pro_dialogs import BlockEditorDialog
        from content_editor import replace_text_block
        target_page = tab.index if page_index is None else int(page_index)
        dlg = BlockEditorDialog(tab.path, target_page, tab.password, self, click_point=click_point)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        output = self._edit_output(tab.path)
        if not output:
            return
        p = dlg.selected_payload()
        self._run_op(
            'Blok metin düzenleme',
            replace_text_block,
            tab.path,
            output,
            p['page_index'],
            p['rect'],
            p['new_text'],
            font_name=p['font_name'],
            font_size=p['font_size'],
            color=p['color'],
            align=p['align'],
            bg_color=p.get('bg_color', 'auto'),
            password=tab.password,
        )

    def add_vector_shape(self):
        tab = self.require()
        if tab is None:
            return
        from studio_pro_dialogs import VectorAnnotDialog
        from content_editor import add_vector_annotation
        dlg = VectorAnnotDialog(tab.path, tab.index, tab.password, self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        output = self._edit_output(tab.path)
        if not output:
            return
        p = dlg.payload()
        self._run_op(
            'Vektör şekil ekleme',
            add_vector_annotation,
            tab.path,
            output,
            p['page_index'],
            p['shape'],
            p['geometry'],
            stroke_color=p['stroke_color'],
            width=p['width'],
            author=self.preferences.comment_author,
            password=tab.password,
        )

    def edit_bookmarks_dialog(self):
        tab = self.require()
        if tab is None:
            return
        from studio_pro_dialogs import BookmarkEditorDialog
        from content_editor import set_bookmarks, auto_generate_bookmarks
        dlg = BookmarkEditorDialog(tab.path, tab.password, self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        output = self._prepare_safe_save('Yer imleri', '_yerimi')
        if not output:
            return
        if dlg.auto_requested:
            from production_recovery import digest as _file_digest
            src_resolved = Path(tab.path).resolve()
            pre_digest = _file_digest(src_resolved) if src_resolved.is_file() else None
            existed_before = Path(output).exists()
            try:
                saved, count = self._run_in_worker(
                    'Otomatik yer imleri',
                    auto_generate_bookmarks,
                    tab.path,
                    output,
                    password=tab.password,
                )
                if str(output) in self._pending_inplace:
                    backup_path = self._pending_backups.pop(str(output), None)
                    self._commit_result(saved, tab.password, 'Otomatik yer imleri')
                    if backup_path:
                        self.statusBar().showMessage(
                            tr('Yedek kopya oluşturuldu') + f': {Path(backup_path).name}'
                        )
                else:
                    self._commit_result(saved, tab.password, 'Otomatik yer imleri')
                    self.statusBar().showMessage(
                        tr('Güvenli yeni kopya oluşturuldu; kaynak dosya korundu') + f': {Path(str(saved)).name}'
                    )
                QMessageBox.information(self, 'Yer İmleri', f'{count} adet yer imi başlıklardan otomatik oluşturuldu.')
            except Exception as exc:
                in_place = str(output) in self._pending_inplace
                self._pending_inplace.pop(output, None)
                backup_path = self._pending_backups.pop(str(output), None)
                if (in_place or not existed_before) and Path(output).resolve() != src_resolved:
                    Path(output).unlink(missing_ok=True)
                notes = [str(exc)]
                if pre_digest is not None and src_resolved.is_file() and _file_digest(src_resolved) == pre_digest:
                    notes.append(tr('Kaynak dosya korundu ve değiştirilmedi') + f': {src_resolved.name}')
                if backup_path:
                    notes.append(tr('Yedek kopya korundu') + f': {Path(backup_path).name}')
                QMessageBox.warning(self, 'Yer İmleri', '\n'.join(notes))
            return
        self._run_op('Yer imlerini kaydetme', set_bookmarks, tab.path, output, dlg.entries(), password=tab.password)

    def page_engineering_dialog(self):
        tab = self.require()
        if tab is None:
            return
        from studio_pro_dialogs import PageEngineeringDialog
        from page_engineering import crop_pages, resize_pages, impose_nup, impose_booklet
        dlg = PageEngineeringDialog(len(tab.page_sizes), self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        output = self._edit_output(tab.path)
        if not output:
            return
        idx = dlg.tabs.currentIndex()
        try:
            if idx == 0:
                pages = parse_pages(dlg.crop_pages.text(), len(tab.page_sizes))
                margins = (dlg.crop_l.value(), dlg.crop_t.value(), dlg.crop_r.value(), dlg.crop_b.value())
                self._run_op('Sayfa kırpma', crop_pages, tab.path, output, pages, margins, password=tab.password)
            elif idx == 1:
                pages = parse_pages(dlg.res_pages.text(), len(tab.page_sizes))
                self._run_op('Sayfa boyutlandırma', resize_pages, tab.path, output, pages,
                             dlg.res_size.currentText(), dlg.res_land.isChecked(), password=tab.password)
            elif idx == 2:
                self._run_op('N-Up yerleşim', impose_nup, tab.path, output,
                             dlg.nup_count.currentData(), dlg.nup_size.currentText(),
                             dlg.nup_land.isChecked(), password=tab.password)
            else:
                self._run_op('Kitapçık (Booklet)', impose_booklet, tab.path, output,
                             dlg.bk_size.currentText(), password=tab.password)
        except Exception as exc:
            QMessageBox.warning(self, 'Sayfa Mühendisliği', str(exc))

    def bates_headers_dialog(self):
        from studio_pro_dialogs import BatesHeaderDialog
        from enterprise_tools import apply_bates_numbering, apply_headers_footers
        dlg = BatesHeaderDialog(self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        if dlg.tabs.currentIndex() == 0 and dlg.batch_paths():
            if not self.ensure_pro():
                return
            out_dir = Path(dlg.batch_output_dir())
            items = [(p, str(out_dir / f"{Path(p).stem}_bates.pdf")) for p in dlg.batch_paths()]
            try:
                res = apply_bates_numbering(
                    items,
                    prefix=dlg.b_prefix.text(),
                    suffix=dlg.b_suffix.text(),
                    start_number=dlg.b_start.value(),
                    digits=dlg.b_digits.value(),
                    position=dlg.b_pos.currentData(),
                )
                QMessageBox.information(
                    self,
                    'Toplu Bates Numaralandırma',
                    f"{len(res)} dosya işlendi.\nAralık: {res[0]['first']} → {res[-1]['last']}\nKlasör: {out_dir}",
                )
            except Exception as exc:
                QMessageBox.warning(self, 'Bates Hatası', str(exc))
            return

        tab = self.require()
        if tab is None:
            return
        output = self._edit_output(tab.path)
        if not output:
            return
        if dlg.tabs.currentIndex() == 0:
            try:
                res = apply_bates_numbering(
                    [(tab.path, output)],
                    prefix=dlg.b_prefix.text(),
                    suffix=dlg.b_suffix.text(),
                    start_number=dlg.b_start.value(),
                    digits=dlg.b_digits.value(),
                    position=dlg.b_pos.currentData(),
                    passwords={tab.path: tab.password} if tab.password else None,
                )
                self._commit_result(res[0]['output'], tab.password, 'Bates numaralandırma')
                QMessageBox.information(self, 'Bates Numaralandırma', f"Aralık: {res[0]['first']} → {res[0]['last']}")
            except Exception as exc:
                self._pending_inplace.pop(output, None)
                Path(output).unlink(missing_ok=True)
                QMessageBox.warning(self, 'Bates Hatası', str(exc))
        else:
            self._run_op(
                'Üstbilgi / Altbilgi',
                apply_headers_footers,
                tab.path,
                output,
                header_left=dlg.h_left.text(),
                header_center=dlg.h_center.text(),
                header_right=dlg.h_right.text(),
                footer_left=dlg.f_left.text(),
                footer_center=dlg.f_center.text(),
                footer_right=dlg.f_right.text(),
                password=tab.password,
            )

    def auto_redact_pii_dialog(self):
        tab = self.require()
        if tab is None:
            return
        from studio_pro_dialogs import PiiRedactDialog
        from enterprise_tools import auto_redact_pii
        dlg = PiiRedactDialog(self, source=tab.path, password=tab.password)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        cats = dlg.selected_categories()
        if not cats:
            return
        output = self._edit_output(tab.path)
        if not output:
            return
        try:
            saved, counts = auto_redact_pii(
                tab.path,
                output,
                categories=cats,
                password=tab.password,
                validate_checksums=dlg.validate_checksums(),
            )
            self._commit_result(saved, tab.password, 'Akıllı PII redaksiyonu')
            summary = ', '.join(f"{k.upper()}: {v}" for k, v in counts.items())
            QMessageBox.information(self, 'Akıllı PII Redaksiyonu', f'Kalıcı karartma tamamlandı.\n{summary}')
        except Exception as exc:
            self._pending_inplace.pop(output, None)
            Path(output).unlink(missing_ok=True)
            QMessageBox.warning(self, 'PII Redaksiyon Hatası', str(exc))

    def preflight_pdfa_dialog(self):
        tab = self.require()
        if tab is None:
            return
        from studio_pro_dialogs import PreflightPdfADialog
        from enterprise_tools import run_preflight, convert_to_pdfa
        try:
            report = run_preflight(tab.path, password=tab.password)
            dlg = PreflightPdfADialog(report, self)
            if dlg.exec() == QDialog.DialogCode.Accepted and dlg.export_pdfa_requested:
                output = self._edit_output(tab.path)
                if output:
                    self._run_op('PDF/A-2b Dönüştürme', convert_to_pdfa, tab.path, output, password=tab.password)
        except Exception as exc:
            QMessageBox.warning(self, 'Preflight Hatası', str(exc))

    def batch_forms_dialog(self):
        tab = self.require()
        if tab is None:
            return
        from studio_pro_dialogs import BatchFormDialog
        BatchFormDialog(tab.path, tab.password, self).exec()

    def ai_assistant_dialog(self):
        tab = self.require()
        if tab is None:
            return
        from studio_pro_dialogs import AiAssistantDialog
        dlg = AiAssistantDialog(tab.path, tab.password, self)
        dlg.page_requested.connect(lambda page: tab.goto(page - 1))
        dlg.citation_requested.connect(lambda page, quote: tab.jump_to_quote(page - 1, quote))
        dlg.exec()

    def ai_trace_dialog(self):
        tab = self.require()
        if tab is None:
            return
        from studio_pro_dialogs import AiTraceDialog
        dlg = AiTraceDialog(tab.path, tab.password, self)
        dlg.page_requested.connect(lambda page: tab.goto(page - 1))
        dlg.annotated_pdf_created.connect(lambda out: self.open_path(out, password=tab.password))
        dlg.highlight_active_requested.connect(self.highlight_ai_traces)
        dlg.exec()

    def highlight_ai_traces(self):
        tab = self.require()
        if tab is None:
            return
        from ai_detector import annotate_ai_traces_pdf
        output = self._edit_output(tab.path)
        if not output:
            return
        try:
            res = annotate_ai_traces_pdf(tab.path, output, password=tab.password, color=(1.0, 0.92, 0.23))
            if not res.get('highlighted_count'):
                self._pending_inplace.pop(output, None)
                Path(output).unlink(missing_ok=True)
                QMessageBox.information(
                    self,
                    tr('Yapay Zeka İzi'),
                    tr(f"Belgede sarıya boyanacak belirgin yapay zeka izi cümlesi/kalıntısı bulunamadı (Genel İz Skoru: %{res['overall_score']})."),
                )
                return
            self._commit_result(res['output'], tab.password, 'Yapay zeka izlerini sarıya boya')
            first_page = res.get('first_page')
            current_tab = self.current()
            if first_page and current_tab is not None:
                current_tab.goto(first_page - 1)
            msg = tr(f"{res['highlighted_count']} yapay zeka izi bölgesi sarıya boyandı (Skor: %{res['overall_score']}).")
            self.statusBar().showMessage(msg)
            QMessageBox.information(self, tr('Yapay Zeka İzleri Sarıya Boyandı'), msg)
        except Exception as exc:
            self._pending_inplace.pop(output, None)
            Path(output).unlink(missing_ok=True)
            QMessageBox.warning(self, tr('Yapay Zeka İzi Hatası'), str(exc))

    def auto_detect_forms_dialog(self):
        tab = self.require()
        if tab is None:
            return
        from studio_pro_dialogs import FormDetectionPreviewDialog
        from form_engine import apply_detected_form_fields
        dlg = FormDetectionPreviewDialog(tab.path, tab.index, tab.password, self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        chosen = dlg.selected_fields()
        if not chosen:
            return
        output = self._edit_output(tab.path)
        if not output:
            return
        try:
            saved, count = apply_detected_form_fields(tab.path, output, chosen, password=tab.password)
            self._commit_result(saved, tab.password, 'Otomatik form algılama')
            QMessageBox.information(self, 'Otomatik Form Algılama', f'{count} adet form alanı otomatik oluşturuldu.')
        except Exception as exc:
            self._pending_inplace.pop(output, None)
            Path(output).unlink(missing_ok=True)
            QMessageBox.warning(self, 'Otomatik Form Hatası', str(exc))

    def area_measure_dialog(self):
        tab = self.require()
        if tab is None:
            return
        from studio_pro_dialogs import AreaMeasureDialog
        from page_engineering import add_area_perimeter_measurement
        dlg = AreaMeasureDialog(tab.path, tab.index, tab.password, self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        output = self._edit_output(tab.path)
        if not output:
            return
        p = dlg.payload()
        try:
            saved, area, perim = add_area_perimeter_measurement(
                tab.path, output, p['page_index'], p['points'],
                unit=p['unit'], scale_per_pt=p['scale_per_pt'],
                author=self.preferences.comment_author, password=tab.password,
            )
            self._commit_result(saved, tab.password, '2D alan ve çevre ölçümü')
            QMessageBox.information(self, '2D Alan ve Çevre', f"Alan: {area} {p['unit']}²\nÇevre: {perim} {p['unit']}")
        except Exception as exc:
            self._pending_inplace.pop(output, None)
            Path(output).unlink(missing_ok=True)
            QMessageBox.warning(self, 'Ölçüm Hatası', str(exc))

    @requires_pro
    def organize_pages_dialog(self):
        tab = self.require()
        if tab is None:
            return
        from organize_pages_dialog import OrganizePagesDialog
        from page_tools import apply_page_plan
        dlg = OrganizePagesDialog(tab.path, tab.password, self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        output = self._edit_output(tab.path)
        if not output:
            return
        self._run_op(
            'Görsel sayfa organizasyonu',
            apply_page_plan,
            tab.path,
            output,
            dlg.page_plan(),
            password=tab.password,
            external_passwords=dlg.external_passwords(),
        )

    @requires_pro
    def compress_pdf_dialog(self):
        tab = self.require()
        if tab is None:
            return
        from pro_workspace_dialogs import CompressPdfDialog, _fmt_bytes
        from pdf_compressor import compress_pdf, compress_pdf_to_target_size
        dlg = CompressPdfDialog(tab.path, tab.password, self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        output = self._edit_output(tab.path)
        if not output:
            return
        opts = dlg.options()
        target_mb = opts.pop("target_mb", None)
        try:
            if target_mb is not None:
                res = compress_pdf_to_target_size(
                    tab.path,
                    output,
                    int(round(target_mb * 1024 * 1024)),
                    grayscale=opts["grayscale"],
                    strip_metadata=opts["strip_metadata"],
                    flatten_forms=opts["flatten_forms"],
                    password=tab.password,
                )
                self._commit_result(res['output'], tab.password, 'PDF sıkıştırma')
                target_note = tr("Hedef boyuta ulaşıldı") if res["target_met"] else tr("Hedef boyutun altına inilemedi; en küçük sürüm kaydedildi")
                QMessageBox.information(
                    self,
                    'PDF Sıkıştırma Tamamlandı',
                    f"{target_note}\n"
                    f"Önce: {_fmt_bytes(res['before_bytes'])}\n"
                    f"Sonra: {_fmt_bytes(res['after_bytes'])}\n"
                    f"Kazanç: {_fmt_bytes(res['saved_bytes'])} (%{res['saved_percent']})\n"
                    f"{tr('Seçilen kalite:')} {res['chosen_dpi']} DPI / JPEG {res['chosen_quality']}\n"
                    f"Yeniden sıkıştırılan görsel: {res['images_recompressed']}",
                )
            else:
                res = compress_pdf(tab.path, output, password=tab.password, **opts)
                self._commit_result(res['output'], tab.password, 'PDF sıkıştırma')
                QMessageBox.information(
                    self,
                    'PDF Sıkıştırma Tamamlandı',
                    f"Önce: {_fmt_bytes(res['before_bytes'])}\n"
                    f"Sonra: {_fmt_bytes(res['after_bytes'])}\n"
                    f"Kazanç: {_fmt_bytes(res['saved_bytes'])} (%{res['saved_percent']})\n"
                    f"Yeniden sıkıştırılan görsel: {res['images_recompressed']}",
                )
        except Exception as exc:
            self._pending_inplace.pop(output, None)
            Path(output).unlink(missing_ok=True)
            QMessageBox.warning(self, 'Sıkıştırma Hatası', str(exc))

    @requires_pro
    def security_center_dialog(self):
        tab = self.require()
        if tab is None:
            return
        from pro_workspace_dialogs import SecurityDialog
        from security_tools import encrypt_with_permissions, remove_security
        dlg = SecurityDialog(tab.path, tab.password, self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        data = dlg.payload()
        if data['mode'] == 'encrypt':
            output = self._output(str(Path(tab.path).with_name(Path(tab.path).stem + '_guvenli.pdf')))
            if output:
                self._run_op(
                    'Güvenlik ve izin şifrelemesi',
                    encrypt_with_permissions,
                    tab.path,
                    output,
                    user_password=data['user_password'],
                    owner_password=data['owner_password'],
                    allow_print=data['allow_print'],
                    allow_copy=data['allow_copy'],
                    allow_modify=data['allow_modify'],
                    allow_annotate=data['allow_annotate'],
                    allow_accessibility=data['allow_accessibility'],
                    flatten_forms=bool(data.get('flatten_forms', False)),
                    source_password=tab.password,
                )
        else:
            output = self._output(str(Path(tab.path).with_name(Path(tab.path).stem + '_sifresiz.pdf')))
            if output:
                self._run_op('Parola kaldırma', remove_security, tab.path, output, data['password'])

    @requires_pro
    def sanitize_document_dialog(self):
        tab = self.require()
        if tab is None:
            return
        from pro_workspace_dialogs import SanitizeDialog, _fmt_bytes
        from enterprise_tools import sanitize_document
        dlg = SanitizeDialog(tab.path, tab.password, self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        output = self._output(str(Path(tab.path).with_name(Path(tab.path).stem + '_paylasima_hazir.pdf')))
        if not output:
            return
        try:
            res = sanitize_document(tab.path, output, password=tab.password, **dlg.options())
            self.open_path(res['output'], password=tab.password)
            pii_total = sum(res['pii_counts'].values())
            QMessageBox.information(
                self,
                'Belge Paylaşıma Hazır',
                f"Güvenli kopya oluşturuldu:\n{res['output']}\n\n"
                f"Karartılan PII: {pii_total}  •  Bekleyen karartma: {res['pending_redactions_applied']}\n"
                f"Kaldırılan ek: {res['attachments_removed']}  •  Silinen güvensiz link: {res['unsafe_links_removed']}\n"
                f"Düzleştirilen form: {res['forms_flattened']}  •  "
                f"Boyut: {_fmt_bytes(res['before_bytes'])} → {_fmt_bytes(res['after_bytes'])}",
            )
        except Exception as exc:
            QMessageBox.warning(self, 'Paylaşıma Hazırlama Hatası', str(exc))

    @requires_pro
    def create_pdf_dialog(self):
        from pro_workspace_dialogs import CreatePdfDialog
        from pdf_creator import (
            create_blank_template_pdf, create_pdf_from_docx,
            create_pdf_from_html_file, create_pdf_from_text,
        )
        dlg = CreatePdfDialog(self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        p = dlg.payload()
        suggested = 'yeni_belge.pdf'
        if p['kind'] in {'html', 'docx'}:
            suggested = Path(p['path']).stem + '.pdf'
        elif p['kind'] == 'text' and p.get('title'):
            suggested = p['title'] + '.pdf'
        output = self._output(suggested)
        if not output:
            return
        if p['kind'] == 'text':
            self._run_op('Metinden PDF oluşturma', create_pdf_from_text, p['text'], output,
                         title=p['title'], is_markdown=p['is_markdown'])
        elif p['kind'] == 'html':
            self._run_op('HTML’den PDF oluşturma', create_pdf_from_html_file, p['path'], output)
        elif p['kind'] == 'docx':
            self._run_op('Word’den PDF oluşturma', create_pdf_from_docx, p['path'], output)
        else:
            self._run_op('Şablon PDF oluşturma', create_blank_template_pdf, output,
                         page_size=p['page_size'], pages=p['pages'], template=p['template'])

    def toggle_hand_mode(self, checked=None):
        tab = self.current()
        if checked is None:
            checked = not self.hand_action.isChecked()
            self.hand_action.setChecked(checked)
        if tab is not None:
            tab.set_interaction_mode('hand' if checked else 'select')
        self.statusBar().showMessage('El Aracı etkin — sürükleyerek kaydırın' if checked else 'Metin seçim aracı etkin', 2500)

    def toggle_facing_mode(self, checked=None):
        tab = self.current()
        if checked is None:
            checked = not self.facing_action.isChecked()
            self.facing_action.setChecked(checked)
        if tab is not None:
            tab.set_facing_mode(bool(checked))
            self.refresh()

    def toggle_smart_column_selection(self, checked=None):
        if checked is None:
            checked = not bool(getattr(self.preferences, 'smart_column_selection', True))
        checked = bool(checked)
        self.preferences = self.preference_store.save(
            replace(self.preferences, smart_column_selection=checked)
        )
        if hasattr(self, 'smart_columns_action'):
            self.smart_columns_action.blockSignals(True)
            self.smart_columns_action.setChecked(checked)
            self.smart_columns_action.blockSignals(False)
        for i in range(self.tabs.count()):
            w = self.tabs.widget(i)
            if isinstance(w, DocumentTab):
                w.set_smart_column_selection(checked)
        self.statusBar().showMessage(
            tr('Sütun düzenine göre akıllı metin seçimi etkin')
            if checked
            else tr('Satır bazlı klasik metin seçimi etkin'),
            3000,
        )

    def fit_page(self):
        tab = self.require()
        if tab:
            tab.fit_page()
            self.refresh()

    def toggle_sidebar(self):
        tab = self.current()
        if tab is not None:
            tab.toggle_sidebar()

    def _refresh_theme_icons(self):
        set_icon_theme(self.dark_mode)
        for act in self.findChildren(QAction):
            key = act.property('_icon_key')
            if key:
                act.setIcon(command_icon(str(key)))
        if hasattr(self, 'workspace_tabs'):
            for i in range(self.workspace_tabs.count()):
                self.workspace_tabs.setTabIcon(i, section_icon(self.workspace_tabs.tabData(i)))
        for attr, icon_key in (('recent_menu', 'clock'), ('_export_submenu', 'export'), ('_words_submenu', 'edit')):
            sub = getattr(self, attr, None)
            if sub is not None:
                sub.setIcon(command_icon(icon_key))
        if hasattr(self, 'tabs') and self.tabs.count() > 0:
            self.tabs.setTabIcon(0, command_icon('home'))
            for i in range(1, self.tabs.count()):
                w = self.tabs.widget(i)
                if hasattr(w, 'refresh_theme_icons'):
                    w.refresh_theme_icons()
        if hasattr(self, 'home') and hasattr(self.home, 'refresh_theme_icons'):
            self.home.refresh_theme_icons()
        if hasattr(self, 'inspector_panel') and hasattr(self.inspector_panel, 'refresh_theme_icons'):
            self.inspector_panel.refresh_theme_icons()
        if hasattr(self, '_search_lead_action'):
            self._search_lead_action.setIcon(command_icon('search'))
        if hasattr(self, 'theme_toggle_btn'):
            self.theme_toggle_btn.setIcon(command_icon('sun' if self.dark_mode else 'moon'))
            self.theme_toggle_btn.setToolTip(tr('Açık temaya geç' if self.dark_mode else 'Karanlık temaya geç'))
        if hasattr(self, 'palette_btn'):
            self.palette_btn.setIcon(command_icon('command'))
        for code, act in getattr(self, 'language_actions', {}).items():
            act.setIcon(language_badge_icon(code))

    def set_page_appearance(self, mode: str):
        """Switch the PDF page paper itself: normal, sepia (warm paper) or smart night reading."""
        from dataclasses import replace
        if mode not in {'normal', 'sepia', 'night'}:
            return
        self.preferences = self.preference_store.save(replace(self.preferences, appearance=mode))
        panes = [self.tabs.widget(i) for i in range(self.tabs.count())]
        if self.split_pane is not None:
            panes.append(self.split_pane)
        for tab in panes:
            if isinstance(tab, DocumentTab):
                tab.preferences = self.preferences
                tab.render()
        self._sync_reading_mode_menu()
        names = {'normal': 'Normal', 'sepia': 'Sepya', 'night': 'Gece okuma'}
        self.statusBar().showMessage(f"{tr('Okuma modu')}: {tr(names[mode])}", 3000)

    def cycle_page_appearance(self):
        order = ['normal', 'sepia', 'night']
        current = self.preferences.appearance
        self.set_page_appearance(order[(order.index(current) + 1) % 3] if current in order else 'sepia')

    def _sync_reading_mode_menu(self):
        for key, act in getattr(self, 'reading_mode_actions', {}).items():
            act.blockSignals(True)
            act.setChecked(key == self.preferences.appearance)
            act.blockSignals(False)

    def toggle_dark_theme(self, checked=None):
        if checked is None:
            checked = not self.dark_mode
        checked = bool(checked)
        self.dark_mode = checked
        self.preference_store.settings.setValue('ui/dark_mode', self.dark_mode)
        self.preference_store.settings.sync()
        self.setStyleSheet(DARK_STYLE if self.dark_mode else STYLE)
        for i in range(1, self.tabs.count()):
            w = self.tabs.widget(i)
            if isinstance(w, DocumentTab) and hasattr(w, 'set_dark_mode'):
                w.set_dark_mode(self.dark_mode)
        if hasattr(self, 'dark_theme_action'):
            self.dark_theme_action.blockSignals(True)
            self.dark_theme_action.setChecked(self.dark_mode)
            self.dark_theme_action.blockSignals(False)
        self._refresh_theme_icons()

    def _edit_annotation_from_sidebar(self, tab, page_idx: int, xref: int, current_content: str, *, direct_text: str | None = None):
        if not self.ensure_pro():
            return
        if direct_text is not None:
            new_text = direct_text
        else:
            new_text, ok = QInputDialog.getMultiLineText(
                self, 'Yorumu Düzenle', f'{page_idx + 1}. sayfadaki açıklama metni:', current_content
            )
            if not ok:
                return
        output = self._prepare_safe_save('Yorum düzenleme', '_yorum')
        if output:
            from annotation_manager import update_annotation_text
            self._run_op(
                'Yorum düzenleme',
                update_annotation_text,
                tab.path,
                output,
                page_idx,
                xref,
                new_text,
                password=tab.password,
                author=self.preferences.comment_author,
            )

    def _reply_annotation_from_sidebar(self, tab, page_idx: int, xref: int, reply_text: str = ''):
        if not self.ensure_pro():
            return
        text = str(reply_text or '').strip()
        if not text:
            entered, ok = QInputDialog.getMultiLineText(
                self, tr('Yanıtla…'), f'{page_idx + 1}. sayfadaki yoruma yanıt:'
            )
            if not ok or not entered.strip():
                return
            text = entered.strip()
        output = self._prepare_safe_save('Yorum yanıtlama', '_yanit')
        if output:
            from annotation_manager import add_annotation_reply
            self._run_op(
                'Yorum yanıtlama',
                add_annotation_reply,
                tab.path,
                output,
                page_idx,
                xref,
                text,
                author=self.preferences.comment_author,
                password=tab.password,
            )

    def _set_annotation_status_from_sidebar(self, tab, page_idx: int, xref: int, status_code: str):
        if not self.ensure_pro():
            return
        output = self._prepare_safe_save('Yorum durumu güncelleme', '_durum')
        if output:
            from annotation_manager import set_annotation_review_status
            self._run_op(
                'Yorum durumu güncelleme',
                set_annotation_review_status,
                tab.path,
                output,
                page_idx,
                xref,
                status_code,
                author=self.preferences.comment_author,
                password=tab.password,
            )

    def _merge_annotations_from_sidebar(self, tab=None):
        if not self.ensure_pro():
            return
        tab = tab or self.require()
        if not tab:
            return
        incoming, _ = QFileDialog.getOpenFileName(
            self,
            tr('Yorumları Başka PDF ile Birleştir…'),
            str(Path(tab.path).resolve().parent),
            'PDF (*.pdf)',
        )
        if not incoming:
            return
        if Path(incoming).resolve() == Path(tab.path).resolve():
            QMessageBox.warning(self, tr('Yorum birleştirme'), tr('Farklı bir kaynak PDF seçin.'))
            return
        output = self._prepare_safe_save('Yorum birleştirme', '_birlesik')
        if not output:
            return
        from annotation_manager import merge_annotations_from_pdf
        try:
            report = self._run_in_worker(
                'Yorum birleştirme',
                merge_annotations_from_pdf,
                tab.path,
                incoming,
                output,
                base_password=tab.password,
            )
            pending = self._pending_inplace
            out_path = str(report['output'])
            if str(output) in pending:
                original = pending.pop(str(output))
                self._pending_backups.pop(str(output), None)
                self._commit_inplace(original, out_path, 'Yorum birleştirme')
            else:
                self.open_path(out_path)
            msg = (
                f"+{report['added_roots']} not/açıklama, "
                f"+{report['added_replies']} yanıt, "
                f"{report['updated_statuses']} durum, "
                f"{len(report['conflicts'])} çatışma"
            )
            self.statusBar().showMessage(f"{tr('Yorum birleştirme')} — {msg}")
            QMessageBox.information(self, tr('Yorum birleştirme'), msg)
        except Exception as exc:
            self._pending_inplace.pop(str(output), None)
            self._pending_backups.pop(str(output), None)
            QMessageBox.critical(self, tr('Yorum birleştirme'), str(exc))

    def _delete_annotation_from_sidebar(self, tab, page_idx: int, xref: int):
        if not self.ensure_pro():
            return
        if QMessageBox.question(self, 'Yorumu Sil', 'Seçili açıklama kalıcı olarak silinsin mi?') != QMessageBox.StandardButton.Yes:
            return
        output = self._prepare_safe_save('Yorum silme', '_yorum')
        if output:
            from annotation_manager import delete_annotation
            self._run_op('Yorum silme', delete_annotation, tab.path, output, page_idx, xref, password=tab.password)

    def _export_annotations_from_sidebar(self, tab):
        path, selected_filter = QFileDialog.getSaveFileName(
            self,
            'Yorum Özetini Dışa Aktar',
            str(Path(tab.path).with_suffix('.yorumlar.md')),
            'Markdown (*.md);;Metin (*.txt);;CSV (*.csv);;JSON (*.json)',
        )
        if not path:
            return
        suf = Path(path).suffix.lower().lstrip('.')
        fmt = suf if suf in {'md', 'txt', 'csv', 'json'} else (
            'json' if 'JSON' in selected_filter else (
                'csv' if 'CSV' in selected_filter else ('txt' if 'Metin' in selected_filter else 'md')
            )
        )
        try:
            from annotation_manager import export_annotations_summary
            saved = export_annotations_summary(tab.path, path, fmt=fmt, password=tab.password)
            QMessageBox.information(self, 'Yorum Özeti Kaydedildi', f'Dosya oluşturuldu:\n{saved}')
        except Exception as exc:
            QMessageBox.warning(self, 'Dışa Aktarma Hatası', str(exc))

    def _add_attachment_from_sidebar(self, tab):
        if not self.ensure_pro():
            return
        picked, _ = QFileDialog.getOpenFileName(self, 'PDF İçine Eklenecek Dosya', '', 'Tüm Dosyalar (*.*)')
        if not picked:
            return
        output = self._edit_output(tab.path)
        if output:
            from annotation_manager import add_attachment
            self._run_op('Dosya eki ekleme', add_attachment, tab.path, output, picked, password=tab.password)

    def _extract_attachment_from_sidebar(self, tab, name: str):
        dest, _ = QFileDialog.getSaveFileName(self, 'Ek Dosyayı Kaydet', name, 'Tüm Dosyalar (*.*)')
        if not dest:
            return
        try:
            from annotation_manager import extract_attachment
            saved = extract_attachment(tab.path, name, dest, password=tab.password)
            QMessageBox.information(self, 'Ek Kaydedildi', f'Dosya dışa aktarıldı:\n{saved}')
        except Exception as exc:
            QMessageBox.warning(self, 'Ek Çıkarma Hatası', str(exc))

    def _delete_attachment_from_sidebar(self, tab, name: str):
        if not self.ensure_pro():
            return
        if QMessageBox.question(self, 'Eki Sil', f'“{name}” eki PDF içinden silinsin mi?') != QMessageBox.StandardButton.Yes:
            return
        output = self._edit_output(tab.path)
        if output:
            from annotation_manager import delete_attachment
            self._run_op('Dosya eki silme', delete_attachment, tab.path, output, name, password=tab.password)

    def _open_external_link(self, uri: str):
        from urllib.parse import urlparse
        clean = (uri or '').strip()
        if not clean or any(ord(c) < 32 for c in clean):
            QMessageBox.warning(self, 'Güvenlik Uyarısı', 'Geçersiz bağlantı biçimi.')
            return
        parsed = urlparse(clean)
        scheme = parsed.scheme.lower()
        if scheme not in {'http', 'https', 'mailto'} or (scheme in {'http', 'https'} and not parsed.netloc):
            QMessageBox.warning(self, 'Güvenlik Uyarısı', f'Güvenlik nedeniyle bu bağlantı şeması açılmadı:\n{clean}')
            return
        if QMessageBox.question(
            self,
            'Harici Bağlantı',
            f'Aşağıdaki bağlantı varsayılan tarayıcınızda açılsın mı?\n\n{clean}',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        ) == QMessageBox.StandardButton.Yes:
            QDesktopServices.openUrl(QUrl(clean))

    def _commit_result(self, output, password=None, title='Belge güncellendi'):
        key = str(output)
        if key in self._pending_inplace:
            original = self._pending_inplace.pop(key)
            self._commit_inplace(original, key, title)
        else:
            self.open_path(key, password=password)

    def _open_result(self, output, password=None, title='Belge güncellendi'):
        self._commit_result(output, password=password, title=title)

    def require(self):
        if not self.ensure_pro():
            return None
        tab = self.current()
        if not tab:
            QMessageBox.information(self, 'PDF gerekli', 'Önce bir PDF açın.')
        return tab

    def _build_menus(self):
        bar = self.menuBar()
        bar.setNativeMenuBar(False)

        def add(menu, label, callback, shortcut=None, icon_key=None):
            # Reuse toolbar actions so one shortcut always has one owner.
            existing = None
            if shortcut:
                sequence = QKeySequence(shortcut)
                existing = next((a for a in self.findChildren(QAction)
                                 if a.shortcut() == sequence), None)
            if existing is not None:
                menu.addAction(existing)
                return existing
            return self._action(menu, label, callback, shortcut, icon_key=icon_key)

        file_menu = bar.addMenu('Dosya')
        add(file_menu, 'PDF aç…', self.open_file, 'Ctrl+O')
        self.recent_menu = file_menu.addMenu(command_icon('clock'), 'Son kullanılanlar')
        self._update_recent_menu()
        self.workspaces_menu = file_menu.addMenu(command_icon('layers'), 'Çalışma Oturumları')
        self._update_workspaces_menu()
        add(file_menu, 'Çoklu biçimden PDF oluştur…', self.create_pdf_dialog)
        add(file_menu, 'Görsellerden PDF oluştur…', self.create_from_images)
        add(file_menu, 'Tarama ve OCR…', self.ocr_document)
        add(file_menu, 'PDF birleştir…', self.merge_files)
        file_menu.addSeparator()
        add(file_menu, 'Kaydet', self.save_notice, 'Ctrl+S', icon_key='save')
        add(file_menu, 'Farklı kaydet / Dışa aktar…', self.save_as, 'Ctrl+Shift+S')
        add(file_menu, 'Yedekten geri yükle…', self.restore_from_backup)
        export = file_menu.addMenu(command_icon('export'), 'Dışa aktar')
        self._export_submenu = export
        add(export, 'Tüm biçimler…', self.save_as)
        add(export, 'Metin dosyası…', self.export_txt)
        add(export, 'PNG görselleri…', self.export_png)
        add(export, 'Seçili sayfalar…', self.export_selected_pages)
        add(file_menu, 'Yazdır…', self.print_file, 'Ctrl+P')
        file_menu.addSeparator()
        add(file_menu, 'Etkin sekmeyi kapat', self.close_current_tab, 'Ctrl+W')

        edit = bar.addMenu('Düzenle')
        add(edit, 'Geri al', self.undo_edit, 'Ctrl+Z')
        add(edit, 'Yeniden yap', self.redo_edit, 'Ctrl+Y')
        alternative = QAction('Alternatif yeniden yap', self)
        alternative.setShortcut(QKeySequence('Ctrl+Shift+Z'))
        alternative.triggered.connect(self.redo_edit)
        self.addAction(alternative)
        edit.addSeparator()
        add(edit, 'Kopyala', self.copy_selection, 'Ctrl+C')
        add(edit, 'Kes', self.cut_selection, 'Ctrl+X')
        add(edit, 'Yapıştır', self.paste_clipboard, 'Ctrl+V')
        add(edit, 'Sayfadaki tüm metni seç', self.select_all_page, 'Ctrl+A')
        edit.addSeparator()
        add(edit, 'Seçili metni değiştir…', self.replace_selection)
        add(edit, 'Akıllı blok metin düzenleyici…', self.edit_text_block)
        add(edit, 'Yer imlerini düzenle / otomatik oluştur…', self.edit_bookmarks_dialog)
        add(edit, 'Seçili metni sil', self.remove_selection, 'Delete')
        edit.addSeparator()
        add(edit, 'Tercihler…', self.show_preferences, 'Ctrl+,', icon_key='sliders')
        words = edit.addMenu(command_icon('edit'), 'Kelime düzenleme')
        self._words_submenu = words
        add(words, 'Kelime değiştir…', self.edit_word)
        add(words, 'Kelime sil…', self.delete_word)

        pages = bar.addMenu('Sayfalar')
        add(pages, 'Görsel sayfa organizatörü…', self.organize_pages_dialog)
        pages.addSeparator()
        add(pages, 'Boş sayfa ekle…', self.insert_blank)
        add(pages, 'Başka PDF’den ekle…', self.insert_from_pdf)
        add(pages, 'Sayfaları çoğalt…', self.duplicate_selected)
        pages.addSeparator()
        add(pages, 'Sayfaları taşı…', self.move_selected)
        add(pages, 'Sol paneldeki sırayı uygula', self.save_reordered)
        pages.addSeparator()
        add(pages, '90° sağa döndür', lambda: self.rotate_pages(90), icon_key='rotate_cw')
        add(pages, '90° sola döndür', lambda: self.rotate_pages(270), icon_key='rotate_ccw')
        add(pages, '180° döndür', lambda: self.rotate_pages(180), icon_key='rotate')
        pages.addSeparator()
        add(pages, 'Sayfa numarası ekle…', self.number_document)
        add(pages, 'Sayfa mühendisliği (Kırp / Boyutlandır / N-Up / Kitapçık)…', self.page_engineering_dialog)
        add(pages, 'Renk dönüşümü (Gri / Mürekkep Tasarrufu)…', self.colorize_pdf_dialog, icon_key='clean')
        pages.addSeparator()
        add(pages, 'Seçilen sayfaları dışa aktar…', self.export_selected_pages)
        add(pages, 'PDF böl…', self.split_document)
        pages.addSeparator()
        add(pages, 'Sayfaları sil…', self.delete_selected)

        insert_menu = bar.addMenu('Ekle')
        self.direct_textbox_action = QAction(command_icon('text_block'), 'Sayfaya tıkla-yaz', self)
        self.direct_textbox_action.setProperty('_icon_key', 'text_block')
        self.direct_textbox_action.setCheckable(True)
        self.direct_textbox_action.setToolTip('Sayfaya tıklayarak doğrudan metin kutusu ekleyin')
        self.direct_textbox_action.toggled.connect(self.toggle_direct_textbox_mode)
        self.addAction(self.direct_textbox_action)
        insert_menu.addAction(self.direct_textbox_action)
        add(insert_menu, 'Metin kutusu ekle…', self.insert_text_box)
        add(insert_menu, 'Yapışkan not ekle…', self.insert_note)
        add(insert_menu, 'Görsel ekle…', self.insert_image)
        add(insert_menu, 'Damga ekle…', lambda: self.place_pdf_tool('stamp'), icon_key='stamp')
        add(insert_menu, 'QR kod / Doğrulama damgası ekle…', self.qr_stamp_dialog, icon_key='stamp')
        self.ink_draw_action = QAction(command_icon('edit'), 'Serbest çizim kalemi', self)
        self.ink_draw_action.setProperty('_icon_key', 'edit')
        self.ink_draw_action.setCheckable(True)
        self.ink_draw_action.setShortcut(QKeySequence('Ctrl+Shift+D'))
        self.ink_draw_action.setToolTip('Sayfa üzerinde serbest elle çizim yapın (Ctrl+Shift+D)')
        self.ink_draw_action.toggled.connect(self.toggle_ink_draw_mode)
        self.addAction(self.ink_draw_action)
        insert_menu.addAction(self.ink_draw_action)
        add(insert_menu, 'Vektör şekil ve çizim ekle…', self.add_vector_shape)
        add(insert_menu, 'Filigran ekle…', self.watermark_document)
        insert_menu.addSeparator()
        self.highlighter_mode_action = QAction(command_icon('highlight'), 'Vurgulayıcı modu', self)
        self.highlighter_mode_action.setProperty('_icon_key', 'highlight')
        self.highlighter_mode_action.setCheckable(True)
        self.highlighter_mode_action.setShortcut(QKeySequence('Ctrl+Shift+H'))
        self.highlighter_mode_action.setToolTip('Metni sürükleyerek art arda vurgulayın')
        self.highlighter_mode_action.toggled.connect(self.toggle_highlighter_mode)
        self.addAction(self.highlighter_mode_action)
        insert_menu.addAction(self.highlighter_mode_action)
        add(insert_menu, 'Seçimi vurgula', self.highlight_selection)
        add(insert_menu, 'Seçimin altını çiz', self.underline_selection)
        add(insert_menu, 'Seçimin üstünü çiz', self.strikeout_selection)
        insert_menu.addSeparator()
        add(insert_menu, '2D mesafe ölç…', lambda: self.place_pdf_tool('measure'), icon_key='ruler')
        add(insert_menu, '2D alan ve çevre ölç…', self.area_measure_dialog)
        insert_menu.addSeparator()
        forms = insert_menu.addMenu(command_icon('form'), 'Formlar ve imzalar')
        forms.menuAction().setProperty('_icon_key', 'form')
        add(forms, 'Form Tasarla…', lambda: self.place_pdf_tool('form'), icon_key='form')
        add(forms, 'Otomatik form alanı algıla…', self.auto_detect_forms_dialog, icon_key='sparkles')
        add(forms, 'Form doldur…', self.fill_pdf_form, icon_key='edit')
        add(forms, 'Gelişmiş form verisi ve toplu üretim…', self.batch_forms_dialog, icon_key='table')
        add(forms, 'Görsel imza ekle…', lambda: self.place_pdf_tool('signature'), icon_key='signature')
        forms.addSeparator()
        add(forms, 'Sertifikalar ve dijital imza…', self.show_certificates)

        review = bar.addMenu('İncele')
        add(review, 'PDF içinde ara', self.focus_search_box, 'Ctrl+F', icon_key='search')
        add(review, 'Klasörde toplu ara…', self.batch_search)
        review.addSeparator()
        add(review, 'Belge Otopsisi', self.audit_active)
        add(review, 'Erişilebilirlik denetimi (PDF/UA)…', self.accessibility_audit_dialog, icon_key='check_badge')
        add(review, 'AI Belge Asistanı…', self.ai_assistant_dialog)
        add(review, 'Yapay Zeka İzi Kontrolü…', self.ai_trace_dialog)
        add(review, 'Yapay Zeka İzlerini Sarıya Boya', self.highlight_ai_traces)
        add(review, 'Doküman Çevirisi…', self.document_translator_dialog, 'Ctrl+Shift+L')
        add(review, 'Çift Dilli PDF Çevirisi…', self.bilingual_translate_dialog)
        add(review, 'Kaynakça ve Alıntı (APA 7 / BibTeX / RIS)…', self.citation_dialog, icon_key='citation')
        add(review, 'İki PDF karşılaştır…', self.compare_two)
        add(review, 'Yorumları Başka PDF ile Birleştir…', self._merge_annotations_from_sidebar)
        add(review, 'Belge analizi', self.inspect_active)
        add(review, 'Belge bilgileri', self.show_metadata)
        review.addSeparator()
        adv_review = review.addMenu(command_icon('sparkles'), 'Gelişmiş inceleme araçları')
        add(adv_review, 'Çoklu PDF Vaka Odası…', self.case_room_dialog)
        add(adv_review, 'Sesli Özet Brifing…', self.audio_briefing_dialog)
        add(adv_review, 'Akıllı Tablo Çıkarıcı (Excel/CSV/JSON)…', self.table_extractor_dialog)
        add(adv_review, 'Otomatik İzleme Klasörü…', self.watch_folder_dialog)

        security = bar.addMenu('Güvenlik')
        add(security, 'Belge Otopsisi', self.audit_active)
        add(security, 'Yapay Zeka İzi Kontrolü…', self.ai_trace_dialog)
        add(security, 'Yapay Zeka İzlerini Sarıya Boya', self.highlight_ai_traces)
        add(security, 'Tek tıkla paylaşıma hazırla…', self.sanitize_document_dialog)
        add(security, 'Güvenlik ve izin merkezi…', self.security_center_dialog)
        add(security, 'PDF parola koruması…', self.protect)
        security.addSeparator()
        add(security, 'Seçili alanı kalıcı karart…', self.redact_selection)
        add(security, 'Redaksiyon önizlemesini aç/kapat', self.toggle_redaction_preview)
        add(security, 'İşaretli redaksiyonları uygula…', self.apply_staged_redactions)
        add(security, 'Redaksiyon işaretlerini temizle', self.clear_staged_redactions)
        add(security, 'Akıllı PII otomatik karartma…', self.auto_redact_pii_dialog)
        add(security, 'Belge üstverisini temizle…', self.clear_metadata)
        security.addSeparator()
        add(security, 'PDF sıkıştır ve alan denetimi…', self.compress_pdf_dialog)
        add(security, 'Preflight ve PDF/A-2b…', self.preflight_pdfa_dialog)
        add(security, 'Kayıpsız PDF optimizasyonu…', self.optimize_document)

        tools = bar.addMenu('Araçlar')
        tools.addAction(self.palette_shortcut_act)
        add(tools, 'Doğal Dil Komut Asistanı…', self.prompt_command_dialog, 'Ctrl+J', icon_key='sparkles')
        add(tools, 'Niş İş Akışları (Playbook)…', self.open_playbook_dialog)
        tools.addSeparator()
        add(tools, 'Tüm araçlar…', self.show_tool_center, 'Ctrl+Shift+T')
        add(tools, 'Bates numaralandırma ve Üst/Altbilgi…', self.bates_headers_dialog)
        add(tools, 'Kalıcı PDF dizini…', self.show_catalog)
        add(tools, 'Sertifikalar ve dijital imza…', self.show_certificates)
        add(tools, 'Toplu İşlem Akışı…', self.show_action_wizard)
        view = bar.addMenu('Görünüm')
        add(view, 'Bölünmüş görünüm (Yan yana)', self.toggle_split_view)
        view.addAction(self.facing_action)
        view.addAction(self.smart_columns_action)
        view.addAction(self.hand_action)
        view.addAction(self.reset_zoom_action)
        add(view, 'Genişliğe sığdır', self.fit_width, icon_key='fit')
        add(view, 'Sayfaya sığdır', self.fit_page)
        view.addAction(self.sidebar_action)
        view.addAction(self.focus_mode_action)
        self.dark_theme_action = QAction(command_icon('moon'), 'Karanlık arayüz teması', self)
        self.dark_theme_action.setProperty('_icon_key', 'moon')
        self.dark_theme_action.setCheckable(True)
        self.dark_theme_action.setChecked(self.dark_mode)
        self.dark_theme_action.toggled.connect(self.toggle_dark_theme)
        view.addAction(self.dark_theme_action)
        fullscreen_action = add(view, 'Tam ekran / Çıkış', self.toggle_fullscreen, 'F11')
        self.addAction(fullscreen_action)
        exit_fullscreen = QAction('Tam ekrandan çık', self)
        exit_fullscreen.setShortcut(QKeySequence('Esc'))
        exit_fullscreen.triggered.connect(self.exit_fullscreen)
        self.addAction(exit_fullscreen)
        add(view, 'Okuma ve görüntüleme tercihleri…', self.show_preferences)

        speech_menu = bar.addMenu('Seslendirme')
        add(speech_menu, 'Yalnızca bu sayfayı oku', lambda: self.read_aloud(False), 'Ctrl+Shift+V', icon_key='play')
        add(speech_menu, 'Belgenin sonuna kadar oku', lambda: self.read_aloud(True), 'Ctrl+Shift+B', icon_key='volume')
        speech_menu.addSeparator()
        add(speech_menu, 'Duraklat / Sürdür', self.pause_reading, 'Ctrl+Shift+C', icon_key='pause')
        add(speech_menu, 'Önceki cümle', self.prev_speech_sentence, 'Ctrl+Shift+Left', icon_key='left')
        add(speech_menu, 'Sonraki cümle', self.next_speech_sentence, 'Ctrl+Shift+Right', icon_key='right')
        add(speech_menu, 'Durdur', self.stop_reading, 'Ctrl+Shift+E', icon_key='stop')
        speech_menu.addSeparator()
        add(speech_menu, 'Sesli Stüdyo çubuğunu göster / gizle', self.toggle_speech_bar)
        add(speech_menu, 'Sesli Özet Brifing…', self.audio_briefing_dialog)
        add(speech_menu, 'Sesli Kitap oluştur (MP3/WAV)…', self.export_audiobook_dialog)
        speech_menu.addSeparator()
        add(speech_menu, 'Seslendirme tercihleri…', self.show_preferences, icon_key='sliders')

        language_menu = bar.addMenu('Dil / Language')
        self.language_actions = {}
        for code, label in LANGUAGE_CHOICES.items():
            action = QAction(language_badge_icon(code), label, self)
            action.setProperty('_lang_icon_code', code)
            action.setCheckable(True)
            action.triggered.connect(lambda checked=False, value=code: self.interface_languages.set_language(value))
            language_menu.addAction(action)
            self.language_actions[code] = action

        help_menu = bar.addMenu('Yardım')
        add(help_menu, 'Lisans ve paketler…', self.show_license, icon_key='award')
        add(help_menu, 'Yardım merkezi', self.show_help, 'F1', icon_key='help_circle')
        add(help_menu, 'Klavye kısayolları', lambda: self.show_help('shortcuts'), icon_key='keyboard')
        add(help_menu, 'Sorun giderme', lambda: self.show_help('troubleshooting'), icon_key='wrench')
        help_menu.addSeparator()
        add(help_menu, 'Sistem bilgileri', lambda: self.show_help('system'), icon_key='info')
        add(help_menu, 'Quantoria hakkında', lambda: self.show_help('about'), icon_key='info')

    def show_help(self, section='guide'):
        if not isinstance(section, str):
            section = 'guide'
        if getattr(self, '_help_center', None) is None:
            from help_center import HelpCenter
            self._help_center = HelpCenter(self)
            self._help_center.workspace_requested.connect(self._help_workspace)
        self._help_center.open_section(section)

    def _help_workspace(self, group):
        for index in range(self.workspace_tabs.count()):
            if self.workspace_tabs.tabData(index) == group:
                self.workspace_tabs.setCurrentIndex(index)
                self.raise_()
                self.activateWindow()
                break

    _DROP_IMAGE_EXTS = {'.png', '.jpg', '.jpeg', '.bmp', '.webp', '.tif', '.tiff'}
    _DROP_DOC_EXTS = {'.docx', '.txt', '.md', '.html', '.htm'}
    _DROP_ALL_EXTS = {'.pdf'} | _DROP_IMAGE_EXTS | _DROP_DOC_EXTS

    @staticmethod
    def _unique_converted_pdf_path(src: Path) -> Path:
        candidate = src.with_suffix('.pdf')
        if not candidate.exists():
            return candidate
        for i in range(2, 1000):
            cand = src.with_name(f"{src.stem}_pdf_{i}.pdf")
            if not cand.exists():
                return cand
        return candidate

    def focus_search_box(self, *_):
        self.search_box.setFocus()
        self.search_box.selectAll()
        if self.current() is None:
            self.statusBar().showMessage(tr('Aramak için önce bir PDF açın.'), 3000)

    def eventFilter(self, watched, event):
        if watched is getattr(self, 'search_box', None) and event.type() == QEvent.Type.KeyPress:
            if event.key() == Qt.Key.Key_Escape:
                self.search_box.clearFocus()
                tab = self.current()
                if tab is not None:
                    tab.setFocus()
                return True
        return super().eventFilter(watched, event)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            for u in event.mimeData().urls():
                local = u.toLocalFile()
                if local and Path(local).suffix.lower() in self._DROP_ALL_EXTS:
                    event.acceptProposedAction()
                    return

    def dropEvent(self, event):
        pdfs: list[Path] = []
        images: list[Path] = []
        docs: list[Path] = []
        for url in event.mimeData().urls():
            raw = url.toLocalFile()
            if not raw:
                continue
            p = Path(raw)
            if not p.is_file():
                continue
            ext = p.suffix.lower()
            if ext == '.pdf':
                pdfs.append(p)
            elif ext in self._DROP_IMAGE_EXTS:
                images.append(p)
            elif ext in self._DROP_DOC_EXTS:
                docs.append(p)
        for p in pdfs:
            self.open_path(str(p))
        if images:
            out_img = self._unique_converted_pdf_path(images[0])
            try:
                images_to_pdf([str(p) for p in images], str(out_img))
                self.open_path(str(out_img))
            except Exception as exc:
                QMessageBox.warning(self, tr('Görsellerden PDF'), str(exc))
        if docs:
            from pdf_creator import create_pdf_from_docx, create_pdf_from_html_file, create_pdf_from_text
            for p in docs:
                ext = p.suffix.lower()
                out_doc = self._unique_converted_pdf_path(p)
                try:
                    if ext == '.docx':
                        create_pdf_from_docx(str(p), str(out_doc))
                    elif ext in {'.html', '.htm'}:
                        create_pdf_from_html_file(str(p), str(out_doc))
                    else:
                        raw_text = p.read_text(encoding='utf-8', errors='replace')
                        create_pdf_from_text(
                            raw_text,
                            str(out_doc),
                            title=p.stem,
                            is_markdown=(ext == '.md'),
                        )
                    self.open_path(str(out_doc))
                except Exception as exc:
                    QMessageBox.warning(self, tr('Çoklu Biçimden PDF'), f"{p.name}: {exc}")
        event.acceptProposedAction()

    def _text_input_focused(self):
        return isinstance(QApplication.focusWidget(), (QLineEdit, QPlainTextEdit))

    def _context_action(self, tab, action, page, x, y):
        if self.current() is not tab:
            self.tabs.setCurrentWidget(tab)
        if action == 'read_from_here': return self.read_from_context(tab, page, x, y)
        if action == 'copy': return self.copy_selection()
        if action == 'copy_rich': return self.copy_selection_rich()
        if action == 'quote': return self.copy_selection_as_quote()
        if action == 'citation': return self.citation_dialog()
        if action == 'export_selection': return self.export_selection_text()
        if action == 'edit': return self.replace_selection()
        if action == 'edit_block': return self.edit_text_block(page_index=page, click_point=(x, y))
        if action == 'highlight': return self.highlight_selection()
        if action == 'strikeout': return self.strikeout_selection()
        if action == 'replacement_note': return self.selection_note('replacement')
        if action == 'comment': return self.selection_note('comment')
        if action == 'bookmark': return self.bookmark_selection(page)
        if action == 'link': return self.link_selection()
        if action == 'smart_fix': return self.smart_fix_selection()
        if action == 'spellcheck': return self.spellcheck_selection()
        if action == 'translate': return self.quick_translate_selection()
        if action == 'source_check': return self.source_check_selection()
        if action == 'redact': return self.redact_selection()
        if action == 'delete': return self.remove_selection()
        if action == 'paste': return self.paste_clipboard_at(tab,page,x,y)
        if action == 'add_text_box_here': return self.insert_text_box()
        if action == 'direct_text_box_here':
            tab.open_inline_textbox(page, x, y)
            return
        if action == 'add_note_here': return self.insert_note()
        if action == 'rotate_page_cw': return self._handle_thumb_action(tab, 'rotate_right', page, [page])
        if action == 'select_all_page': return self.select_all_page()
        if action == 'toggle_smart_columns':
            return self.toggle_smart_column_selection(not bool(getattr(self.preferences, 'smart_column_selection', True)))

    def _selected_text_or_notice(self):
        tab = self.current()
        if tab and tab.selection and tab.selection[1].strip():
            return tab.selection[1]
        QMessageBox.information(self, 'Metin seçin', 'Bu araç için önce PDF üzerinde metin seçin.')
        return None

    @requires_pro
    def smart_fix_selection(self):
        value=self._selected_text_or_notice()
        if value is None:return
        from smart_tools import smart_cleanup
        corrected, proposals=smart_cleanup(value)
        if not proposals:
            QMessageBox.information(self,'Akıllı düzeltme','Bu seçimde bilinen yazım veya boşluk önerisi bulunamadı.\nTam dil denetimi değildir.')
            return
        items='\n'.join(f"• {p['original']!r} → {p['suggestion']!r} ({p['reason']})" for p in proposals[:20])
        if QMessageBox.question(self,'Akıllı düzeltme',f"{len(proposals)} öneri:\n{items}\n\nÖnerileri düzenleme penceresinde gözden geçirmek ister misiniz?",QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
        edited,ok=QInputDialog.getMultiLineText(self,'Düzeltmeyi incele','PDF’ye uygulanacak metin (gözden geçirin):',corrected)
        if ok and edited!=value:
            info=self._selection()
            if info:
                tab,page,text,box=info
                self._save_replacement(tab,page,text,box,edited)

    def spellcheck_selection(self):
        value=self._selected_text_or_notice()
        if value is None:return
        from smart_tools import suggest_turkish
        proposals=suggest_turkish(value)
        if not proposals:
            QMessageBox.information(self,'Türkçe yazım denetimi','Sınırlı yerel sözlükte öneri bulunamadı.\nBu araç tam Türkçe morfolojik yazım denetimi değildir.')
            return
        report='\n'.join(f"{p['original']} → {p['suggestion']} ({p['reason']})" for p in proposals[:40])
        if QMessageBox.question(self,'Türkçe yazım önerileri',report+'\n\nDüzeltme ekranını açayım mı?',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No)==QMessageBox.StandardButton.Yes:
            self.smart_fix_selection()

    @requires_pro
    def _confirm_session_translation_consent(self, provider: str) -> bool:
        if provider == 'offline':
            return True
        if provider in self._online_translate_session_approved:
            return True
        service = 'MyMemory' if provider == 'mymemory' else 'Google Translate'
        approval = QMessageBox.question(
            self,
            tr('Çeviri için veri aktarımı izni'),
            f'Seçili metin {service} hizmetine gönderilecek.\n'
            'Gizli veya kişisel bilgiler içeriyorsa devam etmeyin.\n'
            'Bu oturum için gönderimi onaylıyor musunuz?',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if approval == QMessageBox.StandardButton.Yes:
            self._online_translate_session_approved.add(provider)
            return True
        return False

    def _on_popover_prefs_changed(self, source: str, target: str, provider: str):
        settings = self.preference_store.settings
        settings.setValue('translation/last_source', source)
        settings.setValue('translation/last_target', target)
        settings.setValue('translation/last_provider', provider)

    def _add_translation_as_note(self, tab, translated_text: str):
        if not translated_text.strip() or not getattr(tab, 'selection', None):
            return
        page, _text, (box, _rects) = tab.selection
        output = self._edit_output(str(Path(tab.path).with_name(Path(tab.path).stem + '_not.pdf')))
        if output:
            from context_tools import add_selection_note
            self._run_op(
                'Çeviri notu ekle',
                add_selection_note,
                tab.path,
                output,
                page,
                box,
                translated_text,
                'comment',
                password=tab.password,
            )

    def quick_translate_selection(self):
        value = self._selected_text_or_notice()
        tab = self.current()
        if value is None or not isinstance(tab, DocumentTab):
            return
        tab.hide_floating_bar()
        pop = tab.translation_popover
        pop.consent_checker = self._confirm_session_translation_consent
        try:
            pop.preferences_changed.disconnect()
        except Exception:
            pass
        try:
            pop.add_note_requested.disconnect()
        except Exception:
            pass
        pop.preferences_changed.connect(self._on_popover_prefs_changed)
        pop.add_note_requested.connect(lambda txt, t=tab: self._add_translation_as_note(t, txt))

        settings = self.preference_store.settings
        last_src = str(settings.value('translation/last_source', 'auto') or 'auto')
        last_dst = str(settings.value('translation/last_target', 'tr') or 'tr')
        last_prov = str(settings.value('translation/last_provider', 'auto') or 'auto')
        pop.show_for_selection(
            value,
            tab.selection_viewport_rect(),
            source=last_src,
            target=last_dst,
            provider=last_prov,
        )

    def translate_selection(self):
        value = self._selected_text_or_notice()
        if value is None:
            return
        from translation_engine import (
            LANGUAGE_LABELS,
            TranslationError,
            default_translation_provider,
            translate,
        )
        ordered_codes = ['en', 'tr'] + [c for c in LANGUAGE_LABELS if c not in ('en', 'tr')]
        target_languages = {LANGUAGE_LABELS[c]: c for c in ordered_codes}
        auto_label = tr('Otomatik Algıla')
        source_languages = {auto_label: 'auto', **target_languages}
        source_label, ok = QInputDialog.getItem(self, tr('Metin çevirisi'), tr('Kaynak dil:'), list(source_languages), 0, False)
        if not ok:
            return
        src_choice = source_languages.get(source_label, 'auto')
        if src_choice == 'auto':
            from speech_languages import detect_speech_language
            detected = detect_speech_language(value)
            src_code = detected if detected in LANGUAGE_LABELS else 'en'
        else:
            src_code = src_choice
        target_label, ok = QInputDialog.getItem(self, tr('Metin çevirisi'), tr('Hedef dil:'), list(target_languages), 1, False)
        if not ok:
            return
        dst_code = target_languages.get(target_label, 'tr')
        provider_labels = [
            'MyMemory (çevrim içi; ücretsiz hizmet, kullanım sınırı olabilir)',
            'Argos Translate (çevrim dışı; dil modeli kurulmalı)',
            'Google (çevrim içi; bağlantı hatası yaşanabilir)'
        ]
        default_provider = default_translation_provider(src_code, dst_code)
        default_idx = ['mymemory', 'offline', 'google'].index(default_provider)
        selected, ok = QInputDialog.getItem(self, tr('Metin çevirisi'), tr('Çeviri sağlayıcısı:'), provider_labels, default_idx, False)
        selected = source_text(selected)
        if not ok:return
        provider = ['mymemory','offline','google'][provider_labels.index(selected)]
        if provider != 'offline':
            service = 'MyMemory' if provider == 'mymemory' else 'Google Translate'
            approval = QMessageBox.question(
                self, tr('Çeviri için veri aktarımı izni'),
                f'Seçili metin {service} hizmetine gönderilecek.\n'
                'Gizli veya kişisel bilgiler içeriyorsa devam etmeyin.\n'
                'Gönderimi onaylıyor musunuz?',
                QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No)
            if approval != QMessageBox.StandardButton.Yes:return
        try:
            result = translate(value, src_code, dst_code, provider)
        except TranslationError as exc:
            if provider == 'offline':
                fallback_ok = QMessageBox.question(
                    self,
                    tr('Çevrim dışı dil modeli yok'),
                    f'Çevrim dışı {src_code} → {dst_code} dil modeli bulunamadı.\n\n'
                    'Seçili metni tüm 18 dili destekleyen çevrimiçi Google Translate hizmetiyle hemen çevirmek ister misiniz?\n'
                    'Gizli veya kişisel bilgiler içeriyorsa "Hayır" seçin.',
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                )
                if fallback_ok == QMessageBox.StandardButton.Yes:
                    try:
                        result = translate(value, src_code, dst_code, 'google')
                    except TranslationError as online_exc:
                        QMessageBox.warning(self, tr('Çeviri tamamlanamadı'), str(online_exc))
                        return
                else:
                    return
            elif provider == 'mymemory':
                retry_google = QMessageBox.question(
                    self,
                    tr('Çeviri tamamlanamadı'),
                    f'{exc}\n\n'
                    'Seçili metni çevrimiçi Google Translate hizmetiyle göndermeyi onaylayarak tekrar denemek ister misiniz?\n'
                    'Gizli veya kişisel bilgiler içeriyorsa "Hayır" seçin.',
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                )
                if retry_google == QMessageBox.StandardButton.Yes:
                    try:
                        result = translate(value, src_code, dst_code, 'google')
                    except TranslationError as online_exc:
                        QMessageBox.warning(self, tr('Çeviri tamamlanamadı'), str(online_exc))
                        return
                else:
                    return
            else:
                QMessageBox.warning(self, tr('Çeviri tamamlanamadı'), str(exc))
                return
        except Exception:
            QMessageBox.warning(self,'Çeviri tamamlanamadı',
                'Beklenmeyen bir çeviri hatası oluştu. Farklı bir sağlayıcı deneyin.')
            return
        dialog = QDialog(self)
        dialog.setWindowTitle(tr('Quantoria — Çeviri sonucu'))
        dialog.resize(640, 380)
        layout = QVBoxLayout(dialog)
        view = QPlainTextEdit()
        view.setReadOnly(True)
        view.setPlainText(result)
        layout.addWidget(view, 1)
        note = QLabel(tr('Çeviri PDF üzerinde otomatik değişiklik yapmaz.'))
        note.setWordWrap(True)
        layout.addWidget(note)
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        copy_button = QPushButton(tr('Sonucu kopyala'))
        close_button = QPushButton(tr('Kapat'))
        copy_button.clicked.connect(lambda: QApplication.clipboard().setText(result))
        close_button.clicked.connect(dialog.accept)
        btn_row.addWidget(copy_button)
        btn_row.addWidget(close_button)
        layout.addLayout(btn_row)
        dialog.exec()

    def source_check_selection(self):
        value=self._selected_text_or_notice()
        if value is None:return
        from smart_tools import find_dois, verify_doi
        dois=find_dois(value)
        if not dois:
            QMessageBox.information(self,'Kaynak kontrolü','Seçimde DOI bulunamadı. DOI biçimi: 10.xxxx/xxxxx\nBu araç henüz DOI dışı kaynakları doğrulamaz.')
            return
        if QMessageBox.question(self,'Crossref sorgusu',
          f'{len(dois)} DOI bulundu. DOI kimlikleri Crossref sunucusuna gönderilecek.\nDevam edilsin mi?',
          QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
        report=[]
        for doi in dois[:10]:
            try:
                item=verify_doi(doi)
                report.append(f"DOI: {item['doi']}\nBaşlık: {item['title']}\nDergi: {item['journal']}\nYıl: {item['year']}\nYazarlar: {item['authors']}\nAdres: {item['url']}")
            except Exception as exc:
                report.append(f'{doi}: doğrulanamadı ({exc})')
        box=QMessageBox(self)
        box.setWindowTitle('DOI / kaynak kontrolü — Crossref')
        box.setText('\n\n'.join(report)[:9000])
        box.setInformativeText('DOI kaydı bulunması, makalenin kalitesini veya metindeki atıf doğruluğunu kanıtlamaz.')
        box.exec()

    def copy_selection_rich(self):
        tab=self.current()
        if not tab or not tab.selection:
            self.statusBar().showMessage('Önce metin seçin.')
            return
        page,text,(box,rects)=tab.selection
        try:
            from context_tools import selection_html
            html=selection_html(tab.path,page,text,rects,password=tab.password)
            mime=QMimeData()
            mime.setText(text)
            mime.setHtml(html)
            QApplication.clipboard().setMimeData(mime)
            self.statusBar().showMessage('Seçim, düz metin ve temel HTML olarak panoya kopyalandı.')
        except Exception as exc:
            QMessageBox.warning(self,'Kopyalama başarısız',str(exc))

    def copy_selection_as_quote(self):
        tab = self.current()
        if not tab or not tab.selection or not tab.selection[1].strip():
            self.statusBar().showMessage(tr('Önce PDF üzerinde metin seçin.'), 3000)
            return
        from citation_tools import extract_reference_metadata, format_quote, missing_fields
        pages_map = getattr(tab, 'selection_pages', None) or {}
        if len(pages_map) > 1:
            page_arg = (min(pages_map) + 1, max(pages_map) + 1)
        else:
            page_arg = int(tab.selection[0]) + 1
        meta = extract_reference_metadata(tab.path, password=tab.password, settings=self.preference_store.settings)
        quoted = format_quote(tab.selection[1], meta, page_arg)
        QApplication.clipboard().setText(quoted)
        miss = missing_fields(meta)
        note = (
            f"{tr('Eksik alan:')} {', '.join(miss)}" if miss
            else f"APA 7 ({len(quoted)} {tr('karakter')})"
        )
        self.statusBar().showMessage(f"{tr('Alıntı panoya kopyalandı')} — {note}", 5000)
        toasts = getattr(self, 'toasts', None)
        if toasts is not None:
            toasts.show_toast(
                tr('Alıntı panoya kopyalandı'),
                note,
                actions=[(tr('Alıntıyı Düzenle'), self.citation_dialog)],
                timeout_ms=6500,
                kind='info' if miss else 'success',
            )

    def citation_dialog(self, _checked=False):
        tab = self.require()
        if tab is None:
            return
        from citation_dialog import CitationDialog
        selected_text = ''
        selected_pages = None
        if tab.selection and tab.selection[1].strip():
            selected_text = tab.selection[1]
            pages_map = getattr(tab, 'selection_pages', None) or {}
            if len(pages_map) > 1:
                selected_pages = (min(pages_map) + 1, max(pages_map) + 1)
            else:
                selected_pages = int(tab.selection[0]) + 1
        dlg = CitationDialog(
            tab.path,
            password=tab.password,
            settings=self.preference_store.settings,
            selected_text=selected_text,
            selected_pages=selected_pages,
            parent=self,
        )
        dlg.exec()
        dlg.deleteLater()

    def export_selection_text(self):
        tab=self.current()
        if not tab or not tab.selection:
            self.statusBar().showMessage('Önce metin seçin.')
            return
        name,_=QFileDialog.getSaveFileName(self,'Seçimi dışa aktar',str(Path(tab.path).with_name('secili_metin.txt')),'Metin (*.txt)')
        if not name:return
        try:
            Path(name).write_text(tab.selection[1],encoding='utf-8')
            self.statusBar().showMessage(f'Seçim dışa aktarıldı: {name}')
        except OSError as exc:
            QMessageBox.warning(self,'Dışa aktarma başarısız',str(exc))

    def selection_note(self, kind):
        data=self._selected_rects()
        if not data:return
        tab,page,box,rects=data
        title='Metin değiştirme önerisi' if kind=='replacement' else 'Metne not ekle'
        value,ok=QInputDialog.getMultiLineText(self,title,'Not veya önerilen metin:', '')
        if not ok or not value.strip():return
        output=self._prepare_safe_save(title, '_not')
        if output:
            from context_tools import add_selection_note
            self._run_op(title,add_selection_note,tab.path,output,page,box,value,kind,password=tab.password)

    @requires_pro
    def bookmark_selection(self, page):
        tab=self.require()
        if not tab:return
        title,ok=QInputDialog.getText(self,'Yer imi ekle','Yer imi başlığı:',text=f'Sayfa {page+1}')
        if not ok or not title.strip():return
        output=self._prepare_safe_save('Yer imi ekle', '_yerimi')
        if output:
            from context_tools import add_selection_bookmark
            self._run_op('Yer imi ekle',add_selection_bookmark,tab.path,output,page,title,password=tab.password)

    @requires_pro
    def link_selection(self):
        data=self._selected_rects()
        if not data:return
        tab,page,box,rects=data
        target,ok=QInputDialog.getText(self,'Bağlantı oluştur','HTTPS bağlantısı:',text='https://')
        if not ok or not target.strip():return
        output=self._edit_output(str(Path(tab.path).with_name(Path(tab.path).stem+'_baglanti.pdf')))
        if output:
            from context_tools import add_selection_link
            self._run_op('Bağlantı oluştur',add_selection_link,tab.path,output,page,box,target,password=tab.password)

    def copy_selection(self):
        if self._text_input_focused():
            QApplication.focusWidget().copy();return
        tab=self.current()
        if not tab or not tab.selection:
            self.statusBar().showMessage('Kopyalamak için PDF üzerinde fareyle metin seçin.')
            return
        QApplication.clipboard().setText(tab.selection[1])
        self.statusBar().showMessage('Seçilen metin panoya kopyalandı.')

    def _selection(self):
        tab=self.require()
        if not tab:return None
        if not tab.selection:
            QMessageBox.information(self,'Metin seçin','Önce PDF üzerinde sol fare tuşuyla metin seçin.')
            return None
        page,text,(box,rects)=tab.selection
        # Multi-line / multi-page redaction requires layout-aware editing; do not silently remove unrelated glyphs.
        pages = getattr(tab, 'selection_pages', None) or {}
        lines={round(r[1]/4)*4 for r in rects}
        if len(pages) > 1 or len(lines)>1:
            QMessageBox.warning(self,'Çok satırlı seçim','Güvenlik nedeniyle çok satırlı metin burada doğrudan değiştirilemez. Tek satır seçin. Çok satırlı metni yine kopyalayabilirsiniz.')
            return None
        return tab,page,text,box

    @requires_pro
    def _save_replacement(self, tab,page,text,box,replacement):
        output=self._edit_output(str(Path(tab.path).with_name(Path(tab.path).stem+'_duzenlendi.pdf')))
        if output:
            self._run_op('Seçili metni düzenleme',replace_text_at,tab.path,page,box,replacement,output,
                         password=tab.password,font_path=self._font_path())

    @requires_pro
    def replace_selection(self):
        info=self._selection()
        if not info:return
        tab,page,text,box=info
        replacement,ok=QInputDialog.getMultiLineText(self,'Metni değiştir',
                     'Seçili metnin yerine yazılacak metin:',text)
        if ok and replacement != text:
            self._save_replacement(tab,page,text,box,replacement)

    @requires_pro
    def remove_selection(self):
        if self._text_input_focused():return
        info=self._selection()
        if not info:return
        tab,page,text,box=info
        if QMessageBox.question(self,'Metni sil',f'Seçilen metin ({len(text)} karakter) PDF içeriğinden kaldırılsın mı?') == QMessageBox.StandardButton.Yes:
            self._save_replacement(tab,page,text,box,'')

    @requires_pro
    def cut_selection(self):
        if self._text_input_focused():
            QApplication.focusWidget().cut();return
        info=self._selection()
        if not info:return
        tab,page,text,box=info
        output=self._edit_output(str(Path(tab.path).with_name(Path(tab.path).stem+'_kesildi.pdf')))
        if not output:return
        self._run_op('Metni kesme',replace_text_at,tab.path,page,box,'',output,
                     password=tab.password,font_path=self._font_path())
        # Kopyalama, kullanıcının kesilen metni başka yere yapıştırabilmesini sağlar.
        QApplication.clipboard().setText(text)

    def select_all_page(self):
        if self._text_input_focused():
            QApplication.focusWidget().selectAll();return
        tab=self.require()
        if not tab:return
        if not tab.select_all_on_page():
            self.statusBar().showMessage(tr('Bu sayfada seçilebilir metin bulunamadı.'))

    @requires_pro
    def paste_clipboard_at(self,tab,page,x,y):
        text=QApplication.clipboard().text()
        if not text.strip():
            QMessageBox.information(self,'Pano boş','Panoda yapıştırılabilecek metin yok.');return
        output=self._edit_output(str(Path(tab.path).with_name(Path(tab.path).stem+'_yapistirildi.pdf')))
        if output:
            self._run_op('Metin yapıştırma',insert_text_at,tab.path,page,x,y,text,output,
                         password=tab.password,font_path=self._font_path())

    @requires_pro
    def paste_clipboard(self):
        if self._text_input_focused():
            QApplication.focusWidget().paste();return
        tab=self.require()
        if not tab:return
        if tab.selection:
            info=self._selection()
            if info:
                t,page,old,box=info
                self._save_replacement(t,page,old,box,QApplication.clipboard().text())
            return
        label=tab.page_labels[tab.index]
        self.paste_clipboard_at(tab,tab.index,*label.last_click)

    def _font_path(self):
        return str(Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent)) / 'assets' / 'DejaVuSans.ttf')

    @requires_pro
    def _replace_at_rect(self,tab,page,rect,old_text,remove=False):
        if remove:
            replacement=''
            answer=QMessageBox.question(self,'Kelime sil',
                f'{page+1}. sayfada “{old_text}” gerçekten silinsin mi?\nAynı PDF dosyası güncellenecek.')
            if answer != QMessageBox.StandardButton.Yes: return
        else:
            replacement,ok=QInputDialog.getText(self,'PDF kelime düzelt',
                f'{page+1}. sayfa — “{old_text}” yerine:',text=old_text)
            if not ok or replacement==old_text: return
        output=self._edit_output(str(Path(tab.path).with_name(Path(tab.path).stem+'_duzeltilmis.pdf')))
        if output:
            self._run_op('PDF metin düzeltme',replace_text_at,tab.path,page,rect,replacement,output,
                         password=tab.password,font_path=self._font_path())

    @requires_pro
    def edit_at_position(self,tab,page,x,y):
        try:
            match=find_word_at(tab.path,page,x,y,tab.password)
        except Exception as exc:
            QMessageBox.warning(self,'Metin seçilemedi',str(exc));return
        if not match:
            QMessageBox.information(self,'Metin bulunamadı',
                'Bu noktada seçilebilir PDF metni bulunamadı. Görüntü tabanlı PDF için OCR gerekir.')
            return
        word,rect=match
        self._replace_at_rect(tab,page,rect,word)

    @requires_pro
    def _word_action(self,remove=False):
        tab=self.require()
        if not tab:return
        word,ok=QInputDialog.getText(self,'Kelime ara','Düzeltilecek/silinecek kelime veya ifade:')
        if not ok or not word.strip():return
        try: matches=search_words(tab.path,tab.index,word,tab.password)
        except Exception as exc: QMessageBox.warning(self,'Arama hatası',str(exc));return
        if not matches:
            QMessageBox.information(self,'Bulunamadı','Bu sayfada seçilebilir eşleşme yok. Diğer sayfaya geçebilir veya OCR uygulayabilirsiniz.')
            return
        selected=0
        if len(matches)>1:
            occurrence,ok=QInputDialog.getInt(self,'Eşleşmeyi seç',
                f'{tab.index+1}. sayfada {len(matches)} eşleşme var. Kaçıncı?',1,1,len(matches))
            if not ok:return
            selected=occurrence-1
        self._replace_at_rect(tab,tab.index,matches[selected],word,remove)

    def edit_word(self): self._word_action(remove=False)

    def delete_word(self): self._word_action(remove=True)

    def _selected_rects(self):
        tab = self.require()
        if not tab or not tab.selection:
            QMessageBox.information(self,'Metin seçin','Metni fareyle sürükleyerek seçin.')
            return None
        page, text, payload = tab.selection
        box, rects = payload
        return tab, page, box, rects

    def _annotation(self, mode, title, color=None):
        data=self._selected_rects()
        if not data:return
        tab,page,box,rects=data
        output=self._edit_output(str(Path(tab.path).with_name(Path(tab.path).stem+'_'+mode+'.pdf')))
        if output:
            kwargs = {'password': tab.password}
            if color is not None:
                kwargs['color'] = color
            pages = getattr(tab, 'selection_pages', None) or {}
            if len(pages) > 1:
                page_rects = {p: pr[1] for p, pr in pages.items() if pr and pr[1]}
                self._run_op(title, annotate_selection_pages, tab.path, output, page_rects, mode, **kwargs)
            else:
                self._run_op(title, annotate_selection, tab.path, output, page, rects, mode, **kwargs)

    def highlight_selection(self):
        if not self._selected_rects():
            return
        from studio_pro_dialogs import HighlightColorDialog
        initial = getattr(self, '_last_highlight_color', (1.0, 0.84, 0.15))
        dlg = HighlightColorDialog(initial=initial, parent=self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        self._last_highlight_color = dlg.chosen_color
        self._annotation('highlight', 'Metin vurgulama', color=dlg.chosen_color)

    def toggle_highlighter_mode(self, checked=None):
        tab = self.current()
        if checked is None:
            checked = not bool(getattr(tab, 'highlighter_mode', False)) if tab else False
        checked = bool(checked)
        if hasattr(self, 'highlighter_mode_action'):
            self.highlighter_mode_action.blockSignals(True)
            self.highlighter_mode_action.setChecked(checked)
            self.highlighter_mode_action.blockSignals(False)
        if tab is not None and hasattr(tab, 'set_highlighter_mode'):
            tab.set_highlighter_mode(checked)
        if checked:
            self.statusBar().showMessage(tr('Metni sürükleyerek art arda vurgulayın'), 4000)

    @requires_pro
    def apply_staged_highlights(self):
        tab = self.require()
        if not tab or not hasattr(tab, 'pending_highlight_count') or tab.pending_highlight_count() <= 0:
            return
        page_items_map = tab.pending_highlights_map()
        output = self._prepare_safe_save('Vurgulama kaydetme', '_vurgulu')
        if not output:
            return
        before_count = tab.pending_highlight_count()
        self._run_op(
            'Vurgulama kaydetme',
            apply_colored_highlights,
            tab.path,
            output,
            page_items_map,
            password=tab.password,
            author=self.preferences.comment_author,
        )
        if tab.pending_highlight_count() == before_count:
            tab.clear_staged_highlights()
            self.statusBar().showMessage(tr('Vurgular kaydedildi'), 4000)

    def toggle_ink_draw_mode(self, checked=None):
        tab = self.current()
        if checked is None:
            checked = not bool(getattr(tab, 'ink_draw_mode', False)) if tab else False
        checked = bool(checked)
        if hasattr(self, 'ink_draw_action'):
            self.ink_draw_action.blockSignals(True)
            self.ink_draw_action.setChecked(checked)
            self.ink_draw_action.blockSignals(False)
        if tab is not None and hasattr(tab, 'set_ink_draw_mode'):
            tab.set_ink_draw_mode(checked)
        if checked:
            self.statusBar().showMessage(tr('Sayfa üzerinde sürükleyerek çizin'), 4000)

    @requires_pro
    def apply_staged_ink(self):
        tab = self.require()
        if not tab or not hasattr(tab, 'pending_ink_count') or tab.pending_ink_count() <= 0:
            return
        strokes_map = tab.pending_ink_map()
        output = self._prepare_safe_save('Çizim kaydetme', '_cizim')
        if not output:
            return
        before_cnt = tab.pending_ink_count()
        self._run_op(
            'Çizim kaydetme',
            apply_ink_drawings,
            tab.path,
            output,
            strokes_map,
            password=tab.password,
            author=self.preferences.comment_author,
        )
        if tab.pending_ink_count() == before_cnt:
            tab.clear_staged_ink()
            self.statusBar().showMessage(tr('Çizimler kaydedildi'), 4000)

    @requires_pro
    def colorize_pdf_dialog(self, preset_mode: str | None = None, preset_pages: list[int] | None = None):
        tab = self.require()
        if not tab:
            return
        from pdf_color_and_qr import colorize_pdf
        from studio_beyond_dialogs import ColorizePdfDialog
        dlg = ColorizePdfDialog(len(tab.pdf), tab.index, parent=self)
        if preset_mode:
            idx = dlg.mode_combo.findData(preset_mode)
            if idx >= 0:
                dlg.mode_combo.setCurrentIndex(idx)
        if preset_pages is not None:
            dlg.scope_combo.setCurrentIndex(2)
            dlg.range_edit.setText(",".join(str(p + 1) for p in preset_pages))
        try:
            if dlg.exec() != QDialog.DialogCode.Accepted:
                return
            opts = dlg.options()
        except Exception as exc:
            QMessageBox.warning(self, tr('Renk dönüşümü'), str(exc))
            return
        finally:
            dlg.deleteLater()
        suffix = f"_{opts['mode']}"
        output = self._edit_output(str(Path(tab.path).with_name(Path(tab.path).stem + suffix + '.pdf')))
        if output:
            self._run_op(
                'Renk dönüşümü',
                colorize_pdf,
                tab.path,
                output,
                opts['mode'],
                pages=opts['pages'],
                dpi=opts['dpi'],
                preserve_text=opts['preserve_text'],
                password=tab.password,
            )

    @requires_pro
    def qr_stamp_dialog(self, preset_page: int | None = None, preset_payload: str | None = None):
        tab = self.require()
        if not tab:
            return
        from pdf_color_and_qr import add_qr_stamp
        from studio_beyond_dialogs import QrStampDialog
        page_idx = tab.index if preset_page is None else int(preset_page)
        dlg = QrStampDialog(tab.path, len(tab.pdf), page_idx, parent=self)
        if preset_payload:
            dlg.payload_edit.setText(preset_payload)
        try:
            if dlg.exec() != QDialog.DialogCode.Accepted:
                return
            opts = dlg.options()
        finally:
            dlg.deleteLater()
        output = self._prepare_safe_save('QR kod damgası', '_qr')
        if output:
            self._run_op(
                'QR kod damgası',
                add_qr_stamp,
                tab.path,
                output,
                opts['page_index'],
                opts['payload'],
                corner=opts['corner'],
                size_pt=opts['size_pt'],
                caption=opts['caption'],
                password=tab.password,
            )

    @requires_pro
    def accessibility_audit_dialog(self):
        tab = self.require()
        if not tab:
            return
        from accessibility_auditor import remediate_pdf_accessibility
        from studio_beyond_dialogs import AccessibilityDialog
        dlg = AccessibilityDialog(tab.path, tab.password, parent=self)
        dlg.page_requested.connect(self.goto)
        pending_fix: list[dict] = []
        dlg.remediate_requested.connect(lambda opts: pending_fix.append(opts))
        try:
            dlg.exec()
        finally:
            dlg.deleteLater()
        if not pending_fix:
            return
        opts = pending_fix[0]
        output = self._edit_output(str(Path(tab.path).with_name(Path(tab.path).stem + '_erisilebilir.pdf')))
        if not output:
            return

        def _do_remediate():
            res = remediate_pdf_accessibility(
                tab.path,
                output,
                title=opts['title'],
                lang=opts['lang'],
                display_doc_title=opts['display_doc_title'],
                auto_bookmarks=opts['auto_bookmarks'],
                fix_form_tooltips=opts['fix_form_tooltips'],
                password=tab.password,
            )
            return res['output']

        self._run_op('Erişilebilirlik iyileştirme', _do_remediate)

    def prompt_command_dialog(self, _checked=False):
        from studio_beyond_dialogs import PromptCommandDialog
        dlg = PromptCommandDialog(self, parent=self)
        try:
            if dlg.exec() != QDialog.DialogCode.Accepted:
                return
            plan = dlg.selected_plan
        finally:
            dlg.deleteLater()
        if plan and plan.supported:
            self._execute_command_plan(plan)

    def _execute_command_plan(self, plan):
        if plan.requires_document and not self.require():
            return
        intent = plan.intent
        params = plan.params or {}
        if intent == 'focus_mode':
            self.toggle_focus_mode()
        elif intent == 'dark_theme':
            self.toggle_dark_theme(params.get('enabled', True))
        elif intent == 'rotate':
            tab = self.require()
            if tab:
                pages = params.get('pages') or [tab.index]
                angle = int(params.get('angle', 90))
                output = self._prepare_safe_save('Sayfa döndürme', '_donmus')
                if output:
                    self._run_op('Sayfa döndürme', rotate, tab.path, pages, angle, output, password=tab.password)
        elif intent == 'delete_pages':
            self.delete_selected()
        elif intent == 'extract_pages':
            self.export_selected_pages()
        elif intent == 'colorize':
            self.colorize_pdf_dialog(preset_mode=params.get('mode'), preset_pages=params.get('pages'))
        elif intent == 'qr_stamp':
            self.qr_stamp_dialog(preset_page=params.get('page'), preset_payload=params.get('payload'))
        elif intent == 'watermark':
            tab = self.require()
            if tab:
                text = str(params.get('text') or 'GİZLİ')
                output = self._prepare_safe_save('Filigran ekleme', '_filigran')
                if output:
                    self._run_op('Filigran ekleme', add_watermark, tab.path, text, output, password=tab.password)
        elif intent == 'page_numbers':
            self.number_document()
        elif intent == 'accessibility_audit':
            self.accessibility_audit_dialog()
        elif intent == 'auto_bookmarks':
            self.edit_bookmarks_dialog()
        elif intent == 'compress':
            self.compress_pdf_dialog()
        elif intent == 'pii_redact':
            self.auto_redact_pii_dialog()
        elif intent == 'ocr':
            self.ocr_document()
        elif intent == 'ai_summary':
            self.ai_assistant_dialog()

    def toggle_direct_textbox_mode(self, checked=None):
        tab = self.current()
        if checked is None:
            checked = not bool(getattr(tab, 'direct_textbox_mode', False)) if tab else False
        checked = bool(checked)
        if hasattr(self, 'direct_textbox_action'):
            self.direct_textbox_action.blockSignals(True)
            self.direct_textbox_action.setChecked(checked)
            self.direct_textbox_action.blockSignals(False)
        if tab is not None and hasattr(tab, 'set_direct_textbox_mode'):
            tab.set_direct_textbox_mode(checked)

    @requires_pro
    def _commit_direct_textbox(self, tab, page_idx: int, rect: tuple, text: str, fontsize: int, color: tuple):
        output = self._prepare_safe_save('Metin ekleme', '_metin')
        if not output:
            return
        self._run_op(
            'Metin ekleme',
            add_text_box,
            tab.path,
            int(page_idx),
            str(text),
            output,
            password=tab.password,
            rect=rect,
            fontsize=int(fontsize),
            color=color,
            bg_color=None,
            bg_opacity=0.0,
            verify=True,
        )

    @requires_pro
    def save_inline_form_updates(self):
        tab = self.require()
        if not tab or not getattr(tab, 'pending_form_updates', None):
            return
        if tab._active_form_editor is not None:
            tab._close_inline_form_editor(commit=True)
        updates = tab.pending_form_updates_list()
        if not updates:
            return
        from advanced_pdf_tools import fill_form_fields
        output = self._prepare_safe_save('Form doldurma', '_form')
        if not output:
            return
        self._run_op(
            'Form doldurma',
            fill_form_fields,
            tab.path,
            output,
            updates,
            password=tab.password,
        )
        tab.clear_pending_form_updates()

    def other_document_tabs(self, current_tab) -> list[DocumentTab]:
        """Return all open DocumentTab instances other than current_tab."""
        return [
            self.tabs.widget(i)
            for i in range(1, self.tabs.count())
            if isinstance(self.tabs.widget(i), DocumentTab) and self.tabs.widget(i) is not current_tab
        ]

    @requires_pro
    def transfer_pages_between_tabs(self, src_tab, dst_tab, pages: list[int], *, move: bool = False) -> bool:
        """Copy or move selected pages from src_tab into dst_tab atomically with undo history."""
        sorted_pages = sorted({int(p) for p in pages if 0 <= int(p) < len(src_tab.pdf)})
        if not sorted_pages:
            return False
        if move and len(sorted_pages) >= len(src_tab.pdf):
            QMessageBox.warning(
                self,
                tr('Sayfa taşıma'),
                tr('Tüm sayfalar taşınamaz; kaynak PDF’de en az bir sayfa kalmalıdır.'),
            )
            return False
        src_path = str(Path(src_tab.path).resolve())
        dst_path = str(Path(dst_tab.path).resolve())
        dst_dir = Path(dst_path).parent
        src_dir = Path(src_path).parent
        with tempfile.NamedTemporaryFile(prefix='.quantoria-xfer-', suffix='.pdf', dir=dst_dir, delete=False) as tf:
            tmp_dst = Path(tf.name)
        tmp_src = None
        try:
            insert_pdf_pages(
                dst_path,
                src_path,
                sorted_pages,
                len(dst_tab.pdf),
                str(tmp_dst),
                password=dst_tab.password,
                other_password=src_tab.password,
            )
            title = 'Sayfa taşıma' if move else 'Sayfa kopyalama'
            self._commit_inplace(dst_path, str(tmp_dst), title)
            if move:
                with tempfile.NamedTemporaryFile(prefix='.quantoria-mv-', suffix='.pdf', dir=src_dir, delete=False) as tf2:
                    tmp_src = Path(tf2.name)
                delete_pages(src_path, sorted_pages, str(tmp_src), password=src_tab.password)
                self._commit_inplace(src_path, str(tmp_src), title)
            msg = tr('Sayfalar diğer sekmeye taşındı') if move else tr('Sayfalar diğer sekmeye kopyalandı')
            self.statusBar().showMessage(f"{msg}: {Path(dst_path).name}", 5000)
            return True
        except Exception as exc:
            QMessageBox.critical(self, tr('Sayfa taşıma' if move else 'Sayfa kopyalama'), tr(str(exc)))
            return False
        finally:
            tmp_dst.unlink(missing_ok=True)
            if tmp_src is not None:
                tmp_src.unlink(missing_ok=True)
    def underline_selection(self): self._annotation('underline','Altını çizme')
    def strikeout_selection(self): self._annotation('strikeout','Üstünü çizme')

    @requires_pro
    def redact_selection(self):
        data = self._selected_rects()
        if not data:
            return
        tab, page, _box, rects = data
        pages = getattr(tab, 'selection_pages', None) or {}
        if len(pages) > 1:
            raw_page_rects = {int(p): list(pr[1]) for p, pr in pages.items() if pr and pr[1]}
        else:
            raw_page_rects = {int(page): list(rects)} if rects else {}
        if not raw_page_rects:
            return
        try:
            safe_map = compute_safe_redaction_rects(
                tab.path, raw_page_rects, password=tab.password, preserve_neighbors=True
            )
        except Exception as exc:
            QMessageBox.critical(self, tr('Redaksiyon işaretlenemedi'), str(exc))
            return
        if not safe_map:
            QMessageBox.information(self, tr('Redaksiyon'), tr('Karartılacak geçerli metin alanı bulunamadı.'))
            return
        sel_text = str(tab.selection[1] or '') if tab.selection else ''
        texts_map = {int(p): sel_text for p in safe_map}
        added = tab.add_redaction_marks(safe_map, texts_map)
        tab.selection = None
        tab.selection_pages = {}
        tab.hide_floating_bar()
        for lbl in getattr(tab, 'page_labels', ()):
            lbl._fixed_rects = []
            lbl._external_rects = []
            lbl.start = lbl.end = None
            lbl.update()
        total = tab.pending_redaction_count()
        self.statusBar().showMessage(
            tr('Redaksiyon işaretlendi — Önizle ve Uygula ile yeni güvenli kopya oluşturun') + f' ({total})'
        )
        if added > 0 and hasattr(self, 'notify'):
            self.notify(
                tr('Redaksiyon işaretlendi'),
                tr(f'{total} alan önizleme ve uygulama için hazır.'),
                kind='info',
            )

    def toggle_redaction_preview(self):
        tab = self.require()
        if not tab or tab.pending_redaction_count() <= 0:
            return
        tab.set_redaction_preview(not tab.redaction_preview_mode)

    def clear_staged_redactions(self):
        tab = self.require()
        if not tab:
            return
        tab.clear_redaction_marks()
        self.statusBar().showMessage(tr('Redaksiyon işaretleri temizlendi'))

    @requires_pro
    def apply_staged_redactions(self):
        tab = self.require()
        if not tab:
            return
        if tab.pending_redaction_count() <= 0:
            QMessageBox.information(
                self,
                tr('Redaksiyon'),
                tr('Önce metin seçip "Seçili alanı kalıcı karart…" ile redaksiyon alanı işaretleyin.'),
            )
            return
        from redaction_dialog import RedactionApplyDialog
        dlg = RedactionApplyDialog(tab, parent=self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            dlg.deleteLater()
            return
        use_new_copy = dlg.use_new_copy()
        out_path = dlg.output_path()
        scrub_hidden = dlg.scrub_hidden()
        do_verify = dlg.verify_output()
        dlg.deleteLater()

        rects_map = tab.pending_redaction_rects_map()
        if not rects_map:
            return
        removed_terms = list({
            str(it.get("text") or "").strip()
            for items in tab.pending_redactions.values()
            for it in items
            if len(str(it.get("text") or "").strip()) >= 3
        })
        if not use_new_copy:
            answer = QMessageBox.warning(
                self,
                tr('Kalıcı karartma'),
                tr(
                    'Bu işlem seçilen alanla kesişen PDF içeriğini kalıcı olarak kaldırır. '
                    'Değişiklik mevcut PDF dosyasının üzerine kaydedilir. Devam edilsin mi?'
                ),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
            output = self._edit_output(str(Path(tab.path).with_name(Path(tab.path).stem + '_karartildi.pdf')))
            if not output:
                return
            src_path = tab.path
            src_pw = tab.password
            try:
                result_path = self._run_in_worker(
                    'Kalıcı karartma',
                    redact_areas,
                    src_path,
                    output,
                    rects_map,
                    password=src_pw,
                    preserve_neighbors=True,
                    remove_intersecting_annots=scrub_hidden,
                    scrub_metadata=scrub_hidden,
                )
                verify_report = None
                if do_verify:
                    verify_report = verify_redaction_output(
                        str(result_path),
                        rects_map,
                        removed_terms=removed_terms,
                        password=src_pw,
                        expect_scrubbed_metadata=scrub_hidden,
                    )
                self._pending_inplace.pop(output, None)
                self._commit_inplace(src_path, str(result_path), 'Kalıcı karartma')
                if verify_report and not verify_report['ok']:
                    QMessageBox.warning(
                        self,
                        tr('Redaksiyon doğrulama uyarısı'),
                        '\n'.join(verify_report['issues']),
                    )
                elif hasattr(self, 'notify'):
                    msg = tr('Redaksiyon uygulandı ve bağımsız motorlarla doğrulandı.') if do_verify else tr('Redaksiyon uygulandı.')
                    self.notify(tr('Kalıcı karartma tamamlandı'), msg, kind='success', path=src_path, allow_open=False)
            except Exception as exc:
                self._pending_inplace.pop(output, None)
                try:
                    Path(output).unlink(missing_ok=True)
                except OSError:
                    pass
                QMessageBox.critical(self, tr('Kalıcı karartma başarısız'), str(exc))
            return

        # Default safe mode: create a new copy, keep source untouched
        try:
            saved = self._run_in_worker(
                'Kalıcı karartma',
                redact_areas,
                tab.path,
                out_path,
                rects_map,
                password=tab.password,
                preserve_neighbors=True,
                remove_intersecting_annots=scrub_hidden,
                scrub_metadata=scrub_hidden,
            )
            verify_report = None
            if do_verify:
                verify_report = verify_redaction_output(
                    str(saved),
                    rects_map,
                    removed_terms=removed_terms,
                    password=tab.password,
                    expect_scrubbed_metadata=scrub_hidden,
                )
            tab.clear_redaction_marks()
            self.open_path(str(saved), password=tab.password)
            if verify_report and not verify_report['ok']:
                QMessageBox.warning(
                    self,
                    tr('Redaksiyon doğrulama uyarısı'),
                    '\n'.join(verify_report['issues']),
                )
            else:
                msg = Path(str(saved)).name
                if do_verify:
                    msg += ' — ' + tr('bağımsız doğrulama geçti')
                self.statusBar().showMessage(tr('Güvenli karartılmış kopya oluşturuldu') + f': {msg}')
                if hasattr(self, 'notify'):
                    self.notify(tr('Kalıcı karartma tamamlandı'), msg, kind='success', path=str(saved), allow_open=False)
        except Exception as exc:
            QMessageBox.critical(self, tr('Kalıcı karartma başarısız'), str(exc))

    @requires_pro
    def insert_image(self):
        tab=self.require()
        if not tab:return
        image,_=QFileDialog.getOpenFileName(self,'Görsel seç','','Görseller (*.png *.jpg *.jpeg *.bmp)')
        if not image:return
        width,ok=QInputDialog.getDouble(self,'Görsel ekle','Genişlik (PDF noktası):',160,10,1000,0)
        if not ok:return
        output=self._edit_output(str(Path(tab.path).with_name(Path(tab.path).stem+'_gorsel.pdf')))
        if output:
            self._run_op('Görsel ekleme',place_image,tab.path,output,tab.index,image,
                         35,35,width,password=tab.password)

    @requires_pro
    def optimize_document(self):
        tab=self.require()
        if not tab:return
        output=self._edit_output(str(Path(tab.path).with_name(Path(tab.path).stem+'_optimize.pdf')))
        if output:self._run_op('Kayıpsız optimizasyon',optimize_pdf,tab.path,output,password=tab.password)

    @requires_pro
    def clear_metadata(self):
        tab=self.require()
        if not tab:return
        output=self._edit_output(str(Path(tab.path).with_name(Path(tab.path).stem+'_metadata_temiz.pdf')))
        if output:self._run_op('Üstveri temizleme',clean_metadata,tab.path,output,password=tab.password)

    @requires_pro
    def create_from_images(self):
        files,_=QFileDialog.getOpenFileNames(self,'Görselleri seç','','Görseller (*.png *.jpg *.jpeg *.bmp *.webp *.tif *.tiff)')
        if not files: return
        output=self._output('gorseller.pdf')
        if output: self._run_op('Görsellerden PDF',images_to_pdf,files,output)

    def save_as(self, *_):
        self._export_as('pdf')

    @requires_pro
    def _export_as(self, format_key):
        tab = self.require()
        if not tab:
            return
        from export_dialog import ExportDialog
        page_order = None
        if format_key == 'pdf' and hasattr(tab, 'has_unsaved_thumb_order') and tab.has_unsaved_thumb_order():
            page_order = tab.thumb_page_order()
        dialog = ExportDialog(tab.path, len(tab.pdf), tab.index, tab.password, self,
                              initial_format=format_key, page_order=page_order)
        dialog.exec()

    def export_txt(self, *_):
        self._export_as('txt')

    def export_png(self, *_):
        self._export_as('png')

    @requires_pro
    def insert_text_box(self):
        tab = self.require()
        if not tab:
            return
        from text_box_dialog import TextBoxStudioDialog
        dlg = TextBoxStudioDialog(tab.path, tab.index, tab.password, parent=self)
        try:
            if dlg.exec() != QDialog.DialogCode.Accepted:
                return
            payload = dlg.result_payload()
        finally:
            dlg.deleteLater()
        if not payload:
            return
        act = payload.get('action')
        if act == 'add':
            output = self._prepare_safe_save('Metin ekleme', '_metin')
            if output:
                self._run_op(
                    'Metin ekleme',
                    add_text_box,
                    tab.path,
                    tab.index,
                    payload['text'],
                    output,
                    password=tab.password,
                    rect=payload['rect'],
                    fontsize=payload['fontsize'],
                    color=payload['color'],
                    bg_color=payload['bg_color'],
                    bg_opacity=payload['bg_opacity'],
                    verify=True,
                )
        elif act == 'update':
            output = self._prepare_safe_save('Metin kutusu düzenleme', '_metin')
            if output:
                self._run_op(
                    'Metin kutusu düzenleme',
                    update_text_box,
                    tab.path,
                    tab.index,
                    payload['box_id'],
                    output,
                    text=payload['text'],
                    rect=payload['rect'],
                    fontsize=payload['fontsize'],
                    color=payload['color'],
                    bg_color=payload['bg_color'],
                    bg_opacity=payload['bg_opacity'],
                    password=tab.password,
                    verify=True,
                )
        elif act == 'delete':
            output = self._prepare_safe_save('Metin kutusu silme', '_metin')
            if output:
                self._run_op(
                    'Metin kutusu silme',
                    delete_text_box,
                    tab.path,
                    tab.index,
                    payload['box_id'],
                    output,
                    password=tab.password,
                )

    @requires_pro
    def watermark_document(self):
        tab = self.require()
        if not tab:
            return
        from workspace_tools_dialogs import WatermarkStudioDialog
        dlg = WatermarkStudioDialog(tab.path, len(tab.pdf), tab.index, password=tab.password, parent=self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        vals = dlg.values()
        output = self._edit_output(str(Path(tab.path).with_name(Path(tab.path).stem + '_filigran.pdf')))
        if output:
            self._run_op(
                'Filigran',
                add_watermark_advanced,
                tab.path,
                output,
                text=vals['text'],
                image_path=vals['image_path'],
                opacity=vals['opacity'],
                angle=vals['angle'],
                font_size=vals['font_size'],
                color=vals['color'],
                position=vals['position'],
                pages=vals['pages'],
                password=tab.password,
            )

    @requires_pro
    def number_document(self):
        tab=self.require()
        if not tab: return
        output=self._edit_output(str(Path(tab.path).with_name(Path(tab.path).stem+'_numarali.pdf')))
        if output: self._run_op('Sayfa numarası',add_page_numbers,tab.path,output,password=tab.password)

    def open_file(self):
        path, _ = QFileDialog.getOpenFileName(self, 'PDF Aç', '', 'PDF (*.pdf)')
        if path:
            self.open_path(path)

    def _prompt_pdf_password(self, path: str, *, initial_wrong: bool = False, max_attempts: int = 5) -> str | None:
        """Prompt for an encrypted PDF password with bounded, localized retries."""
        import fitz

        for attempt in range(1, max_attempts + 1):
            if attempt == 1 and not initial_wrong:
                prompt = tr('Belgenin parolasını girin:')
            else:
                prompt = (
                    tr('Parola hatalı. Lütfen tekrar deneyin veya İptal ile çıkın:')
                    + f' ({attempt}/{max_attempts})'
                )
            pw, ok = QInputDialog.getText(
                self, tr('PDF Parolası'), prompt, QLineEdit.EchoMode.Password
            )
            if not ok:
                return None
            valid = False
            try:
                with fitz.open(path) as probe:
                    valid = (not probe.needs_pass) or bool(probe.authenticate(pw))
            except Exception:
                valid = False
            if valid:
                return pw
            self.statusBar().showMessage(tr('PDF parolası hatalı; yeniden deneyin.'))
        QMessageBox.warning(
            self,
            tr('PDF açılamadı'),
            tr('Parola birden fazla kez hatalı girildi. Dosya açılamadı.'),
        )
        return None

    @requires_pro
    def open_path(self, path, password=None):
        source = Path(path).expanduser().resolve()
        if not source.is_file():
            QMessageBox.warning(self, tr('PDF açılamadı'), tr('Dosya bulunamadı veya erişilemiyor.'))
            return
        path = str(source)
        for index in range(1, self.tabs.count()):
            existing = self.tabs.widget(index)
            if isinstance(existing, DocumentTab) and Path(existing.path).resolve() == source:
                self.tabs.setCurrentIndex(index)
                return existing
        try:
            tab = DocumentTab(path, password, parent=self, preferences=self.preferences)
        except Exception as opening_error:
            # A corrupt or inaccessible file must not trigger a password prompt.
            encrypted = False
            try:
                import fitz
                with fitz.open(path) as probe:
                    encrypted = bool(probe.needs_pass)
            except Exception:
                pass
            if not encrypted:
                from production_recovery import find_recovery_copies
                valid_rec: Path | None = None
                for cand in find_recovery_copies(source):
                    try:
                        import fitz as _fitz_rec
                        with _fitz_rec.open(str(cand)) as rdoc:
                            if rdoc.is_pdf and rdoc.page_count >= 1:
                                valid_rec = cand
                                break
                    except Exception:
                        continue
                if valid_rec is not None:
                    ans = QMessageBox.question(
                        self,
                        tr('PDF açılamadı'),
                        tr('Bozuk veya okunamayan PDF için doğrulanmış bir kurtarma kopyası bulundu. Kurtarma kopyası yeni sekmede açılsın mı? (Kaynak dosya değiştirilmez)')
                        + f'\n\n{valid_rec.name}',
                        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                        QMessageBox.StandardButton.Yes,
                    )
                    if ans == QMessageBox.StandardButton.Yes:
                        return self.open_path(str(valid_rec), password=password)
                    return None
                QMessageBox.critical(self, tr('PDF açılamadı'), tr(str(opening_error)))
                return
            pw = self._prompt_pdf_password(path, initial_wrong=bool(password))
            if pw is None:
                return
            try:
                tab = DocumentTab(path, pw, parent=self, preferences=self.preferences)
            except Exception as exc:
                QMessageBox.critical(self, tr('PDF açılamadı'), tr(str(exc)))
                return
        # Double click now selects a word; use context menu to edit it.
        def _on_tab_zoom_changed(value, t=tab):
            self.preference_store.remember_view(t.path, t.index, value, len(t.pdf))
            self._schedule_session_checkpoint()
            if self.current() is t:
                self.refresh()

        tab.zoom_changed.connect(_on_tab_zoom_changed)
        tab.copy_requested.connect(self.copy_selection)
        tab.edit_requested.connect(self.replace_selection)
        tab.remove_requested.connect(self.remove_selection)
        tab.paste_requested.connect(lambda i,x,y,t=tab: self.paste_clipboard_at(t,i,x,y))
        tab.context_requested.connect(lambda action,i,x,y,t=tab: self._context_action(t,action,i,x,y))
        def _on_tab_text_selected(page, text, _payload, t=tab):
            if not text:
                self.statusBar().showMessage(tr('Metin seçmek için fareyle sürükleyin'))
                return
            word_count = len(text.split())
            pages = getattr(t, 'selection_pages', None) or {}
            if len(pages) > 1:
                p_lo, p_hi = min(pages) + 1, max(pages) + 1
                self.statusBar().showMessage(
                    f"{tr('Sayfa')} {p_lo}–{p_hi} • {word_count} {tr('kelime')} "
                    f"({len(text)} {tr('karakter')}) {tr('seçildi')} — {tr('Ctrl+C kopyala • Esc temizle')}"
                )
            elif getattr(t, '_selection_is_full_page', False):
                self.statusBar().showMessage(
                    f"{tr('Sayfa')} {page + 1} ({tr('tüm sayfa')}) • {word_count} {tr('kelime')} "
                    f"({len(text)} {tr('karakter')}) {tr('seçildi')} — {tr('Ctrl+C kopyala • Esc temizle')}"
                )
            else:
                self.statusBar().showMessage(
                    f"{tr('Sayfa')} {page + 1} • {word_count} {tr('kelime')} "
                    f"({len(text)} {tr('karakter')}) {tr('seçildi')} — {tr('Ctrl+C kopyala • Esc temizle')}"
                )

        tab.text_selected.connect(_on_tab_text_selected)
        def _on_tab_active_page_changed(i, t=tab):
            self.preference_store.remember_view(t.path, i, t.zoom, len(t.pdf))
            self._schedule_session_checkpoint()
            if self.current() is t:
                self.refresh()

        tab.active_page_changed.connect(_on_tab_active_page_changed)
        tab.redaction_apply_requested.connect(self.apply_staged_redactions)
        tab.dirty_changed.connect(lambda _d, t=tab: self._sync_tab_dirty_label(t))
        tab.bookmarks_edit_requested.connect(self.edit_bookmarks_dialog)
        tab.thumb_action_requested.connect(
            lambda action, page, pages, t=tab: self._handle_thumb_action(t, action, page, pages)
        )
        tab._thumb_signal_connected = True
        tab.annotation_edit_requested.connect(lambda p,x,c,t=tab: self._edit_annotation_from_sidebar(t,p,x,c))
        tab.annotation_update_requested.connect(lambda p,x,c,t=tab: self._edit_annotation_from_sidebar(t,p,x,c,direct_text=c))
        tab.annotation_reply_requested.connect(lambda p,x,r,t=tab: self._reply_annotation_from_sidebar(t,p,x,r))
        tab.annotation_status_requested.connect(lambda p,x,s,t=tab: self._set_annotation_status_from_sidebar(t,p,x,s))
        tab.annotations_merge_requested.connect(lambda t=tab: self._merge_annotations_from_sidebar(t))
        tab.annotation_delete_requested.connect(lambda p,x,t=tab: self._delete_annotation_from_sidebar(t,p,x))
        tab.annotations_export_requested.connect(lambda t=tab: self._export_annotations_from_sidebar(t))
        tab.attachment_add_requested.connect(lambda t=tab: self._add_attachment_from_sidebar(t))
        tab.attachment_extract_requested.connect(lambda name,t=tab: self._extract_attachment_from_sidebar(t,name))
        tab.attachment_delete_requested.connect(lambda name,t=tab: self._delete_attachment_from_sidebar(t,name))
        tab.external_link_requested.connect(self._open_external_link)
        tab.scroll.verticalScrollBar().valueChanged.connect(
            lambda _v, t=tab: self._mirror_split_scroll(t))
        tab.link_hovered.connect(lambda hint: self.statusBar().showMessage(hint, 3000) if hint else self.refresh())
        def _on_search_result_selected(match_idx: int, t=tab):
            if 0 <= match_idx < len(t.matches):
                t.match_index = match_idx
                t.jump_to_match(match_idx)
                self.refresh()
                self._update_match_status(t)
        tab.search_result_selected.connect(_on_search_result_selected)
        tab.highlighter_save_requested.connect(self.apply_staged_highlights)
        tab.ocr_requested.connect(self.ocr_document)
        tab.direct_textbox_committed.connect(
            lambda p, r, txt, fs, col, t=tab: self._commit_direct_textbox(t, p, r, txt, fs, col)
        )
        tab.inline_form_save_requested.connect(self.save_inline_form_updates)
        tab.ink_save_requested.connect(self.apply_staged_ink)
        if hasattr(self, 'hand_action') and self.hand_action.isChecked():
            tab.set_interaction_mode('hand')
        if hasattr(self, 'facing_action') and self.facing_action.isChecked():
            tab.set_facing_mode(True)
        if hasattr(self, 'smart_columns_action'):
            tab.set_smart_column_selection(self.smart_columns_action.isChecked())
        self.tabs.setCurrentIndex(self.tabs.addTab(tab, section_icon("document"), Path(path).name))
        self.tabs.setTabToolTip(self.tabs.indexOf(tab), path)
        self.preference_store.remember_file(path)
        self._update_recent_menu()
        state = self.preference_store.restore_view(path, len(tab.pdf))
        if state:
            tab.zoom = state[1]
            tab.render()
            QTimer.singleShot(0, lambda t=tab, page=state[0]: self._restore_tab_view(t, page))
        else:
            if self.preferences.default_zoom in {"fit_width", "fit_page"}:
                QTimer.singleShot(0, lambda t=tab: self._fit_preferred(t))
            self.preference_store.remember_view(tab.path, tab.index, tab.zoom, len(tab.pdf))
        self.home.refresh_recent()
        self.refresh()
        self._checkpoint_open_session()
        from production_recovery import find_recovery_copies
        rec_list = find_recovery_copies(source)
        if rec_list:
            self.statusBar().showMessage(f"{tr('Çökme kurtarma kopyası algılandı')}: {rec_list[0].name}", 6000)
        return tab

    def _sync_tab_dirty_label(self, tab):
        idx = self.tabs.indexOf(tab)
        if idx <= 0:
            return
        base = Path(tab.path).name
        is_dirty = bool(hasattr(tab, 'is_dirty') and tab.is_dirty())
        self.tabs.setTabText(idx, f"● {base}" if is_dirty else base)

    def _confirm_close_dirty_tab(self, tab) -> str:
        if not isinstance(tab, DocumentTab) or not (hasattr(tab, 'is_dirty') and tab.is_dirty()):
            return 'discard'
        reasons = '\n'.join(f'• {r}' for r in tab.dirty_reasons())
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(tr('Kaydedilmemiş değişiklikler'))
        box.setText(
            f"{tr('Dosya')}: {Path(tab.path).name}\n\n"
            f"{reasons}\n\n"
            f"{tr('Kaydedilmemiş değişiklikleriniz var. Çıkmadan önce ne yapmak istersiniz?')}"
        )
        btn_save = box.addButton(tr('Kaydet'), QMessageBox.ButtonRole.AcceptRole)
        btn_discard = box.addButton(tr('Vazgeç'), QMessageBox.ButtonRole.DestructiveRole)
        btn_cancel = box.addButton(tr('İptal'), QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(btn_cancel)
        box.exec()
        clicked = box.clickedButton()
        if clicked is btn_cancel or clicked is None:
            return 'cancel'
        if clicked is btn_discard:
            if hasattr(tab, 'clear_redaction_marks'):
                tab.clear_redaction_marks()
            tab.clear_dirty()
            return 'discard'
        if clicked is btn_save:
            idx = self.tabs.indexOf(tab)
            if idx > 0:
                self.tabs.setCurrentIndex(idx)
            if tab.has_unsaved_thumb_order():
                self.save_reordered()
            elif tab.pending_redaction_count() > 0:
                self.apply_staged_redactions()
            else:
                self.save_as()
            return 'saved' if not tab.is_dirty() else 'cancel'
        return 'cancel'

    def close_tab(self, index, *, prompt_dirty: bool = True):
        if index == 0: return
        tab = self.tabs.widget(index)
        if prompt_dirty and isinstance(tab, DocumentTab) and hasattr(tab, 'is_dirty') and tab.is_dirty():
            if self._confirm_close_dirty_tab(tab) == 'cancel':
                return False
        if isinstance(tab, DocumentTab):
            self.preference_store.remember_view(tab.path, tab.index, tab.zoom, len(tab.pdf))
            if self.speech_reader is not None:
                self.speech_reader.stop()
        if self._fullscreen_state is not None and self._fullscreen_state[1] is tab:
            self.exit_fullscreen()
        self.tabs.removeTab(index)
        tab.close()
        tab.deleteLater()
        if hasattr(self, 'home') and hasattr(self.home, 'refresh_recent'):
            self.home.refresh_recent()
        return True

    def _update_workspaces_menu(self):
        menu = getattr(self, 'workspaces_menu', None)
        if menu is None:
            return
        menu.clear()
        save_act = QAction(command_icon('save'), tr('Açık Sekmeleri Çalışma Oturumu Olarak Kaydet…'), menu)
        save_act.triggered.connect(self.save_workspace_dialog)
        menu.addAction(save_act)
        manage_act = QAction(command_icon('layers'), tr('Çalışma Oturumlarını Yönet…'), menu)
        manage_act.triggered.connect(self.workspaces_dialog)
        menu.addAction(manage_act)
        workspaces = self.preference_store.list_workspaces() if hasattr(self.preference_store, 'list_workspaces') else []
        if workspaces:
            menu.addSeparator()
            for ws in workspaces[:12]:
                act = QAction(command_icon('layers'), f"{ws['name']} ({len(ws['tabs'])})", menu)
                act.setProperty('interfaceUserItems', True)
                act.triggered.connect(lambda _c=False, wid=ws['id']: self.open_workspace(wid))
                menu.addAction(act)

    def _on_tabs_widget_context_menu(self, pos):
        strip_h = max(self.tabs.tabBar().height(), 36)
        if pos.y() > strip_h:
            return
        self._show_tab_strip_context_menu(self.tabs.mapToGlobal(pos), tab_index=-1)

    def _on_tab_bar_context_menu(self, pos):
        idx = self.tabs.tabBar().tabAt(pos)
        self._show_tab_strip_context_menu(self.tabs.tabBar().mapToGlobal(pos), tab_index=idx)

    def _show_tab_strip_context_menu(self, global_pos, tab_index: int = -1):
        menu = self._build_tab_strip_context_menu(tab_index)
        try:
            menu.exec(global_pos)
        finally:
            menu.deleteLater()

    def _build_tab_strip_context_menu(self, tab_index: int = -1) -> QMenu:
        menu = QMenu(self)

        def _add(icon_key: str, label: str, callback, *, enabled: bool = True):
            act = QAction(command_icon(icon_key), tr(label), menu)
            act.setEnabled(enabled)
            act.triggered.connect(callback)
            menu.addAction(act)
            return act

        target = self.tabs.widget(tab_index) if tab_index >= 1 else None
        if tab_index >= 1 and isinstance(target, DocumentTab):
            path = target.path
            _add('folder', 'Yeni PDF aç…', self.open_file)
            _add('file_plus', 'Çoklu biçimden PDF oluştur…', self.create_pdf_dialog)
            _add('merge', 'PDF birleştir…', self.merge_files)
            menu.addSeparator()
            _add('copy', 'Dosya yolunu kopyala', lambda _=False, p=path: self._copy_tab_path(p))
            _add('folder_sync', 'Dosya konumunu aç', lambda _=False, p=path: self._reveal_file_in_explorer(p))
            is_pinned = self.preference_store.is_pinned(path)
            _add(
                'star',
                'Sabitlemeyi kaldır' if is_pinned else 'Belgeyi sabitle',
                lambda _=False, p=path: self._toggle_pin_path(p),
            )
            menu.addSeparator()
            _add('close', 'Bu sekmeyi kapat', lambda _=False, i=tab_index: self.close_tab(i))
            _add('close', 'Diğer sekmeleri kapat', lambda _=False, i=tab_index: self.close_other_tabs(i), enabled=self.tabs.count() > 2)
            _add('trash', 'Tüm PDF sekmelerini kapat', self.close_all_document_tabs, enabled=self.tabs.count() > 1)
            menu.addSeparator()
            _add('save', 'Açık sekmeleri çalışma oturumu olarak kaydet…', self.save_workspace_dialog)
            _add('layers', 'Çalışma oturumlarını yönet…', self.workspaces_dialog)
        else:
            _add('folder', 'Yeni PDF aç…', self.open_file)
            _add('file_plus', 'Çoklu biçimden PDF oluştur…', self.create_pdf_dialog)
            _add('image', 'Görsellerden PDF oluştur…', self.create_from_images)
            _add('merge', 'PDF birleştir…', self.merge_files)
            _add('scan', 'Tarama ve OCR…', self.ocr_document)
            menu.addSeparator()
            recent_sub = menu.addMenu(command_icon('clock'), tr('Son kullanılanlar'))
            recents = self.preference_store.recent_files()[:8]
            if recents:
                for path in recents:
                    act = QAction(command_icon('file'), Path(path).name, recent_sub)
                    act.setToolTip(path)
                    act.triggered.connect(lambda _=False, p=path: self.open_path(p))
                    recent_sub.addAction(act)
            else:
                empty_act = QAction(tr('(Kayıt yok)'), recent_sub)
                empty_act.setEnabled(False)
                recent_sub.addAction(empty_act)
            if self.tabs.count() > 1:
                menu.addSeparator()
                _add('split_pane', 'Bölünmüş görünüm (Yan yana)', self.toggle_split_view)
                _add('save', 'Açık sekmeleri çalışma oturumu olarak kaydet…', self.save_workspace_dialog)
                _add('trash', 'Tüm PDF sekmelerini kapat', self.close_all_document_tabs)
            menu.addSeparator()
            _add('layers', 'Çalışma oturumlarını yönet…', self.workspaces_dialog)
        return menu

    def _copy_tab_path(self, path: str):
        QApplication.clipboard().setText(str(path))
        self.statusBar().showMessage(tr('Dosya yolu panoya kopyalandı.'), 3000)

    def _reveal_file_in_explorer(self, path: str):
        resolved = Path(path).expanduser().resolve()
        if os.name == 'nt' and resolved.is_file():
            import subprocess
            subprocess.Popen(['explorer', '/select,', str(resolved)])
            return
        folder = resolved.parent if resolved.parent.exists() else resolved
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def _toggle_pin_path(self, path: str):
        self.preference_store.toggle_pin_file(path)
        if hasattr(self, 'home') and hasattr(self.home, 'refresh_recent'):
            self.home.refresh_recent()

    def _update_workspaces_menu(self):
        menu = getattr(self, 'workspaces_menu', None)
        if menu is None:
            return
        menu.clear()
        save_act = QAction(command_icon('save'), tr('Açık Sekmeleri Çalışma Oturumu Olarak Kaydet…'), menu)
        save_act.triggered.connect(self.save_workspace_dialog)
        menu.addAction(save_act)
        manage_act = QAction(command_icon('layers'), tr('Çalışma Oturumlarını Yönet…'), menu)
        manage_act.triggered.connect(self.workspaces_dialog)
        menu.addAction(manage_act)
        workspaces = self.preference_store.list_workspaces() if hasattr(self.preference_store, 'list_workspaces') else []
        if workspaces:
            menu.addSeparator()
            for ws in workspaces[:12]:
                act = QAction(command_icon('layers'), f"{ws['name']} ({len(ws['tabs'])})", menu)
                act.setProperty('interfaceUserItems', True)
                act.triggered.connect(lambda _c=False, wid=ws['id']: self.open_workspace(wid))
                menu.addAction(act)

    def close_other_tabs(self, keep_index: int):
        for idx in range(self.tabs.count() - 1, 0, -1):
            if idx != keep_index:
                self.close_tab(idx)

    def close_all_document_tabs(self):
        for idx in range(self.tabs.count() - 1, 0, -1):
            self.close_tab(idx)
        self.tabs.setCurrentIndex(0)

    @staticmethod
    def _estimate_word_count(tab) -> int:
        cached = getattr(tab, '_cached_word_count', None)
        if cached is not None:
            return cached
        total = 0
        try:
            doc_len = len(tab.pdf)
            sample_count = min(doc_len, 8)
            if sample_count > 0:
                if doc_len <= sample_count:
                    indices = range(doc_len)
                else:
                    step = doc_len / sample_count
                    indices = sorted({min(doc_len - 1, int(i * step)) for i in range(sample_count)})
                for idx in indices:
                    page = tab.pdf[idx]
                    try:
                        tp = page.get_textpage()
                        try:
                            total += len(tp.get_text_range().split())
                        finally:
                            tp.close()
                    finally:
                        page.close()
                sampled = len(list(indices)) if not isinstance(indices, range) else len(indices)
                if doc_len > sampled and sampled > 0:
                    total = int(total * (doc_len / sampled))
        except Exception:
            total = 0
        tab._cached_word_count = total
        return total

    def refresh(self, *_):
        tab = self.current()
        self.page_box.blockSignals(True)
        self.page_box.setRange(1, len(tab.pdf) if tab else 1)
        self.page_box.setValue(tab.index+1 if tab else 1)
        self.page_box.blockSignals(False)
        self.total_label.setText(f'/ {len(tab.pdf) if tab else 0}')
        self.zoom_box.setEnabled(tab is not None)
        percent = round(tab.zoom * 100) if tab else 100
        if self.zoom_box.value() != percent:
            self.zoom_box.blockSignals(True)
            try:
                self.zoom_box.setValue(percent)
            finally:
                self.zoom_box.blockSignals(False)
        if hasattr(self, 'zoom_slider'):
            self.zoom_slider.setEnabled(tab is not None)
            if self.zoom_slider.value() != percent:
                self.zoom_slider.blockSignals(True)
                try:
                    self.zoom_slider.setValue(percent)
                finally:
                    self.zoom_slider.blockSignals(False)
        if hasattr(self, 'doc_stats_label'):
            if tab is not None:
                total_pg = max(1, len(tab.pdf))
                pct = int(round(((tab.index + 1) / total_pg) * 100))
                words = self._estimate_word_count(tab)
                mins = max(1, round(words / 200)) if words > 0 else 1
                sec_badge = f"🔒 {tr('Şifreli')}" if tab.password else f"✓ {tr('Yerel')}"
                self.doc_stats_label.setText(
                    f"{tr('Sayfa')} {tab.index + 1}/{total_pg} (%{pct})  •  ~{mins} {tr('dk')}  •  {sec_badge}"
                )
            else:
                self.doc_stats_label.setText('')
        if hasattr(self, 'search_count_label'):
            if tab is not None and tab.matches and tab.match_index >= 0:
                self.search_count_label.setText(f'{tab.match_index + 1}/{len(tab.matches)}')
            elif tab is not None and tab.search_term and not tab.matches:
                self.search_count_label.setText('0/0')
            else:
                self.search_count_label.setText('')
        if tab:
            self.statusBar().showMessage(f"{Path(tab.path).name} · {tr('Sayfa')} {tab.index+1}/{len(tab.pdf)}")
            if hasattr(self, 'hand_action'):
                self.hand_action.blockSignals(True)
                self.hand_action.setChecked(tab.interaction_mode == 'hand')
                self.hand_action.blockSignals(False)
            if hasattr(self, 'facing_action'):
                self.facing_action.blockSignals(True)
                self.facing_action.setChecked(bool(tab.facing_mode))
                self.facing_action.blockSignals(False)
        if hasattr(self, 'inspector_panel'):
            self.inspector_panel.set_document(
                tab.path if tab else None,
                tab.password if tab else None,
                len(tab.pdf) if tab else 0,
            )

    def goto(self, n):
        tab = self.current()
        if tab:
            tab.goto(n)
            self.refresh()

    def navigate(self, delta):
        tab = self.require()
        if tab:
            self.goto(tab.index+delta)

    def _on_zoom_slider_changed(self, value: int):
        self._pending_slider_zoom = int(value)
        if hasattr(self, 'zoom_box') and self.zoom_box.value() != value:
            self.zoom_box.blockSignals(True)
            try:
                self.zoom_box.setValue(value)
            finally:
                self.zoom_box.blockSignals(False)
        if not self.zoom_slider.isSliderDown():
            self._zoom_slider_timer.stop()
            self.set_zoom_percent(self._pending_slider_zoom)
        else:
            self._zoom_slider_timer.start()

    def _apply_slider_zoom(self):
        self._zoom_slider_timer.stop()
        self.set_zoom_percent(getattr(self, '_pending_slider_zoom', self.zoom_slider.value()))

    def set_zoom_percent(self, percent):
        tab = self.current()
        if tab is None:
            return
        value = max(.25, min(4, percent / 100))
        if abs(tab.zoom - value) > 1e-9:
            tab.zoom = value
            tab.render()
            self.refresh()

    def zoom(self, multiplier):
        tab = self.require()
        if tab:
            tab.zoom = max(.25, min(4, tab.zoom * multiplier))
            tab.render()
            self.refresh()

    def fit_width(self):
        tab = self.require()
        if tab:
            tab.fit_width()
            self.refresh()

    def _on_search_text_changed(self, text: str):
        if text.strip():
            return
        if hasattr(self, 'search_count_label'):
            self.search_count_label.setText('')
        tab = self.current()
        if tab is not None and (tab.matches or tab.search_term):
            tab.search_term = ''
            tab.matches = []
            tab.match_index = -1
            tab.last_search_meta = None
            tab.show_search_hits()
            if hasattr(tab, 'update_search_results_panel'):
                tab.update_search_results_panel('', [], [])

    def find_text(self):
        tab = self.require()
        if not tab:
            return
        term = self.search_box.text().strip()
        if not term:
            self.search_box.setFocus()
            self.search_box.selectAll()
            return
        if tab.search_term == term and tab.matches:
            self.next_match()
            return
        if self._op_busy:
            self.statusBar().showMessage(tr('Başka bir işlem sürüyor…'))
            return
        progress = {'done': 0, 'total': len(tab.pdf), 'hits': 0}

        def _on_progress(done: int, total: int, hits: int):
            progress['done'] = done
            progress['total'] = total
            progress['hits'] = hits

        def _update_progress_ui():
            d, tot, hits = progress['done'], progress['total'], progress['hits']
            if tot > 0:
                self.search_count_label.setText(f'{d}/{tot}')
                self.statusBar().showMessage(f"{tr('Aranıyor…')} {d}/{tot} ({hits})")

        try:
            meta = self._run_in_worker(
                'Arama',
                search_document_detailed,
                tab.path,
                term,
                tab.password,
                progress_cb=_on_progress,
                on_tick=_update_progress_ui,
            )
        except Exception as exc:
            QMessageBox.warning(self, tr('Arama hatası'), tr(str(exc)))
            return
        found = meta['matches']
        tab.search_term = term
        tab.matches = found
        tab.match_index = -1
        tab.last_search_meta = meta
        tab.show_search_hits()
        if hasattr(tab, 'update_search_results_panel'):
            tab.update_search_results_panel(term, found, meta.get('snippets'))
        if found:
            self.next_match()
            return
        self.search_count_label.setText('0/0')
        toasts = getattr(self, 'toasts', None)
        if meta.get('is_fully_scanned'):
            msg = (
                f'“{term}” — {tr("sonuç bulunamadı")}. '
                f'{tr("Bu PDF taranmış görünüyor (metin katmanı yok); arama için OCR önerilir.")}'
            )
            self.statusBar().showMessage(msg, 10000)
            if toasts is not None:
                toasts.show_toast(
                    tr('Arama'),
                    msg,
                    actions=[(tr('Tarama ve OCR'), self.ocr_document)],
                    kind='info',
                    timeout_ms=8000,
                )
        elif meta.get('needs_ocr_hint'):
            tl = meta['textless_pages']
            tot = meta['total_pages']
            msg = (
                f'“{term}” — {tr("sonuç bulunamadı")}. '
                f'{tl}/{tot} {tr("sayfada metin katmanı yok (OCR gerekebilir).")}'
            )
            self.statusBar().showMessage(msg, 10000)
            if toasts is not None:
                toasts.show_toast(
                    tr('Arama'),
                    msg,
                    actions=[(tr('Tarama ve OCR'), self.ocr_document)],
                    kind='info',
                    timeout_ms=8000,
                )
        else:
            msg = f'“{term}” — {tr("sonuç bulunamadı")}.'
            self.statusBar().showMessage(msg, 8000)
            if toasts is not None:
                toasts.show_toast(tr('Arama'), msg, kind='info', timeout_ms=4500)

    def _update_match_status(self, tab):
        self.search_count_label.setText(f'{tab.match_index + 1}/{len(tab.matches)}')
        msg = f"{tr('Eşleşme')} {tab.match_index + 1}/{len(tab.matches)} — {tr('Sayfa')} {tab.index + 1}"
        meta = getattr(tab, 'last_search_meta', None) or {}
        tl = int(meta.get('textless_pages', 0) or 0)
        if tl > 0:
            msg += f" ({tl} {tr('taranmış sayfa atlandı')})"
        self.statusBar().showMessage(msg)

    def next_match(self):
        tab = self.require()
        if not tab:
            return
        if tab.search_term != self.search_box.text().strip():
            self.find_text()
            return
        if not tab.matches:
            return
        tab.match_index = (tab.match_index + 1) % len(tab.matches)
        tab.jump_to_match(tab.match_index)
        self.refresh()
        self._update_match_status(tab)

    def prev_match(self):
        tab = self.require()
        if not tab:
            return
        if tab.search_term != self.search_box.text().strip():
            self.find_text()
            return
        if not tab.matches:
            return
        tab.match_index = (tab.match_index - 1) % len(tab.matches)
        tab.jump_to_match(tab.match_index)
        self.refresh()
        self._update_match_status(tab)

    def _output(self, suggested):
        # Yalnızca yeni belge üretme işlemleri (birleştir, görsellerden PDF, şifreli kopya).
        output, _ = QFileDialog.getSaveFileName(self, 'Yeni PDF oluştur', suggested, 'PDF (*.pdf)')
        return output

    def _resolve_external_conflict(self, tab, title: str) -> str:
        """Ask how to proceed when a PDF changed externally on disk after opening."""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(tr('Çatışma Algılandı') + f" — {tr(title)}")
        box.setText(
            tr('Bu PDF açıldıktan sonra diskte başka bir işlem tarafından değiştirilmiş.')
            + '\n'
            + Path(tab.path).name
        )
        btn_copy = box.addButton(tr('Yeni kopya olarak kaydet'), QMessageBox.ButtonRole.AcceptRole)
        btn_backup = box.addButton(tr('Yedekle ve üzerine yaz'), QMessageBox.ButtonRole.DestructiveRole)
        btn_cancel = box.addButton(tr('İptal'), QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(btn_copy)
        box.exec()
        clicked = box.clickedButton()
        if clicked is btn_copy:
            return 'new_copy'
        if clicked is btn_backup:
            return 'backup_inplace'
        return 'cancel'

    def _check_signed_before_inplace(self, tab, title: str) -> bool:
        """Warn explicitly before modifying a digitally signed PDF in-place."""
        st = getattr(tab, 'signed_status', None)
        if not isinstance(st, dict) or not st.get('is_signed'):
            return True
        ans = QMessageBox.warning(
            self,
            tr('Dijital imza uyarısı'),
            f"{tr('Dosya')}: {Path(tab.path).name}\n\n"
            f"{tr('Belge değiştirilirse mevcut dijital imza geçersiz olur')}.\n"
            f"{tr('Kaynağın yedeğini al veya yeni kopya oluşturmanız önerilir.')}",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        return ans == QMessageBox.StandardButton.Yes

    def _edit_output(self, suggested, *, _conflict_checked: bool = False):
        """PDF düzeltmelerinde kullanıcıya farklı kaydet sorulmaz.

        İşlem önce kaynakla aynı klasördeki geçici bir PDF'ye yazılır.
        Kaynak PDF ancak çıktı başarıyla oluşturulup doğrulandıktan sonra değiştirilir.
        """
        tab = self.current()
        if tab is None:
            return None
        if not _conflict_checked and not self._check_signed_before_inplace(tab, 'Kaydetme'):
            return None
        if not _conflict_checked and hasattr(tab, 'has_external_modification') and tab.has_external_modification():
            choice = self._resolve_external_conflict(tab, 'Kaydetme')
            if choice == 'cancel':
                return None
            if choice == 'new_copy':
                from safe_save_dialog import default_copy_path
                return default_copy_path(tab.path, '_catisma_kopyasi')
            if choice == 'backup_inplace':
                from safe_save_dialog import create_verified_backup
                try:
                    backup = create_verified_backup(tab.path)
                except Exception as exc:
                    QMessageBox.critical(
                        self,
                        tr('Yedek oluşturulamadı'),
                        f'{exc}\n' + tr('Kaynak dosya korundu ve değiştirilmedi') + f': {Path(tab.path).name}',
                    )
                    return None
                output = self._edit_output(suggested, _conflict_checked=True)
                if output:
                    self._pending_backups[str(output)] = str(backup)
                return output
        source = Path(tab.path).resolve()
        if not os.access(source, os.W_OK):
            QMessageBox.warning(self, 'Salt okunur dosya', 'PDF değiştirilemiyor: dosya yazmaya kapalı.')
            return None
        try:
            with tempfile.NamedTemporaryFile(prefix='.quantoria_', suffix='.pdf',
                                             dir=str(source.parent), delete=True) as handle:
                output = handle.name
        except OSError as exc:
            QMessageBox.critical(self, 'Kaydetme hatası', f'PDF klasörüne yazılamıyor: {exc}')
            return None
        self._pending_inplace[output] = str(source)
        return output

    def _prepare_safe_save(self, title: str, suffix: str = '_kopya') -> str | None:
        """Show explicit save target dialog defaulting to a safe new copy or verified backup."""
        tab = self.current()
        if tab is None:
            return None
        ext_conflict = bool(hasattr(tab, 'has_external_modification') and tab.has_external_modification())
        from safe_save_dialog import SaveTargetDialog, create_verified_backup, default_copy_path
        dlg_kwargs = {'suffix': suffix, 'parent': self}
        if ext_conflict:
            dlg_kwargs['external_conflict'] = True
        dlg = SaveTargetDialog(tab.path, title, **dlg_kwargs)
        try:
            if dlg.exec() != QDialog.DialogCode.Accepted:
                return None
            mode = dlg.save_mode()
            copy_path = dlg.copy_path()
        finally:
            dlg.deleteLater()
        if mode == 'new_copy':
            return copy_path
        if ext_conflict:
            choice = self._resolve_external_conflict(tab, title)
            if choice == 'cancel':
                return None
            if choice == 'new_copy':
                return copy_path or default_copy_path(tab.path, '_catisma_kopyasi')
            mode = 'backup_inplace'
        if mode == 'backup_inplace':
            try:
                backup = create_verified_backup(tab.path)
            except Exception as exc:
                QMessageBox.critical(
                    self,
                    tr('Yedek oluşturulamadı'),
                    f'{exc}\n' + tr('Kaynak dosya korundu ve değiştirilmedi') + f': {Path(tab.path).name}',
                )
                return None
            output = self._edit_output(tab.path, _conflict_checked=True)
            if not output:
                return None
            self._pending_backups[str(output)] = str(backup)
            return output
        return self._edit_output(tab.path, _conflict_checked=True)

    def _run_in_worker(self, title, function, *args, on_tick=None, **kwargs):
        """Run a blocking PDF job in a background thread while keeping Qt painting responsive."""
        self._op_busy = True
        self.op_progress.show()
        self.statusBar().showMessage(f"{tr(title)} — {tr('işleniyor…')}")
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        done = threading.Event()
        box: dict[str, object] = {}
        t0 = time.perf_counter()

        def _worker():
            try:
                box['value'] = function(*args, **kwargs)
            except BaseException as exc:
                box['error'] = exc
            finally:
                done.set()

        thread = threading.Thread(target=_worker, daemon=True, name='quantoria-op-worker')
        thread.start()
        ok = False
        try:
            while not done.is_set():
                if callable(on_tick):
                    on_tick()
                QApplication.processEvents(QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents, 30)
                done.wait(0.015)
            if callable(on_tick):
                on_tick()
            QApplication.processEvents(QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents, 15)
            if 'error' in box:
                raise box['error']  # type: ignore[misc]
            ok = True
            return box.get('value')
        finally:
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            self._last_op_metrics = {'title': title, 'elapsed_ms': elapsed_ms, 'ok': ok}
            QApplication.restoreOverrideCursor()
            self.op_progress.hide()
            self._op_busy = False

    def _run_op(self, title, function, *args, **kwargs):
        if not self.ensure_pro():
            return
        if self._op_busy:
            self.statusBar().showMessage(tr('Başka bir işlem sürüyor…'))
            return
        self.stop_reading()
        if function in {add_note, annotate_selection} or getattr(function, '__name__', '') == 'add_selection_note':
            kwargs.setdefault('author', self.preferences.comment_author)
        pending = self._pending_inplace
        output = next((str(arg) for arg in args if isinstance(arg, (str, Path)) and
                       str(arg) in pending), None)
        tab = self.current()
        source_path = Path(tab.path).resolve() if tab is not None and getattr(tab, 'path', None) else None
        pre_digest = None
        if source_path is not None and source_path.is_file():
            try:
                from production_recovery import digest as _file_digest
                pre_digest = _file_digest(source_path)
            except OSError:
                pre_digest = None
        copy_target: Path | None = None
        copy_existed = False
        if output is None:
            for arg in args:
                if isinstance(arg, (str, Path)) and str(arg).lower().endswith('.pdf'):
                    cand = Path(arg).resolve()
                    if source_path is None or cand != source_path:
                        copy_target = cand
                        copy_existed = cand.exists()
        backup_path = None
        op_title = tr(title)
        try:
            result = self._run_in_worker(title, function, *args, **kwargs)
            elapsed_ms = float((self._last_op_metrics or {}).get('elapsed_ms', 0.0))
            elapsed_suffix = f' ({elapsed_ms / 1000.0:.1f} s)' if elapsed_ms >= 500.0 else ''
            done_title = f"{op_title} — {tr('Tamamlandı')}"
            if output is None:
                self.open_path(str(result))
                msg = f'{done_title}: {Path(str(result)).name}{elapsed_suffix}'
                if source_path is not None and Path(str(result)).resolve() != source_path:
                    msg += ' — ' + tr('Kaynak dosya korundu')
                self.statusBar().showMessage(msg)
                self.notify(done_title, msg, path=result, allow_open=False)
                return
            original = pending.pop(output)
            backup_path = self._pending_backups.pop(output, None)
            self._commit_inplace(original, str(result), title)
            msg = Path(original).name + elapsed_suffix
            if backup_path:
                msg += ' — ' + tr('Yedek kopya') + f': {Path(backup_path).name}'
            self.statusBar().showMessage(f'{done_title}: {msg}')
            self.notify(done_title, msg, path=original, allow_open=False)
        except Exception as exc:
            if output:
                pending.pop(output, None)
                if backup_path is None:
                    backup_path = self._pending_backups.pop(output, None)
                try:
                    Path(output).unlink(missing_ok=True)
                except OSError:
                    pass
            elif copy_target is not None and not copy_existed and copy_target != source_path:
                try:
                    copy_target.unlink(missing_ok=True)
                except OSError:
                    pass
            details = [tr(str(exc))]
            if source_path is not None and source_path.is_file() and pre_digest is not None:
                try:
                    from production_recovery import digest as _file_digest
                    if _file_digest(source_path) == pre_digest:
                        details.append(tr('Kaynak dosya korundu ve değiştirilmedi') + f': {source_path.name}')
                except OSError:
                    pass
            if backup_path:
                details.append(tr('Yedek kopya korundu') + f': {Path(backup_path).name}')
            full_msg = '\n'.join(details)
            err_title = f"{op_title} — {tr('Başarısız')}"
            self.statusBar().showMessage(f"{err_title} — {tr('Kaynak dosya korundu')}")
            QMessageBox.critical(self, err_title, full_msg)

    def _commit_inplace(self, original, temporary, title, *, record_history=True):
        """Atomic save, with actual before/after disk snapshots for undo/redo."""
        from inplace_save import check_pdf, replace_verified_pdf
        check_pdf(temporary)
        source = Path(original).resolve()
        entry = self.undo_history.stage(source, temporary, title) if record_history else None
        snapshot = []
        for index in range(self.tabs.count()-1, 0, -1):
            tab = self.tabs.widget(index)
            if isinstance(tab, DocumentTab) and Path(tab.path).resolve() == source:
                snapshot.append((tab.index, tab.zoom, tab.password))
                self.close_tab(index, prompt_dirty=False)
        split_snapshot = None
        if self.split_pane is not None and Path(self.split_pane.path).resolve() == source:
            split_snapshot = (self.split_pane.index, self.split_pane.zoom, self.split_pane.password)
            self.split_pane.close()
            self.split_pane.setParent(None)
            self.split_pane.deleteLater()
            self.split_pane = None
        try:
            from production_recovery import protected_replace
            protected_replace(source, lambda: replace_verified_pdf(temporary, original))
        except Exception:
            if entry:
                self.undo_history._discard(entry)
            for _, _, pw in snapshot:
                self.open_path(original, password=pw)
            if split_snapshot is not None:
                self._reopen_split_pane(original, *split_snapshot)
            raise
        if entry:
            self.undo_history.record(source, entry)
        for page, zoom, pw in reversed(snapshot or [(0, 1.0, None)]):
            self.open_path(original, password=pw)
            current = self.current()
            if current:
                current.zoom = zoom
                current.render()
                try: current.goto(min(page, len(current.pdf)-1))
                except Exception: pass
        if split_snapshot is not None:
            self._reopen_split_pane(original, *split_snapshot)
        self.refresh()
        self.statusBar().showMessage(f'{title} — aynı dosya güncellendi: {original}')

    def _reopen_split_pane(self, path, page, zoom, pw):
        try:
            pane = DocumentTab(path, pw, self, self.preferences)
            pane.zoom = zoom
            pane.render()
            pane.goto(min(page, len(pane.pdf) - 1))
            self._attach_split_pane(pane)
        except Exception:
            pass

    def _focused_editor(self):
        focused = QApplication.focusWidget()
        return focused if isinstance(focused, (QLineEdit, QPlainTextEdit)) else None

    def _apply_history(self, reverse=False):
        editor = self._focused_editor()
        if editor and hasattr(editor, 'undo') and hasattr(editor, 'redo'):
            (editor.redo if reverse else editor.undo)()
            return
        tab = self.current()
        if not tab:
            self.statusBar().showMessage('Önce bir PDF açın.')
            return
        path = tab.path
        change = self.undo_history.peek(path, reverse=reverse)
        if change is None:
            self.statusBar().showMessage('Yeniden yapılacak işlem yok.' if reverse else 'Geri alınacak işlem yok.')
            return
        try:
            chosen = self.undo_history.verify_change(change, reverse=reverse)
            from inplace_save import check_pdf
            check_pdf(str(chosen))
            with tempfile.NamedTemporaryFile(prefix='.quantoria_history_', suffix='.pdf',
                                              dir=str(Path(path).resolve().parent), delete=False) as f:
                scratch = f.name
            try:
                import shutil
                shutil.copyfile(chosen, scratch)
                self._commit_inplace(path, scratch, 'Yeniden Yap' if reverse else 'Geri Al', record_history=False)
                self.undo_history.applied(path, reverse=reverse)
            finally:
                Path(scratch).unlink(missing_ok=True)
            prefix = tr('Yeniden yapıldı') if reverse else tr('Geri alındı')
            self.statusBar().showMessage(f'{prefix}: {change.label}')
            self.refresh()
        except Exception as exc:
            QMessageBox.critical(self, 'İşlem geçmişi hatası', str(exc))

    @requires_pro
    def restore_from_backup(self):
        tab = self.require()
        if not tab:
            return
        from safe_save_dialog import find_backups_for
        backups = find_backups_for(tab.path)
        chosen_backup: str | None = None
        if backups:
            labels = [
                f"{p.name} ({p.stat().st_size} B)"
                for p in backups
            ]
            picked, ok = QInputDialog.getItem(
                self,
                tr('Yedekten geri yükle'),
                tr('Yedek seçin') + ':',
                labels,
                0,
                False,
            )
            if not ok:
                return
            chosen_backup = str(backups[labels.index(picked)])
        else:
            picked, _ = QFileDialog.getOpenFileName(
                self,
                tr('Yedekten geri yükle'),
                str(Path(tab.path).resolve().parent),
                'PDF (*.pdf)',
            )
            if not picked:
                return
            chosen_backup = picked
        if Path(chosen_backup).resolve() == Path(tab.path).resolve():
            QMessageBox.warning(self, tr('Yedekten geri yükle'), tr('Farklı bir yedek dosyası seçin.'))
            return
        scratch = None
        try:
            from inplace_save import check_pdf
            import shutil
            check_pdf(chosen_backup)
            with tempfile.NamedTemporaryFile(
                prefix='.quantoria_restore_', suffix='.pdf',
                dir=str(Path(tab.path).resolve().parent), delete=False
            ) as f:
                scratch = f.name
            shutil.copyfile(chosen_backup, scratch)
            self._commit_inplace(tab.path, scratch, 'Yedekten geri yükleme', record_history=True)
            msg = tr('Yedekten geri yükleme') + f': {Path(chosen_backup).name}'
            self.statusBar().showMessage(msg)
            if hasattr(self, 'notify'):
                self.notify(tr('Yedekten geri yükleme'), msg, kind='success', path=tab.path, allow_open=False)
            self.refresh()
        except Exception as exc:
            QMessageBox.critical(
                self,
                tr('Yedekten geri yükle'),
                f'{exc}\n' + tr('Kaynak dosya korundu ve değiştirilmedi') + f': {Path(tab.path).name}',
            )
        finally:
            if scratch:
                Path(scratch).unlink(missing_ok=True)

    def undo_edit(self):
        self._apply_history(False)

    def redo_edit(self):
        self._apply_history(True)

    def close_current_tab(self):
        idx = self.tabs.currentIndex()
        if idx > 0:
            self.close_tab(idx)

    def save_notice(self, *_):
        tab = self.current()
        if not tab:
            return
        if hasattr(tab, 'has_unsaved_thumb_order') and tab.has_unsaved_thumb_order():
            self.save_reordered()
            return
        if hasattr(tab, 'pending_redaction_count') and tab.pending_redaction_count() > 0:
            self.apply_staged_redactions()
            return
        if hasattr(tab, 'pending_highlight_count') and tab.pending_highlight_count() > 0:
            self.apply_staged_highlights()
            return
        if getattr(tab, 'pending_form_updates', None):
            self.save_inline_form_updates()
            return
        if hasattr(tab, 'pending_ink_count') and tab.pending_ink_count() > 0:
            self.apply_staged_ink()
            return
        self.save_as()

    @requires_pro
    def merge_files(self):
        from workspace_tools_dialogs import MergeStudioDialog
        open_paths = []
        for i in range(1, self.tabs.count()):
            w = self.tabs.widget(i)
            if isinstance(w, DocumentTab) and getattr(w, 'path', None) and not getattr(w, 'password', None):
                open_paths.append(w.path)
        dlg = MergeStudioDialog(open_paths=open_paths, parent=self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        entries = dlg.entries()
        add_bm = dlg.add_bookmarks()
        output = self._output('birlesik.pdf')
        if output:
            self._run_op('Birleştirme', merge_advanced, entries, output, add_bookmarks=add_bm)

    def _page_selection(self, tab):
        selection, ok = QInputDialog.getText(self, 'Sayfa seçimi', f'Sayfaları seçin (1-{len(tab.pdf)}). Örnek: 1,3-5', text=str(tab.index+1))
        if not ok:
            return None
        try:
            return parse_pages(selection, len(tab.pdf))
        except ValueError as exc:
            QMessageBox.warning(self, 'Geçersiz sayfa aralığı', str(exc))
            return None

    @requires_pro
    def _edit(self, title, operation, suffix, extra=None):
        tab = self.require()
        if not tab:
            return
        pages = self._page_selection(tab)
        if pages is None:
            return
        if operation is rotate:
            output = self._prepare_safe_save(title, suffix)
        else:
            output = self._edit_output(str(Path(tab.path).with_name(Path(tab.path).stem + suffix + '.pdf')))
        if output:
            args = [tab.path, pages]
            if extra is not None:
                args.append(extra)
            args.append(output)
            self._run_op(title, operation, *args, password=tab.password)

    def _insertion_position(self, tab):
        choices = ['Belgenin başına', f'{tab.index+1}. sayfadan önce',
                   f'{tab.index+1}. sayfadan sonra', 'Belgenin sonuna']
        value, ok = QInputDialog.getItem(self, 'Sayfa ekleme konumu', 'Nereye eklensin?', choices, 2, False)
        value = source_text(value)
        if not ok:
            return None
        return [0, tab.index, tab.index+1, len(tab.pdf)][choices.index(value)]

    @requires_pro
    def insert_blank(self):
        tab = self.require()
        if not tab: return
        pos = self._insertion_position(tab)
        if pos is None: return
        count, ok = QInputDialog.getInt(self, 'Boş sayfa ekle', 'Kaç sayfa?', 1, 1, 100)
        if not ok: return
        output = self._edit_output(tab.path)
        if output:
            self._run_op('Boş sayfa ekleme', add_blank_pages, tab.path, pos, count,
                         output, password=tab.password)

    @requires_pro
    def insert_from_pdf(self):
        tab = self.require()
        if not tab: return
        path, _ = QFileDialog.getOpenFileName(self, 'Sayfa alınacak PDF', '', 'PDF (*.pdf)')
        if not path: return
        if Path(path).resolve() == Path(tab.path).resolve():
            QMessageBox.information(self, 'Sayfa çoğaltma', 'Aynı belgeden sayfa eklemek için Sayfaları çoğalt aracını kullanın.')
            return
        other_password = None
        try:
            from pypdf import PdfReader
            source_reader = PdfReader(path)
            if source_reader.is_encrypted:
                other_password, ok = QInputDialog.getText(self, 'Kaynak PDF parolası',
                    'Sayfa alınacak PDF parolası:', QLineEdit.EchoMode.Password)
                if not ok: return
                if not source_reader.decrypt(other_password):
                    raise ValueError('Kaynak PDF parolası hatalı.')
            count = len(source_reader.pages)
        except Exception as exc:
            QMessageBox.warning(self, 'PDF okunamadı', str(exc)); return
        spec, ok = QInputDialog.getText(self, 'Aktarılacak sayfalar',
            f'1–{count} arası sayfaları yazın (ör. 1,3-5):', text=f'1-{count}')
        if not ok: return
        try: indices = parse_pages(spec,count)
        except ValueError as exc:
            QMessageBox.warning(self, 'Geçersiz sayfa seçimi', str(exc)); return
        pos = self._insertion_position(tab)
        if pos is None: return
        output = self._edit_output(tab.path)
        if output:
            self._run_op('PDF’den sayfa ekleme', insert_pdf_pages, tab.path, path,
                         indices, pos, output, password=tab.password, other_password=other_password)

    @requires_pro
    def duplicate_selected(self):
        tab = self.require()
        if not tab: return
        indices = self._page_selection(tab)
        if indices is None: return
        pos = self._insertion_position(tab)
        if pos is None: return
        output = self._edit_output(tab.path)
        if output:
            self._run_op('Sayfa çoğaltma', duplicate_pages, tab.path, indices, pos,
                         output, password=tab.password)

    @requires_pro
    def move_selected(self):
        tab = self.require()
        if not tab: return
        indices = self._page_selection(tab)
        if indices is None: return
        pos = self._insertion_position(tab)
        if pos is None: return
        output = self._edit_output(tab.path)
        if output:
            self._run_op('Sayfa taşıma', move_pages, tab.path, indices, pos,
                         output, password=tab.password)

    @requires_pro
    def export_selected_pages(self):
        tab = self.require()
        if not tab: return
        indices = self._page_selection(tab)
        if indices is None: return
        # Çıkarma, kaynak belgeyi değiştirmez; ayrı bir PDF oluşturur.
        suggested = str(Path(tab.path).with_name(Path(tab.path).stem + '_secilen_sayfalar.pdf'))
        output = self._output(suggested)
        if output:
            self._run_op('Seçili sayfaları dışa aktarma', extract, tab.path, indices,
                         output, password=tab.password)

    def extract_selected(self):
        self.export_selected_pages()

    @staticmethod
    def _format_page_list(indices: list[int]) -> str:
        nums = sorted({int(i) + 1 for i in indices})
        if not nums:
            return ''
        ranges = []
        start = prev = nums[0]
        for n in nums[1:]:
            if n == prev + 1:
                prev = n
            else:
                ranges.append(f'{start}–{prev}' if start != prev else f'{start}')
                start = prev = n
        ranges.append(f'{start}–{prev}' if start != prev else f'{start}')
        return ', '.join(ranges)

    def _confirm_delete_pages(self, tab, pages: list[int]) -> bool:
        total = len(tab.pdf)
        remaining = max(0, total - len(pages))
        page_label = self._format_page_list(pages)
        body = (
            f"{tr('Kaynak dosya')}: {Path(tab.path).name}\n"
            f"({Path(tab.path).resolve()})\n\n"
            f"{tr('Silinecek sayfalar')}: {page_label} ({len(pages)})\n"
            f"{tr('Etki')}: {total} → {remaining} {tr('sayfa')}\n\n"
            f"{tr('Güvenli yeni kopya oluştur (kaynak dosya korunur)')} — "
            f"{tr('Aynı dosyaya yazmak için bir sonraki pencerede açık seçim yapmanız gerekir.')}"
        )
        return (
            QMessageBox.question(
                self,
                tr('Sayfa silme onayı'),
                body,
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            == QMessageBox.StandardButton.Yes
        )

    @requires_pro
    def delete_selected(self):
        tab = self.require()
        if not tab:
            return
        pages = self._page_selection(tab)
        if pages is None:
            return
        if len(pages) >= len(tab.pdf):
            QMessageBox.warning(self, tr('Sayfa silme'), tr('Belgedeki tüm sayfalar silinemez.'))
            return
        if not self._confirm_delete_pages(tab, pages):
            return
        output = self._prepare_safe_save('Sayfa silme', '_silinmis')
        if output:
            self._run_op('Sayfa silme', delete_pages, tab.path, pages, output, password=tab.password)

    def rotate_pages(self, degrees):
        self._edit('Döndürme', rotate, '_donmus', degrees)

    def rotate_selected(self):
        options = {'90° sağa döndür': 90, '90° sola döndür': 270, '180° döndür': 180}
        label, ok = QInputDialog.getItem(self, 'Döndür', 'Yön ve açı:', list(options), 0, False)
        if ok:
            self.rotate_pages(options[source_text(label)])

    @requires_pro
    def protect(self):
        tab = self.require()
        if not tab:
            return
        pw, ok = QInputDialog.getText(self, 'Parola koruması', 'Yeni PDF açılış parolası:', QLineEdit.EchoMode.Password)
        if not ok:
            return
        confirm, ok = QInputDialog.getText(self, 'Parola doğrula', 'Parolayı yeniden girin:', QLineEdit.EchoMode.Password)
        if not ok:
            return
        if not pw or pw != confirm:
            QMessageBox.warning(self, 'Parola', 'Parolalar boş veya eşleşmiyor.')
            return
        output = self._output(str(Path(tab.path).with_name(Path(tab.path).stem + '_korumali.pdf')))
        if output:
            self._run_op('Parola koruması', encrypt, tab.path, output, pw, source_password=tab.password)

    def _handle_thumb_action(self, tab, action: str, clicked_page: int, pages):
        if tab is None:
            return
        idx = self.tabs.indexOf(tab)
        if idx > 0 and self.tabs.currentIndex() != idx:
            self.tabs.setCurrentIndex(idx)
        total = len(tab.pdf)
        valid_pages = sorted({int(p) for p in (pages or []) if 0 <= int(p) < total})
        if not valid_pages and 0 <= clicked_page < total:
            valid_pages = [int(clicked_page)]

        if action == "save":
            if tab.has_unsaved_thumb_order():
                self.save_reordered()
            else:
                self.save_as()
            return
        if action == "save_as":
            self.save_as()
            return
        if action == "insert_blank":
            self.insert_blank()
            return
        if action == "insert_from_pdf":
            self.insert_from_pdf()
            return
        if action == "organize_pages":
            self.organize_pages_dialog()
            return
        if action == "open_in_split":
            if self.split_pane is None:
                self.toggle_split_view()
            if self.split_pane is not None and 0 <= clicked_page < len(self.split_pane.pdf):
                self.split_pane.goto(int(clicked_page))
            return

        if not self.ensure_pro():
            return

        if action in {"rotate_right", "rotate_left", "rotate_180"}:
            if not valid_pages:
                return
            deg = {"rotate_right": 90, "rotate_left": 270, "rotate_180": 180}[action]
            output = self._prepare_safe_save('Sayfa döndürme', '_donmus')
            if output:
                self._run_op('Döndürme', rotate, tab.path, valid_pages, deg, output, password=tab.password)
            return

        if action in {"insert_blank_before", "insert_blank_after"}:
            base = int(clicked_page) if 0 <= clicked_page < total else tab.index
            pos = base if action == "insert_blank_before" else base + 1
            output = self._edit_output(tab.path)
            if output:
                self._run_op('Boş sayfa ekleme', add_blank_pages, tab.path, pos, 1,
                             output, password=tab.password)
            return

        if action == "insert_from_pdf_after":
            path, _ = QFileDialog.getOpenFileName(self, 'Sayfa alınacak PDF', '', 'PDF (*.pdf)')
            if not path:
                return
            if Path(path).resolve() == Path(tab.path).resolve():
                QMessageBox.information(self, 'Sayfa çoğaltma', 'Aynı belgeden sayfa eklemek için Sayfaları çoğalt aracını kullanın.')
                return
            other_password = None
            try:
                from pypdf import PdfReader
                source_reader = PdfReader(path)
                if source_reader.is_encrypted:
                    other_password, ok = QInputDialog.getText(
                        self, 'Kaynak PDF parolası',
                        'Sayfa alınacak PDF parolası:', QLineEdit.EchoMode.Password
                    )
                    if not ok:
                        return
                    if not source_reader.decrypt(other_password):
                        raise ValueError('Kaynak PDF parolası hatalı.')
                count = len(source_reader.pages)
            except Exception as exc:
                QMessageBox.warning(self, 'PDF okunamadı', str(exc))
                return
            spec, ok = QInputDialog.getText(
                self, 'Aktarılacak sayfalar',
                f'1–{count} arası sayfaları yazın (ör. 1,3-5):', text=f'1-{count}'
            )
            if not ok:
                return
            try:
                indices = parse_pages(spec, count)
            except ValueError as exc:
                QMessageBox.warning(self, 'Geçersiz sayfa seçimi', str(exc))
                return
            pos = (int(clicked_page) + 1) if 0 <= clicked_page < total else total
            output = self._edit_output(tab.path)
            if output:
                self._run_op('PDF’den sayfa ekleme', insert_pdf_pages, tab.path, path,
                             indices, pos, output, password=tab.password, other_password=other_password)
            return

        if action == "duplicate":
            if not valid_pages:
                return
            pos = max(valid_pages) + 1
            output = self._edit_output(tab.path)
            if output:
                self._run_op('Sayfa çoğaltma', duplicate_pages, tab.path, valid_pages, pos,
                             output, password=tab.password)
            return

        if action == "extract":
            if not valid_pages:
                return
            suggested = str(Path(tab.path).with_name(Path(tab.path).stem + '_secilen_sayfalar.pdf'))
            output = self._output(suggested)
            if output:
                self._run_op('Seçili sayfaları dışa aktarma', extract, tab.path, valid_pages,
                             output, password=tab.password)
            return

        if action == "delete":
            if not valid_pages:
                return
            if len(valid_pages) >= total:
                QMessageBox.warning(self, tr('Sayfa silme'), tr('Belgedeki tüm sayfalar silinemez.'))
                return
            if not self._confirm_delete_pages(tab, valid_pages):
                return
            output = self._prepare_safe_save('Sayfa silme', '_silinmis')
            if output:
                self._run_op('Sayfa silme', delete_pages, tab.path, valid_pages, output, password=tab.password)
            return

    @requires_pro
    def save_reordered(self):
        tab = self.require()
        if not tab:
            return
        order = [int(tab.thumbs.item(i).data(Qt.ItemDataRole.UserRole))
                 for i in range(tab.thumbs.count())]
        if order == list(range(len(tab.pdf))):
            QMessageBox.information(self, 'Sıralama', 'Sayfaları sol listede sürükleyerek yeni konuma taşıyın.')
            return
        output = self._edit_output(str(Path(tab.path).with_name(Path(tab.path).stem + '_sirali.pdf')))
        if output:
            self._run_op('Sayfa sıralama', reorder, tab.path, order, output, password=tab.password)

    @requires_pro
    def split_document(self):
        tab = self.require()
        if not tab:
            return
        n, ok = QInputDialog.getInt(self, 'PDF Böl', 'Her dosyada kaç sayfa?', 5, 1, len(tab.pdf))
        if not ok:
            return
        folder = QFileDialog.getExistingDirectory(self, 'Parçaların kaydedileceği klasör')
        if folder:
            try:
                created = split_every(tab.path, n, folder, password=tab.password)
                QMessageBox.information(self, 'PDF Böl', f'{len(created)} PDF dosyası oluşturuldu.')
            except Exception as exc:
                QMessageBox.critical(self, 'PDF bölünemedi', str(exc))

    def insert_note(self):
        tab = self.require()
        if not tab:
            return
        value, ok = QInputDialog.getMultiLineText(self, 'PDF notu',
                      f'{tab.index + 1}. sayfaya yapışkan not ekle:', '')
        if not ok or not value.strip():
            return
        output = self._prepare_safe_save('PDF notu', '_notlu')
        if output:
            self._run_op('PDF notu', add_note, tab.path, tab.index, value, output,
                         password=tab.password)

    def show_metadata(self):
        tab = self.require()
        if not tab:
            return
        try:
            info = metadata(tab.path, tab.password)
            lines = [f'{key}: {value}' for key,value in info.items()]
            QMessageBox.information(self, 'PDF bilgileri', '\n'.join(lines)[:5000] if lines else 'Belge meta verisi bulunamadı.')
        except Exception as exc:
            QMessageBox.warning(self, 'PDF bilgileri', str(exc))

    def print_file(self):
        tab = self.require()
        if not tab:
            return
        from print_dialog import PrintPreviewDialog
        dlg = PrintPreviewDialog(
            tab.path,
            tab.pdf,
            current_page=tab.index,
            dark_mode=self.dark_mode,
            parent=self,
        )
        if dlg.exec() == QDialog.DialogCode.Accepted and dlg.printed_pages > 0:
            msg = f'Yazdırma kuyruğuna gönderildi: {dlg.printer_name} ({dlg.printed_pages} sayfa)'
            self.statusBar().showMessage(msg, 6000)
            if hasattr(self, 'notify'):
                self.notify('Yazdırılıyor', msg, kind='success')
        dlg.deleteLater()

    def _collect_open_tab_entries(self) -> tuple[list[dict], int]:
        entries = []
        active_tab_idx = 0
        current_widget = self.tabs.currentWidget()
        for i in range(1, self.tabs.count()):
            tab = self.tabs.widget(i)
            if isinstance(tab, DocumentTab) and getattr(tab, 'path', None):
                if tab is current_widget:
                    active_tab_idx = len(entries)
                entries.append({'path': tab.path, 'page': tab.index, 'zoom': tab.zoom})
        return entries, active_tab_idx

    def _schedule_session_checkpoint(self):
        timer = getattr(self, '_session_checkpoint_timer', None)
        if timer is not None:
            timer.start()

    def _checkpoint_open_session(self):
        """Persist open tabs during active work so ungraceful crashes can restore them."""
        entries, active_tab_idx = self._collect_open_tab_entries()
        if entries:
            self.preference_store.save_session(entries, active_index=active_tab_idx)

    def save_current_session(self):
        entries, active_tab_idx = self._collect_open_tab_entries()
        self.preference_store.save_session(entries, active_index=active_tab_idx)

    def save_workspace_dialog(self, _checked=False):
        entries, active_idx = self._collect_open_tab_entries()
        if not entries:
            QMessageBox.information(self, tr('Çalışma Oturumları'), tr('Kaydedilecek açık PDF sekmesi yok.'))
            return
        cur = self.current()
        suggested = Path(cur.path).parent.name or Path(cur.path).stem if cur else 'Çalışma Oturumu'
        name, ok = QInputDialog.getText(
            self,
            tr('Çalışma Oturumu Olarak Kaydet'),
            tr('Oturum adı:'),
            text=suggested,
        )
        if not ok or not name.strip():
            return
        try:
            rec = self.preference_store.save_workspace(name, entries, active_index=active_idx)
            self._update_workspaces_menu()
            self.notify(tr('Çalışma oturumu kaydedildi'), f"{rec['name']} ({len(rec['tabs'])} PDF)", kind='success')
        except Exception as exc:
            QMessageBox.warning(self, tr('Çalışma Oturumları'), str(exc))

    def workspaces_dialog(self, _checked=False):
        from workspaces_dialog import WorkspacesDialog
        entries, active_idx = self._collect_open_tab_entries()
        dlg = WorkspacesDialog(self, self.preference_store, entries, active_index=active_idx, parent=self)
        dlg.exec()
        self._update_workspaces_menu()
        dlg.deleteLater()

    @requires_pro
    def open_workspace(self, workspace_id: str, *, replace_existing: bool = False):
        ws = self.preference_store.get_workspace(workspace_id)
        if ws is None:
            QMessageBox.warning(self, tr('Çalışma Oturumları'), tr('Çalışma oturumu bulunamadı.'))
            return
        if replace_existing and self.tabs.count() > 1:
            self.close_all_document_tabs()
        opened = []
        for item in ws['tabs']:
            p = item['path']
            if not Path(p).is_file():
                continue
            tab = self.open_path(p)
            if tab is not None:
                target_pg = min(item['page'], max(0, len(tab.pdf) - 1))
                tab.zoom = item['zoom']
                tab.render()
                tab.goto(target_pg)
                self.preference_store.remember_view(tab.path, target_pg, item['zoom'], len(tab.pdf))
                QTimer.singleShot(0, lambda t=tab, pg=target_pg: t.goto(pg) if getattr(t.pdf, 'raw', None) else None)
                opened.append(tab)
        if not opened:
            QMessageBox.warning(self, tr('Çalışma Oturumları'), tr('Çalışma oturumundaki dosyalar açılamadı.'))
            return
        act_i = max(0, min(len(opened) - 1, int(ws.get('active_index', 0))))
        self.tabs.setCurrentWidget(opened[act_i])
        self.refresh()
        self.notify(tr('Çalışma oturumu açıldı'), f"{ws['name']} ({len(opened)} PDF)", kind='success')

    def restore_last_session(self):
        if not self.license_store.access().allowed:
            return
        if not self.preferences.restore_session or self.tabs.count() > 1:
            return
        entries, active_idx = self.preference_store.load_session()
        if not entries:
            return
        from pypdf import PdfReader
        opened = []
        for item in entries:
            p = item['path']
            try:
                if not Path(p).is_file():
                    continue
                reader = PdfReader(p)
                encrypted = bool(reader.is_encrypted)
                if hasattr(reader, 'close'):
                    reader.close()
                if encrypted:
                    continue
                tab = self.open_path(p)
                if tab is not None:
                    tab.zoom = item['zoom']
                    tab.render()
                    tab.goto(min(item['page'], max(0, len(tab.pdf) - 1)))
                    opened.append(tab)
            except Exception:
                continue
        if opened and 0 <= active_idx < len(opened):
            self.tabs.setCurrentWidget(opened[active_idx])
            self.refresh()

    def closeEvent(self, event):
        if getattr(self, '_closing_done', False):
            event.accept()
            return
        dirty_tabs = [
            self.tabs.widget(i)
            for i in range(1, self.tabs.count())
            if isinstance(self.tabs.widget(i), DocumentTab)
            and getattr(self.tabs.widget(i).pdf, 'raw', None)
            and hasattr(self.tabs.widget(i), 'is_dirty')
            and self.tabs.widget(i).is_dirty()
        ]
        for dtab in dirty_tabs:
            if self._confirm_close_dirty_tab(dtab) == 'cancel':
                event.ignore()
                return
        count = sum(isinstance(self.tabs.widget(i), DocumentTab) for i in range(self.tabs.count()))
        if self.preferences.confirm_close and count > 1:
            answer = QMessageBox.question(self, tr('Belgeleri kapat'), tr('Birden çok PDF kapatılacak. Devam edilsin mi?'),
                                          QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                          QMessageBox.StandardButton.No)
            if answer != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
        self.access_timer.stop()
        if getattr(self, '_session_checkpoint_timer', None) is not None:
            self._session_checkpoint_timer.stop()
        if getattr(self, 'toasts', None) is not None:
            self.toasts.clear()
        if self.store_controller is not None:
            self.store_controller.close()
        self.stop_reading()
        self.presentation_timer.stop()
        self.save_current_session()
        for i in range(self.tabs.count()):
            tab = self.tabs.widget(i)
            if isinstance(tab, DocumentTab):
                page_total = len(tab.pdf) if getattr(tab.pdf, 'raw', None) else len(getattr(tab, 'page_sizes', ()))
                self.preference_store.remember_view(tab.path, tab.index, tab.zoom, page_total)
        self.preference_store.settings.sync()
        if getattr(self, '_help_center', None) is not None:
            self._help_center.close()
        if self.split_pane is not None:
            self.split_pane.close()
            self.split_pane = None
        for i in range(self.tabs.count()):
            tab = self.tabs.widget(i)
            if isinstance(tab, DocumentTab) and getattr(tab.pdf, 'raw', None):
                tab.close()
        self.undo_history.close()
        self._closing_done = True
        event.accept()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName('Quantoria PDF Studio')
    app.setWindowIcon(application_icon())
    window = MainWindow()
    window.show()
    for path in sys.argv[1:]:
        if Path(path).is_file() and Path(path).suffix.lower() == '.pdf':
            window.queue_startup_path(path)
    sys.exit(app.exec())


if __name__ == '__main__':
    main()
