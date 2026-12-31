"""Shared desktop palette and crisp, font-independent command icons."""
from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from original_icons import section_icon, set_section_icon_theme

STYLE = """
QMainWindow, QDialog { background: #f3f5fa; }
QScrollArea#homeScroll, QWidget#homeContent { background: #f3f5fa; border: 0; }
QWidget { color: #23324b; }
QMenuBar { background: #15243c; color: #e8eef8; padding: 5px 12px; spacing: 3px; }
QMenuBar::item { background: transparent; padding: 8px 15px; border-radius: 5px; }
QMenuBar::item:selected, QMenuBar::item:pressed { background: #304566; color: white; }
QMenu { background: white; color: #23324b; border: 1px solid #dce3ed; padding: 7px; }
QMenu::item { padding: 9px 34px 9px 30px; border-radius: 5px; margin: 1px 0; }
QMenu::item:selected { background: #eaf0ff; color: #174db2; }
QMenu::item:disabled { color: #9aa5b5; }
QMenu::icon { padding-left: 7px; }
QMenu::separator { height: 1px; background: #e8edf5; margin: 6px 9px; }
QToolBar { background: #ffffff; border: 0; border-bottom: 1px solid #e4e9f2; padding: 4px 12px; spacing: 3px; }
QToolBar#quickBar { background: #ffffff; border-bottom: 1px solid #e6ebf4; padding: 5px 14px; spacing: 4px; }
QToolBar#ribbonBar { background: #f7f9fc; border-bottom: 1px solid #e4e9f2; padding: 4px 10px; spacing: 1px; }
QToolBar#ribbonBar QToolButton { padding: 4px 6px; font-size: 12px; }
QToolBar#ribbonBar::separator { width: 1px; background: #dfe6f0; margin: 4px 3px; }
QToolBar#navigationBar { background: #ffffff; border-bottom: 1px solid #dde4ef; padding: 4px 14px; spacing: 6px; }
QToolBar::separator { width: 1px; background: #dfe6f0; margin: 5px 6px; }
QToolButton { background: transparent; color: #2f3e57; padding: 5px 8px; border: 1px solid transparent; border-radius: 7px; font-size: 12px; font-weight: 500; }
QToolButton:hover { background: #ebf1fd; color: #1d4ed8; }
QToolButton:pressed, QToolButton:checked { background: #dde8fc; color: #1a45a8; }
QToolButton:disabled { color: #a2adbd; }
QToolButton:focus { border: 2px solid #2563eb; }
QToolButton#quickPrimaryBtn { background: #eef1ff; color: #3642b8; border: 1px solid #dce1fc; border-radius: 8px; padding: 5px 10px 5px 8px; font-weight: 600; }
QToolButton#quickPrimaryBtn:hover { background: #e2e7ff; border-color: #c7d0fa; color: #2b36a3; }
QToolButton#capsuleBtn { background: transparent; color: #33435d; padding: 3px 7px; border: 1px solid transparent; border-radius: 6px; font-size: 12px; font-weight: 500; }
QToolButton#capsuleBtn:hover { background: #e7eefb; color: #1d4ed8; }
QToolButton#capsuleBtn:checked { background: #ffffff; border: 1px solid #d5dff2; color: #2449b8; font-weight: 600; }
QToolButton#capsuleBtn:pressed { background: #dce7fc; color: #1a45a8; }
QToolButton#capsuleIconBtn { background: transparent; color: #33435d; padding: 2px; min-width: 22px; min-height: 22px; border: 1px solid transparent; border-radius: 6px; }
QToolButton#capsuleIconBtn:hover { background: #e7eefb; color: #1d4ed8; }
QToolButton#capsuleIconBtn:pressed, QToolButton#capsuleIconBtn:checked { background: #ffffff; border: 1px solid #d5dff2; color: #2449b8; }
QToolButton#capsuleIconBtn:disabled, QToolButton#capsuleBtn:disabled { color: #a2adbd; }
QFrame#workspaceTrack { background: #eff2f8; border: 1px solid #e2e7f2; border-radius: 10px; }
QTabBar#workspaceTabs { background: transparent; }
QTabBar#workspaceTabs::tab { background: transparent; color: #52627b; border: 1px solid transparent; border-radius: 7px; margin: 0 1px; padding: 5px 12px; font-size: 12px; font-weight: 600; }
QTabBar#workspaceTabs::tab:hover { background: #e5eaf5; color: #1f3358; }
QTabBar#workspaceTabs::tab:selected { background: #ffffff; color: #3743b8; border: 1px solid #d9e0f2; font-weight: 700; }
QLabel#toolbarBrand { color: #3a46be; font-size: 13px; font-weight: 800; letter-spacing: 0.2px; padding: 0 10px 0 2px; }
QLabel#workspaceCaption { background: #e8eef8; color: #384863; border: 1px solid #dce4f2; border-radius: 6px; font-size: 10px; font-weight: 700; letter-spacing: 0.7px; padding: 3px 9px; margin-right: 4px; }
QPushButton#ribbonCustomizeBtn { background: #ffffff; color: #395078; border: 1px solid #d7e0ef; border-radius: 7px; padding: 4px 10px; font-size: 11px; font-weight: 600; }
QPushButton#ribbonCustomizeBtn:hover { background: #edf2fd; border-color: #b7c8ea; color: #1d4ed8; }
QFrame#navCapsule { background: #f3f6fb; border: 1px solid #e1e7f2; border-radius: 8px; }
QFrame#searchCapsule { background: #f5f7fc; border: 1px solid #dbe2ef; border-radius: 8px; }
QFrame#capsuleDivider { background: #dbe2ef; max-width: 1px; min-width: 1px; margin: 3px 2px; }
QLineEdit#pageNumberEdit, QFrame#zoomControl { background: #ffffff; border: 1px solid #dce3ef; border-radius: 5px; padding: 1px 4px; font-size: 12px; font-weight: 600; color: #23324b; }
QLineEdit#pageNumberEdit:focus { border: 1px solid #7299ec; }
QLineEdit#zoomValue { color: #23324b; background: transparent; border: 0; border-radius: 0; padding: 0; margin: 0; font-size: 12px; font-weight: 600; }
QLineEdit#zoomValue:disabled { color: #6e7c92; }
QLabel#zoomSuffix, QLabel#navMuted { color: #3f4f68; background: transparent; border: 0; padding: 0 2px; margin: 0; font-size: 12px; font-weight: 600; }
QLabel#zoomSuffix:disabled { color: #6e7c92; }
QLineEdit#navSearchBox { color: #23324b; background: transparent; border: 0; padding: 3px 4px; font-size: 12px; }
QLineEdit#navSearchBox:focus { border: 0; background: transparent; }
QTabWidget::pane { border: 0; }
QTabBar::tab { background: #e8edf6; color: #65728a; padding: 10px 18px; margin: 7px 3px 0 0; border-top-left-radius: 7px; border-top-right-radius: 7px; }
QTabBar::tab:selected { background: #ffffff; color: #174db2; font-weight: 600; }
QTabBar::tab:hover { background: #f3f6fc; }
QListWidget { background: white; border: 0; outline: 0; }
QListWidget::item:selected { background: #e8efff; color: #174db2; }
QListWidget::item:hover { background: #f1f5fc; }
QLineEdit, QSpinBox, QComboBox { color: #23324b; border: 1px solid #dbe2ee; background: white; border-radius: 6px; padding: 6px 8px; selection-background-color: #dbe7ff; selection-color: #173e7a; placeholder-text-color: #586780; }
QLineEdit:focus, QSpinBox:focus, QComboBox:focus { border: 1px solid #7299ec; background: #ffffff; }
QComboBox { padding-right: 23px; }
QComboBox::drop-down { border: 0; width: 22px; }
QPlainTextEdit, QTextEdit { background: white; color: #23324b; border: 1px solid #dbe2ee; border-radius: 6px; padding: 8px; }
QPushButton { background: #245ac7; color: white; padding: 10px 15px; border: 1px solid #245ac7; border-radius: 7px; font-weight: 600; }
QPushButton:hover { background: #194bb4; border-color: #194bb4; }
QPushButton:pressed { background: #143d94; }
QPushButton:disabled { background: #e6ebf3; border-color: #e6ebf3; color: #8d9aaf; }
QPushButton:focus { border: 2px solid #2563eb; }
QPushButton#secondary { background: #f1f5fd; border-color: #e4ebf7; color: #2455a6; }
QPushButton#secondary:hover { background: #e5edfc; border-color: #d1dff8; }
QStatusBar { background: #ffffff; color: #3f4f68; border-top: 1px solid #e2e7f0; padding: 4px 12px; font-size: 12px; }
QStatusBar::item { border: 0; }
QLabel#brand { color: #152f56; font-size: 26px; font-weight: 800; }
QLabel#section { color: #273d5c; font-size: 15px; font-weight: 700; }
QLabel#muted { color: #586780; font-size: 12px; }
QFrame#tile { background: white; border: 1px solid #e0e6f0; border-radius: 10px; }
QFrame#tile:hover { border-color: #aec5ef; }
QTreeWidget, QTableWidget { background: white; alternate-background-color: #f7f9fd; border: 1px solid #dbe2ee; border-radius: 6px; gridline-color: #e7ecf4; selection-background-color: #e8efff; selection-color: #174db2; }
QTreeWidget::item, QTableWidget::item { padding: 5px; }
QTreeWidget::item:hover, QTableWidget::item:hover { background: #f0f4fc; }
QHeaderView::section { background: #edf2fa; color: #405471; border: 0; border-bottom: 1px solid #dbe2ee; padding: 7px; font-weight: 600; }
QLineEdit:disabled, QSpinBox:disabled, QComboBox:disabled { background: #edf0f5; color: #8894a7; }
QToolTip { color: #f4f7ff; background: #233653; border: 0; padding: 6px 9px; }
"""


