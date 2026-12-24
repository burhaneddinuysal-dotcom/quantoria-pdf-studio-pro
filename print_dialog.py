"""Modern PDF Print & Live Paper Preview dialog and rendering engine."""
from __future__ import annotations

from pathlib import Path
import ctypes
import sys
import threading

from PySide6.QtCore import QRectF, QSize, QSizeF, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QImage,
    QPageLayout,
    QPageSize,
    QPainter,
    QPen,
)
from PySide6.QtPrintSupport import QPrintDialog, QPrinter, QPrinterInfo
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressDialog,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from pdf_core import parse_pages
from ui_languages import tr
from ui_theme import DARK_STYLE, STYLE, command_icon


def resolve_print_pages(
    total_pages: int,
    *,
    mode: str = "all",
    current_page: int = 0,
    range_text: str = "",
    subset: str = "all",
    reverse: bool = False,
) -> list[int]:
    """Return 0-based page indices to print after range, subset, and order filters."""
    if total_pages <= 0:
        raise ValueError("Yazdırılacak sayfa bulunamadı.")
    if mode == "all":
        pages = list(range(total_pages))
    elif mode == "current":
        idx = max(0, min(total_pages - 1, int(current_page)))
        pages = [idx]
    elif mode == "custom":
        text = (range_text or "").strip()
        if not text:
            raise ValueError("Özel sayfa aralığı girin (örn: 1, 3-5).")
        pages = parse_pages(text, total_pages)
    else:
        raise ValueError("Geçersiz sayfa seçimi.")

    if subset == "odd":
        pages = [idx for idx in pages if idx % 2 == 0]
    elif subset == "even":
        pages = [idx for idx in pages if idx % 2 == 1]
    elif subset != "all":
        raise ValueError("Geçersiz sayfa alt kümesi.")

    if reverse:
        pages.reverse()
    if not pages:
        raise ValueError("Seçili ölçütlere uyan sayfa yok.")
    return pages


def compute_target_rect(
    page_w_pt: float,
    page_h_pt: float,
    viewport_rect: QRectF,
    dpi: float,
    *,
    scale_mode: str = "fit",
) -> QRectF:
    """Compute centered destination QRectF using pure float math (no QSize/QSizeF mismatch)."""
    vw = max(1.0, float(viewport_rect.width()))
    vh = max(1.0, float(viewport_rect.height()))
    pw = max(1.0, float(page_w_pt))
    ph = max(1.0, float(page_h_pt))
    eff_dpi = max(1.0, float(dpi))

    actual_w = pw * eff_dpi / 72.0
    actual_h = ph * eff_dpi / 72.0

    if scale_mode == "actual":
        tw, th = actual_w, actual_h
    elif scale_mode == "shrink":
        if actual_w <= vw and actual_h <= vh:
            tw, th = actual_w, actual_h
        else:
            factor = min(vw / pw, vh / ph)
            tw, th = pw * factor, ph * factor
    else:  # "fit"
        factor = min(vw / pw, vh / ph)
        tw, th = pw * factor, ph * factor

    x = float(viewport_rect.x()) + (vw - tw) * 0.5
    y = float(viewport_rect.y()) + (vh - th) * 0.5
    return QRectF(x, y, tw, th)


_PRINTER_CAPS_LOCK = threading.Lock()
_PRINTER_CAPS_CACHE: dict[str, tuple[QPageSize, tuple[QPrinter.DuplexMode, ...]]] = {}
_PRINTER_CAPS_INFLIGHT: set[str] = set()


def clear_printer_caps_cache() -> None:
    """Clear cached printer capabilities (page size & duplex support)."""
    with _PRINTER_CAPS_LOCK:
        _PRINTER_CAPS_CACHE.clear()
        _PRINTER_CAPS_INFLIGHT.clear()


_DMPAPER_TO_PAGE_SIZE: dict[int, QPageSize.PageSizeId] = {
    1: QPageSize.PageSizeId.Letter,
    3: QPageSize.PageSizeId.Tabloid,
    5: QPageSize.PageSizeId.Legal,
    7: QPageSize.PageSizeId.Executive,
    8: QPageSize.PageSizeId.A3,
    9: QPageSize.PageSizeId.A4,
    11: QPageSize.PageSizeId.A5,
    12: QPageSize.PageSizeId.JisB4,
    13: QPageSize.PageSizeId.JisB5,
    66: QPageSize.PageSizeId.A2,
    70: QPageSize.PageSizeId.A6,
}


