import re

from PySide6.QtCore import Qt, QSignalBlocker, QTimer, Signal
from PySide6.QtWidgets import (
    QCheckBox, QHBoxLayout, QLineEdit, QProgressBar, QVBoxLayout, QWidget,
)

from aion_checklist.ui.theme import label


class IntegerEditor(QLineEdit):
    value_changed = Signal(object)
    invalid_input = Signal(str)

    def __init__(self, activity, value, tr, parent=None):
        super().__init__(parent)
        self.activity = activity
        self.value = value
        self.tr = tr
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setFixedWidth(120)
        self.setPlaceholderText(tr("empty_value"))
        self.setToolTip(tr("integer_error", minimum=activity.minimum, maximum=activity.maximum))
        self.setText("" if value is None else str(value))
        self.save_timer = QTimer(self)
        self.save_timer.setSingleShot(True)
        self.save_timer.setInterval(450)
        self.save_timer.timeout.connect(lambda: self.commit(quiet=True))
        self.editingFinished.connect(self.commit)
        self.textEdited.connect(self.clear_error)
        self.textEdited.connect(lambda: self.save_timer.start())

    def set_value(self, value, *, preserve_draft=False):
        current = "" if self.value is None else str(self.value)
        if preserve_draft and (self.isModified() or self.text() != current):
            self.value = value
            return
        self.save_timer.stop()
        self.value = value
        self.setText("" if value is None else str(value))
        self.setModified(False)
        self.clear_error()

    def clear_error(self):
        self.setProperty("invalid", False)
        self.style().unpolish(self)
        self.style().polish(self)

    def commit(self, quiet=False):
        self.save_timer.stop()
        text = self.text().strip()
        if not text and self.value is None:
            return True
        modified = self.isModified()
        try:
            value = int(text) if re.fullmatch(r"[0-9]+", text) else None
        except ValueError:
            value = None
        if value is None or not self.activity.minimum <= value <= self.activity.maximum:
            if quiet:
                return False
            self.setText("" if self.value is None else str(self.value))
            self.setProperty("invalid", True)
            self.style().unpolish(self)
            self.style().polish(self)
            self.invalid_input.emit(self.tr("integer_error", minimum=self.activity.minimum, maximum=self.activity.maximum))
            return False
        self.setText(str(value))
        self.setModified(False)
        if value != self.value or modified:
            self.value = value
            self.value_changed.emit(value)
        return True


class DurationEditor(QLineEdit):
    value_changed = Signal(object)
    invalid_input = Signal(str)

    def __init__(self, seconds: int, tr, parent=None):
        super().__init__(parent)
        self.value = seconds
        self.tr = tr
        self.setFixedWidth(105)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setInputMask("99:99:99;_")
        self.setText(self.formatted(seconds))
        self.save_timer = QTimer(self)
        self.save_timer.setSingleShot(True)
        self.save_timer.setInterval(450)
        self.save_timer.timeout.connect(lambda: self.commit(quiet=True))
        self.setToolTip(tr("duration_error"))
        self.editingFinished.connect(self.commit)
        self.textEdited.connect(self.clear_error)
        self.textEdited.connect(lambda: self.save_timer.start())

    def set_value(self, value, *, preserve_draft=False):
        if preserve_draft and (self.isModified() or self.text() != self.formatted(self.value)):
            self.value = value
            return
        self.save_timer.stop()
        self.value = value
        self.setText(self.formatted(value))
        self.setModified(False)
        self.clear_error()

    @staticmethod
    def formatted(seconds):
        return f"{seconds // 3600:02}:{seconds % 3600 // 60:02}:{seconds % 60:02}"

    def clear_error(self):
        self.setProperty("invalid", False)
        self.style().unpolish(self)
        self.style().polish(self)

    def commit(self, quiet=False):
        self.save_timer.stop()
        text = self.text()
        modified = self.isModified()
        valid = re.fullmatch(r"[0-9]{2}:[0-5][0-9]:[0-5][0-9]", text)
        seconds = sum(int(part) * factor for part, factor in zip(text.split(":"), (3600, 60, 1))) if valid else -1
        if not 0 <= seconds <= 10800:
            if quiet:
                return False
            self.setText(self.formatted(self.value))
            self.setProperty("invalid", True)
            self.style().unpolish(self)
            self.style().polish(self)
            self.invalid_input.emit(self.tr("duration_error"))
            return False
        self.setModified(False)
        if seconds != self.value or modified:
            self.value = seconds
            self.value_changed.emit(seconds)
        return True