# Modern desktop surfaces; object names keep the document canvas independent.
STYLE += """
QMainWindow, QDialog { background: #f5f6fb; }
QScrollArea#homeScroll, QWidget#homeContent { background: #f5f6fb; }
QMenuBar { background: #202b47; padding: 3px 12px; }
QMenuBar::item { padding: 7px 12px; }
QFrame#homeHero { border: 1px solid #344c7c; border-radius: 18px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #223556, stop:1 #424d88); }
QFrame#homeHero QLabel#brand { color: #ffffff; font-size: 28px; font-weight: 800; background: transparent; }
QLabel#heroSubtitle { color: #dce4f6; font-size: 13px; background: transparent; }
QPushButton#heroPrimary { background: #ffffff; color: #253b68; border: 1px solid #ffffff; border-radius: 9px; padding: 9px 20px; }
QPushButton#heroPrimary:hover { background: #eef1ff; border-color: #eef1ff; }
QPushButton#heroSecondary { background: #4a5c8b; color: #ffffff; border: 1px solid #6a7ba6; border-radius: 9px; padding: 9px 20px; }
QPushButton#heroSecondary:hover { background: #5b6da0; border-color: #a0aed0; }
QFrame#tile { background: #ffffff; border: 1px solid #e1e5f0; border-radius: 13px; }
QFrame#tile:hover { border: 1px solid #9fa9e6; background: #fdfdff; }
QLabel#tileIcon { background: transparent; border: 0; }
QLabel#section { color: #283650; font-size: 14px; font-weight: 700; background: transparent; }
QLabel#muted { color: #3f4f68; font-size: 12px; background: transparent; }
QPushButton#tileAction { background: #f4f4fc; color: #5145bc; border: 1px solid #eeedf8; border-radius: 8px; padding: 7px 12px; }
QPushButton#tileAction:hover { background: #eae8fc; border-color: #d6d1f7; }
QLabel#homeHint { color: #586780; background: #eceff7; border: 1px solid #e2e6f1; border-radius: 10px; padding: 12px; font-size: 11px; }
QScrollBar:vertical { background: #f1f3f8; width: 10px; margin: 2px; border: 0; }
QScrollBar::handle:vertical { background: #c2cada; border-radius: 3px; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: #9daac1; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QSplitter::handle { background: #e6eaf3; }
QGroupBox { border: 1px solid #dfe4ef; border-radius: 10px; margin-top: 13px; padding: 14px 10px 10px; font-weight: 600; }
QGroupBox::title { subcontrol-origin: margin; subcontrol-position: top left; left: 12px; padding: 0 5px; color: #455575; }
QPushButton#nichePill { background: transparent; color: #e2e8f0; border: 1px solid transparent; border-radius: 10px; padding: 6px 13px; font-size: 11px; font-weight: 600; }
QPushButton#nichePill:hover { background: rgba(255, 255, 255, 0.16); color: #ffffff; }
QPushButton#nichePill[active="true"] { background: #ffffff; color: #1e2e5c; border-color: #ffffff; font-weight: 700; }
QFrame#nicheTrack { background: rgba(15, 23, 42, 0.28); border: 1px solid rgba(255, 255, 255, 0.18); border-radius: 13px; }
QLabel#sectionCaption { color: #52627b; font-size: 11px; font-weight: 800; letter-spacing: 1.0px; background: transparent; }
QPushButton#sectionLinkBtn { background: transparent; color: #364fc7; border: 1px solid transparent; border-radius: 7px; padding: 4px 10px; font-size: 12px; font-weight: 600; }
QPushButton#sectionLinkBtn:hover { background: #eaf0ff; border-color: #d3e0fc; color: #1d4ed8; }
QLabel#dropBadge { color: #4f5f7a; background: #eaf0fb; border: 1px solid #d5e0f4; border-radius: 10px; padding: 3px 10px; font-size: 10px; font-weight: 700; letter-spacing: 0.6px; margin-top: 4px; }
QFrame#recentCard { background: #ffffff; border: 1px solid #e1e5f0; border-radius: 13px; }
QListWidget#recentList { background: transparent; border: 0; outline: 0; }
QListWidget#recentList::item { padding: 8px 10px; border-radius: 8px; margin: 1px 0; }
QPushButton#paletteTriggerBtn { background: #f3f6fb; color: #364766; border: 1px solid #d9e2f0; border-radius: 8px; padding: 5px 11px; font-size: 11px; font-weight: 600; }
QPushButton#paletteTriggerBtn:hover { background: #e8eefb; border-color: #b4c6ea; color: #1d4ed8; }
QComboBox#nicheSelector { background: #eef2fb; color: #243b6b; border: 1px solid #d5dff2; border-radius: 8px; padding: 4px 22px 4px 10px; font-size: 11px; font-weight: 700; }
QFrame#dropzoneCard { background: #f8faff; border: 2px dashed #b9c9e8; border-radius: 14px; }
QFrame#dropzoneCard:hover { background: #eef4ff; border-color: #4f46e5; }
QFrame#playbookCard { background: #ffffff; border: 1px solid #dde3f0; border-left: 4px solid #4f46e5; border-radius: 12px; }
QFrame#playbookCard:hover { border-color: #9fa9e6; border-left: 4px solid #4338ca; background: #fbfcff; }
QFrame#kpiCard { background: #ffffff; border: 1px solid #dce3f0; border-radius: 10px; }
QLabel#kpiValue { color: #1d3668; font-size: 18px; font-weight: 800; background: transparent; }
QLabel#kpiLabel { color: #52627b; font-size: 11px; font-weight: 600; background: transparent; }
QDialog#commandPalette { background: #f5f7fc; }
QLineEdit#paletteInput { background: #ffffff; color: #1e293b; border: 2px solid #4f46e5; border-radius: 10px; padding: 9px 12px; font-size: 13px; }
QListWidget#paletteList { background: #ffffff; border: 1px solid #dce3f0; border-radius: 10px; padding: 4px; }
QListWidget#paletteList::item { padding: 8px 10px; border-radius: 6px; margin: 1px 0; }
QFrame#speechStudioBar { background: #ffffff; border-top: 1px solid #d7e0ef; }
QLabel#speechStudioBadge { background: #e8eefb; color: #1d4ed8; border-radius: 6px; padding: 3px 8px; font-size: 11px; font-weight: 700; }
QLabel#speechProgressLabel { color: #475569; font-size: 11px; font-weight: 600; padding: 0 6px; }
QToolButton#speechPrimaryBtn { background: #2563eb; color: #ffffff; border: 1px solid #2563eb; border-radius: 7px; padding: 4px 10px; font-weight: 600; }
QToolButton#speechPrimaryBtn:hover { background: #1d4ed8; }
QFrame#floatingSelectionBar { background: #1e293b; border: 1px solid #334155; border-radius: 11px; }
QFrame#translationPopover { background: #ffffff; border: 1px solid #cbd5e1; border-radius: 12px; }
QFrame#toastCard { background: #ffffff; border: 1px solid #cbd5e1; border-left: 4px solid #10b981; border-radius: 10px; }
QFrame#toastCard[kind="error"] { border-left: 4px solid #ef4444; }
QFrame#toastCard[kind="info"] { border-left: 4px solid #3b82f6; }
QLabel#toastTitle { font-weight: 700; color: #0f172a; background: transparent; }
QLabel#toastBadge { background: #d1fae5; color: #047857; border-radius: 11px; font-weight: 800; }
QLabel#toastBadge[kind="error"] { background: #fee2e2; color: #b91c1c; }
QLabel#toastBadge[kind="info"] { background: #dbeafe; color: #1d4ed8; }
QToolButton#toastClose { border: 0; background: transparent; color: #64748b; font-size: 16px; }
QPushButton#toastAction { background: #eef2ff; color: #3730a3; border: 1px solid #c7d2fe; border-radius: 7px; padding: 4px 10px; font-weight: 600; }
QPushButton#toastAction:hover { background: #e0e7ff; }
QToolButton#floatingPillBtn { background: transparent; color: #f1f5f9; border: 0; border-radius: 7px; padding: 5px 8px; font-size: 11px; font-weight: 600; }
QToolButton#floatingPillBtn:hover { background: #334155; color: #ffffff; }
QFrame#studioInspector { background: #ffffff; border-left: 1px solid #dce3f0; }
QLabel#inspectorTitle { color: #1e293b; font-size: 13px; font-weight: 800; background: transparent; }
QLabel#inspectorBadge { background: #eef2ff; color: #3730a3; border: 1px solid #c7d2fe; border-radius: 8px; padding: 6px 10px; font-size: 12px; font-weight: 700; }
QFrame#searchResultsPanel { background: #ffffff; border-left: 1px solid #dce3f0; }
QLabel#searchResultsTitle { color: #1e293b; font-size: 12px; font-weight: 700; background: transparent; }
QListWidget#searchResultsList { background: #ffffff; border: 0; outline: 0; padding: 2px; }
QListWidget#searchResultsList::item { padding: 7px 9px; border-radius: 6px; margin: 1px 0; color: #23324b; }
QListWidget#searchResultsList::item:hover { background: #f1f5fc; }
QListWidget#searchResultsList::item:selected { background: #e8efff; color: #174db2; font-weight: 600; }
QFrame#ocrHintBanner { background: #fffbeb; border-bottom: 1px solid #fcd34d; }
QFrame#ocrHintBanner QLabel { color: #92400e; font-weight: 500; background: transparent; }
QFrame#highlighterBar { background: #fefce8; border-bottom: 1px solid #fde047; }
QFrame#highlighterBar QLabel { color: #713f12; font-weight: 600; background: transparent; }
QToolButton#swatchBtn { border: 2px solid transparent; border-radius: 7px; padding: 3px 9px; font-size: 11px; font-weight: 600; color: #1e293b; }
QToolButton#swatchBtn:checked { border: 2px solid #1e293b; }
QFrame#formEditBar { background: #eff6ff; border-bottom: 1px solid #bfdbfe; }
QFrame#formEditBar QLabel { color: #1e3a8a; font-weight: 600; background: transparent; }
QFrame#inlineTextBoxOverlay { background: #ffffff; border: 2px solid #2563eb; border-radius: 8px; }
QFrame#inkDrawBar { background: #fef2f2; border-bottom: 1px solid #fecaca; }
QFrame#inkDrawBar QLabel { color: #991b1b; font-weight: 600; background: transparent; }
"""