def _probe_windows_printer_caps(name: str) -> tuple[QPageSize, tuple[QPrinter.DuplexMode, ...]]:
    """Query winspool.drv via ctypes (releases Python GIL cleanly even on offline WSD printers)."""
    default_ps = QPageSize(QPageSize.PageSizeId.A4)
    if not name:
        return default_ps, ()
    try:
        import ctypes.wintypes as wt

        class _DEVMODEW(ctypes.Structure):
            _fields_ = [
                ("dmDeviceName", wt.WCHAR * 32),
                ("dmSpecVersion", wt.WORD),
                ("dmDriverVersion", wt.WORD),
                ("dmSize", wt.WORD),
                ("dmDriverExtra", wt.WORD),
                ("dmFields", wt.DWORD),
                ("dmOrientation", ctypes.c_short),
                ("dmPaperSize", ctypes.c_short),
                ("dmPaperLength", ctypes.c_short),
                ("dmPaperWidth", ctypes.c_short),
                ("dmScale", ctypes.c_short),
                ("dmCopies", ctypes.c_short),
                ("dmDefaultSource", ctypes.c_short),
                ("dmPrintQuality", ctypes.c_short),
                ("dmColor", ctypes.c_short),
                ("dmDuplex", ctypes.c_short),
            ]

        class _PRINTER_INFO_2W(ctypes.Structure):
            _fields_ = [
                ("pServerName", wt.LPWSTR),
                ("pPrinterName", wt.LPWSTR),
                ("pShareName", wt.LPWSTR),
                ("pPortName", wt.LPWSTR),
                ("pDriverName", wt.LPWSTR),
                ("pComment", wt.LPWSTR),
                ("pLocation", wt.LPWSTR),
                ("pDevMode", ctypes.POINTER(_DEVMODEW)),
                ("pSepFile", wt.LPWSTR),
                ("pPrintProcessor", wt.LPWSTR),
                ("pDatatype", wt.LPWSTR),
                ("pParameters", wt.LPWSTR),
                ("pSecurityDescriptor", ctypes.c_void_p),
                ("Attributes", wt.DWORD),
                ("Priority", wt.DWORD),
                ("DefaultPriority", wt.DWORD),
                ("StartTime", wt.DWORD),
                ("UntilTime", wt.DWORD),
                ("Status", wt.DWORD),
                ("cJobs", wt.DWORD),
                ("AveragePPM", wt.DWORD),
            ]

        winspool = ctypes.WinDLL("winspool.drv", use_last_error=True)
        winspool.OpenPrinterW.argtypes = [wt.LPWSTR, ctypes.POINTER(wt.HANDLE), ctypes.c_void_p]
        winspool.OpenPrinterW.restype = wt.BOOL
        winspool.GetPrinterW.argtypes = [wt.HANDLE, wt.DWORD, ctypes.c_void_p, wt.DWORD, ctypes.POINTER(wt.DWORD)]
        winspool.GetPrinterW.restype = wt.BOOL
        winspool.ClosePrinter.argtypes = [wt.HANDLE]
        winspool.ClosePrinter.restype = wt.BOOL
        winspool.DeviceCapabilitiesW.argtypes = [wt.LPWSTR, wt.LPWSTR, wt.WORD, ctypes.c_void_p, ctypes.c_void_p]
        winspool.DeviceCapabilitiesW.restype = wt.DWORD

        handle = wt.HANDLE()
        if not winspool.OpenPrinterW(str(name), ctypes.byref(handle), None):
            return default_ps, ()
        ps = default_ps
        port: str | None = None
        try:
            needed = wt.DWORD(0)
            winspool.GetPrinterW(handle, 2, None, 0, ctypes.byref(needed))
            if needed.value > 0:
                buf = ctypes.create_string_buffer(needed.value)
                if winspool.GetPrinterW(handle, 2, buf, needed.value, ctypes.byref(needed)):
                    info2 = _PRINTER_INFO_2W.from_buffer(buf)
                    port = info2.pPortName
                    if info2.pDevMode:
                        dm = info2.pDevMode.contents
                        mapped = _DMPAPER_TO_PAGE_SIZE.get(int(dm.dmPaperSize))
                        if mapped is not None:
                            candidate = QPageSize(mapped)
                            if candidate.isValid():
                                ps = candidate
                        elif dm.dmPaperWidth > 0 and dm.dmPaperLength > 0:
                            candidate = QPageSize(
                                QSizeF(float(dm.dmPaperWidth) / 10.0, float(dm.dmPaperLength) / 10.0),
                                QPageSize.Unit.Millimeter,
                            )
                            if candidate.isValid():
                                ps = candidate
        finally:
            winspool.ClosePrinter(handle)

        dc_duplex = 7
        dup = int(winspool.DeviceCapabilitiesW(str(name), port, dc_duplex, None, None))
        if dup == 0:
            modes: tuple[QPrinter.DuplexMode, ...] = (QPrinter.DuplexMode.DuplexNone,)
        elif dup == 1:
            modes = (
                QPrinter.DuplexMode.DuplexNone,
                QPrinter.DuplexMode.DuplexLongSide,
                QPrinter.DuplexMode.DuplexShortSide,
            )
        else:
            modes = ()
        return ps, modes
    except Exception:
        return default_ps, ()


def _probe_printer_caps(name: str) -> tuple[QPageSize, tuple[QPrinter.DuplexMode, ...]]:
    """Query OS print spooler for default paper size and duplex modes (safe off GUI thread)."""
    if QApplication.platformName() == "offscreen":
        return (
            QPageSize(QPageSize.PageSizeId.A4),
            (
                QPrinter.DuplexMode.DuplexNone,
                QPrinter.DuplexMode.DuplexLongSide,
                QPrinter.DuplexMode.DuplexShortSide,
            ),
        )
    if sys.platform == "win32":
        return _probe_windows_printer_caps(name)
    try:
        info = QPrinterInfo.printerInfo(str(name)) if name else QPrinterInfo()
        if info.isNull():
            return QPageSize(QPageSize.PageSizeId.A4), ()
        ps = info.defaultPageSize()
        if not ps.isValid():
            ps = QPageSize(QPageSize.PageSizeId.A4)
        modes = tuple(info.supportedDuplexModes())
        return ps, modes
    except Exception:
        return QPageSize(QPageSize.PageSizeId.A4), ()


