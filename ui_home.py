"""Modern Bento Home dashboard with Niche Profile switching, 1-Click Playbooks, Dropzone, and Recent PDFs."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QFrame, QGridLayout, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
    QPushButton, QScrollArea, QStyle, QStyledItemDelegate, QVBoxLayout, QWidget,
)

from niche_workflows import NICHE_PROFILES, PLAYBOOKS, get_niche_profile
from original_icons import section_icon
from ui_languages import tr
from ui_theme import command_icon


class _RecentProgressDelegate(QStyledItemDelegate):
    """Render a compact reading-progress bar on the right side of Recent PDF items."""

    _BAR_W = 92
    _PAD_X = 12

    def sizeHint(self, option, index):
        sz = super().sizeHint(option, index)
        progress = index.data(Qt.ItemDataRole.UserRole + 2)
        min_h = 40 if isinstance(progress, dict) else 34
        return QSize(sz.width(), max(sz.height(), min_h))

    def paint(self, painter, option, index):
        progress = index.data(Qt.ItemDataRole.UserRole + 2)
        has_prog = isinstance(progress, dict) and int(progress.get("page_count", 0)) > 0
        if has_prog:
            opt = type(option)(option)
            opt.rect = option.rect.adjusted(0, 0, -(self._BAR_W + self._PAD_X * 2), 0)
            super().paint(painter, opt, index)
        else:
            super().paint(painter, option, index)
            return

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        if option.state & QStyle.StateFlag.State_Selected:
            painter.fillRect(
                option.rect.adjusted(option.rect.width() - (self._BAR_W + self._PAD_X * 2), 0, 0, 0),
                option.palette.highlight(),
            )
        pct = max(0, min(100, int(progress.get("percent", 0))))
        page = int(progress.get("page", 0)) + 1
        total = int(progress.get("page_count", 1))
        right_box = QRect(
            option.rect.right() - self._BAR_W - self._PAD_X,
            option.rect.top(),
            self._BAR_W,
            option.rect.height(),
        )
        font = painter.font()
        font.setPointSize(max(7, font.pointSize() - 2))
        font.setBold(True)
        painter.setFont(font)

        dark = option.palette.window().color().lightness() < 128
        txt_color = QColor("#e2e8f0" if dark else "#475569")
        if option.state & QStyle.StateFlag.State_Selected:
            txt_color = option.palette.highlightedText().color()
        painter.setPen(txt_color)
        label_rect = QRect(right_box.left(), right_box.top() + 3, self._BAR_W, 16)
        painter.drawText(
            label_rect,
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            f"%{pct} • S.{page}/{total}",
        )

        bar_y = right_box.top() + 23
        track_rect = QRect(right_box.left(), bar_y, self._BAR_W, 5)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#26354d" if dark else "#d9e2f0"))
        painter.drawRoundedRect(track_rect, 2.5, 2.5)
        fill_w = max(5, int(round((pct / 100.0) * self._BAR_W))) if pct > 0 else 0
        if fill_w > 0:
            fill_color = QColor("#10b981" if pct >= 100 else "#2563eb")
            painter.setBrush(fill_color)
            painter.drawRoundedRect(QRect(right_box.left(), bar_y, fill_w, 5), 2.5, 2.5)
        painter.restore()


class _DropzoneCard(QFrame):
    """Clickable Bento dropzone card prompting drag-and-drop or file browser selection."""

    def __init__(self, on_click, parent=None):
        super().__init__(parent)
        self._on_click = on_click
        self.setObjectName("dropzoneCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and callable(self._on_click):
            self._on_click()
            event.accept()
            return
        super().mousePressEvent(event)


class HomePage(QScrollArea):
    """Modern Studio landing page adapting Playbooks and Bento tools to the selected Niche Profile."""

    def __init__(self, window):
        super().__init__()
        self.window = window
        self.setObjectName('homeScroll')
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setWidgetResizable(True)

        viewport_host = QWidget()
        viewport_host.setObjectName('homeContent')
        self.setWidget(viewport_host)

        host_layout = QHBoxLayout(viewport_host)
        host_layout.setContentsMargins(24, 22, 24, 24)
        host_layout.addStretch(1)

        content = QWidget()
        content.setObjectName('homeContent')
        content.setMaximumWidth(1220)
        host_layout.addWidget(content, 100)
        host_layout.addStretch(1)

        outer = QVBoxLayout(content)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(20)

        # 1. Hero banner with segmented Niche Profile switcher
        hero = QFrame()
        hero.setObjectName('homeHero')
        hero_layout = QVBoxLayout(hero)
        hero_layout.setContentsMargins(28, 24, 28, 24)
        hero_layout.setSpacing(14)

        top_hero = QHBoxLayout()
        top_hero.setSpacing(12)
        brand = QLabel('Quantoria PDF Studio Pro')
        brand.setObjectName('brand')
        top_hero.addWidget(brand)
        top_hero.addStretch()

        niche_track = QFrame()
        niche_track.setObjectName('nicheTrack')
        niche_bar = QHBoxLayout(niche_track)
        niche_bar.setContentsMargins(4, 4, 4, 4)
        niche_bar.setSpacing(4)
        self.niche_buttons: dict[str, QPushButton] = {}
        for key, prof in NICHE_PROFILES.items():
            pill = QPushButton(tr(prof.label))
            pill.setObjectName('nichePill')
            pill.setCursor(Qt.CursorShape.PointingHandCursor)
            pill.clicked.connect(lambda _c=False, k=key: self.window.set_niche_profile(k))
            self.niche_buttons[key] = pill
            niche_bar.addWidget(pill)
        top_hero.addWidget(niche_track)
        hero_layout.addLayout(top_hero)

        self.subtitle_lbl = QLabel()
        self.subtitle_lbl.setObjectName('heroSubtitle')
        self.subtitle_lbl.setWordWrap(True)
        hero_layout.addWidget(self.subtitle_lbl)

        buttonrow = QHBoxLayout()
        buttonrow.setSpacing(10)
        for label, icon_key, callback, tip in [
            ('PDF aç', 'open_file', window.open_file, 'Ctrl+O'),
            ('Çoklu Biçimden PDF', 'create_pdf_dialog', window.create_pdf_dialog, ''),
            ('PDF birleştir', 'merge_files', window.merge_files, ''),
            ('Komut Paleti', 'command', window.show_command_palette, 'Ctrl+K / Ctrl+Shift+P'),
        ]:
            btn = QPushButton(tr(label))
            primary = callback == window.open_file
            btn.setObjectName('heroPrimary' if primary else 'heroSecondary')
            btn.setIcon(command_icon(icon_key, color='#1e3563' if primary else '#ffffff'))
            btn.setMinimumHeight(40)
            if tip:
                btn.setToolTip(tip)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(callback)
            buttonrow.addWidget(btn)
        buttonrow.addStretch()
        hero_layout.addLayout(buttonrow)
        outer.addWidget(hero)

        # 2. Bento Top Row: Interactive Dropzone + 1-Click Niche Playbooks
        bento_top = QHBoxLayout()
        bento_top.setSpacing(18)

        drop_card = _DropzoneCard(window.open_file)
        drop_card.setMinimumHeight(188)
        drop_lay = QVBoxLayout(drop_card)
        drop_lay.setContentsMargins(24, 22, 24, 22)
        drop_lay.setSpacing(8)
        drop_lay.addStretch()
        drop_icon = QLabel()
        drop_icon.setPixmap(section_icon('folder').pixmap(46, 46))
        drop_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._drop_icon_lbl = drop_icon
        drop_lay.addWidget(drop_icon)
        drop_title = QLabel(tr('PDF dosyasını sürükleyip bırakın'))
        drop_title.setObjectName('section')
        drop_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        drop_lay.addWidget(drop_title)
        drop_sub = QLabel(tr('veya dosya seçmek için bu alana tıklayın'))
        drop_sub.setObjectName('muted')
        drop_sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        drop_sub.setWordWrap(True)
        drop_lay.addWidget(drop_sub)
        drop_badge = QLabel('PDF  •  DOCX  •  TXT / MD / HTML  •  PNG / JPG')
        drop_badge.setObjectName('dropBadge')
        drop_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        drop_lay.addWidget(drop_badge, 0, Qt.AlignmentFlag.AlignCenter)
        drop_lay.addStretch()
        bento_top.addWidget(drop_card, 2)

        playbooks_wrap = QWidget()
        pb_outer = QVBoxLayout(playbooks_wrap)
        pb_outer.setContentsMargins(0, 0, 0, 0)
        pb_outer.setSpacing(10)
        pb_hdr = QLabel(tr('TEK TIKLA NİŞ İŞ AKIŞLARI'))
        pb_hdr.setObjectName('sectionCaption')
        pb_outer.addWidget(pb_hdr)
        self.playbook_layout = QVBoxLayout()
        self.playbook_layout.setSpacing(10)
        pb_outer.addLayout(self.playbook_layout)
        pb_outer.addStretch()
        bento_top.addWidget(playbooks_wrap, 3)
        outer.addLayout(bento_top)

        # 3. Niche-filtered Curated Bento Tool Grid (3x2)
        tools_bar = QHBoxLayout()
        self.tools_heading = QLabel(tr('BELGE ARAÇLARI'))
        self.tools_heading.setObjectName('sectionCaption')
        tools_bar.addWidget(self.tools_heading)
        tools_bar.addStretch()
        self._all_tools_btn = None
        self._playbook_btns: list[QPushButton] = []
        self._tile_icon_labels: list[tuple[QLabel, str]] = []
        if callable(getattr(window, 'show_tool_center', None)):
            all_tools_btn = QPushButton(tr('Tüm araçlar'))
            all_tools_btn.setObjectName('sectionLinkBtn')
            all_tools_btn.setIcon(command_icon('show_tool_center'))
            all_tools_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            all_tools_btn.clicked.connect(window.show_tool_center)
            tools_bar.addWidget(all_tools_btn)
            self._all_tools_btn = all_tools_btn
        outer.addLayout(tools_bar)

        self.tiles_grid = QGridLayout()
        self.tiles_grid.setSpacing(14)
        for col in range(3):
            self.tiles_grid.setColumnStretch(col, 1)
        outer.addLayout(self.tiles_grid)

        # 4. Recent Documents + Pinned Documents
        recent_hdr_row = QHBoxLayout()
        recent_hdr = QLabel(tr('SON AÇILAN BELGELER'))
        recent_hdr.setObjectName('sectionCaption')
        recent_hdr_row.addWidget(recent_hdr)
        recent_hdr_row.addStretch()
        self.pin_btn = QPushButton(tr('Sabitle / Kaldır'))
        self.pin_btn.setObjectName('sectionLinkBtn')
        self.pin_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.pin_btn.clicked.connect(self._toggle_selected_pin)
        recent_hdr_row.addWidget(self.pin_btn)
        outer.addLayout(recent_hdr_row)
        recent_frame = QFrame()
        recent_frame.setObjectName('recentCard')
        recent_lay = QVBoxLayout(recent_frame)
        recent_lay.setContentsMargins(8, 8, 8, 8)
        self.recent_list = QListWidget()
        self.recent_list.setObjectName('recentList')
        self.recent_list.setProperty("interfaceUserItems", True)
        self.recent_list.setMaximumHeight(185)
        self._recent_delegate = _RecentProgressDelegate(self.recent_list)
        self.recent_list.setItemDelegate(self._recent_delegate)
        self.recent_list.itemActivated.connect(self._open_recent_item)
        self.recent_list.itemDoubleClicked.connect(self._open_recent_item)
        recent_lay.addWidget(self.recent_list)
        outer.addWidget(recent_frame)
        self.refresh_recent()

        hint = QLabel(
            tr('İPUCU  Ctrl+K: Komut Paleti  •  Ctrl+O: Aç  •  Ctrl+F: Ara  •  Ctrl+0: %100  •  Ctrl+,: Tercihler  •  F4: Yan Panel')
        )
        hint.setObjectName('homeHint')
        hint.setWordWrap(True)
        outer.addWidget(hint)
        outer.addStretch()

        self.apply_niche_profile(getattr(window, 'niche_profile', 'general'))

    def apply_niche_profile(self, profile_key: str | None) -> None:
        """Update hero subtitle, active niche pills, 1-click Playbooks, and Bento tool cards."""
        prof = get_niche_profile(profile_key)
        self.subtitle_lbl.setText(tr(prof.subtitle))

        for key, pill in self.niche_buttons.items():
            pill.setProperty('active', 'true' if key == prof.key else 'false')
            pill.style().unpolish(pill)
            pill.style().polish(pill)

        # Rebuild Playbook cards
        self._playbook_btns = []
        self._tile_icon_labels = []
        while self.playbook_layout.count():
            item = self.playbook_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()

        for pb_key in prof.playbooks:
            spec = PLAYBOOKS[pb_key]
            card = QFrame()
            card.setObjectName('playbookCard')
            row = QHBoxLayout(card)
            row.setContentsMargins(18, 14, 18, 14)
            row.setSpacing(14)
            info = QVBoxLayout()
            info.setSpacing(4)
            t_lbl = QLabel(tr(spec.title))
            t_lbl.setObjectName('section')
            d_lbl = QLabel(tr(spec.description))
            d_lbl.setObjectName('muted')
            d_lbl.setWordWrap(True)
            info.addWidget(t_lbl)
            info.addWidget(d_lbl)
            row.addLayout(info, 1)

            go_btn = QPushButton(tr(spec.button_label))
            go_btn.setObjectName('tileAction')
            go_btn.setIcon(command_icon('workflow'))
            go_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            go_btn.clicked.connect(lambda _c=False, k=spec.key: self.window.open_playbook_dialog(playbook_key=k))
            row.addWidget(go_btn)
            self._playbook_btns.append(go_btn)
            self.playbook_layout.addWidget(card)

        # Rebuild 3x2 curated Bento tool cards
        while self.tiles_grid.count():
            item = self.tiles_grid.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()

        for i, (name, description, method_name) in enumerate(prof.home_tools):
            fn = getattr(self.window, method_name, None)
            if not callable(fn):
                continue
            tile = QFrame()
            tile.setObjectName('tile')
            column = QVBoxLayout(tile)
            column.setContentsMargins(18, 16, 18, 16)
            column.setSpacing(10)
            heading = QHBoxLayout()
            heading.setSpacing(12)
            icon = QLabel()
            icon.setObjectName('tileIcon')
            icon.setPixmap(section_icon(method_name).pixmap(36, 36))
            icon.setFixedSize(40, 40)
            icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
            heading.addWidget(icon)
            self._tile_icon_labels.append((icon, method_name))
            t = QLabel(tr(name))
            t.setObjectName('section')
            t.setWordWrap(True)
            heading.addWidget(t, 1)
            column.addLayout(heading)
            desc = QLabel(tr(description))
            desc.setObjectName('muted')
            desc.setWordWrap(True)
            column.addWidget(desc)
            column.addStretch(1)
            btn = QPushButton(tr('Aracı aç'))
            btn.setObjectName('tileAction')
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(fn)
            column.addWidget(btn)
            self.tiles_grid.addWidget(tile, i // 3, i % 3)

    def refresh_theme_icons(self):
        if hasattr(self, '_drop_icon_lbl'):
            self._drop_icon_lbl.setPixmap(section_icon('folder').pixmap(46, 46))
        if getattr(self, '_all_tools_btn', None) is not None:
            self._all_tools_btn.setIcon(command_icon('show_tool_center'))
        for btn in getattr(self, '_playbook_btns', ()):
            btn.setIcon(command_icon('workflow'))
        for lbl, method_name in getattr(self, '_tile_icon_labels', ()):
            lbl.setPixmap(section_icon(method_name).pixmap(36, 36))
        self.refresh_recent()

    def refresh_recent(self):
        self.recent_list.clear()
        store = getattr(self.window, 'preference_store', None)
        pinned = store.pinned_files() if store is not None else []
        recent = store.recent_files()[:6] if store is not None else []
        seen = set()
        entries: list[tuple[str, bool]] = []
        for path in pinned:
            key = path.casefold()
            if key not in seen:
                seen.add(key)
                entries.append((path, True))
        for path in recent:
            key = path.casefold()
            if key not in seen:
                seen.add(key)
                entries.append((path, False))
        for path, is_pinned in entries:
            p = Path(path)
            prefix = "★  " if is_pinned else ""
            item = QListWidgetItem(f"{prefix}{p.name}   —   {p.parent}")
            item.setData(Qt.ItemDataRole.UserRole, path)
            item.setData(Qt.ItemDataRole.UserRole + 1, is_pinned)
            prog = store.reading_progress(path) if store is not None else None
            if prog is not None:
                item.setData(Qt.ItemDataRole.UserRole + 2, prog)
                item.setToolTip(f"{path}\nSayfa {prog['page'] + 1}/{prog['page_count']} (%{prog['percent']})")
            else:
                item.setToolTip(path)
            item.setIcon(command_icon('star' if is_pinned else 'file'))
            self.recent_list.addItem(item)
        if not entries:
            empty = QListWidgetItem(tr("Henüz son açılan belge yok."))
            empty.setFlags(Qt.ItemFlag.NoItemFlags)
            self.recent_list.addItem(empty)

    def _toggle_selected_pin(self):
        store = getattr(self.window, 'preference_store', None)
        if store is None:
            return
        item = self.recent_list.currentItem()
        path = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
        if path:
            store.toggle_pin_file(path)
            self.refresh_recent()

    def _open_recent_item(self, item: QListWidgetItem):
        path = item.data(Qt.ItemDataRole.UserRole)
        if path:
            self.window.open_path(path)
