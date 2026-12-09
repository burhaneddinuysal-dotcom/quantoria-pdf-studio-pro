"""Keep UI tests out of the user's actual preferences and recent-file history."""
import gc
import pytest
from PySide6.QtCore import QCoreApplication, QEvent, QSettings, QTimer
from PySide6.QtWidgets import QApplication
try:
    from shiboken6 import isValid as _qt_is_valid
except ImportError:
    def _qt_is_valid(_obj):
        return True


@pytest.fixture(scope="session", autouse=True)
def isolated_application_settings(tmp_path_factory):
    original = QSettings.defaultFormat()
    directory = str(tmp_path_factory.mktemp("application-settings"))
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, directory)
    yield
    QSettings.setDefaultFormat(original)


@pytest.fixture(autouse=True)
def _cleanup_qt_widgets():
    app = QApplication.instance()
    before = {w for w in app.topLevelWidgets() if _qt_is_valid(w)} if app is not None else set()
    yield
    app = QApplication.instance()
    if app is None:
        return
    for w in list(app.topLevelWidgets()):
        if w in before or not _qt_is_valid(w):
            continue
        try:
            for timer in w.findChildren(QTimer):
                if _qt_is_valid(timer):
                    timer.stop()
            w.close()
            w.deleteLater()
        except RuntimeError:
            pass
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()
    gc.collect()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()
