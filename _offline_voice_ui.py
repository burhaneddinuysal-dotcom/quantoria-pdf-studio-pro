from pathlib import Path
p=Path('preferences_dialog.py');s=p.read_text(encoding='utf-8')
s=s.replace('from PySide6.QtCore import QSize','from PySide6.QtCore import QSize, QUrl\nfrom PySide6.QtGui import QDesktopServices',1)
marker='        form = page("Yorum kimliği")'
assert marker in s
s=s.replace(marker,'''        self.manage_speech_voices = QPushButton("Çevrimdışı ses dillerini yönet")
        self.manage_speech_voices.setObjectName("secondary")
        self.manage_speech_voices.clicked.connect(lambda: QDesktopServices.openUrl(QUrl("ms-settings:speech")))
        form.addRow(self.manage_speech_voices)
        voice_note = QLabel("Ses paketleri Windows ayarlarından bir kez indirilir. Kurulduktan sonra çevrimdışı çalışır. Yeni sesler için uygulamayı yeniden açın.")
        voice_note.setWordWrap(True)
        form.addRow(voice_note)

'''+marker,1)
p.write_text(s,encoding='utf-8')
p=Path('ui_languages.py');s=p.read_text(encoding='utf-8')
s=s.replace('_LOCAL_REVERSE = {}','''EN.update({
    "Çevrimdışı ses dillerini yönet": "Manage offline speech languages",
    "Ses paketleri Windows ayarlarından bir kez indirilir. Kurulduktan sonra çevrimdışı çalışır. Yeni sesler için uygulamayı yeniden açın.": "Download voice packs once from Windows settings. They work offline after installation. Restart the app to use new voices.",
})
_LOCAL_REVERSE = {}''',1)
p.write_text(s,encoding='utf-8')
