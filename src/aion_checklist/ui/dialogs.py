from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup, QDialog, QGridLayout, QHBoxLayout, QLineEdit,
    QRadioButton, QStackedWidget, QVBoxLayout, QWidget,
)

from aion_checklist.domain.models import CLASSES
from aion_checklist.translations import LANGUAGES
from aion_checklist.ui.theme import button, label


class LanguageDialog(QDialog):
    def __init__(self, tr, first_run=False, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("language_title"))
        self.setMinimumWidth(440)
        self.selected_language = tr.language
        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 28, 30, 26)
        layout.setSpacing(16)
        layout.addWidget(label(tr("dialog_brand"), "eyebrow"))
        title = label(tr("language_title"), "dialogTitle")
        title.setWordWrap(True)
        layout.addWidget(title)
        subtitle = label(tr("language_description"), "muted")
        subtitle.setWordWrap(True)
        layout.addWidget(subtitle)
        self.options = QButtonGroup(self)
        for index, code in enumerate(LANGUAGES):
            radio = QRadioButton(tr("language_" + code))
            radio.setObjectName(f"language_{code}")
            radio.setChecked(code == tr.language)
            radio.setMinimumHeight(35)
            self.options.addButton(radio, index)
            layout.addWidget(radio)
        layout.addSpacing(8)
        actions = QHBoxLayout()
        actions.addStretch()
        if not first_run:
            cancel = button(tr("cancel"), "ghost")
            cancel.clicked.connect(self.reject)
            actions.addWidget(cancel)
        confirm = button(tr("continue"), "primary")
        confirm.setDefault(True)
        confirm.clicked.connect(self.confirm)
        actions.addWidget(confirm)
        layout.addLayout(actions)

    def confirm(self):
        self.selected_language = list(LANGUAGES)[self.options.checkedId()]
        self.accept()


class CharacterDialog(QDialog):
    def __init__(self, tr, parent=None):
        super().__init__(parent)
        self.tr = tr
        self.class_name = ""
        self.custom_name = ""
        self.setWindowTitle(tr("add_character"))
        self.setMinimumWidth(600)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 26, 28, 26)
        self.stack = QStackedWidget()
        self.stack.addWidget(self.class_page())
        self.stack.addWidget(self.name_page())
        layout.addWidget(self.stack)

    def class_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(15)
        layout.addWidget(label(self.tr("step_class"), "eyebrow"))
        layout.addWidget(label(self.tr("choose_class"), "dialogTitle"))
        description = label(self.tr("choose_class_description"), "muted")
        description.setWordWrap(True)
        layout.addWidget(description)
        layout.addSpacing(8)
        grid = QGridLayout()
        grid.setSpacing(10)
        for index, class_name in enumerate(CLASSES):
            choice = button(self.tr.class_name(class_name), "class")
            choice.setObjectName(f"class_{class_name}")
            choice.setMinimumSize(164, 60)
            choice.clicked.connect(lambda checked=False, name=class_name: self.select_class(name))
            grid.addWidget(choice, index // 3, index % 3)
        layout.addLayout(grid)
        cancel = button(self.tr("cancel"), "ghost")
        cancel.clicked.connect(self.reject)
        layout.addWidget(cancel, alignment=Qt.AlignmentFlag.AlignRight)
        return page

    def name_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)
        layout.addWidget(label(self.tr("step_name"), "eyebrow"))
        self.class_label = label("", "badge")
        layout.addWidget(self.class_label, alignment=Qt.AlignmentFlag.AlignLeft)
        title = label(self.tr("name_title"), "dialogTitle")
        title.setWordWrap(True)
        layout.addWidget(title)
        description = label(self.tr("name_description"), "muted")
        description.setWordWrap(True)
        layout.addWidget(description)
        self.name_edit = QLineEdit()
        self.name_edit.setObjectName("character_name")
        self.name_edit.setPlaceholderText(self.tr("name_placeholder"))
        self.name_edit.setMinimumHeight(37)
        self.name_edit.setAccessibleName(self.tr("name_title"))
        layout.addWidget(self.name_edit)
        confirm = button(self.tr("confirm"), "primary")
        confirm.clicked.connect(self.confirm)
        self.name_edit.returnPressed.connect(self.confirm)
        layout.addWidget(confirm)
        skip = button(self.tr("skip_step"), "ghost")
        skip.clicked.connect(self.skip)
        layout.addWidget(skip)
        layout.addStretch()
        back = button("‹ " + self.tr("back"), "ghost")
        back.clicked.connect(lambda: self.stack.setCurrentIndex(0))
        layout.addWidget(back, alignment=Qt.AlignmentFlag.AlignLeft)
        return page

    def select_class(self, class_name):
        self.class_name = class_name
        self.class_label.setText(self.tr.class_name(class_name))
        self.stack.setCurrentIndex(1)
        self.name_edit.setFocus()

    def confirm(self):
        if not self.class_name:
            return
        self.custom_name = self.name_edit.text().strip()
        self.accept()

    def skip(self):
        self.custom_name = ""
        self.accept()


class RenameDialog(QDialog):
    def __init__(self, character, tr, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("edit_name"))
        self.setMinimumWidth(440)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 26, 26, 26)
        layout.setSpacing(15)
        layout.addWidget(label(tr.class_name(character.class_name), "badge"), alignment=Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(label(tr("edit_name"), "dialogTitle"))
        layout.addWidget(label(tr("edit_description"), "muted"))
        self.name_edit = QLineEdit(character.custom_name)
        self.name_edit.setPlaceholderText(tr("name_placeholder"))
        self.name_edit.setAccessibleName(tr("name_title"))
        layout.addWidget(self.name_edit)
        actions = QHBoxLayout()
        actions.addStretch()
        cancel = button(tr("cancel"), "ghost")
        cancel.clicked.connect(self.reject)
        actions.addWidget(cancel)
        save = button(tr("save"), "primary")
        save.setDefault(True)
        save.clicked.connect(self.accept)
        actions.addWidget(save)
        layout.addLayout(actions)
        self.name_edit.selectAll()
