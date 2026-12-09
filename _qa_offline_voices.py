import os
os.environ["QT_QPA_PLATFORM"]="offscreen"
from pathlib import Path
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication
from main import _ui_font
from studio_preferences import Preferences
from preferences_dialog import PreferencesDialog
from ui_languages import install_languages
app=QApplication([]);app.setFont(_ui_font())
out=Path(os.environ["TEMP"])/"quantoria-offline-voice-ui";out.mkdir(exist_ok=True)
service=install_languages(QSettings(str(out/"language.ini"),QSettings.IniFormat));service.set_language("tr")
dialog=PreferencesDialog(Preferences());dialog.categories.setCurrentRow(3)
dialog.show();app.processEvents();service.apply();app.processEvents()
dialog.grab().save(str(out/"preferences.png"));dialog.close()
print(out,flush=True)