def render_print_image(
    pdf_doc,
    page_index: int,
    *,
    dpi: int = 300,
    grayscale: bool = False,
    max_side: int = 4200,
) -> QImage:
    """Render one PDF page to a detached RGB QImage without closing pdf_doc."""
    page = pdf_doc[page_index]
    bitmap = None
    image = None
    try:
        pw, ph = page.get_size()
        scale = min(max(0.25, float(dpi) / 72.0), float(max_side) / max(1.0, float(pw), float(ph)))
        bitmap = page.render(scale=scale, fill_color=(255, 255, 255, 255), may_draw_forms=True)
        with bitmap.to_pil() as original:
            if grayscale:
                gray = original.convert("L")
                try:
                    image = gray.convert("RGB")
                finally:
                    gray.close()
            else:
                image = original.convert("RGB")
        raw = image.tobytes("raw", "RGB")
        return QImage(raw, image.width, image.height, image.width * 3, QImage.Format.Format_RGB888).copy()
    finally:
        if image is not None:
            image.close()
        if bitmap is not None:
            bitmap.close()
        page.close()


def _resolve_orientation(page_w_pt: float, page_h_pt: float, orientation: str) -> QPageLayout.Orientation:
    if orientation == "portrait":
        return QPageLayout.Orientation.Portrait
    if orientation == "landscape":
        return QPageLayout.Orientation.Landscape
    return QPageLayout.Orientation.Landscape if page_w_pt > page_h_pt else QPageLayout.Orientation.Portrait


def _page_size_pt(pdf_doc, page_index: int) -> tuple[float, float]:
    page = pdf_doc[page_index]
    try:
        w, h = page.get_size()
        return float(w), float(h)
    finally:
        page.close()


def _painter_page_area(printer: QPrinter, painter: QPainter) -> QRectF:
    """Return active printable page area, resetting stale Windows GDI viewport/window after orientation changes."""
    vp = painter.viewport()
    pr = printer.pageRect(QPrinter.Unit.DevicePixel)
    pr_w = int(round(pr.width())) if pr.isValid() else 0
    pr_h = int(round(pr.height())) if pr.isValid() else 0
    if pr_w > 0 and pr_h > 0:
        if vp.x() != 0 or vp.y() != 0 or vp.width() != pr_w or vp.height() != pr_h:
            painter.setViewport(0, 0, pr_w, pr_h)
            painter.setWindow(0, 0, pr_w, pr_h)
        return QRectF(0.0, 0.0, float(pr_w), float(pr_h))
    return QRectF(0.0, 0.0, float(max(1, vp.width())), float(max(1, vp.height())))


def print_pdf_document(
    pdf_doc,
    printer: QPrinter,
    page_indices: list[int],
    *,
    scale_mode: str = "fit",
    orientation: str = "auto",
    grayscale: bool = False,
    dpi: int = 300,
    progress_cb=None,
    is_cancelled=None,
    on_started=None,
) -> int:
    """Print selected PDF pages onto QPrinter with live orientation and pure QRectF scaling."""
    if not page_indices:
        raise ValueError("Yazdırılacak sayfa seçilmedi.")

    requested_copies = max(1, int(printer.copyCount()))
    sw_copies = 1
    job_pages = list(page_indices)
    if requested_copies > 1 and not printer.supportsMultipleCopies():
        sw_copies = requested_copies
        if printer.collateCopies():
            job_pages = list(page_indices) * sw_copies
        else:
            job_pages = [idx for idx in page_indices for _ in range(sw_copies)]
        printer.setCopyCount(1)

    try:
        printer.setColorMode(QPrinter.ColorMode.GrayScale if grayscale else QPrinter.ColorMode.Color)
        first_w, first_h = _page_size_pt(pdf_doc, job_pages[0])
        printer.setPageOrientation(_resolve_orientation(first_w, first_h, orientation))

        painter = QPainter(printer)
        if not painter.isActive():
            if printer.printerState() == QPrinter.PrinterState.Aborted:
                return 0
            raise RuntimeError(tr("Yazıcı başlatılamadı. Seçili yazıcının hazır olduğundan emin olun."))

        printed = 0
        total = len(job_pages)
        img_cache: dict[int, QImage] = {}
        try:
            if on_started is not None:
                on_started(total)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

            for pos, page_index in enumerate(job_pages):
                if is_cancelled and is_cancelled():
                    printer.abort()
                    break

                pw, ph = _page_size_pt(pdf_doc, page_index)
                target_orient = _resolve_orientation(pw, ph, orientation)
                if pos > 0:
                    printer.setPageOrientation(target_orient)
                    if not printer.newPage():
                        raise RuntimeError(f"{page_index + 1}. sayfa için yeni yazdırma sayfası açılamadı.")

                if sw_copies > 1:
                    if page_index not in img_cache:
                        if len(img_cache) >= 16:
                            img_cache.clear()
                        img_cache[page_index] = render_print_image(pdf_doc, page_index, dpi=dpi, grayscale=grayscale)
                    img = img_cache[page_index]
                else:
                    img = render_print_image(pdf_doc, page_index, dpi=dpi, grayscale=grayscale)

                area = _painter_page_area(printer, painter)
                effective_dpi = float(printer.resolution() or dpi)
                target = compute_target_rect(pw, ph, area, effective_dpi, scale_mode=scale_mode)
                painter.save()
                painter.setClipRect(area)
                painter.drawImage(target, img)
                painter.restore()
                printed += 1

                if progress_cb:
                    progress_cb(printed, total)
        finally:
            img_cache.clear()
            painter.end()
        return printed
    finally:
        if sw_copies > 1:
            printer.setCopyCount(requested_copies)


