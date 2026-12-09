"""Local, persistent search catalog UI."""
from pathlib import Path
from PySide6.QtCore import QStandardPaths, QTimer, Qt
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QPushButton,
    QLineEdit, QLabel, QTreeWidget, QTreeWidgetItem, QFileDialog, QMessageBox, QDialogButtonBox)
from pdf_catalog import PdfCatalog
from ui_theme import STYLE
from ui_languages import tr


class CatalogDialog(QDialog):
    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner
        self.setWindowTitle("Kalıcı PDF dizini")
        self.resize(940, 620)
        self.setStyleSheet(STYLE)
        base = QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation)
        self.catalog = PdfCatalog(Path(base) / "catalog.sqlite3")
        self.steps = None
        layout = QVBoxLayout(self)
        note = QLabel("Dizin, PDF metinlerini bilgisayarınızda saklar. Değişen dosyalar için klasörü yeniden güncelleyin.")
        note.setWordWrap(True)
        layout.addWidget(note)
        row = QHBoxLayout()
        self.query = QLineEdit()
        self.query.setClearButtonEnabled(True)
        self.query.setPlaceholderText("Tüm sözcükleri içeren sayfaları ara…")
        row.addWidget(self.query)
        search = QPushButton("Ara")
        search.setDefault(True)
        search.clicked.connect(self.search)
        self.query.returnPressed.connect(self.search)
        row.addWidget(search)
        layout.addLayout(row)
        row = QHBoxLayout()
        self.update = QPushButton("Klasörü dizine al / güncelle")
        self.update.clicked.connect(self.start)
        row.addWidget(self.update)
        self.cancel = QPushButton("Durdur")
        self.cancel.setEnabled(False)
        self.cancel.clicked.connect(self.stop)
        row.addWidget(self.cancel)
        clear = QPushButton("Dizini temizle")
        clear.clicked.connect(self.clear)
        row.addWidget(clear)
        layout.addLayout(row)
        self.results = QTreeWidget()
        self.results.setHeaderLabels(["Dosya", "Sayfa", "Metin"])
        self.results.setColumnWidth(0, 320)
        self.results.setColumnWidth(1, 65)
        self.results.setAlternatingRowColors(True)
        self.results.setRootIsDecorated(False)
        self.results.itemDoubleClicked.connect(self.open_result)
        layout.addWidget(self.results)
        self.status = QLabel("Aramak için sözcük girin veya bir klasörü dizine alın.")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.button(QDialogButtonBox.Close).setText(tr("Kapat"))
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.advance)

    def start(self):
        folder = QFileDialog.getExistingDirectory(self, "PDF klasörü")
        if folder:
            self.steps = self.catalog.update_steps(folder)
            self.update.setEnabled(False)
            self.cancel.setEnabled(True)
            self.timer.start(1)

    def advance(self):
        try:
            path, status = next(self.steps)
            self.status.setText(f"{Path(path).name}: {status}")
        except StopIteration:
            self.stop()
            self.status.setText("Dizin güncellendi.")
        except Exception as exc:
            self.stop()
            self.status.setText(str(exc))

    def stop(self):
        if self.steps is not None:
            self.status.setText(tr("Dizin güncellemesi durduruldu; tamamlanan belgeler korundu."))
        self.timer.stop()
        if self.steps is not None:
            self.steps.close()
            self.steps = None
        self.update.setEnabled(True)
        self.cancel.setEnabled(False)

    def search(self):
        self.results.clear()
        if not self.query.text().strip():
            self.status.setText(tr("Aramak için en az bir sözcük girin."))
            self.query.setFocus()
            return
        try:
            rows = self.catalog.search(self.query.text())
            for path, page, text in rows:
                item = QTreeWidgetItem([path, str(page), text])
                item.setData(0, Qt.UserRole, (path, page))
                item.setToolTip(0, path)
                item.setToolTip(2, text)
                self.results.addTopLevelItem(item)
            self.status.setText(f"{len(rows)} sonuç (en fazla 200)" if rows else tr("Sonuç bulunamadı. Dosyalar değiştiyse dizini güncelleyin."))
        except Exception as exc:
            self.status.setText(str(exc))

    def open_result(self, item, _column):
        path, page = item.data(0, Qt.UserRole)
        if not Path(path).is_file():
            self.status.setText("Dosya bulunamadı; dizini güncelleyin.")
            return
        self.owner.open_path(path)
        tab = self.owner.current()
        if tab is not None and Path(tab.path).resolve() == Path(path).resolve():
            QTimer.singleShot(0, lambda t=tab, n=page - 1: self.owner._restore_tab_view(t, n))
            self.accept()

    def clear(self):
        if QMessageBox.question(self, "Dizini temizle", "Saklanan PDF metinleri silinsin mi?") == QMessageBox.Yes:
            self.stop()
            self.catalog.clear()
            self.results.clear()
            self.status.setText("Dizin temizlendi.")

    def done(self, result):
        self.stop()
        self.catalog.close()
        super().done(result)