DARK_STYLE = """
QMainWindow, QDialog { background: #0f172a; color: #e2e8f0; }
QScrollArea#homeScroll, QWidget#homeContent { background: #0f172a; border: 0; }
QWidget { color: #e2e8f0; }
QMenuBar { background: #0b1220; color: #e2e8f0; padding: 5px 12px; spacing: 3px; border-bottom: 1px solid #1e293b; }
QMenuBar::item { background: transparent; padding: 7px 12px; border-radius: 5px; }
QMenuBar::item:selected, QMenuBar::item:pressed { background: #1e293b; color: #ffffff; }
QMenu { background: #1e293b; color: #e2e8f0; border: 1px solid #334155; padding: 7px; }
QMenu::item { padding: 8px 30px; border-radius: 5px; margin: 1px 0; }
QMenu::item:selected { background: #2563eb; color: #ffffff; }
QMenu::item:disabled { color: #64748b; }
QMenu::separator { height: 1px; background: #334155; margin: 6px 9px; }
QToolBar { background: #151f32; border: 0; border-bottom: 1px solid #24324a; padding: 4px 12px; spacing: 3px; }
QToolBar#quickBar { background: #0f172a; border-bottom: 1px solid #1e293b; padding: 5px 14px; spacing: 4px; }
QToolBar#ribbonBar { background: #151f32; border-bottom: 1px solid #22304a; padding: 4px 10px; spacing: 1px; }
QToolBar#ribbonBar QToolButton { padding: 4px 6px; font-size: 12px; }
QToolBar#ribbonBar::separator { width: 1px; background: #29374f; margin: 4px 3px; }
QToolBar#navigationBar { background: #111a2c; border-bottom: 1px solid #1e293b; padding: 4px 14px; spacing: 6px; }
QToolBar::separator { width: 1px; background: #29374f; margin: 5px 6px; }
QToolButton { background: transparent; color: #cbd5e1; padding: 5px 8px; border: 1px solid transparent; border-radius: 7px; font-size: 12px; font-weight: 500; }
QToolButton:hover { background: #1e293b; color: #60a5fa; }
QToolButton:pressed, QToolButton:checked { background: #1d4ed8; color: #ffffff; }
QToolButton:disabled { color: #475569; }
QToolButton#quickPrimaryBtn { background: #1e3a8a; color: #dbeafe; border: 1px solid #2563eb; border-radius: 8px; padding: 5px 10px 5px 8px; font-weight: 600; }
QToolButton#quickPrimaryBtn:hover { background: #2563eb; color: #ffffff; border-color: #3b82f6; }
QToolButton#capsuleBtn { background: transparent; color: #cbd5e1; padding: 3px 7px; border: 1px solid transparent; border-radius: 6px; font-size: 12px; font-weight: 500; }
QToolButton#capsuleBtn:hover { background: #22314c; color: #93c5fd; }
QToolButton#capsuleBtn:checked { background: #2563eb; border: 1px solid #3b82f6; color: #ffffff; font-weight: 600; }
QToolButton#capsuleBtn:pressed { background: #1d4ed8; color: #ffffff; }
QToolButton#capsuleIconBtn { background: transparent; color: #cbd5e1; padding: 2px; min-width: 22px; min-height: 22px; border: 1px solid transparent; border-radius: 6px; }
QToolButton#capsuleIconBtn:hover { background: #22314c; color: #93c5fd; }
QToolButton#capsuleIconBtn:pressed, QToolButton#capsuleIconBtn:checked { background: #2563eb; border: 1px solid #3b82f6; color: #ffffff; }
QToolButton#capsuleIconBtn:disabled, QToolButton#capsuleBtn:disabled { color: #475569; }
QFrame#workspaceTrack { background: #172236; border: 1px solid #26344d; border-radius: 10px; }
QTabBar#workspaceTabs { background: transparent; }
QTabBar#workspaceTabs::tab { background: transparent; color: #94a3b8; border: 1px solid transparent; border-radius: 7px; margin: 0 1px; padding: 5px 12px; font-size: 12px; font-weight: 600; }
QTabBar#workspaceTabs::tab:hover { background: #22314c; color: #f1f5f9; }
QTabBar#workspaceTabs::tab:selected { background: #253759; color: #93c5fd; border: 1px solid #3b5587; font-weight: 700; }
QLabel#toolbarBrand { color: #60a5fa; font-size: 13px; font-weight: 800; letter-spacing: 0.2px; padding: 0 10px 0 2px; }
QLabel#workspaceCaption { background: #1e293b; color: #93c5fd; border: 1px solid #2d3f5e; border-radius: 6px; font-size: 10px; font-weight: 700; letter-spacing: 0.7px; padding: 3px 9px; margin-right: 4px; }
QPushButton#ribbonCustomizeBtn { background: #1e293b; color: #cbd5e1; border: 1px solid #334155; border-radius: 7px; padding: 4px 10px; font-size: 11px; font-weight: 600; }
QPushButton#ribbonCustomizeBtn:hover { background: #26354d; border-color: #475569; color: #93c5fd; }
QFrame#navCapsule { background: #172236; border: 1px solid #283752; border-radius: 8px; }
QFrame#searchCapsule { background: #172236; border: 1px solid #2c3c57; border-radius: 8px; }
QFrame#capsuleDivider { background: #2d3f5e; max-width: 1px; min-width: 1px; margin: 3px 2px; }
QLineEdit#pageNumberEdit, QFrame#zoomControl { background: #0f172a; border: 1px solid #334155; border-radius: 5px; padding: 1px 4px; font-size: 12px; font-weight: 600; color: #f1f5f9; }
QLineEdit#pageNumberEdit:focus { border: 1px solid #3b82f6; }
QLineEdit#zoomValue { color: #f1f5f9; background: transparent; border: 0; border-radius: 0; padding: 0; margin: 0; font-size: 12px; font-weight: 600; }
QLineEdit#zoomValue:disabled { color: #64748b; }
QLabel#zoomSuffix, QLabel#navMuted { color: #94a3b8; background: transparent; border: 0; padding: 0 2px; margin: 0; font-size: 11px; font-weight: 600; }
QLabel#zoomSuffix:disabled { color: #64748b; }
QLineEdit#navSearchBox { color: #f1f5f9; background: transparent; border: 0; padding: 3px 4px; font-size: 12px; }
QLineEdit#navSearchBox:focus { border: 0; background: transparent; }
QTabWidget::pane { border: 0; }
QTabBar::tab { background: #1e293b; color: #94a3b8; padding: 9px 16px; margin: 5px 3px 0 0; border-top-left-radius: 7px; border-top-right-radius: 7px; }
QTabBar::tab:selected { background: #0f172a; color: #60a5fa; font-weight: 600; }
QTabBar::tab:hover { background: #263449; }
QListWidget, QTreeWidget, QTableWidget { background: #162033; color: #e2e8f0; alternate-background-color: #1b273d; border: 1px solid #293548; border-radius: 6px; outline: 0; selection-background-color: #1d4ed8; selection-color: #ffffff; }
QListWidget::item:selected, QTreeWidget::item:selected, QTableWidget::item:selected { background: #1d4ed8; color: #ffffff; }
QListWidget::item:hover, QTreeWidget::item:hover, QTableWidget::item:hover { background: #22304a; }
QHeaderView::section { background: #1e293b; color: #cbd5e1; border: 0; border-bottom: 1px solid #334155; padding: 7px; font-weight: 600; }
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QPlainTextEdit, QTextEdit { color: #f1f5f9; border: 1px solid #334155; background: #1e293b; border-radius: 6px; padding: 6px 8px; selection-background-color: #2563eb; selection-color: #ffffff; placeholder-text-color: #94a3b8; }
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus, QPlainTextEdit:focus, QTextEdit:focus { border: 2px solid #60a5fa; background: #1e293b; }
QPushButton { background: #2563eb; color: #ffffff; padding: 9px 14px; border: 1px solid #2563eb; border-radius: 7px; font-weight: 600; }
QPushButton:hover { background: #1d4ed8; border-color: #1d4ed8; }
QPushButton:pressed { background: #1e40af; }
QPushButton:disabled { background: #1e293b; border-color: #334155; color: #64748b; }
QPushButton#secondary, QPushButton#tileAction { background: #1e293b; border-color: #334155; color: #93c5fd; }
QPushButton#secondary:hover, QPushButton#tileAction:hover { background: #293548; border-color: #475569; }
QStatusBar { background: #0b1220; color: #94a3b8; border-top: 1px solid #1e293b; padding: 3px 12px; font-size: 11px; }
QStatusBar::item { border: 0; }
QFrame#homeHero { border: 1px solid #334155; border-radius: 18px; background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #0f172a, stop:1 #1e3a8a); }
QFrame#homeHero QLabel#brand { color: #ffffff; font-size: 28px; font-weight: 800; background: transparent; }
QLabel#heroSubtitle { color: #cbd5e1; font-size: 13px; background: transparent; }
QPushButton#heroPrimary { background: #ffffff; color: #0f172a; border: 1px solid #ffffff; border-radius: 9px; padding: 9px 20px; }
QPushButton#heroSecondary { background: #1e3a8a; color: #ffffff; border: 1px solid #3b82f6; border-radius: 9px; padding: 9px 20px; }
QFrame#tile { background: #162033; border: 1px solid #293548; border-radius: 13px; }
QFrame#tile:hover { border: 1px solid #3b82f6; background: #1b273d; }
QLabel#tileIcon { background: transparent; border: 0; }
QLabel#brand { color: #f8fafc; font-size: 26px; font-weight: 800; }
QLabel#section { color: #f1f5f9; font-size: 14px; font-weight: 700; background: transparent; }
QLabel#muted { color: #cbd5e1; font-size: 12px; background: transparent; }
QLabel#homeHint { color: #cbd5e1; background: #162033; border: 1px solid #293548; border-radius: 10px; padding: 12px; font-size: 11px; }
QGroupBox { border: 1px solid #334155; border-radius: 10px; margin-top: 13px; padding: 14px 10px 10px; font-weight: 600; }
QGroupBox::title { subcontrol-origin: margin; subcontrol-position: top left; left: 12px; padding: 0 5px; color: #93c5fd; }
QScrollBar:vertical, QScrollBar:horizontal { background: #0f172a; width: 10px; height: 10px; margin: 2px; border: 0; }
QScrollBar::handle:vertical, QScrollBar::handle:horizontal { background: #334155; border-radius: 3px; min-height: 30px; min-width: 30px; }
QScrollBar::handle:vertical:hover, QScrollBar::handle:horizontal:hover { background: #475569; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical, QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; height: 0; }
QSplitter::handle { background: #1e293b; }
QToolTip { color: #f8fafc; background: #1e293b; border: 1px solid #334155; padding: 6px 9px; }
QPushButton#nichePill { background: transparent; color: #cbd5e1; border: 1px solid transparent; border-radius: 10px; padding: 6px 13px; font-size: 11px; font-weight: 600; }
QPushButton#nichePill:hover { background: rgba(255, 255, 255, 0.12); color: #ffffff; }
QPushButton#nichePill[active="true"] { background: #3b82f6; color: #ffffff; border-color: #60a5fa; font-weight: 700; }
QFrame#nicheTrack { background: rgba(15, 23, 42, 0.45); border: 1px solid rgba(148, 163, 184, 0.22); border-radius: 13px; }
QLabel#sectionCaption { color: #94a3b8; font-size: 11px; font-weight: 800; letter-spacing: 1.0px; background: transparent; }
QPushButton#sectionLinkBtn { background: transparent; color: #93c5fd; border: 1px solid transparent; border-radius: 7px; padding: 4px 10px; font-size: 12px; font-weight: 600; }
QPushButton#sectionLinkBtn:hover { background: #1e293b; border-color: #334155; color: #ffffff; }
QLabel#dropBadge { color: #93c5fd; background: #17253e; border: 1px solid #283c60; border-radius: 10px; padding: 3px 10px; font-size: 10px; font-weight: 700; letter-spacing: 0.6px; margin-top: 4px; }
QFrame#recentCard { background: #162033; border: 1px solid #293548; border-radius: 13px; }
QListWidget#recentList { background: transparent; border: 0; outline: 0; }
QListWidget#recentList::item { padding: 8px 10px; border-radius: 8px; margin: 1px 0; }
QPushButton#paletteTriggerBtn { background: #172236; color: #cbd5e1; border: 1px solid #2b3c59; border-radius: 8px; padding: 5px 11px; font-size: 11px; font-weight: 600; }
QPushButton#paletteTriggerBtn:hover { background: #22314c; border-color: #3b82f6; color: #ffffff; }
QComboBox#nicheSelector { background: #172236; color: #93c5fd; border: 1px solid #2d4061; border-radius: 8px; padding: 4px 22px 4px 10px; font-size: 11px; font-weight: 700; }
QFrame#dropzoneCard { background: #131d31; border: 2px dashed #334a73; border-radius: 14px; }
QFrame#dropzoneCard:hover { background: #18253d; border-color: #60a5fa; }
QFrame#playbookCard { background: #162033; border: 1px solid #293548; border-left: 4px solid #3b82f6; border-radius: 12px; }
QFrame#playbookCard:hover { border-color: #3b82f6; border-left: 4px solid #60a5fa; background: #1b273d; }
QFrame#kpiCard { background: #162033; border: 1px solid #293548; border-radius: 10px; }
QLabel#kpiValue { color: #93c5fd; font-size: 18px; font-weight: 800; background: transparent; }
QLabel#kpiLabel { color: #94a3b8; font-size: 11px; font-weight: 600; background: transparent; }
QDialog#commandPalette { background: #0f172a; }
QLineEdit#paletteInput { background: #162033; color: #f8fafc; border: 2px solid #3b82f6; border-radius: 10px; padding: 9px 12px; font-size: 13px; }
QListWidget#paletteList { background: #162033; border: 1px solid #293548; border-radius: 10px; padding: 4px; }
QListWidget#paletteList::item { padding: 8px 10px; border-radius: 6px; margin: 1px 0; }
QFrame#speechStudioBar { background: #151f32; border-top: 1px solid #293548; }
QLabel#speechStudioBadge { background: #1e3a8a; color: #93c5fd; border-radius: 6px; padding: 3px 8px; font-size: 11px; font-weight: 700; }
QLabel#speechProgressLabel { color: #cbd5e1; font-size: 11px; font-weight: 600; padding: 0 6px; }
QToolButton#speechPrimaryBtn { background: #2563eb; color: #ffffff; border: 1px solid #3b82f6; border-radius: 7px; padding: 4px 10px; font-weight: 600; }
QToolButton#speechPrimaryBtn:hover { background: #1d4ed8; }
QFrame#floatingSelectionBar { background: #0b1220; border: 1px solid #3b82f6; border-radius: 11px; }
QFrame#translationPopover { background: #0f172a; border: 1px solid #3b82f6; border-radius: 12px; }
QFrame#toastCard { background: #111a2e; border: 1px solid #2b3c59; border-left: 4px solid #10b981; border-radius: 10px; }
QFrame#toastCard[kind="error"] { border-left: 4px solid #ef4444; }
QFrame#toastCard[kind="info"] { border-left: 4px solid #3b82f6; }
QLabel#toastTitle { font-weight: 700; color: #f8fafc; background: transparent; }
QLabel#toastBadge { background: #064e3b; color: #6ee7b7; border-radius: 11px; font-weight: 800; }
QLabel#toastBadge[kind="error"] { background: #7f1d1d; color: #fecaca; }
QLabel#toastBadge[kind="info"] { background: #1e3a8a; color: #bfdbfe; }
QToolButton#toastClose { border: 0; background: transparent; color: #94a3b8; font-size: 16px; }
QPushButton#toastAction { background: #1e3a8a; color: #dbeafe; border: 1px solid #3b82f6; border-radius: 7px; padding: 4px 10px; font-weight: 600; }
QPushButton#toastAction:hover { background: #2563eb; }
QToolButton#floatingPillBtn { background: transparent; color: #e2e8f0; border: 0; border-radius: 7px; padding: 5px 8px; font-size: 11px; font-weight: 600; }
QToolButton#floatingPillBtn:hover { background: #1e3a8a; color: #ffffff; }
QFrame#studioInspector { background: #111a2c; border-left: 1px solid #24324a; }
QLabel#inspectorTitle { color: #f8fafc; font-size: 13px; font-weight: 800; background: transparent; }
QLabel#inspectorBadge { background: #1e3a8a; color: #dbeafe; border: 1px solid #3b82f6; border-radius: 8px; padding: 6px 10px; font-size: 12px; font-weight: 700; }
QFrame#searchResultsPanel { background: #111a2c; border-left: 1px solid #24324a; }
QLabel#searchResultsTitle { color: #f8fafc; font-size: 12px; font-weight: 700; background: transparent; }
QListWidget#searchResultsList { background: #111a2c; border: 0; outline: 0; padding: 2px; }
QListWidget#searchResultsList::item { padding: 7px 9px; border-radius: 6px; margin: 1px 0; color: #e2e8f0; }
QListWidget#searchResultsList::item:hover { background: #1e293b; }
QListWidget#searchResultsList::item:selected { background: #1d4ed8; color: #ffffff; font-weight: 600; }
QFrame#ocrHintBanner { background: #3b2a09; border-bottom: 1px solid #92400e; }
QFrame#ocrHintBanner QLabel { color: #fde68a; font-weight: 500; background: transparent; }
QFrame#highlighterBar { background: #2e2508; border-bottom: 1px solid #a16207; }
QFrame#highlighterBar QLabel { color: #fef08a; font-weight: 600; background: transparent; }
QToolButton#swatchBtn { border: 2px solid transparent; border-radius: 7px; padding: 3px 9px; font-size: 11px; font-weight: 600; color: #0f172a; }
QToolButton#swatchBtn:checked { border: 2px solid #f8fafc; }
QFrame#formEditBar { background: #172554; border-bottom: 1px solid #2563eb; }
QFrame#formEditBar QLabel { color: #dbeafe; font-weight: 600; background: transparent; }
QFrame#inlineTextBoxOverlay { background: #162033; border: 2px solid #60a5fa; border-radius: 8px; }
QFrame#inkDrawBar { background: #2a1215; border-bottom: 1px solid #991b1b; }
QFrame#inkDrawBar QLabel { color: #fecaca; font-weight: 600; background: transparent; }
"""