class _PrintPreviewCanvas(QWidget):
    """Live paper-framed preview showing exact page placement and margins."""

    def __init__(self, *, dark_mode: bool = False, parent=None):
        super().__init__(parent)
        self.dark_mode = dark_mode
        self._image: QImage | None = None
        self._page_w_pt = 595.0
        self._page_h_pt = 842.0
        self._paper_w_pt = 595.28
        self._paper_h_pt = 841.89
        self._scale_mode = "fit"
        self._margin_ratio = 0.035
        self._message = ""
        self.setMinimumSize(420, 460)

    def preview_image(self) -> QImage | None:
        return self._image

    def set_preview(
        self,
        image: QImage | None,
        page_w_pt: float,
        page_h_pt: float,
        paper_w_pt: float,
        paper_h_pt: float,
        *,
        scale_mode: str = "fit",
        message: str = "",
    ):
        self._image = image
        self._page_w_pt = max(1.0, float(page_w_pt))
        self._page_h_pt = max(1.0, float(page_h_pt))
        self._paper_w_pt = max(1.0, float(paper_w_pt))
        self._paper_h_pt = max(1.0, float(paper_h_pt))
        self._scale_mode = scale_mode
        self._message = message
        self.update()

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        bg = QColor("#0f172a") if self.dark_mode else QColor("#dfe6f0")
        painter.fillRect(self.rect(), bg)

        pad = 26.0
        avail_w = max(40.0, self.width() - pad * 2.0)
        avail_h = max(40.0, self.height() - pad * 2.0)

        sheet_scale = min(avail_w / self._paper_w_pt, avail_h / self._paper_h_pt)
        sheet_w = self._paper_w_pt * sheet_scale
        sheet_h = self._paper_h_pt * sheet_scale
        sx = (self.width() - sheet_w) * 0.5
        sy = (self.height() - sheet_h) * 0.5
        sheet_rect = QRectF(sx, sy, sheet_w, sheet_h)

        # Subtle drop shadow
        shadow_color = QColor(0, 0, 0, 75) if self.dark_mode else QColor(15, 23, 42, 38)
        painter.fillRect(sheet_rect.translated(0, 4), shadow_color)

        # White paper surface
        painter.fillRect(sheet_rect, QColor("#ffffff"))
        border_color = QColor("#475569") if self.dark_mode else QColor("#cbd5e1")
        painter.setPen(QPen(border_color, 1))
        painter.drawRect(sheet_rect)

        # Faint printable-margin guide
        mx = sheet_w * self._margin_ratio
        my = sheet_h * self._margin_ratio
        margin_rect = QRectF(sx + mx, sy + my, max(1.0, sheet_w - mx * 2.0), max(1.0, sheet_h - my * 2.0))
        guide_pen = QPen(QColor(100, 116, 139, 65), 1, Qt.PenStyle.DashLine)
        painter.setPen(guide_pen)
        painter.drawRect(margin_rect)

        if self._image is not None and not self._image.isNull():
            preview_dpi = 72.0 * sheet_scale
            target = compute_target_rect(
                self._page_w_pt,
                self._page_h_pt,
                margin_rect,
                preview_dpi,
                scale_mode=self._scale_mode,
            )
            painter.save()
            painter.setClipRect(sheet_rect)
            painter.drawImage(target, self._image)
            painter.restore()
        elif self._message:
            painter.setPen(QColor("#475569"))
            painter.drawText(sheet_rect.adjusted(16, 16, -16, -16), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, self._message)

        painter.end()