class CheckField(QWidget):
    value_changed = Signal(object)

    def __init__(self, value: bool, tr, parent=None):
        super().__init__(parent)
        self.checkbox = QCheckBox()
        self.checkbox.setChecked(value)
        self.checkbox.setToolTip(tr("mark_done"))
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 0, 12, 0)
        layout.addStretch()
        layout.addWidget(self.checkbox)
        layout.addStretch()
        self.checkbox.toggled.connect(self.value_changed.emit)

    def set_value(self, value, *, preserve_draft=False):
        with QSignalBlocker(self.checkbox):
            self.checkbox.setChecked(bool(value))


class CounterField(QWidget):
    value_changed = Signal(object)
    invalid_input = Signal(str)

    def __init__(self, activity, value, tr, parent=None, *, demo=False):
        super().__init__(parent)
        self.activity = activity
        self.tr = tr
        self.demo = demo
        self.editor = IntegerEditor(activity, value, tr)
        self.editor.value_changed.connect(self._changed)
        self.editor.invalid_input.connect(self.invalid_input)
        layout = QVBoxLayout(self)
        layout.setSpacing(4)
        layout.setContentsMargins(22, 6, 22, 6)
        if activity.parent == "daily_dungeon":
            self.controls = QWidget()
            controls = QHBoxLayout(self.controls)
            controls.setContentsMargins(0, 0, 0, 0)
        else:
            controls = QHBoxLayout()
        controls.setSpacing(7)
        controls.addStretch()
        controls.addWidget(self.editor)
        controls.addWidget(label(f"/ {activity.maximum}", "muted"))
        controls.addStretch()
        if activity.parent == "daily_dungeon":
            layout.addWidget(self.controls)
        else:
            layout.addLayout(controls)
        self.note = label("", "fieldNote")
        self.note.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        if activity.parent == "daily_dungeon":
            self.completed = label(tr("done"), "muted")
            self.completed.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.completed.hide()
            layout.addWidget(self.completed)
        if activity.id == "energy":
            self.progress = QProgressBar()
            self.progress.setRange(0, activity.maximum)
            self.progress.setTextVisible(False)
            layout.addWidget(self.progress)
        self.update_note(value)

    def update_note(self, value):
        key = "initial_required" if value is None else "energy_max" if self.activity.id == "energy" and value == 840 else "energy_demo" if self.demo else "manual_balance"
        self.note.setText(self.tr(key))
        if hasattr(self, "progress"):
            self.progress.setValue(value or 0)
            self.progress.setVisible(value is not None)

    def _changed(self, value):
        self.update_note(value)
        self.value_changed.emit(value)

    def set_value(self, value, *, preserve_draft=False):
        self.editor.set_value(value, preserve_draft=preserve_draft)
        self.update_note(value)

    def set_completed(self, done):
        self.controls.setVisible(not done)
        self.note.setVisible(not done)
        self.completed.setVisible(done)


class CompletionField(QWidget):
    value_changed = Signal(object)
    done_changed = Signal(object)
    invalid_input = Signal(str)

    def __init__(self, activity, value, done, tr, parent=None):
        super().__init__(parent)
        self.is_ascension = activity.id == "ascencion"
        self.editor = DurationEditor(value, tr) if activity.kind == "duration_check" else IntegerEditor(activity, value, tr)
        if self.is_ascension:
            self.editor.setFixedWidth(105)
        self.editor.value_changed.connect(self.value_changed)
        self.editor.invalid_input.connect(self.invalid_input)
        self.checkbox = QCheckBox()
        self.checkbox.setToolTip(tr("mark_done"))
        self.completed = label(tr("done"), "muted")
        self.completed.setMinimumWidth(105)
        self.completed.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 0, 16, 0)
        layout.setSpacing(12)
        layout.addStretch()
        layout.addWidget(self.editor)
        if self.is_ascension:
            layout.addWidget(label(f"/ {activity.maximum}", "muted"))
        layout.addWidget(self.completed)
        layout.addWidget(self.checkbox)
        layout.addStretch()
        self.checkbox.setChecked(done)
        self.set_completed(done)
        self.checkbox.toggled.connect(self._toggled)

    def set_completed(self, done):
        self.editor.setVisible(self.is_ascension or not done)
        self.completed.setVisible(done and not self.is_ascension)

    def set_value(self, value, *, preserve_draft=False):
        self.editor.set_value(value, preserve_draft=preserve_draft)

    def set_done(self, done):
        with QSignalBlocker(self.checkbox):
            self.checkbox.setChecked(bool(done))
        self.set_completed(done)

    def _toggled(self, done):
        # Commit the draft first. Ordinary completion preserves the value;
        # Ascension's counter/checkbox relationship is applied by the session.
        self.editor.commit()
        self.set_completed(done)
        self.done_changed.emit(done)