_PATHS = {
    "file": '<path d="M13 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V10Z"/><path d="M13 3v7h7M8 14h8M8 17h5"/>',
    "folder": '<path d="M3 7V5a1 1 0 0 1 1-1h5l2 3h9a1 1 0 0 1 1 1v11H3Z"/><path d="M3 10h18"/>',
    "home": '<path d="m3 10 9-7 9 7M5 9v12h5v-7h4v7h5V9"/>',
    "undo": '<path d="m8 5-5 5 5 5M3 10h11a6 6 0 0 1 0 12" transform="translate(0 -2)"/>',
    "redo": '<path d="m16 5 5 5-5 5M21 10H10a6 6 0 0 0 0 12" transform="translate(0 -2)"/>',
    "save": '<path d="M4 3h13l4 4v14H3V3ZM7 3v6h10V3M7 21v-8h10v8"/>',
    "copy": '<rect x="8" y="8" width="13" height="13" rx="2"/><path d="M16 8V3H3v13h5"/>',
    "cut": '<circle cx="6" cy="6" r="3"/><circle cx="6" cy="18" r="3"/><path d="m8.5 7.5 12 13m-12-4 12-13"/>',
    "paste": '<rect x="7" y="3" width="10" height="4" rx="1"/><path d="M7 5H4v16h16V5h-3M8 12h8M8 16h6"/>',
    "search": '<circle cx="10" cy="10" r="6.5"/><path d="m15 15 6 6"/>',
    "shield": '<path d="m12 2 9 4v6c0 5-9 10-9 10S3 17 3 12V6Z"/><path d="m8 12 3 3 5-6"/>',
    "lock": '<rect x="5" y="10" width="14" height="11" rx="2"/><path d="M8 10V6a4 4 0 0 1 8 0v4M12 14v3"/>',
    "pages": '<rect x="7" y="3" width="14" height="16" rx="2"/><path d="M3 7v14h14M11 8h6M11 12h6"/>',
    "text": '<path d="M4 5h16M12 5v16M8 21h8M4 5v3M20 5v3"/>',
    "edit": '<path d="m4 16 12-12 4 4L8 20l-5 1ZM14 6l4 4"/>',
    "note": '<path d="M3 3h18v13l-5 5H3ZM16 21v-5h5M7 8h10M7 12h7"/>',
    "highlight": '<path d="m5 15 9-11 6 5-9 11ZM3 21h16M6 14l6 5"/>',
    "underline": '<path d="M6 3v8a6 6 0 0 0 12 0V3M4 21h16"/>',
    "strikeout": '<path d="M17 5c-3-3-10-2-10 2 0 2 2 3 5 4M7 18c3 3 10 2 10-2M3 12h18"/>',
    "redact": '<rect x="3" y="5" width="18" height="6" rx="1" fill="currentColor" stroke="none"/><path d="M3 16h18M3 20h11"/>',
    "image": '<rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="8" cy="8" r="2"/><path d="m3 17 5-5 4 4 4-6 5 7"/>',
    "merge": '<path d="M5 3v5l7 6 7-6V3M12 14v7m-4-4 4 4 4-4"/>',
    "split": '<path d="M12 21v-8L5 7V3m7 10 7-6V3M2 6l3-3 3 3m8 0 3-3 3 3"/>',
    "export": '<path d="M4 14v7h16v-7M12 3v13m-5-5 5 5 5-5"/>',
    "print": '<path d="M6 8V3h12v5M6 17H3V8h18v9h-3M6 14h12v7H6Z"/><path d="M17 11h1"/>',
    "trash": '<path d="M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7M14 10v7"/>',
    "rotate": '<path d="M20 10a8 8 0 1 0-2 8M20 3v7h-7"/>',
    "sort": '<path d="M7 3v18m-4-4 4 4 4-4M13 5h8M13 10h6M13 15h4"/>',
    "move": '<path d="M12 2v20M2 12h20M8 6l4-4 4 4M8 18l4 4 4-4M6 8l-4 4 4 4M18 8l4 4-4 4"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "minus": '<path d="M5 12h14"/>',
    "left": '<path d="m14 5-7 7 7 7"/>',
    "right": '<path d="m10 5 7 7-7 7"/>',
    "fit": '<path d="M8 4H3v16h5M16 4h5v16h-5M7 12h10m-7-3-3 3 3 3m4-6 3 3-3 3"/>',
    "info": '<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7v1"/>',
    "compare": '<path d="M3 3h7v18H3ZM14 3h7v18h-7M6 8h1M6 12h1M17 8h1M17 16h1"/>',
    "number": '<path d="m9 3-4 18M18 3l-4 18M3 9h18M2 15h18"/>',
    "clean": '<path d="m4 17 9-13 8 6-8 11H8ZM8 12l9 6M13 21h8"/>',
    "close": '<path d="m6 6 12 12M6 18 18 6"/>',
    "link": '<path d="m10 14 4-4M8 16l-1 1a4 4 0 0 1-6-6l5-5a4 4 0 0 1 6 0m0 12a4 4 0 0 0 6 0l5-5a4 4 0 0 0-6-6l-1 1" transform="translate(0 0) scale(.95)"/>',
    "grid": '<rect x="3" y="3" width="7.5" height="7.5" rx="2"/><rect x="13.5" y="3" width="7.5" height="7.5" rx="2"/><rect x="3" y="13.5" width="7.5" height="7.5" rx="2"/><rect x="13.5" y="13.5" width="7.5" height="7.5" rx="2"/>',
    "crop": '<path d="M6 2v14a2 2 0 0 0 2 2h14M18 22V8a2 2 0 0 0-2-2H2"/>',
    "sparkles": '<path d="m12 3 1.8 4.8L18.5 9.5l-4.7 1.7L12 16l-1.8-4.8L5.5 9.5l4.7-1.7ZM19 15l.9 2.1L22 18l-2.1.9L19 21l-.9-2.1L16 18l2.1-.9Z"/>',
    "ai_scan": '<circle cx="10.5" cy="10.5" r="6.5"/><path d="m15.5 15.5 5 5M10.5 7.2v6.6M7.2 10.5h6.6"/>',
    "compress": '<path d="M4 14h6v6M20 10h-6V4M14 10l6.5-6.5M3.5 20.5 10 14"/>',
    "file_plus": '<path d="M13 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V10Z"/><path d="M13 3v7h7M12 12v6M9 15h6"/>',
    "text_block": '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M7 9h10M7 13h10M7 17h6"/>',
    "shapes": '<rect x="3" y="4" width="10" height="10" rx="2"/><circle cx="15" cy="15" r="6"/>',
    "bookmark": '<path d="M6 3h12a1 1 0 0 1 1 1v17l-7-4-7 4V4a1 1 0 0 1 1-1Z"/>',
    "check_badge": '<circle cx="12" cy="12" r="9"/><path d="m8.5 12 2.5 2.5 5-5"/>',
    "split_pane": '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M12 4v16"/>',
    "bolt": '<path d="M13 2 4 14h7l-1 8 9-12h-7Z"/>',
    "scan": '<path d="M3 7V4h3M18 4h3v3M3 17v3h3M18 20h3v-3M4 12h16"/>',
    "hand": '<path d="M8 13V6a1.5 1.5 0 0 1 3 0v5m0-6.5a1.5 1.5 0 0 1 3 0V11m0-5a1.5 1.5 0 0 1 3 0v6.5m0-4a1.5 1.5 0 0 1 3 0V15a6 6 0 0 1-6 6h-2a6 6 0 0 1-5-2.7L4.8 14a1.5 1.5 0 0 1 2.4-1.8L8 13Z"/>',
    "sidebar": '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M9 4v16"/>',
    "fit_page": '<path d="M4 9V4h5M15 4h5v5M4 15v5h5M15 20h5v-5"/>',
    "moon": '<path d="M20 14.5A8.5 8.5 0 1 1 9.5 4a6.8 6.8 0 0 0 10.5 10.5Z"/>',
    "sun": '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
    "form": '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M7 9h10M7 14h6"/>',
    "command": '<path d="M18 3a3 3 0 0 0-3 3v12a3 3 0 0 0 3 3 3 3 0 0 0 3-3 3 3 0 0 0-3-3H6a3 3 0 0 0-3 3 3 3 0 0 0 3 3 3 3 0 0 0 3-3V6a3 3 0 0 0-3-3 3 3 0 0 0-3 3 3 3 0 0 0 3 3h12a3 3 0 0 0 3-3 3 3 0 0 0-3-3Z"/>',
    "workflow": '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/><path d="M10 6.5h4a2 2 0 0 1 2 2V14M6.5 10v5.5a2 2 0 0 0 2 2H14"/>',
    "scale": '<path d="M12 3v18M6 21h12M4 7h16M7 7l-3 7h6Zm10 0-3 7h6Z"/>',
    "graduation": '<path d="m2 10 10-5 10 5-10 5Z"/><path d="M6 12v5c0 2 3 4 6 4s6-2 6-4v-5M22 10v6"/>',
    "compass": '<circle cx="12" cy="5" r="2"/><path d="M12 7v2M9 9l-5 12M15 9l5 12M7 15h10"/>',
    "headphones": '<path d="M4 14v-2a8 8 0 0 1 16 0v2"/><rect x="3" y="14" width="4" height="6" rx="1.5"/><rect x="17" y="14" width="4" height="6" rx="1.5"/>',
    "translate": '<path d="M4 7h8M8 5v2M5.5 7c0 3.5 2 6 4.5 7M10 7c-.8 2.8-2.4 5-4.5 6.5M14 20l3-8 3 8M15 17.5h4"/>',
    "globe": '<circle cx="12" cy="12" r="9"/><ellipse cx="12" cy="12" rx="4" ry="9"/><path d="M3 12h18"/>',
    "table": '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9h18M3 14.5h18M9 4v16M15 4v16"/>',
    "folder_sync": '<path d="M3 7V5a1 1 0 0 1 1-1h5l2 3h9a1 1 0 0 1 1 1v3"/><path d="M3 7v12h9M19 14a4 4 0 1 0 1 5.5M22 12v3h-3"/>',
    "briefcase": '<rect x="3" y="7" width="18" height="13" rx="2"/><path d="M8 7V5a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2M3 12h18"/>',
    "signature": '<path d="M3 18h18M5 14c1.5-4 3-6 4-2 .8 3 1.8 3 3-1 1-3 2-2 3 1 .8 2 2 1 3-1"/>',
    "stamp": '<path d="M5 17h14v3H5ZM9 17v-3.5l1.5-2.5a3 3 0 1 1 3 0L15 14v3"/>',
    "ruler": '<path d="M4 7h16v5H9v9H4Z"/><path d="M9 7v2.5M13 7v2.5M17 7v2.5M4 15.5h2.5"/>',
    "play": '<path d="m7 5 12 7-12 7Z"/>',
    "pause": '<rect x="6" y="5" width="4" height="14" rx="1"/><rect x="14" y="5" width="4" height="14" rx="1"/>',
    "stop": '<rect x="6" y="6" width="12" height="12" rx="1.5"/>',
    "volume": '<path d="M4 10h4l5-4v12l-5-4H4Z"/><path d="M17 9a4.5 4.5 0 0 1 0 6M19.5 6.5a8 8 0 0 1 0 11"/>',
    "sliders": '<path d="M4 7h16M4 12h16M4 17h16"/><circle cx="9" cy="7" r="2"/><circle cx="15" cy="12" r="2"/><circle cx="10" cy="17" r="2"/>',
    "award": '<circle cx="12" cy="9" r="5.5"/><path d="m9 14-1 7 4-2 4 2-1-7"/>',
    "star": '<polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/>',
    "keyboard": '<rect x="2.5" y="6" width="19" height="12" rx="2"/><path d="M6 10h1M10 10h1M14 10h1M18 10h0M8 14h8"/>',
    "wrench": '<path d="M14.7 6.3a4.5 4.5 0 0 0-5.4 5.4L4 17l3 3 5.3-5.3a4.5 4.5 0 0 0 5.4-5.4l-2.5 2.5-2.5-2.5Z"/>',
    "eye": '<path d="M2.5 12S6 6.5 12 6.5 21.5 12 21.5 12 18 17.5 12 17.5 2.5 12 2.5 12Z"/><circle cx="12" cy="12" r="2.5"/>',
    "paperclip": '<path d="m17 11-6.5 6.5a3.5 3.5 0 0 1-5-5l7.5-7.5a2.2 2.2 0 1 1 3.1 3.1l-7.5 7.5a1 1 0 0 1-1.4-1.4l6-6"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3.5 2"/>',
    "rotate_cw": '<path d="M20 11a8 8 0 1 0-2.3 5.6M20 4v7h-7"/>',
    "rotate_ccw": '<path d="M4 11a8 8 0 1 1 2.3 5.6M4 4v7h7"/>',
    "database": '<ellipse cx="12" cy="6" rx="8" ry="3"/><path d="M4 6v12c0 1.7 3.6 3 8 3s8-1.3 8-3V6M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/>',
    "help_circle": '<circle cx="12" cy="12" r="9"/><path d="M9.5 9.5a2.5 2.5 0 0 1 5 .5c0 1.8-2.5 2.2-2.5 4M12 17.5v.5"/>',
    "layers": '<path d="m12 3 9 4.5-9 4.5-9-4.5ZM3 12l9 4.5 9-4.5M3 16.5 12 21l9-4.5"/>',
}

