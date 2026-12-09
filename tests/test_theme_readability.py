import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QPalette, QColor
from PySide6.QtWidgets import QApplication, QDialog, QFrame, QLabel, QVBoxLayout
from ui_theme import STYLE


def contrast(first, second):
    def lightness(color):
        channels = [v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4
                    for v in (color.redF(), color.greenF(), color.blueF())]
        return sum(a * b for a, b in zip(channels, (.2126, .7152, .0722)))
    low, high = sorted((lightness(first), lightness(second)))
    return (high + .05) / (low + .05)


def test_light_dialog_heading_and_dark_hero_have_separate_text_colors():
    app = QApplication.instance() or QApplication([])
    dialog = QDialog()
    dialog.setStyleSheet(STYLE)
    layout = QVBoxLayout(dialog)
    heading = QLabel("Help center")
    heading.setObjectName("brand")
    layout.addWidget(heading)
    hero = QFrame()
    hero.setObjectName("homeHero")
    hero_layout = QVBoxLayout(hero)
    hero_heading = QLabel("QUANTORIA")
    hero_heading.setObjectName("brand")
    hero_layout.addWidget(hero_heading)
    layout.addWidget(hero)
    dialog.show()
    app.processEvents()
    try:
        assert contrast(heading.palette().color(QPalette.WindowText), QColor("#f3f5fa")) >= 4.5
        assert contrast(hero_heading.palette().color(QPalette.WindowText), QColor("#424d88")) >= 4.5
        assert heading.palette().color(QPalette.WindowText) != hero_heading.palette().color(QPalette.WindowText)
    finally:
        dialog.close()


def test_secondary_labels_and_placeholder_text_remain_readable():
    app = QApplication.instance() or QApplication([])
    dialog = QDialog()
    dialog.setStyleSheet(STYLE)
    layout = QVBoxLayout(dialog)
    labels = []
    for name in ("muted", "section", "workspaceCaption", "homeHint"):
        label = QLabel("Supporting information")
        label.setObjectName(name)
        layout.addWidget(label)
        labels.append(label)
    dialog.show()
    app.processEvents()
    try:
        for label in labels:
            assert contrast(label.palette().color(QPalette.WindowText), QColor("#eceff7")) >= 4.5, label.objectName()
    finally:
        dialog.close()
