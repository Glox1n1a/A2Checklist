import sqlite3
from dataclasses import replace

from PySide6.QtCore import QPoint, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPalette
from PySide6.QtWidgets import (
    QApplication, QAbstractItemView, QFrame, QHBoxLayout, QHeaderView, QMenu, QSizePolicy,
    QStackedLayout, QTableWidget, QToolButton, QVBoxLayout, QWidget,
)

from aion_checklist.domain.activities import ACTIVITIES, BY_ID, TEMPORAL_RULES, FieldKind, Scope
from aion_checklist.domain.schedules import RuleMode
from aion_checklist.domain.models import CLASS_COLORS
from aion_checklist.domain.validation import ValidationError
from aion_checklist.ui.components import CheckField, CompletionField, CounterField
from aion_checklist.ui.theme import (
    ACCENT, GROUP_SURFACE, LINE, MUTED, SURFACE, TEXT, ACTIVITY_WIDTH,
    CHARACTER_WIDTH, HEADER_HEIGHT, ROW_GROUP, ROW_FIELD, ROW_ENERGY,
    ROW_TICKETS, ROW_COMPOUND, SPACE_XS, SPACE_SM, SPACE_MD,
    RoundedPanel, button, label, paint_header,
)
from aion_checklist.ui.time_display import TimeDisplay


# Presentation-only wrappers: the original field IDs, definitions and rules
# continue to be used by the session and database.
COLLAPSIBLE_FIELDS = {"nightmare": "nightmare_group", "ascencion": "ascencion_group", "ludra": "ludra_group"}


def panel_rows():
    for activity in ACTIVITIES:
        if activity.id in COLLAPSIBLE_FIELDS:
            group_id = COLLAPSIBLE_FIELDS[activity.id]
            yield replace(activity, id=group_id, kind=FieldKind.GROUP)
            yield replace(activity, parent=group_id)
        else:
            yield activity


PANEL_ROWS = tuple(panel_rows())
PANEL_BY_ID = {activity.id: activity for activity in PANEL_ROWS}
PANEL_GROUPS = tuple(activity.id for activity in PANEL_ROWS if activity.kind == FieldKind.GROUP)


class ActivityHeader(QHeaderView):
    def __init__(self, tr, parent=None):
        super().__init__(Qt.Orientation.Horizontal, parent)
        self.tr = tr
        self.setFixedHeight(HEADER_HEIGHT)
        self.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)

    def paintSection(self, painter, rect, logical_index):
        painter.save()
        paint_header(painter, rect)
        painter.setPen(QColor(ACCENT))
        font = QFont(QApplication.font())
        font.setPixelSize(18)
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(rect.adjusted(26, 12, -12, -34), Qt.AlignmentFlag.AlignVCenter, self.tr("activities"))
        painter.setPen(QColor(MUTED))
        font.setPixelSize(12)
        font.setBold(False)
        painter.setFont(font)
        painter.drawText(rect.adjusted(26, 40, -12, -12), Qt.AlignmentFlag.AlignVCenter, self.tr("activities_subtitle"))
        painter.setPen(QColor(LINE))
        painter.drawLine(rect.bottomLeft(), rect.bottomRight())
        painter.drawLine(rect.topRight(), rect.bottomRight())
        painter.restore()


class CharacterHeader(QHeaderView):
    def __init__(self, session, tr, parent=None):
        super().__init__(Qt.Orientation.Horizontal, parent)
        self.session = session
        self.tr = tr
        self.setFixedHeight(HEADER_HEIGHT)
        self.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        self.setSectionsClickable(True)
        self.setHighlightSections(False)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(tr("characters_hint"))

    def paintSection(self, painter: QPainter, rect: QRect, index: int):
        if index >= len(self.session.characters):
            return
        character = self.session.characters[index]
        painter.save()
        painter.setClipRect(rect)
        paint_header(painter, rect)
        color = QColor(CLASS_COLORS[character.class_name])
        painter.fillRect(QRect(rect.x() + 22, rect.y() + 13, 3, 46), color)
        font = QFont(QApplication.font())
        font.setPixelSize(11)
        painter.setFont(font)
        painter.setPen(color)
        painter.drawText(rect.adjusted(39, 8, -32, -49), Qt.AlignmentFlag.AlignVCenter, f"{index + 1:02}")
        painter.setPen(QColor(MUTED))
        painter.drawText(rect.adjusted(rect.width() - 31, 8, -10, -49), Qt.AlignmentFlag.AlignVCenter, "•••")
        font.setPixelSize(20)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor(TEXT))
        title_rect = rect.adjusted(39, 24, -18, -22)
        title = painter.fontMetrics().elidedText(self.tr.character_name(character), Qt.TextElideMode.ElideRight, title_rect.width())
        painter.drawText(title_rect, Qt.AlignmentFlag.AlignVCenter, title)
        font.setPixelSize(13)
        font.setBold(False)
        painter.setFont(font)
        painter.setPen(color if character.custom_name else QColor(MUTED))
        secondary = self.tr.class_name(character.class_name) if character.custom_name else ""
        painter.drawText(rect.adjusted(39, 49, -14, -7), Qt.AlignmentFlag.AlignVCenter, secondary)
        painter.setPen(QColor(LINE))
        painter.drawLine(rect.bottomLeft(), rect.bottomRight())
        painter.drawLine(rect.topRight(), rect.bottomRight())
        painter.restore()