_ICON_PALETTE: dict[str, tuple[str, str]] = {
    # Files & Folders
    "file": ("#2563eb", "#60a5fa"),
    "file_plus": ("#2563eb", "#60a5fa"),
    "folder": ("#d97706", "#fbbf24"),
    "home": ("#4f46e5", "#818cf8"),
    "clock": ("#6366f1", "#a5b4fc"),
    "save": ("#1d4ed8", "#60a5fa"),
    "export": ("#0d9488", "#2dd4bf"),
    "print": ("#0284c7", "#38bdf8"),
    "close": ("#dc2626", "#f87171"),
    # Edit & Text
    "undo": ("#0284c7", "#38bdf8"),
    "redo": ("#0284c7", "#38bdf8"),
    "copy": ("#2563eb", "#60a5fa"),
    "cut": ("#ea580c", "#fb923c"),
    "paste": ("#0d9488", "#2dd4bf"),
    "text": ("#7c3aed", "#a78bfa"),
    "text_block": ("#7c3aed", "#a78bfa"),
    "edit": ("#6d28d9", "#c4b5fd"),
    "bookmark": ("#d97706", "#fbbf24"),
    "trash": ("#dc2626", "#f87171"),
    "sliders": ("#0891b2", "#22d3ee"),
    # Pages & Layout
    "grid": ("#4f46e5", "#818cf8"),
    "pages": ("#059669", "#34d399"),
    "plus": ("#16a34a", "#4ade80"),
    "minus": ("#64748b", "#94a3b8"),
    "merge": ("#4f46e5", "#818cf8"),
    "split": ("#ea580c", "#fb923c"),
    "move": ("#2563eb", "#60a5fa"),
    "sort": ("#0891b2", "#22d3ee"),
    "rotate": ("#0d9488", "#2dd4bf"),
    "rotate_cw": ("#0d9488", "#2dd4bf"),
    "rotate_ccw": ("#0284c7", "#38bdf8"),
    "number": ("#7c3aed", "#a78bfa"),
    "crop": ("#d97706", "#fbbf24"),
    "layers": ("#4f46e5", "#818cf8"),
    # Forms, Signatures & Annotations
    "form": ("#1d4ed8", "#60a5fa"),
    "signature": ("#059669", "#34d399"),
    "stamp": ("#e11d48", "#fb7185"),
    "shapes": ("#9333ea", "#c084fc"),
    "ruler": ("#0f766e", "#2dd4bf"),
    "note": ("#d97706", "#fbbf24"),
    "image": ("#16a34a", "#4ade80"),
    "highlight": ("#ca8a04", "#facc15"),
    "underline": ("#2563eb", "#60a5fa"),
    "strikeout": ("#e11d48", "#fb7185"),
    "paperclip": ("#0d9488", "#2dd4bf"),
    "link": ("#2563eb", "#60a5fa"),
    # Review, AI, Security & Tools
    "shield": ("#059669", "#34d399"),
    "lock": ("#d97706", "#fbbf24"),
    "redact": ("#dc2626", "#f87171"),
    "clean": ("#0d9488", "#2dd4bf"),
    "compress": ("#0891b2", "#22d3ee"),
    "check_badge": ("#16a34a", "#4ade80"),
    "sparkles": ("#7c3aed", "#c084fc"),
    "ai_scan": ("#9333ea", "#e879f9"),
    "briefcase": ("#b45309", "#fbbf24"),
    "translate": ("#0284c7", "#38bdf8"),
    "globe": ("#0284c7", "#38bdf8"),
    "table": ("#15803d", "#4ade80"),
    "folder_sync": ("#4f46e5", "#818cf8"),
    "info": ("#0284c7", "#38bdf8"),
    "search": ("#2563eb", "#60a5fa"),
    "compare": ("#4338ca", "#818cf8"),
    "command": ("#4f46e5", "#818cf8"),
    "workflow": ("#7c3aed", "#a78bfa"),
    "database": ("#0d9488", "#2dd4bf"),
    "award": ("#d97706", "#fbbf24"),
    "bolt": ("#ea580c", "#fb923c"),
    "scan": ("#0f766e", "#2dd4bf"),
    "scale": ("#4f46e5", "#818cf8"),
    "graduation": ("#7c3aed", "#a78bfa"),
    "compass": ("#0d9488", "#2dd4bf"),
    "star": ("#d97706", "#fbbf24"),
    # View, Speech & Help
    "split_pane": ("#2563eb", "#60a5fa"),
    "sidebar": ("#4f46e5", "#818cf8"),
    "hand": ("#d97706", "#fbbf24"),
    "fit": ("#0d9488", "#2dd4bf"),
    "fit_page": ("#0d9488", "#2dd4bf"),
    "moon": ("#4f46e5", "#a5b4fc"),
    "sun": ("#d97706", "#fbbf24"),
    "eye": ("#0284c7", "#38bdf8"),
    "play": ("#16a34a", "#4ade80"),
    "pause": ("#d97706", "#fbbf24"),
    "stop": ("#dc2626", "#f87171"),
    "volume": ("#ea580c", "#fb923c"),
    "headphones": ("#ea580c", "#fb923c"),
    "left": ("#2563eb", "#60a5fa"),
    "right": ("#2563eb", "#60a5fa"),
    "help_circle": ("#2563eb", "#60a5fa"),
    "keyboard": ("#4f46e5", "#818cf8"),
    "wrench": ("#d97706", "#fbbf24"),
}

