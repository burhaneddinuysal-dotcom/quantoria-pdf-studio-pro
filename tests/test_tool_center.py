import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication
from main import MainWindow
from tool_center import ToolCenter, TOOLS
from ui_languages import InterfaceLanguages


def test_tool_routes_and_favorites(tmp_path):
    app=QApplication.instance() or QApplication([])
    previous=getattr(app,"_ui_languages",None)
    if previous: app.removeEventFilter(previous)
    settings=QSettings(str(tmp_path/"tools.ini"),QSettings.Format.IniFormat)
    service=InterfaceLanguages(app,settings)
    app._ui_languages=service
    window=MainWindow()
    dialog=ToolCenter(window,settings)
    try:
        assert all(callable(getattr(window,tool.method,None)) for tool in TOOLS)
        dialog.favorite("ocr",True)
        dialog.favorites_only.setChecked(True)
        assert dialog.grid.count()==1
        assert "ocr" in settings.value("tools/favorites")
        service.set_language("en")
        dialog.favorites_only.setChecked(False)
        dialog.search.setText("PNG/JPEG")
        assert "1" in dialog.status.text()
        calls=[]
        window.ocr_document=lambda: calls.append("ocr")
        dialog.launch(next(tool for tool in TOOLS if tool.key=="ocr"))
        app.processEvents()
        assert calls==["ocr"]
    finally:
        dialog.close()
        window.close()
        app.removeEventFilter(service)
        if previous:
            app._ui_languages=previous
            app.installEventFilter(previous)
        else:
            del app._ui_languages
