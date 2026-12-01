from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QLinearGradient, QPainterPath, QRegion
from PySide6.QtWidgets import QApplication, QFrame


# Presentation tokens shared by the stylesheet, headers and widget layouts.
BACKGROUND = "#100d16"
SURFACE = "#1b1526"
GROUP_SURFACE = "#261e32"
ELEVATED = "#292035"
LINE = "#443650"
TEXT = "#f3edf9"
MUTED = "#beacd0"
ACCENT = "#ad7de8"
ERROR = "#f1a9c1"
SPACE_XS, SPACE_SM, SPACE_MD, SPACE_LG = 4, 8, 12, 24
RADIUS_CONTROL, RADIUS_PANEL, RADIUS_PILL = 10, 18, 16
HEADER_HEIGHT, ACTIVITY_WIDTH, CHARACTER_WIDTH = 74, 370, 214
ROW_GROUP, ROW_FIELD, ROW_ENERGY, ROW_TICKETS, ROW_COMPOUND = 52, 50, 96, 88, 64


def apply_theme(app: QApplication):
    app.setStyle("Fusion")
    family = next(
        (name for name in ("Cambria Math", "Cambria", "Segoe UI") if name in QFontDatabase.families()),
        app.font().family(),
    )
    app.setFont(QFont(family, 11))
    check_icon = (Path(__file__).resolve().parents[1] / "assets" / "check.svg").as_posix()
    tokens = dict(BG=BACKGROUND, SURFACE=SURFACE, GROUP=GROUP_SURFACE,
                  ELEVATED=ELEVATED, LINE=LINE, TEXT=TEXT, MUTED=MUTED,
                  ACCENT=ACCENT, ERROR=ERROR, RADIUS=RADIUS_CONTROL,
                  PANEL_RADIUS=RADIUS_PANEL, PILL_RADIUS=RADIUS_PILL,
                  CHECK_ICON=check_icon, FONT_FAMILY=family)
    stylesheet = STYLESHEET
    for key, value in tokens.items():
        stylesheet = stylesheet.replace("@" + key + "@", str(value))
    app.setStyleSheet(stylesheet)


def set_role(widget, role):
    widget.setProperty("role", role)
    widget.style().unpolish(widget)
    widget.style().polish(widget)


def paint_header(painter, rect):
    gradient = QLinearGradient(rect.topLeft(), rect.bottomLeft())
    gradient.setColorAt(0, QColor("#34293f"))
    gradient.setColorAt(1, QColor("#241c2e"))
    painter.fillRect(rect, gradient)