_LANGUAGE_BADGES: dict[str, tuple[str, str, str]] = {
    "tr": ("TR", "#dc2626", "#f87171"),
    "en": ("EN", "#2563eb", "#60a5fa"),
    "fr": ("FR", "#4f46e5", "#818cf8"),
    "es": ("ES", "#d97706", "#fbbf24"),
    "zh-CN": ("ZH", "#e11d48", "#fb7185"),
    "ja": ("JA", "#be123c", "#fda4af"),
    "pt": ("PT", "#059669", "#34d399"),
    "ar": ("AR", "#0d9488", "#2dd4bf"),
}
_COMMANDS = {
    "open_file": "folder", "merge_files": "merge", "split_document": "split",
    "create_from_images": "image", "undo_edit": "undo", "redo_edit": "redo",
    "copy_selection": "copy", "cut_selection": "cut", "paste_clipboard": "paste",
    "select_all_page": "text", "replace_selection": "edit", "remove_selection": "trash",
    "edit_word": "edit", "delete_word": "trash", "insert_text_box": "text",
    "highlight_selection": "highlight", "underline_selection": "underline",
    "strikeout_selection": "strikeout", "insert_image": "image",
    "insert_blank": "plus", "insert_from_pdf": "pages", "delete_selected": "trash",
    "duplicate_selected": "copy", "move_selected": "move", "save_reordered": "sort",
    "rotate_selected": "rotate", "export_selected_pages": "export", "extract_selected": "export",
    "audit_active": "shield", "inspect_active": "info", "batch_search": "search",
    "compare_two": "compare", "find_text": "search", "show_metadata": "info",
    "protect": "lock", "redact_selection": "redact", "clear_metadata": "clean",
    "optimize_document": "clean", "export_txt": "text", "export_png": "image",
    "print_file": "print", "fit_width": "fit", "prev_match": "left", "next_match": "right",
    "insert_note": "note", "watermark_document": "edit", "number_document": "number",
    "save_notice": "save", "save_as": "export", "close_current_tab": "close",
    "copy": "copy", "copy_rich": "copy", "export_selection": "export", "edit": "edit",
    "highlight": "highlight", "strikeout": "strikeout", "replacement_note": "note",
    "comment": "note", "bookmark": "note", "link": "link", "smart_fix": "clean",
    "spellcheck": "text", "translate": "text", "source_check": "search", "delete": "trash",
    "organize_pages_dialog": "grid", "page_engineering_dialog": "crop",
    "ai_assistant_dialog": "sparkles", "ai_trace_dialog": "ai_scan",
    "highlight_ai": "highlight", "highlight_ai_traces": "highlight",
    "compress_pdf_dialog": "compress", "security_center_dialog": "lock",
    "sanitize_document_dialog": "shield", "create_pdf_dialog": "file_plus",
    "edit_text_block": "text_block", "edit_block": "text_block", "add_vector_shape": "shapes",
    "auto_redact_pii_dialog": "redact", "preflight_pdfa_dialog": "check_badge",
    "edit_bookmarks_dialog": "bookmark", "bates_headers_dialog": "number",
    "batch_forms_dialog": "form", "toggle_split_view": "split_pane",
    "show_tool_center": "grid", "show_action_wizard": "bolt",
    "ocr_document": "scan", "fit_page": "fit_page",
    "toggle_hand_mode": "hand", "toggle_sidebar": "sidebar",
    "toggle_dark_theme": "moon",
    "show_command_palette": "command", "command_palette": "command",
    "open_playbook_dialog": "workflow", "playbook": "workflow",
    "niche_legal": "scale", "niche_academic": "graduation", "niche_technical": "compass",
    "audiobook": "headphones", "export_audiobook_dialog": "headphones", "toggle_speech_bar": "headphones",
    "translate": "translate", "translate_selection": "translate",
    "document_translator_dialog": "translate", "bilingual_translate_dialog": "translate",
    "case_room_dialog": "briefcase", "audio_briefing_dialog": "volume",
    "table_extractor_dialog": "table", "watch_folder_dialog": "folder_sync",
    "citation_dialog": "bookmark", "citation": "bookmark", "quote": "copy",
    "copy_selection_as_quote": "copy", "workspaces_dialog": "layers", "workspaces": "layers",
    "show_preferences": "sliders", "show_license": "award", "show_certificates": "award",
    "show_catalog": "database", "show_help": "help_circle",
    "toggle_fullscreen": "fit_page", "toggle_inspector_panel": "sidebar",
    "area_measure_dialog": "ruler", "auto_detect_forms_dialog": "form", "fill_pdf_form": "form",
    "pause_reading": "pause", "prev_speech_sentence": "left",
    "next_speech_sentence": "right", "stop_reading": "stop", "read_aloud": "play",
    "rotate_pages": "rotate",
}
_CACHE = {}
_DARK_MODE = False


