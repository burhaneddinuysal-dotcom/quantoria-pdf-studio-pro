import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication, QListWidgetItem
from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QFontMetrics
from help_center import HelpTopicList


def test_long_help_topic_grows_when_panel_is_narrowed():
    app = QApplication.instance() or QApplication([])
    topics = HelpTopicList()
    topics.setWordWrap(True)
    item = QListWidgetItem("Sayfaları düzenleyin ve PDF belgelerini birleştirin\nSayfalar", topics)
    topics.resize(400, 400)
    topics.show()
    app.processEvents()
    topics.update_item_heights()
    wide_height = item.sizeHint().height()
    topics.resize(210, 400)
    app.processEvents()
    topics.update_item_heights()
    try:
        bounds = QFontMetrics(topics.font()).boundingRect(
            QRect(0, 0, topics.viewport().width() - 40, 10000), Qt.TextWordWrap, item.text())
        assert item.sizeHint().height() >= bounds.height() + 26
        assert item.sizeHint().height() > wide_height
    finally:
        topics.close()