class Dashboard(QWidget):
    invalid_input = Signal(str)
    edit_character = Signal(str)
    delete_character = Signal(str)
    add_character = Signal()
    progress_saved = Signal()

    def __init__(self, session, tr, parent=None, *, time_display=None):
        super().__init__(parent)
        self.session = session
        self.tr = tr
        self.time_display = time_display or TimeDisplay(tr)
        self.expanded = {group: group in ("account", "abyss") for group in PANEL_GROUPS}
        self.cells = {}
        self._save_failed = False
        self.summaries = {}
        self.arrows = {}
        self.activity_labels = {}
        self.hint_labels = {}
        self.row_for = {activity.id: index for index, activity in enumerate(PANEL_ROWS)}
        self.stack = QStackedLayout(self)
        self.stack.setContentsMargins(0, 0, 0, 0)
        self.matrix = RoundedPanel()
        matrix_layout = QHBoxLayout(self.matrix)
        matrix_layout.setContentsMargins(1, 1, 1, 1)
        matrix_layout.setSpacing(0)
        self.labels_table = self.create_table(1)
        self.labels_table.setObjectName("activity_labels")
        self.labels_table.setFixedWidth(ACTIVITY_WIDTH)
        self.labels_table.setHorizontalHeader(ActivityHeader(tr))
        self.labels_table.setColumnWidth(0, ACTIVITY_WIDTH)
        self.labels_table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.labels_table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        self.labels_table.horizontalScrollBar().setEnabled(False)
        self.table = self.create_table(len(session.characters))
        self.table.setObjectName("character_matrix")
        self.table.setHorizontalHeader(CharacterHeader(session, tr))
        self.table.horizontalHeader().sectionClicked.connect(self.character_menu)
        self.table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        self.labels_table.verticalScrollBar().valueChanged.connect(self.table.verticalScrollBar().setValue)
        self.table.verticalScrollBar().valueChanged.connect(self.labels_table.verticalScrollBar().setValue)
        matrix_layout.addWidget(self.labels_table)
        matrix_layout.addWidget(self.table, 1)
        self.stack.addWidget(self.matrix)
        self.empty = self.empty_page()
        self.stack.addWidget(self.empty)
        self.rebuild()

    @staticmethod
    def create_table(columns):
        table = QTableWidget(len(PANEL_ROWS), columns)
        table.setFrameShape(QFrame.Shape.NoFrame)
        table.setShowGrid(True)
        table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        table.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        table.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        table.verticalHeader().hide()
        table.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        return table

    def empty_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addStretch()
        heading = label(self.tr("empty_title"), "dialogTitle")
        heading.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(heading)
        description = label(self.tr("demo_empty_description" if self.session.is_demo else "empty_description"), "muted")
        description.setWordWrap(True)
        description.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(description)
        layout.addSpacing(15)
        add = button(self.tr("add_character"), "primary")
        add.clicked.connect(self.add_character)
        layout.addWidget(add, alignment=Qt.AlignmentFlag.AlignCenter)
        layout.addStretch()
        return page

    def rebuild(self):
        self.commit_pending()
        scroll_y = self.table.verticalScrollBar().value()
        scroll_x = self.table.horizontalScrollBar().value()
        self.table.clearContents()
        self.labels_table.clearContents()
        self.table.setColumnCount(len(self.session.characters))
        self.cells.clear()
        self.summaries.clear()
        self.arrows.clear()
        self.activity_labels.clear()
        self.hint_labels.clear()
        for col, character in enumerate(self.session.characters):
            self.table.setColumnWidth(col, CHARACTER_WIDTH)
            self.table.setHorizontalHeaderItem(col, self.header_item(character))
        for row, activity in enumerate(PANEL_ROWS):
            height = ROW_ENERGY if activity.id == "energy" else ROW_TICKETS if activity.id in ("nightmare", "stacked_energy", "daily_dungeon_tickets", "daily_dungeon_bonus") else ROW_COMPOUND if activity.kind in (FieldKind.DURATION_CHECK, FieldKind.INTEGER_CHECK) else ROW_GROUP if activity.kind == FieldKind.GROUP else ROW_FIELD
            self.labels_table.setRowHeight(row, height)
            self.table.setRowHeight(row, height)
            self.labels_table.setCellWidget(row, 0, self.activity_label(activity))
            for col, character in enumerate(self.session.characters):
                field = self.activity_cell(activity, character)
                self.table.setCellWidget(row, col, field)
                self.cells[(character.id, activity.id)] = field
        self.apply_expansion()
        self.table.horizontalHeader().viewport().update()
        self.stack.setCurrentWidget(self.matrix if self.session.characters else self.empty)
        self.table.verticalScrollBar().setValue(scroll_y)
        self.table.horizontalScrollBar().setValue(scroll_x)
        self.refresh_timing()
        QTimer.singleShot(0, self.fit_columns)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        QTimer.singleShot(0, self.fit_columns)

    def fit_columns(self):
        # Fill the available width for a small roster, preserving the original
        # minimum column width and horizontal scrolling for larger rosters.
        count = self.table.columnCount()
        if count:
            width = max(CHARACTER_WIDTH, self.table.viewport().width() // count)
            for index in range(count):
                self.table.setColumnWidth(index, width)

    def header_item(self, character):
        from PySide6.QtWidgets import QTableWidgetItem
        item = QTableWidgetItem(self.tr.character_name(character))
        item.setToolTip(f"{self.tr.character_name(character)}\n{self.tr.class_name(character.class_name)}")
        return item

    def activity_label(self, activity):
        widget = QWidget()
        self.activity_labels[activity.id] = widget
        self.color_cell(widget, activity.kind == FieldKind.GROUP)
        if activity.id in COLLAPSIBLE_FIELDS:
            # Keep the existing title and description in the group header;
            # the child row contains only the original editing controls.
            self.hint_labels[activity.id] = self.hint_labels[activity.parent]
            return widget
        layout = QHBoxLayout(widget)
        layout.setContentsMargins(20 if activity.kind == FieldKind.GROUP else 28, SPACE_XS, SPACE_SM, SPACE_XS)
        layout.setSpacing(SPACE_MD)
        if activity.kind == FieldKind.GROUP:
            arrow = QToolButton()
            arrow.setFixedSize(25, 28)
            arrow.setProperty("role", "groupArrow")
            arrow.clicked.connect(lambda checked=False, key=activity.id: self.toggle_group(key))
            arrow.setCursor(Qt.CursorShape.PointingHandCursor)
            layout.addWidget(arrow)
            self.arrows[activity.id] = arrow
        elif activity.parent:
            tick = label("·", "eyebrow")
            tick.setFixedWidth(12)
            layout.addWidget(tick)
        text_layout = QVBoxLayout()
        text_layout.setSpacing(1)
        title = self.tr.activity_name(activity)
        name = label(title, "activityTitle" if activity.kind == FieldKind.GROUP else "fieldTitle")
        text_layout.addWidget(name)
        if activity.hint_key:
            hint_key = "demo_shared" if self.session.is_demo and activity.scope == Scope.SHARED else activity.hint_key
            hint = label(self.tr(hint_key), "activityHint")
            text_layout.addWidget(hint)
            self.hint_labels[activity.id] = hint
        layout.addLayout(text_layout)
        layout.addStretch()
        return widget

    @staticmethod
    def color_cell(widget, is_group=False):
        widget.setProperty("cell", "group" if is_group else "field")
        widget.setBackgroundRole(QPalette.ColorRole.Window)
        palette = widget.palette()
        palette.setColor(QPalette.ColorRole.Window, QColor(GROUP_SURFACE if is_group else SURFACE))
        widget.setAutoFillBackground(True)
        widget.setPalette(palette)

    def activity_cell(self, activity, character):
        if activity.kind == FieldKind.GROUP:
            cell = QWidget()
            layout = QHBoxLayout(cell)
            layout.setContentsMargins(SPACE_SM, SPACE_XS, SPACE_SM, SPACE_XS)
            summary = label(self.summary(activity.id, character.id), "summary")
            summary.setAlignment(Qt.AlignmentFlag.AlignCenter)
            summary.setMinimumWidth(90)
            summary.setFixedHeight(32)
            summary.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
            layout.addStretch()
            layout.addWidget(summary)
            layout.addStretch()
            self.summaries[(character.id, activity.id)] = summary
        else:
            value = self.session.get_value(character.id, activity.id)
            if activity.kind == FieldKind.CHECK:
                cell = CheckField(bool(value), self.tr)
            elif activity.kind == FieldKind.INTEGER:
                cell = CounterField(activity, value, self.tr, demo=self.session.is_demo)
                if activity.parent == "daily_dungeon":
                    cell.set_completed(self.session.get_value(character.id, "daily_dungeon_completed"))
            else:
                done = self.session.get_value(character.id, activity.id + ".done")
                cell = CompletionField(activity, value, bool(done), self.tr)
                cell.done_changed.connect(lambda checked, cid=character.id, key=activity.id: self.update_value(cid, key + ".done", checked))
            cell.value_changed.connect(lambda value, cid=character.id, key=activity.id: self.update_value(cid, key, value))
            if hasattr(cell, "invalid_input"):
                cell.invalid_input.connect(self.invalid_input)
            field_name = self.tr.activity_name(activity)
            accessible_name = self.tr("input_label", activity=field_name, character=self.tr.character_name(character))
            if hasattr(cell, "editor"):
                cell.editor.setAccessibleName(accessible_name)
                cell.editor.setObjectName(f"field_{character.id}_{activity.id}")
            if hasattr(cell, "checkbox"):
                cell.checkbox.setAccessibleName(accessible_name + " — " + self.tr("mark_done"))
                cell.checkbox.setObjectName(f"check_{character.id}_{activity.id}")
        self.color_cell(cell, activity.kind == FieldKind.GROUP)
        return cell

    def summary(self, group_id, character_id):
        if group_id == "account":
            value = self.session.get_value(character_id, "energy")
            return f"{value} / 840" if value is not None else self.tr("initial_required")
        if group_id == COLLAPSIBLE_FIELDS["nightmare"]:
            value = self.session.get_value(character_id, "nightmare")
            return f"{value} / {BY_ID['nightmare'].maximum}" if value is not None else self.tr("initial_required")
        if group_id == COLLAPSIBLE_FIELDS["ascencion"]:
            return f"{self.session.get_value(character_id, 'ascencion')} / 3"
        if group_id == "daily_dungeon":
            return (self.tr("done") if self.session.get_value(character_id, "daily_dungeon_completed")
                    else f"{self.session.get_value(character_id, 'daily_dungeon_tickets')} / 14")
        children = [a for a in PANEL_ROWS if a.parent == group_id]
        count = sum(bool(self.session.get_value(character_id, a.id + ".done" if a.kind in (FieldKind.DURATION_CHECK, FieldKind.INTEGER_CHECK) else a.id)) for a in children)
        return f"{count} / {len(children)}"

    def update_value(self, character_id, field_id, value):
        activity = BY_ID[field_id.removesuffix(".done")]
        try:
            changes = self.session.set_value(character_id, field_id, value)
        except ValidationError as error:
            self._save_failed = True
            self.sync_fields([character_id], [field_id])
            self.sync_temporal_changes()
            self.invalid_input.emit(self.tr(error.key, **error.values))
            return
        except sqlite3.Error:
            self._save_failed = True
            self.sync_fields([character_id], [field_id])
            self.sync_temporal_changes()
            self.invalid_input.emit(self.tr("save_error"))
            return
        characters = [character_id]
        if activity.scope == Scope.SHARED and (not self.session.is_demo or activity.parent == "daily_dungeon"):
            characters = [character.id for character in self.session.characters]
        self.sync_fields(characters, changes)
        self.sync_temporal_changes()
        self.refresh_timing()
        if not self.session.is_demo:
            self.progress_saved.emit()

    def sync_fields(self, character_ids, field_ids, *, preserve_draft=False):
        for character_id in character_ids:
            for field_id in field_ids:
                activity = PANEL_BY_ID[field_id.removesuffix(".done")]
                cell = self.cells[(character_id, activity.id)]
                value = self.session.get_value(character_id, field_id)
                if field_id.endswith(".done"):
                    cell.set_done(value)
                else:
                    cell.set_value(value, preserve_draft=preserve_draft)
                if field_id == "daily_dungeon_completed":
                    for key in ("daily_dungeon_tickets", "daily_dungeon_bonus"):
                        self.cells[(character_id, key)].set_completed(value)
                if activity.parent:
                    self.summaries[(character_id, activity.parent)].setText(self.summary(activity.parent, character_id))

    def sync_temporal_changes(self):
        if self.session.is_demo:
            return
        for (cid, key) in self.session.take_temporal_changes():
            characters = [character.id for character in self.session.characters] if cid is None else [cid]
            characters = [character_id for character_id in characters if (character_id, key.removesuffix(".done")) in self.cells]
            self.sync_fields(characters, [key], preserve_draft=True)

    def refresh_timing(self):
        if self.session.is_demo:
            return
        now = self.session.now()
        display = self.time_display
        for activity in PANEL_ROWS:
            rule_id = activity.rule
            if activity.id in ("breeze", "crafted", "transcendence"):
                rule_id = "weekly"
            if not rule_id:
                continue
            rule = TEMPORAL_RULES[rule_id]
            next_event = rule.schedule.next_after(now)
            if rule.mode == RuleMode.RESET:
                tooltip = self.tr("reset_at", event=display.event(next_event))
                if rule_id == "siege":
                    tooltip += "\n" + self.tr("reset_at", event=display.event(rule.schedule.next_after(next_event)))
                if activity.hint_key == "weekly":
                    self.hint_labels[activity.id].setText(self.tr("reset_short", event=display.event(next_event, short=True)))
                elif activity.id in ("reshanta", "siege"):
                    key = "duration_reset_short" if activity.id == "reshanta" else "siege_reset_short"
                    self.hint_labels[activity.id].setText(self.tr(key, event=display.event(next_event, short=True)))
            elif activity.id == "energy":
                events = rule.schedule.next_occurrences(now, 8)
                tooltip = self.tr("energy_schedule") + "\n" + "\n".join(display.event(event) for event in events)
            else:
                tooltip = self.tr("tickets_at", event=display.event(next_event))
            self.activity_labels[activity.id].setToolTip(tooltip)
            if activity.id not in ("energy", "nightmare"):
                continue
            for character in self.session.characters:
                cell = self.cells[(character.id, activity.id)]
                value = self.session.get_value(character.id, activity.id)
                credit = self.session.next_credit(character.id, activity.id, now)
                if value is None:
                    text = self.tr("initial_required")
                elif credit is None:
                    text = self.tr("energy_paused")
                elif value == rule.cap:
                    text = self.tr("credit_capped_countdown", countdown=display.countdown(credit, now))
                else:
                    text = self.tr("credit_countdown", amount=rule.credit, countdown=display.countdown(credit, now))
                cell.note.setText(text)
                cell.setToolTip(tooltip if credit is None else self.tr("credit_at", event=display.event(credit)) + "\n\n" + tooltip)

    def commit_pending(self, *, confirm=False):
        # Includes edits still focused when the window closes or columns rebuild.
        if confirm:
            self._save_failed = False
        valid = True
        for cell in list(self.cells.values()):
            if hasattr(cell, "editor"):
                valid = cell.editor.commit() and valid
        return valid and not self._save_failed

    def toggle_group(self, group_id):
        self.expanded[group_id] = not self.expanded[group_id]
        self.apply_expansion()

    def expand_all(self, expanded):
        self.expanded = dict.fromkeys(PANEL_GROUPS, expanded)
        self.apply_expansion()

    def apply_expansion(self):
        for row, activity in enumerate(PANEL_ROWS):
            hidden = activity.parent is not None and not self.expanded[activity.parent]
            self.labels_table.setRowHidden(row, hidden)
            self.table.setRowHidden(row, hidden)
        for group_id, arrow in self.arrows.items():
            expanded = self.expanded[group_id]
            arrow.setText("▾" if expanded else "▸")
            arrow.setAccessibleName(self.tr("group_close" if expanded else "group_open", activity=self.tr.activity_name(PANEL_BY_ID[group_id])))
            arrow.setToolTip(arrow.accessibleName())

    def character_menu(self, index):
        if index >= len(self.session.characters):
            return
        character = self.session.characters[index]
        menu = QMenu(self)
        edit = menu.addAction(self.tr("edit_name"))
        delete = menu.addAction(self.tr("delete_character"))
        header = self.table.horizontalHeader()
        position = header.mapToGlobal(QPoint(header.sectionViewportPosition(index) + 10, header.height() - 8))
        action = menu.exec(position)
        if action == edit:
            self.edit_character.emit(character.id)
        elif action == delete:
            self.delete_character.emit(character.id)