def set_icon_theme(dark: bool):
    global _DARK_MODE
    _DARK_MODE = bool(dark)
    set_section_icon_theme(_DARK_MODE)


def _icon_ratios():
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    screen = app.primaryScreen() if app is not None else None
    if screen is not None and screen.devicePixelRatio() > 2.0:
        return (1, 2, 3)
    return (1, 2)


def command_icon(command, *, color=None):
    if color is None and command in {"folder", "open_file"}:
        return section_icon("folder")
    name = _COMMANDS.get(command, command)
    if name not in _PATHS:
        name = "file"
    if color is None:
        light_c, dark_c = _ICON_PALETTE.get(name, ("#2563eb", "#60a5fa"))
        normal_color = dark_c if _DARK_MODE else light_c
        use_backdrop = True
    else:
        normal_color = color
        use_backdrop = False
    disabled_color = "#475569" if _DARK_MODE else "#b1bdce"
    ratios = _icon_ratios()
    cache_key = (name, normal_color, disabled_color, use_backdrop, _DARK_MODE, ratios)
    if cache_key not in _CACHE:
        icon = QIcon()
        for mode, stroke in ((QIcon.Mode.Normal, normal_color), (QIcon.Mode.Disabled, disabled_color)):
            if use_backdrop:
                if mode == QIcon.Mode.Normal:
                    bg_op = "0.18" if _DARK_MODE else "0.12"
                    bd_op = "0.34" if _DARK_MODE else "0.22"
                else:
                    bg_op = "0.08" if _DARK_MODE else "0.07"
                    bd_op = "0.18" if _DARK_MODE else "0.14"
                body = (
                    f'<rect x="0.8" y="0.8" width="22.4" height="22.4" rx="6" '
                    f'fill="{stroke}" fill-opacity="{bg_op}" stroke="{stroke}" '
                    f'stroke-opacity="{bd_op}" stroke-width="0.9"/>'
                    f'<g transform="translate(2.4 2.4) scale(0.8)" fill="none" '
                    f'stroke="{stroke}" color="{stroke}" stroke-width="2.0" '
                    f'stroke-linecap="round" stroke-linejoin="round">{_PATHS[name]}</g>'
                )
            else:
                body = _PATHS[name]
            svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" '
                   f'viewBox="0 0 24 24" fill="none" stroke="{stroke}" color="{stroke}" '
                   f'stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round">'
                   + body + '</svg>')
            renderer = QSvgRenderer(QByteArray(svg.encode()))
            for ratio in ratios:
                pixmap = QPixmap(24 * ratio, 24 * ratio)
                pixmap.fill(Qt.GlobalColor.transparent)
                painter = QPainter(pixmap)
                renderer.render(painter)
                painter.end()
                pixmap.setDevicePixelRatio(ratio)
                icon.addPixmap(pixmap, mode)
        _CACHE[cache_key] = icon
    return _CACHE[cache_key]