class PrintPreviewDialog(QDialog):
    """Quantoria Studio Print settings and live paper preview dialog."""

    _printer_caps_ready = Signal(str)

    def __init__(self, path: str, pdf_doc, *, current_page: int = 0, dark_mode: bool = False, parent=None):
        super().__init__(parent)
        self.path = str(path)
        self.pdf_doc = pdf_doc
        self.total_pages = len(pdf_doc)
        self.current_page = max(0, min(max(0, self.total_pages - 1), int(current_page)))
        self.dark_mode = bool(dark_mode)
        self.printed_pages = 0
        self.printer_name = ""
        self._custom_printer: QPrinter | None = None
        self._custom_dpi: int | None = None
        self._printer_infos: dict[str, QPrinterInfo] = {}
        self._closing = False
        self._selected_pages: list[int] = list(range(self.total_pages))
        self._preview_pos = 0
        self._image_cache: dict[tuple[int, bool], QImage] = {}
        self._printer_caps_ready.connect(self._on_printer_caps_ready, Qt.ConnectionType.QueuedConnection)

        self.setWindowTitle(tr(f"Yazdır — {Path(self.path).name}"))
        extra_style = (
            "QScrollArea#printSettingsScroll, QWidget#printSettingsHost { background: transparent; border: 0; }"
        )
        self.setStyleSheet((DARK_STYLE if self.dark_mode else STYLE) + extra_style)
        self.resize(1100, 760)
        self.setMinimumSize(900, 620)

        root = QHBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(14)

        # --- LEFT SETTINGS PANEL ---
        left_scroll = QScrollArea()
        left_scroll.setObjectName("printSettingsScroll")
        left_scroll.setWidgetResizable(True)
        left_scroll.setFrameShape(QFrame.Shape.NoFrame)
        left_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        left_scroll.setFixedWidth(380)
        left_host = QWidget()
        left_host.setObjectName("printSettingsHost")
        left_lay = QVBoxLayout(left_host)
        left_lay.setContentsMargins(0, 0, 8, 0)
        left_lay.setSpacing(9)

        heading = QLabel("Yazdırma Ayarları")
        heading.setObjectName("section")
        left_lay.addWidget(heading)

        # Printer group
        printer_grp = QGroupBox("Yazıcı")
        pg_lay = QVBoxLayout(printer_grp)
        pg_lay.setSpacing(7)
        self.printer_combo = QComboBox()
        self.printer_combo.setProperty("interfaceUserItems", True)
        self.printer_combo.setMinimumWidth(0)
        self._populate_printers()
        self.printer_combo.currentIndexChanged.connect(self._on_printer_changed)
        pg_lay.addWidget(self.printer_combo)

        props_row = QHBoxLayout()
        self.props_btn = QPushButton("Yazıcı Özellikleri…")
        self.props_btn.setObjectName("secondary")
        self.props_btn.setEnabled(self.printer_combo.count() > 0)
        self.props_btn.clicked.connect(self._open_native_properties)
        props_row.addWidget(self.props_btn)
        pg_lay.addLayout(props_row)

        copies_row = QHBoxLayout()
        copies_row.addWidget(QLabel("Kopya:"))
        self.copies_spin = QSpinBox()
        self.copies_spin.setRange(1, 999)
        self.copies_spin.setValue(1)
        self.copies_spin.setFixedWidth(74)
        copies_row.addWidget(self.copies_spin)
        copies_row.addSpacing(8)
        self.collate_chk = QCheckBox("Harmanla")
        self.collate_chk.setChecked(True)
        copies_row.addWidget(self.collate_chk)
        copies_row.addStretch()
        pg_lay.addLayout(copies_row)
        left_lay.addWidget(printer_grp)

        # Page Range group
        pages_grp = QGroupBox("Yazdırılacak Sayfalar")
        pr_lay = QVBoxLayout(pages_grp)
        pr_lay.setSpacing(6)
        self.mode_group = QButtonGroup(self)
        self.rb_all = QRadioButton(tr(f"Tüm sayfalar ({self.total_pages})"))
        self.rb_current = QRadioButton(tr(f"Geçerli sayfa ({self.current_page + 1})"))
        self.rb_custom = QRadioButton("Özel aralık:")
        self.rb_all.setChecked(True)
        for rb in (self.rb_all, self.rb_current, self.rb_custom):
            self.mode_group.addButton(rb)
            rb.toggled.connect(self._update_preview)
            pr_lay.addWidget(rb)

        self.range_edit = QLineEdit()
        self.range_edit.setPlaceholderText("Örn: 1, 3-5")
        self.range_edit.setEnabled(False)
        self.range_edit.textChanged.connect(self._update_preview)
        pr_lay.addWidget(self.range_edit)

        sub_form = QFormLayout()
        sub_form.setSpacing(6)
        self.subset_combo = QComboBox()
        self.subset_combo.addItem("Tümü", "all")
        self.subset_combo.addItem("Yalnızca tek sayfalar", "odd")
        self.subset_combo.addItem("Yalnızca çift sayfalar", "even")
        self.subset_combo.currentIndexChanged.connect(self._update_preview)
        sub_form.addRow("Alt küme:", self.subset_combo)
        pr_lay.addLayout(sub_form)

        self.reverse_chk = QCheckBox("Ters sırada yazdır")
        self.reverse_chk.toggled.connect(self._update_preview)
        pr_lay.addWidget(self.reverse_chk)

        self.range_status = QLabel()
        self.range_status.setObjectName("muted")
        self.range_status.setWordWrap(True)
        pr_lay.addWidget(self.range_status)
        left_lay.addWidget(pages_grp)

        # Layout & Appearance group
        layout_grp = QGroupBox("Sayfa Düzeni ve Kalite")
        lf = QFormLayout(layout_grp)
        lf.setSpacing(7)

        self.scale_combo = QComboBox()
        self.scale_combo.addItem("Sayfaya sığdır", "fit")
        self.scale_combo.addItem("Gerçek boyut (%100)", "actual")
        self.scale_combo.addItem("Büyük sayfaları küçült", "shrink")
        self.scale_combo.currentIndexChanged.connect(self._update_preview)
        lf.addRow("Ölçekleme:", self.scale_combo)

        self.orient_combo = QComboBox()
        self.orient_combo.addItem("Otomatik (Belgeye göre)", "auto")
        self.orient_combo.addItem("Dikey", "portrait")
        self.orient_combo.addItem("Yatay", "landscape")
        self.orient_combo.currentIndexChanged.connect(self._update_preview)
        lf.addRow("Yönlendirme:", self.orient_combo)

        self.color_combo = QComboBox()
        self.color_combo.addItem("Renkli", False)
        self.color_combo.addItem("Siyah-Beyaz (Gri)", True)
        self.color_combo.currentIndexChanged.connect(self._update_preview)
        lf.addRow("Renk:", self.color_combo)

        self.duplex_combo = QComboBox()
        self.duplex_combo.addItem("Tek yönlü", QPrinter.DuplexMode.DuplexNone)
        self.duplex_combo.addItem("Çift yönlü (Uzun)", QPrinter.DuplexMode.DuplexLongSide)
        self.duplex_combo.addItem("Çift yönlü (Kısa)", QPrinter.DuplexMode.DuplexShortSide)
        lf.addRow("Çift yön:", self.duplex_combo)

        self.dpi_combo = QComboBox()
        self.dpi_combo.addItem("Yüksek (300 DPI)", 300)
        self.dpi_combo.addItem("Standart (200 DPI)", 200)
        self.dpi_combo.addItem("Taslak (150 DPI)", 150)
        self.dpi_combo.currentIndexChanged.connect(lambda *_: setattr(self, "_custom_dpi", None))
        lf.addRow("Kalite:", self.dpi_combo)

        left_lay.addWidget(layout_grp)
        left_lay.addStretch(1)

        left_scroll.setWidget(left_host)

        left_col = QVBoxLayout()
        left_col.setSpacing(10)
        left_col.addWidget(left_scroll, 1)

        actions_row = QHBoxLayout()
        actions_row.setSpacing(8)
        self.cancel_btn = QPushButton("İptal")
        self.cancel_btn.setObjectName("secondary")
        self.cancel_btn.clicked.connect(self.reject)
        self.print_btn = QPushButton("Yazdır")
        self.print_btn.setIcon(command_icon("print", color="#ffffff"))
        self.print_btn.setDefault(True)
        self.print_btn.clicked.connect(self._execute_print)
        actions_row.addWidget(self.print_btn, 1)
        actions_row.addWidget(self.cancel_btn)
        left_col.addLayout(actions_row)
        root.addLayout(left_col)

        # --- RIGHT LIVE PREVIEW PANEL ---
        right_col = QVBoxLayout()
        right_col.setSpacing(8)

        self.info_bar = QLabel()
        self.info_bar.setObjectName("muted")
        self.info_bar.setAlignment(Qt.AlignmentFlag.AlignCenter)
        right_col.addWidget(self.info_bar)

        self.preview_canvas = _PrintPreviewCanvas(dark_mode=self.dark_mode, parent=self)
        right_col.addWidget(self.preview_canvas, 1)

        pager = QHBoxLayout()
        pager.addStretch(1)
        self.prev_btn = QPushButton("‹ Önceki")
        self.prev_btn.setObjectName("secondary")
        self.prev_btn.clicked.connect(lambda: self._step_preview(-1))
        self.page_label = QLabel()
        self.page_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.page_label.setMinimumWidth(140)
        self.next_btn = QPushButton("Sonraki ›")
        self.next_btn.setObjectName("secondary")
        self.next_btn.clicked.connect(lambda: self._step_preview(1))
        pager.addWidget(self.prev_btn)
        pager.addWidget(self.page_label)
        pager.addWidget(self.next_btn)
        pager.addStretch(1)
        right_col.addLayout(pager)
        root.addLayout(right_col, 1)

        self._request_printer_caps(str(self.printer_combo.currentData() or ""))
        self._update_preview()

    def done(self, r: int):
        self._closing = True
        super().done(r)

    def closeEvent(self, event):
        self._closing = True
        super().closeEvent(event)

    def _populate_printers(self):
        printers = list(QPrinterInfo.availablePrinters())
        default_name = QPrinterInfo.defaultPrinterName()
        selected_idx = 0
        self._printer_infos.clear()
        for idx, info in enumerate(printers):
            name = info.printerName()
            self._printer_infos[name] = info
            self.printer_combo.addItem(name, name)
            if name == default_name:
                selected_idx = idx
        if printers:
            self.printer_combo.setCurrentIndex(selected_idx)

    def _apply_duplex_support(self, modes: tuple[QPrinter.DuplexMode, ...]):
        if not hasattr(self, "duplex_combo"):
            return
        if modes and set(modes) <= {QPrinter.DuplexMode.DuplexNone}:
            self.duplex_combo.setCurrentIndex(0)
            self.duplex_combo.setEnabled(False)
            self.duplex_combo.setToolTip(tr("Bu yazıcı çift yönlü baskıyı desteklemiyor."))
        else:
            self.duplex_combo.setEnabled(True)
            self.duplex_combo.setToolTip("")

    def _request_printer_caps(self, name: str):
        if not name:
            return
        with _PRINTER_CAPS_LOCK:
            cached = _PRINTER_CAPS_CACHE.get(name)
            if cached is None and name in _PRINTER_CAPS_INFLIGHT:
                return
            if cached is None:
                _PRINTER_CAPS_INFLIGHT.add(name)
        if cached is not None:
            self._apply_duplex_support(cached[1])
            return

        def _worker():
            try:
                caps = _probe_printer_caps(name)
            except Exception:
                caps = (QPageSize(QPageSize.PageSizeId.A4), ())
            with _PRINTER_CAPS_LOCK:
                _PRINTER_CAPS_CACHE[name] = caps
                _PRINTER_CAPS_INFLIGHT.discard(name)
            if not self._closing:
                try:
                    self._printer_caps_ready.emit(name)
                except RuntimeError:
                    pass

        threading.Thread(target=_worker, daemon=True).start()

    def _on_printer_caps_ready(self, name: str):
        if self._closing:
            return
        if str(self.printer_combo.currentData() or "") != name:
            return
        with _PRINTER_CAPS_LOCK:
            cached = _PRINTER_CAPS_CACHE.get(name)
        if cached is not None:
            self._apply_duplex_support(cached[1])
        self._render_current_preview()

    def _on_printer_changed(self, _idx: int):
        self._custom_printer = None
        self._custom_dpi = None
        self.duplex_combo.setEnabled(True)
        self.duplex_combo.setToolTip("")
        self._request_printer_caps(str(self.printer_combo.currentData() or ""))
        self._update_preview()

    def _current_mode(self) -> str:
        if self.rb_current.isChecked():
            return "current"
        if self.rb_custom.isChecked():
            return "custom"
        return "all"

    def _paper_info(self, page_w_pt: float, page_h_pt: float) -> tuple[str, float, float, str]:
        orient_mode = str(self.orient_combo.currentData())
        resolved = _resolve_orientation(page_w_pt, page_h_pt, orient_mode)
        if self._custom_printer is not None:
            ps = self._custom_printer.pageLayout().pageSize()
        else:
            name = str(self.printer_combo.currentData() or "")
            with _PRINTER_CAPS_LOCK:
                cached = _PRINTER_CAPS_CACHE.get(name) if name else None
            if cached is not None:
                ps = cached[0]
            else:
                ps = QPageSize(QPageSize.PageSizeId.A4)
                if name:
                    self._request_printer_caps(name)
        if not ps.isValid():
            ps = QPageSize(QPageSize.PageSizeId.A4)
        size_pt: QSizeF = ps.sizePoints()
        short_pt = min(float(size_pt.width()), float(size_pt.height()))
        long_pt = max(float(size_pt.width()), float(size_pt.height()))
        if resolved == QPageLayout.Orientation.Landscape:
            paper_w, paper_h = long_pt, short_pt
            orient_lbl = "Yatay"
        else:
            paper_w, paper_h = short_pt, long_pt
            orient_lbl = "Dikey"
        mm = ps.size(QPageSize.Unit.Millimeter)
        paper_name = ps.name() or "A4"
        return f"{paper_name} ({round(mm.width())} × {round(mm.height())} mm)", paper_w, paper_h, orient_lbl

    def _get_preview_image(self, page_index: int, grayscale: bool) -> QImage:
        key = (page_index, grayscale)
        if key not in self._image_cache:
            # Keep cache bounded for very large PDFs
            if len(self._image_cache) > 12:
                self._image_cache.clear()
            self._image_cache[key] = render_print_image(
                self.pdf_doc, page_index, dpi=144, grayscale=grayscale, max_side=1600
            )
        return self._image_cache[key]

    def _step_preview(self, delta: int):
        if not self._selected_pages:
            return
        self._preview_pos = max(0, min(len(self._selected_pages) - 1, self._preview_pos + delta))
        self._render_current_preview()

    def _update_preview(self, *_):
        mode = self._current_mode()
        self.range_edit.setEnabled(mode == "custom")
        try:
            pages = resolve_print_pages(
                self.total_pages,
                mode=mode,
                current_page=self.current_page,
                range_text=self.range_edit.text(),
                subset=str(self.subset_combo.currentData()),
                reverse=self.reverse_chk.isChecked(),
            )
            self._selected_pages = pages
            self._preview_pos = max(0, min(self._preview_pos, len(pages) - 1))
            self.range_status.setText(tr(f"{len(pages)} sayfa yazdırılacak."))
            self.range_status.setStyleSheet("")
            has_printer = self.printer_combo.count() > 0 or self._custom_printer is not None
            self.print_btn.setEnabled(has_printer)
            if not has_printer:
                self.range_status.setText(tr("Sistemde kullanılabilir yazıcı bulunamadı."))
                self.range_status.setStyleSheet("color:#b91c1c;")
            self._render_current_preview()
        except ValueError as exc:
            self._selected_pages = []
            msg = tr(str(exc))
            self.range_status.setText(msg)
            self.range_status.setStyleSheet("color:#b91c1c;")
            self.print_btn.setEnabled(False)
            self.prev_btn.setEnabled(False)
            self.next_btn.setEnabled(False)
            self.page_label.setText("0 / 0")
            self.info_bar.setText(tr("Geçerli bir sayfa aralığı girin"))
            self.preview_canvas.set_preview(None, 595.0, 842.0, 595.28, 841.89, message=msg)

    def _render_current_preview(self):
        if not self._selected_pages:
            return
        page_idx = self._selected_pages[self._preview_pos]
        grayscale = bool(self.color_combo.currentData())
        scale_mode = str(self.scale_combo.currentData())
        pw, ph = _page_size_pt(self.pdf_doc, page_idx)
        paper_desc, paper_w, paper_h, orient_lbl = self._paper_info(pw, ph)
        img = self._get_preview_image(page_idx, grayscale)
        self.preview_canvas.set_preview(img, pw, ph, paper_w, paper_h, scale_mode=scale_mode)

        scale_src = {
            "fit": "Sayfaya sığdır",
            "actual": "Gerçek boyut (%100)",
            "shrink": "Büyük sayfaları küçült",
        }.get(scale_mode, "Sayfaya sığdır")
        color_lbl = "Gri Tonlama" if grayscale else "Renkli"
        self.info_bar.setText(f"{paper_desc} • {tr(orient_lbl)} • {tr(scale_src)} • {tr(color_lbl)}")
        self.page_label.setText(
            tr(f"Sayfa {page_idx + 1} ({self._preview_pos + 1} / {len(self._selected_pages)})")
        )
        self.prev_btn.setEnabled(self._preview_pos > 0)
        self.next_btn.setEnabled(self._preview_pos < len(self._selected_pages) - 1)

    def _build_printer(self) -> QPrinter:
        if self._custom_printer is not None:
            printer = self._custom_printer
        else:
            selected = str(self.printer_combo.currentData() or "")
            info = self._printer_infos.get(selected) if selected else None
            if info is None and selected:
                info = QPrinterInfo.printerInfo(selected)
            if info is not None and not info.isNull():
                printer = QPrinter(info, QPrinter.PrinterMode.HighResolution)
            else:
                printer = QPrinter(QPrinter.PrinterMode.HighResolution)
                if selected:
                    printer.setPrinterName(selected)
        printer.setDocName(Path(self.path).name)
        printer.setCopyCount(int(self.copies_spin.value()))
        printer.setCollateCopies(bool(self.collate_chk.isChecked()))
        printer.setDuplex(self.duplex_combo.currentData())
        printer.setColorMode(
            QPrinter.ColorMode.GrayScale if bool(self.color_combo.currentData()) else QPrinter.ColorMode.Color
        )
        if self._custom_dpi is None:
            dpi = int(self.dpi_combo.currentData())
            try:
                printer.setResolution(dpi)
            except Exception:
                pass
        return printer

    def _open_native_properties(self):
        printer = self._build_printer()
        native = QPrintDialog(printer, self)
        native.setWindowTitle("Yazıcı Özellikleri")
        if native.exec() == QPrintDialog.DialogCode.Accepted:
            self._custom_printer = printer
            chosen_name = printer.printerName()
            if chosen_name:
                idx = self.printer_combo.findData(chosen_name)
                if idx >= 0:
                    self.printer_combo.blockSignals(True)
                    self.printer_combo.setCurrentIndex(idx)
                    self.printer_combo.blockSignals(False)
            self.copies_spin.blockSignals(True)
            self.copies_spin.setValue(max(1, printer.copyCount()))
            self.copies_spin.blockSignals(False)
            self.collate_chk.blockSignals(True)
            self.collate_chk.setChecked(printer.collateCopies())
            self.collate_chk.blockSignals(False)
            is_gray = printer.colorMode() == QPrinter.ColorMode.GrayScale
            c_idx = self.color_combo.findData(is_gray)
            if c_idx >= 0:
                self.color_combo.blockSignals(True)
                self.color_combo.setCurrentIndex(c_idx)
                self.color_combo.blockSignals(False)
            d_idx = self.duplex_combo.findData(printer.duplex())
            self.duplex_combo.blockSignals(True)
            self.duplex_combo.setCurrentIndex(d_idx if d_idx >= 0 else 0)
            self.duplex_combo.blockSignals(False)
            native_dpi = int(printer.resolution() or 0)
            dpi_idx = self.dpi_combo.findData(native_dpi) if native_dpi > 0 else -1
            if dpi_idx >= 0:
                self.dpi_combo.blockSignals(True)
                self.dpi_combo.setCurrentIndex(dpi_idx)
                self.dpi_combo.blockSignals(False)
                self._custom_dpi = None
            elif native_dpi > 0:
                self._custom_dpi = native_dpi
            self._update_preview()

    def _execute_print(self):
        if not self._selected_pages:
            return
        printer = self._build_printer()
        if not printer.printerName():
            QMessageBox.warning(self, tr("Yazdır"), tr("Lütfen geçerli bir yazıcı seçin."))
            return

        progress_holder: list[QProgressDialog | None] = [None]

        def on_started(total_jobs: int):
            progress = QProgressDialog(tr("Sayfalar yazıcıya gönderiliyor…"), tr("İptal"), 0, total_jobs, self)
            progress.setWindowTitle(tr("Yazdırılıyor"))
            progress.setWindowModality(Qt.WindowModality.WindowModal)
            progress.setMinimumDuration(0)
            progress.setValue(0)
            progress_holder[0] = progress

        def on_progress(done: int, total_jobs: int):
            progress = progress_holder[0]
            if progress is not None:
                progress.setValue(done)
                progress.setLabelText(tr(f"Sayfa {done} / {total_jobs} yazıcıya gönderiliyor…"))
                QApplication.processEvents()

        def is_cancelled() -> bool:
            progress = progress_holder[0]
            return progress is not None and progress.wasCanceled()

        try:
            count = print_pdf_document(
                self.pdf_doc,
                printer,
                self._selected_pages,
                scale_mode=str(self.scale_combo.currentData()),
                orientation=str(self.orient_combo.currentData()),
                grayscale=bool(self.color_combo.currentData()),
                dpi=int(self._custom_dpi or self.dpi_combo.currentData()),
                progress_cb=on_progress,
                is_cancelled=is_cancelled,
                on_started=on_started,
            )
            self.printed_pages = count
            self.printer_name = printer.printerName()
            if count > 0:
                self.accept()
            else:
                QMessageBox.information(self, tr("Yazdır"), tr("Yazdırma işlemi iptal edildi."))
        except Exception as exc:
            QMessageBox.warning(self, tr("Yazdırma hatası"), str(exc))
        finally:
            if progress_holder[0] is not None:
                progress_holder[0].close()
