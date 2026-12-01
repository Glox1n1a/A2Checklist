"""Keep a post-update trial read-only until its supervisor commits success."""
import json
from pathlib import Path
import time

from PySide6.QtCore import QTimer

from .controller import UpdateController
from .protocol import UpdateError
from .startup import announce_ready


def enable_updates(window, settings, directory, *, automatic=True):
    schema = settings.connection.execute('PRAGMA user_version').fetchone()[0]
    updater = UpdateController(directory, schema, window)
    window.attach_updater(updater)
    if automatic:
        QTimer.singleShot(1500, updater.check)


def trial_startup(window, path, job, settings, directory):
    window.centralWidget().setEnabled(False)
    window.time_timer.stop()
    window._update_closing = True
    deadline = time.monotonic() + 60
    timer = QTimer(window)
    timer.setInterval(100)
    window.update_trial_timer = timer

    def poll():
        try:
            current = json.loads(Path(path).read_bytes())
            if current['state'] == 'complete':
                timer.stop()
                window._update_closing = False
                window.centralWidget().setEnabled(True)
                window.time_timer.start()
                enable_updates(window, settings, directory)
            elif current['state'] in ('restoring', 'rolled_back', 'cancelled') or time.monotonic() > deadline:
                timer.stop()
                window.close()
        except (OSError, ValueError, KeyError):
            timer.stop()
            window.close()

    announce_ready(path, job, settings)
    timer.timeout.connect(poll)
    timer.start()