def contrast_ratio(fg_hex: str, bg_hex: str) -> float:
    """Return WCAG 2.1 contrast ratio between two #RRGGBB hex colors (1.0–21.0)."""
    def _lum(hx: str) -> float:
        s = hx.lstrip('#')
        r, g, b = (int(s[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
        vals = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in (r, g, b)]
        return 0.2126 * vals[0] + 0.7152 * vals[1] + 0.0722 * vals[2]

    l1, l2 = _lum(fg_hex), _lum(bg_hex)
    hi, lo = max(l1, l2), min(l1, l2)
    return round((hi + 0.05) / (lo + 0.05), 2)


def language_badge_icon(code: str) -> QIcon:
    """Return a crisp colorful rounded badge icon for UI language actions."""
    if code == "system" or code not in _LANGUAGE_BADGES:
        return command_icon("globe")
    label, light_c, dark_c = _LANGUAGE_BADGES[code]
    color = dark_c if _DARK_MODE else light_c
    bg_op = "0.20" if _DARK_MODE else "0.13"
    bd_op = "0.42" if _DARK_MODE else "0.28"
    ratios = _icon_ratios()
    cache_key = ("_lang_badge", code, color, _DARK_MODE, ratios)
    if cache_key not in _CACHE:
        svg = (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24">'
            f'<rect x="1.5" y="3" width="21" height="18" rx="5.5" fill="{color}" '
            f'fill-opacity="{bg_op}" stroke="{color}" stroke-opacity="{bd_op}" stroke-width="1.1"/>'
            f'<text x="12" y="15.3" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" '
            f'font-size="9.4" font-weight="800" fill="{color}">{label}</text></svg>'
        )
        renderer = QSvgRenderer(QByteArray(svg.encode()))
        icon = QIcon()
        for ratio in ratios:
            pixmap = QPixmap(24 * ratio, 24 * ratio)
            pixmap.fill(Qt.GlobalColor.transparent)
            painter = QPainter(pixmap)
            renderer.render(painter)
            painter.end()
            pixmap.setDevicePixelRatio(ratio)
            icon.addPixmap(pixmap)
        _CACHE[cache_key] = icon
    return _CACHE[cache_key]


def is_dark_parent(parent) -> bool:
    """Return True if parent (or a nearby ancestor) has dark_mode enabled."""
    node = parent
    for _ in range(4):
        if node is None:
            return False
        if bool(getattr(node, "dark_mode", False)):
            return True
        getter = getattr(node, "parentWidget", None)
        node = getter() if callable(getter) else getattr(node, "parent", None)
        if callable(node):
            node = None
    return False


def dialog_stylesheet(parent, *, extra_light: str = "", extra_dark: str = "") -> str:
    """Return cohesive STYLE or DARK_STYLE for secondary dialogs matching parent theme."""
    if is_dark_parent(parent):
        return DARK_STYLE + extra_dark
    return STYLE + extra_light