class RoundedPanel(QFrame):
    """A single rounded viewport boundary; cell widgets remain ordinary Qt widgets."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("activityMatrix")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()), RADIUS_PANEL, RADIUS_PANEL)
        self.setMask(QRegion(path.toFillPolygon().toPolygon()))


STYLESHEET = """
QMainWindow, QDialog { background: @BG@; color: @TEXT@; }
QWidget { color: @TEXT@; font-family: "@FONT_FAMILY@"; }
QWidget#appSurface {
    background: qradialgradient(cx:0.48, cy:0.12, radius:1.1,
        fx:0.48, fy:0.12, stop:0 #2a2038, stop:0.48 #191321, stop:1 @BG@);
}
QDialog { background: qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #251c32,stop:1 @BG@); }
QLabel { background: transparent; }
QLabel[role="muted"] { color: @MUTED@; }
QLabel[role="eyebrow"] { color: #d9b9f5; font-size: 12px; }
QLabel[role="brand"] { color: #ead3ff; font-size: 27px; font-weight: bold; }
QLabel[role="twitch"] { color: #e0c7f6; font-size: 16px; }
QLabel[role="title"] { font-size: 34px; font-weight: bold; }
QLabel[role="dialogTitle"] { font-size: 26px; font-weight: bold; }
QLabel[role="badge"] { color: #efddff; background: #483556; border: 1px solid #6d527d; border-radius: 7px; padding: 5px 12px; font-size: 11px; }
QLabel[role="counter"] { color: #ede0fa; background: @ELEVATED@; border: 1px solid #50405f; border-radius: @RADIUS@px; padding: 9px 19px; }
QLabel[role="summary"] {
    color: @TEXT@; font-size: 15px;
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #3d304c,stop:1 #30263d);
    border: 1px solid #564367; border-radius: @PILL_RADIUS@px; padding: 3px 16px;
}
QLabel[role="activityTitle"] { font-size: 16px; font-weight: bold; }
QLabel[role="fieldTitle"] { font-size: 14px; }
QLabel[role="activityHint"], QLabel[role="fieldNote"] { color: @MUTED@; font-size: 12px; }
QLabel[role="toolbarHint"], QLabel[role="status"] { color: @MUTED@; font-size: 12px; }
QLabel[role="statusSaved"] { color: #d3b6f2; font-size: 12px; }
QLabel[role="statusError"] { color: @ERROR@; font-size: 13px; }
QFrame#demoBanner { background: qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #35283f,stop:0.5 #292034,stop:1 #30243d); border: 1px solid #584267; border-radius: @PANEL_RADIUS@px; }
QFrame#topBar { background: transparent; border: 0; }
QFrame#activityMatrix { background: @SURFACE@; border: 1px solid #786087; border-radius: @PANEL_RADIUS@px; }
QPushButton, QToolButton { background: @ELEVATED@; border: 1px solid #53415f; border-radius: @RADIUS@px; padding: 8px 14px; color: @TEXT@; }
QPushButton:hover, QToolButton:hover { background: #3a2b49; border-color: #9874b5; }
QPushButton:pressed, QToolButton:pressed { background: #493457; border-color: #c5a1ee; }
QPushButton:focus, QToolButton:focus { border: 1px solid #e2bcff; }
QPushButton:default { border-color: #e2bcff; }
QPushButton:disabled, QToolButton:disabled { background: #211a2a; color: #86758f; border-color: #382c42; }
QPushButton[variant="primary"] { background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #c69af4,stop:1 #ad7de8); color: #170e23; border-color: #d8b5ff; font-weight: bold; }
QPushButton[variant="primary"]:hover { background: #d1acf8; border-color: #ead3ff; }
QPushButton[variant="primary"]:pressed { background: #9f6dd7; }
QPushButton[variant="primary"]:disabled { background: #493653; color: #a58bad; border-color: #60496c; }
QPushButton[variant="ghost"] { background: transparent; border-color: transparent; color: #dfccea; }
QPushButton[variant="ghost"]:hover { background: #33263f; border-color: #5c446f; }
QPushButton[variant="ghost"]:focus { border-color: #e2bcff; }
QPushButton[variant="danger"] { background: #593044; border-color: #b27892; }
QPushButton[variant="danger"]:hover { background: #733c56; }
QPushButton[variant="class"] { text-align: left; padding: 14px; font-size: 16px; background: @ELEVATED@; }
QPushButton[variant="class"]:hover { background: #3b2c4b; border-color: @ACCENT@; }
QToolButton#settings_button { background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #443151,stop:1 #292033); border-color: #806096; padding: 6px; }
QToolButton#settings_button:hover { background: #493257; border-color: #d5aaf7; }
QToolButton#settings_button::menu-indicator { image: none; }
QToolButton[role="groupArrow"] { background: transparent; border: 1px solid transparent; padding: 0; font-size: 18px; color: #e2c6f8; border-radius: 5px; }
QToolButton[role="groupArrow"]:hover { background: #493457; border-color: #806096; }
QToolButton[role="groupArrow"]:focus { border-color: #e2bcff; }
QLineEdit { background: #18111f; border: 1px solid #625071; border-radius: @RADIUS@px; padding: 5px 9px; selection-background-color: #7753a4; color: @TEXT@; min-height: 21px; }
QLineEdit:hover { border-color: #9b78b2; }
QLineEdit:focus { border-color: #d5a7fa; background: #251a32; }
QLineEdit:disabled { color: #887892; background: #211a2a; border-color: #403247; }
QLineEdit[invalid="true"] { border-color: @ERROR@; }
QCheckBox { spacing: 8px; color: @MUTED@; padding: 2px; border: 1px solid transparent; border-radius: 5px; }
QCheckBox::indicator { width: 19px; height: 19px; border: 1px solid #80638f; border-radius: 5px; background: #18111f; }
QCheckBox::indicator:hover { border-color: #d9b3fa; background: #3a2847; }
QCheckBox::indicator:checked { background: @ACCENT@; border: 1px solid #e3c8ff; image: url(@CHECK_ICON@); }
QCheckBox:focus { border-color: #e2bcff; }
QCheckBox::indicator:disabled { background: #2b2234; border-color: #51405d; }
QCheckBox::indicator:checked:disabled { background: #6c5187; }
QRadioButton { spacing: 12px; padding: 9px 12px; border: 1px solid transparent; border-radius: @RADIUS@px; }
QRadioButton:hover { background: #34253f; }
QRadioButton:checked { background: #30213c; border-color: #745488; }
QRadioButton:focus { border-color: #e2bcff; }
QRadioButton::indicator { width: 19px; height: 19px; border: 1px solid #9174a4; border-radius: 10px; background: #18111f; }
QRadioButton::indicator:checked { background: qradialgradient(cx:0.5,cy:0.5,radius:0.5,fx:0.5,fy:0.5,stop:0 #e1bafa,stop:0.4 #e1bafa,stop:0.5 #6d4c8b,stop:1 #6d4c8b); border: 1px solid #b68cd6; border-radius: 10px; }
QTableWidget { background: @SURFACE@; border: 0; gridline-color: @LINE@; selection-background-color: transparent; }
QWidget[cell="field"] { background: @SURFACE@; }
QWidget[cell="group"] { background: @GROUP@; }
QTableWidget::item { padding: 0; border: 0; }
QHeaderView { background: @ELEVATED@; }
QHeaderView::section { background: @ELEVATED@; color: @MUTED@; border: 0; border-right: 1px solid @LINE@; border-bottom: 1px solid #695077; padding-left: 16px; text-align: left; }
QTableCornerButton::section { background: @ELEVATED@; border: 0; }
QScrollBar:vertical { background: #18121f; width: 11px; margin: 0; }
QScrollBar:horizontal { background: #18121f; height: 11px; margin: 0; }
QScrollBar::handle { background: #695079; border-radius: 5px; min-height: 28px; min-width: 28px; }
QScrollBar::handle:hover { background: #a77cc5; }
QScrollBar::handle:disabled { background: transparent; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; width: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QMenu { background: #241a30; border: 1px solid #715281; border-radius: @RADIUS@px; padding: 6px; }
QMenu::item { padding: 9px 24px 9px 13px; border-radius: 6px; }
QMenu::item:selected { background: #4b325e; }
QMenu::item:disabled { color: #86758f; }
QToolTip { color: @TEXT@; background: #30213f; border: 1px solid #88649e; padding: 7px; }
QProgressBar { background: #44334f; border: 0; border-radius: 2px; max-height: 4px; }
QProgressBar::chunk { background: #c197ef; border-radius: 2px; }
QMessageBox { background: @BG@; }
QMessageBox QLabel { font-size: 14px; }
"""


def label(text: str, role: str = "", parent=None):
    from PySide6.QtWidgets import QLabel
    widget = QLabel(text, parent)
    if role:
        widget.setProperty("role", role)
    return widget


def button(text: str, variant: str = "", parent=None):
    from PySide6.QtWidgets import QPushButton
    widget = QPushButton(text, parent)
    if variant:
        widget.setProperty("variant", variant)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    return widget
