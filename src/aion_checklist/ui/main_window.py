from pathlib import Path
import sqlite3
import sys

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import QApplication, QDialog, QFrame, QHBoxLayout, QMainWindow, QMenu, QMessageBox, QToolButton, QVBoxLayout, QWidget

from aion_checklist import __version__
from aion_checklist.ui.dashboard import Dashboard
from aion_checklist.domain.validation import ValidationError
from aion_checklist.ui.dialogs import CharacterDialog, LanguageDialog, RenameDialog
from aion_checklist.ui.theme import SPACE_SM, SPACE_MD, SPACE_LG, button, label, set_role
from aion_checklist.ui.time_display import TimeDisplay
from aion_checklist.ui.system_events import SystemTimeEvents


ASSETS = Path(__file__).resolve().parents[1] / "assets"


class MainWindow(QMainWindow):
    def __init__(self, session, settings, tr, *, local_time=None):
        super().__init__()
        self.session = session
        self.settings = settings
        self.tr = tr
        self.demo = session.is_demo
        self._closed = False
        self.updater = None
        self._update_closing = False
        self.time_display = TimeDisplay(tr, local_time)
        self.resize(1250, 920)
        self.setMinimumSize(940, 650)
        self.toast_timer = QTimer(self)
        self.toast_timer.setSingleShot(True)
        self.toast_timer.timeout.connect(self.clear_status)
        self.build_ui()
        self.time_timer = QTimer(self)
        self.time_timer.setInterval(1000)
        self.time_timer.timeout.connect(self.refresh_time)
        self.system_events = None
        if not self.demo:
            self.system_events = SystemTimeEvents(self.refresh_time)
            QApplication.instance().installNativeEventFilter(self.system_events)
            QApplication.instance().applicationStateChanged.connect(self.application_state_changed)
            self.time_timer.start()
            self.refresh_time()

    def build_ui(self, expanded=None, scroll=None):
        old = self.centralWidget()
        self.setWindowTitle(self.tr("app_title_demo" if self.demo else "app_title"))
        self.setWindowIcon(QIcon(str(ASSETS / "app.ico")))
        root = QWidget()
        root.setObjectName("appSurface")
        layout = QVBoxLayout(root)
        layout.setContentsMargins(SPACE_LG, 0, SPACE_LG, SPACE_MD)
        layout.setSpacing(SPACE_MD)
        layout.addWidget(self.top_bar())
        layout.addLayout(self.title_row())
        layout.addWidget(self.demo_banner())
        toolbar = QHBoxLayout()
        hint = label(self.tr("characters_hint"), "toolbarHint")
        toolbar.addWidget(hint)
        toolbar.addStretch()
        expand = button(self.tr("expand_all"), "ghost")
        expand.setObjectName("expand_all")
        collapse = button(self.tr("collapse_all"), "ghost")
        collapse.setObjectName("collapse_all")
        toolbar.addWidget(expand)
        toolbar.addWidget(collapse)
        layout.addLayout(toolbar)
        self.dashboard = Dashboard(self.session, self.tr, time_display=self.time_display)
        self.dashboard.invalid_input.connect(self.show_error)
        self.dashboard.progress_saved.connect(lambda: self.show_status(self.tr("autosaved")))
        self.dashboard.edit_character.connect(self.rename_character)
        self.dashboard.delete_character.connect(self.delete_character)
        self.dashboard.add_character.connect(self.add_character)
        expand.clicked.connect(lambda: self.dashboard.expand_all(True))
        collapse.clicked.connect(lambda: self.dashboard.expand_all(False))
        if expanded:
            self.dashboard.expanded.update(expanded)
            self.dashboard.apply_expansion()
        layout.addWidget(self.dashboard, 1)
        footer = QHBoxLayout()
        self.status_label = label(self.tr("footer_demo" if self.demo else "footer_saved"), "status")
        footer.addWidget(self.status_label, 1)
        self.update_button = button(self.tr("update_action"), "primary")
        self.update_button.setObjectName("update_button")
        self.update_button.clicked.connect(self.request_update)
        self.update_button.hide()
        footer.addWidget(self.update_button)
        footer.addWidget(label(self.tr("footer_local"), "eyebrow"))
        layout.addLayout(footer)
        self.setCentralWidget(root)
        self.refresh_update_button()
        if old:
            old.deleteLater()
        if scroll:
            QTimer.singleShot(0, lambda: self.restore_scroll(scroll))

    def restore_scroll(self, scroll):
        self.dashboard.table.horizontalScrollBar().setValue(scroll[0])
        self.dashboard.table.verticalScrollBar().setValue(scroll[1])

    def top_bar(self):
        frame = QFrame()
        frame.setObjectName("topBar")
        frame.setFixedHeight(74)
        layout = QHBoxLayout(frame)
        layout.setContentsMargins(0, 4, 0, 4)
        layout.setSpacing(SPACE_MD)
        gear = QToolButton()
        gear.setObjectName("settings_button")
        gear.setIcon(QIcon(str(ASSETS / "gear.svg")))
        gear.setIconSize(QSize(21, 21))
        gear.setFixedSize(46, 42)
        gear.setToolTip(self.tr("settings"))
        gear.setAccessibleName(self.tr("settings"))
        menu = QMenu(gear)
        menu.addAction(self.tr("change_language"), self.change_language)
        gear.setMenu(menu)
        gear.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        layout.addWidget(gear)
        brand = label("AION 2", "brand")
        layout.addWidget(brand)
        layout.addWidget(label("/  " + self.tr("brand_subtitle"), "eyebrow"))
        layout.addStretch()
        twitch = label("")
        twitch.setPixmap(QIcon(str(ASSETS / "twitch.svg")).pixmap(23, 27))
        layout.addWidget(twitch)
        twitch_name = label("Twitch.tv/Glox1n1a_", "twitch")
        layout.addWidget(twitch_name)
        butterfly = label("")
        butterfly.setObjectName("twitch_butterfly")
        butterfly.setFixedSize(64, 62)
        butterfly.setAlignment(Qt.AlignmentFlag.AlignCenter)
        butterfly.setPixmap(QPixmap(str(ASSETS / "butterfly.png")).scaled(
            QSize(64, 62), Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation))
        butterfly.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        layout.addWidget(butterfly)
        return frame

    def title_row(self):
        row = QHBoxLayout()
        title = QVBoxLayout()
        title.setSpacing(3)
        title.addWidget(label(self.tr("dashboard"), "title"))
        title.addWidget(label(self.tr("dashboard_description"), "muted"))
        row.addLayout(title)
        row.addStretch()
        self.count_label = label(self.character_count_text(), "counter")
        row.addWidget(self.count_label)
        row.addSpacing(6)
        add = button(self.tr("add_character"), "primary")
        add.setObjectName("add_character")
        add.clicked.connect(self.add_character)
        row.addWidget(add)
        return row

    def demo_banner(self):
        frame = QFrame()
        frame.setObjectName("demoBanner")
        layout = QHBoxLayout(frame)
        layout.setContentsMargins(SPACE_MD, SPACE_SM, SPACE_MD, SPACE_SM)
        layout.setSpacing(SPACE_MD)
        badge = label(self.tr("demo_badge" if self.demo else "saved_badge"), "badge")
        layout.addWidget(badge)
        description = label(self.tr("demo_description" if self.demo else "saved_description"), "muted")
        self.profile_description = description
        description.setWordWrap(True)
        layout.addWidget(description, 1)
        details = button(self.tr("demo_more" if self.demo else "stage_more"), "ghost")
        details.setToolTip(self.tr("demo_tooltip" if self.demo else "stage_tooltip"))
        details.clicked.connect(self.about_demo)
        layout.addWidget(details)
        return frame

    def about_demo(self):
        dialog = QMessageBox(self)
        dialog.setWindowTitle(self.tr("demo_title" if self.demo else "stage_title", version=__version__))
        dialog.setText(self.tr("demo_details" if self.demo else "stage_details"))
        dialog.addButton(self.tr("close"), QMessageBox.ButtonRole.AcceptRole)
        check = dialog.addButton(self.tr("update_check"), QMessageBox.ButtonRole.ActionRole) if self.updater else None
        dialog.exec()
        if check is not None and dialog.clickedButton() == check:
            self.updater.check(force=True)

    def attach_updater(self, updater):
        self.updater = updater
        updater.changed.connect(self.refresh_update_button)
        updater.failed.connect(self.update_error)
        updater.notice.connect(lambda key: self.show_status(self.tr(key)))
        updater.downloaded.connect(self.prepare_update)
        updater.close_requested.connect(self.close_for_update)
        self.refresh_update_button()

    def refresh_update_button(self):
        if not self.updater:
            return
        state = self.updater.state
        self.update_button.setVisible(state in ('available', 'downloading', 'ready', 'preparing'))
        self.update_button.setEnabled(state == 'available')
        key = 'update_download_progress' if state == 'downloading' else 'update_preparing' if state in ('ready', 'preparing') else 'update_action'
        self.update_button.setText(self.tr(key, percent=self.updater.progress))
        if self.updater.manifest:
            self.update_button.setToolTip(self.tr('update_available', version=self.updater.manifest['version']))

    def request_update(self):
        if not getattr(sys, 'frozen', False) or not (Path(sys.executable).parent / 'unins000.exe').is_file():
            self.show_error(self.tr('update_requires_install'))
            return
        self.updater.download()

    def prepare_update(self):
        self.time_timer.stop()
        self.centralWidget().setEnabled(False)
        if not self.dashboard.commit_pending(confirm=True):
            self.updater.state = 'available'
            self.update_error('update_save_error')
            return
        self.updater.launch(Path(sys.executable).parent, self.tr.language)

    def update_error(self, key):
        self.centralWidget().setEnabled(True)
        if not self.demo and not self._closed:
            self.time_timer.start()
        self.refresh_update_button()
        self.show_error(self.tr(key))

    def close_for_update(self):
        self._update_closing = True
        self.close()

    def add_character(self):
        self.dashboard.commit_pending()
        dialog = CharacterDialog(self.tr, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            try:
                self.session.add(dialog.class_name, dialog.custom_name)
            except (ValidationError, sqlite3.Error) as error:
                self.operation_error(error)
                return
            self.refresh_characters()
            QTimer.singleShot(0, lambda: self.dashboard.table.horizontalScrollBar().setValue(self.dashboard.table.horizontalScrollBar().maximum()))
            self.show_status(self.tr("demo_status_added" if self.demo else "status_added"))

    def character(self, character_id):
        return next(c for c in self.session.characters if c.id == character_id)

    def rename_character(self, character_id):
        self.dashboard.commit_pending()
        character = self.character(character_id)
        dialog = RenameDialog(character, self.tr, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            try:
                self.session.rename(character_id, dialog.name_edit.text())
            except (ValidationError, sqlite3.Error) as error:
                self.operation_error(error)
                return
            self.refresh_characters()
            self.show_status(self.tr("demo_status_renamed" if self.demo else "status_renamed"))

    def delete_character(self, character_id):
        self.dashboard.commit_pending()
        character = self.character(character_id)
        dialog = QMessageBox(self)
        dialog.setWindowTitle(self.tr("delete_title"))
        dialog.setTextFormat(Qt.TextFormat.PlainText)
        dialog.setText(self.tr("demo_delete_question" if self.demo else "delete_question", name=self.tr.character_name(character), class_name=self.tr.class_name(character.class_name)))
        dialog.setInformativeText(self.tr("demo_delete_detail" if self.demo else "delete_detail"))
        cancel = dialog.addButton(self.tr("cancel"), QMessageBox.ButtonRole.RejectRole)
        delete = dialog.addButton(self.tr("delete"), QMessageBox.ButtonRole.DestructiveRole)
        delete.setProperty("variant", "danger")
        dialog.setDefaultButton(cancel)
        dialog.exec()
        if dialog.clickedButton() == delete:
            try:
                self.session.remove(character_id)
            except (ValidationError, sqlite3.Error) as error:
                self.operation_error(error)
                return
            self.refresh_characters()
            self.show_status(self.tr("demo_status_deleted" if self.demo else "status_deleted"))

    def refresh_characters(self):
        self.dashboard.rebuild()
        self.count_label.setText(self.character_count_text())
        self.refresh_time()

    def character_count_text(self):
        count = len(self.session.characters)
        return self.tr("character_count_one") if count == 1 else self.tr("character_count", count=count)

    def change_language(self):
        self.dashboard.commit_pending()
        dialog = LanguageDialog(self.tr, parent=self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self.settings.set("language", dialog.selected_language)
        except sqlite3.Error as error:
            self.operation_error(error)
            return
        self.tr.set_language(dialog.selected_language)
        expanded = self.dashboard.expanded.copy()
        scroll = (self.dashboard.table.horizontalScrollBar().value(), self.dashboard.table.verticalScrollBar().value())
        self.build_ui(expanded, scroll)
        self.refresh_time()
        self.show_status(self.tr("saved_language"))

    def show_error(self, message):
        self.status_label.setText(message)
        set_role(self.status_label, "statusError")
        self.toast_timer.start(7000)

    def show_status(self, message):
        self.status_label.setText(message)
        set_role(self.status_label, "statusSaved")
        self.toast_timer.start(5000)

    def clear_status(self):
        self.status_label.setText(self.tr("footer_demo" if self.demo else "footer_saved"))
        set_role(self.status_label, "status")

    def operation_error(self, error):
        message = self.tr(error.key, **error.values) if isinstance(error, ValidationError) else self.tr("save_error")
        self.show_error(message)

    def closeEvent(self, event):
        if not self._update_closing:
            self.dashboard.commit_pending()
        if self.updater:
            self.updater.shutdown()
        self._closed = True
        self.time_timer.stop()
        if self.system_events is not None:
            self.system_events.cancel()
            QApplication.instance().removeNativeEventFilter(self.system_events)
            self.system_events = None
        super().closeEvent(event)

    def application_state_changed(self, state):
        if state == Qt.ApplicationState.ApplicationActive:
            self.refresh_time()

    def refresh_time(self):
        if self.demo or self._closed:
            return
        try:
            self.session.process_due()
        except sqlite3.Error:
            self.show_error(self.tr("time_save_error"))
            return
        self.dashboard.sync_temporal_changes()
        self.dashboard.refresh_timing()
        self.profile_description.setText(self.tr("live_description", zone=self.time_display.zone_label(self.session.now())))
