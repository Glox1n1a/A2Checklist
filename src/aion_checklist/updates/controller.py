"""Nonblocking Qt network client. Only signed, fixed-purpose installers run."""
import json
import os
from pathlib import Path
import shutil
import sys
import time
import uuid

from PySide6.QtCore import QObject, QTimer, QUrl, Signal
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

from aion_checklist import __version__
from .protocol import (APP_ID, HELPER_NAME, INSTALLER_NAME, MANIFEST_NAME, MAX_METADATA,
                       RELEASES_API, Release, UpdateError, digest, read_layout,
                       verify_envelope, verify_installer)
from .startup import spawn_helper
from .transaction import write_json


class UpdateController(QObject):
    changed = Signal()
    failed = Signal(str)
    downloaded = Signal()
    close_requested = Signal()
    notice = Signal(str)

    def __init__(self, profile, schema, parent=None, *, manager=None, key=None):
        super().__init__(parent)
        self.profile = Path(profile).resolve()
        self.cache = self.profile / 'updates'
        self.schema = schema
        self.network = manager or QNetworkAccessManager(self)
        self.key = key
        self.state, self.progress = 'idle', 0
        self.release = self.manifest = self.envelope = self.job_dir = None
        self.reply = self.output = None
        self.buffer = bytearray()
        self.manual = False
        self.checked = False
        self.stopped = False
        self.total_timer = QTimer(self)
        self.total_timer.setSingleShot(True)
        self.total_timer.timeout.connect(self.cancel_request)
        self.helper_timer = QTimer(self)
        self.helper_timer.setInterval(100)
        self.helper_timer.timeout.connect(self.poll_helper)

    def check(self, *, force=False):
        if self.reply or self.state in ('downloading', 'preparing'):
            return
        if self.checked and not force:
            return
        self.checked = True
        self.manual = force
        self.release = self.manifest = self.envelope = None
        try:
            self.cache.mkdir(parents=True, exist_ok=True)
        except (OSError, ValueError, KeyError):
            return self.error('update_network_error')
        self.state = 'checking'
        self.changed.emit()
        self.request(RELEASES_API, self.got_release)

    def request(self, url, callback, *, download=False):
        request = QNetworkRequest(QUrl(url))
        request.setRawHeader(b'User-Agent', ('A2Checklist/' + __version__).encode())
        request.setRawHeader(b'Accept', b'application/vnd.github+json' if url == RELEASES_API else b'application/octet-stream')
        request.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute,
                             QNetworkRequest.RedirectPolicy.NoLessSafeRedirectPolicy)
        request.setTransferTimeout(15000)
        self.buffer = bytearray()
        self.callback = callback
        self.reply = self.network.get(request)
        self.reply.setReadBufferSize(256 * 1024)
        self.reply.readyRead.connect(self.read_response)
        self.reply.finished.connect(self.finish_response)
        if download:
            self.reply.downloadProgress.connect(self.download_progress)
        self.total_timer.start(15 * 60 * 1000 if download else 30000)

    def read_response(self):
        if not self.reply or self.stopped:
            return
        block = bytes(self.reply.readAll())
        try:
            if self.output:
                if self.output.tell() + len(block) > self.manifest['installer']['size']:
                    raise UpdateError('Oversized installer')
                self.output.write(block)
            else:
                self.buffer.extend(block)
                if len(self.buffer) > MAX_METADATA:
                    raise UpdateError('Oversized response')
        except (OSError, UpdateError):
            self.reply.abort()

    def finish_response(self):
        if not self.reply:
            return
        self.read_response()
        if not self.reply:
            return
        reply, self.reply = self.reply, None
        self.total_timer.stop()
        status = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
        error = reply.error()
        reply.deleteLater()
        if self.stopped:
            return self.cleanup_partial()
        if status == 404 and self.state == 'checking' and self.callback == self.got_release:
            self.release = None
            self.state = 'idle'
            self.changed.emit()
            if self.manual:
                self.notice.emit('update_none')
            return
        if error != QNetworkReply.NetworkError.NoError or status != 200:
            return self.error('update_network_error')
        try:
            self.callback(bytes(self.buffer))
        except (OSError, ValueError, KeyError, TypeError, UpdateError):
            self.error('update_invalid')

    def got_release(self, data):
        self.release = Release.parse(json.loads(data), __version__)
        if self.release is None:
            self.state = 'idle'
            self.changed.emit()
            if self.manual:
                self.notice.emit('update_none')
            return
        self.request(self.release.assets[MANIFEST_NAME], self.got_manifest)

    def got_manifest(self, data):
        manifest = verify_envelope(data, key=self.key)
        if manifest['version'] != self.release.version or not manifest['minimum_schema'] <= self.schema <= manifest['schema']:
            raise UpdateError('Incompatible release')
        self.envelope, self.manifest = data, manifest
        self.state = 'available'
        self.changed.emit()

    def download(self):
        if self.state != 'available' or not self.manifest:
            return
        self.manual = True
        try:
            self.job_dir = self.cache / uuid.uuid4().hex
            self.job_dir.mkdir()
            (self.job_dir / 'manifest.json').write_bytes(self.envelope)
            self.output = (self.job_dir / 'installer.part').open('xb')
            self.state, self.progress = 'downloading', 0
            self.changed.emit()
            self.request(self.release.assets[INSTALLER_NAME], self.got_installer, download=True)
        except OSError:
            self.error('update_disk_error')

    def got_installer(self, unused):
        self.output.flush()
        os.fsync(self.output.fileno())
        self.output.close()
        self.output = None
        part = self.job_dir / 'installer.part'
        verify_installer(part, self.manifest)
        part.replace(self.job_dir / INSTALLER_NAME)
        self.state = 'ready'
        self.changed.emit()
        self.downloaded.emit()

    def download_progress(self, received, total):
        if self.manifest:
            self.progress = min(100, int(100 * received / self.manifest['installer']['size']))
            self.changed.emit()

    def launch(self, root, language):
        try:
            root = Path(root).resolve()
            layout = read_layout(root)
            helper = root / HELPER_NAME
            if digest(helper) != layout['files'][HELPER_NAME]:
                raise UpdateError('The installed helper is damaged')
            shutil.copy2(helper, self.job_dir / HELPER_NAME)
            if digest(self.job_dir / HELPER_NAME) != layout['files'][HELPER_NAME]:
                raise UpdateError('The staged helper is damaged')
            write_json(self.job_dir / 'job.json', {'application': APP_ID, 'state': 'prepared',
                       'install_dir': str(root), 'profile': str(self.profile), 'parent_pid': os.getpid(),
                       'nonce': self.job_dir.name, 'language': language})
            self.helper_process = spawn_helper(self.job_dir / HELPER_NAME, self.job_dir / 'job.json')
            self.state, self.helper_deadline = 'preparing', time.monotonic() + 30
            self.helper_timer.start()
            self.changed.emit()
        except (OSError, KeyError, UpdateError):
            self.error('update_helper_error')

    def poll_helper(self):
        try:
            job = json.loads((self.job_dir / 'job.json').read_bytes())
            ready = self.job_dir / 'helper-ready.json'
            if job['state'] == 'cancelled':
                raise UpdateError('Helper cancelled')
            if ready.is_file() and json.loads(ready.read_bytes())['nonce'] == self.job_dir.name:
                self.helper_timer.stop()
                self.close_requested.emit()
            elif self.helper_process.poll() is not None or time.monotonic() > self.helper_deadline:
                job['state'] = 'cancelled'
                write_json(self.job_dir / 'job.json', job)
                raise UpdateError('Helper did not start')
        except (OSError, ValueError, KeyError, UpdateError):
            self.helper_timer.stop()
            self.error('update_helper_error')

    def cleanup_partial(self):
        try:
            if self.output:
                self.output.close()
                self.output = None
            if self.job_dir and (self.job_dir / 'installer.part').exists():
                (self.job_dir / 'installer.part').unlink()
        except OSError:
            self.output = None

    def error(self, key):
        self.cleanup_partial()
        self.state = 'available' if self.release and self.manifest else 'idle'
        self.changed.emit()
        if self.manual:
            self.failed.emit(key)

    def cancel_request(self):
        if self.reply:
            self.reply.abort()

    def shutdown(self):
        self.stopped = True
        self.total_timer.stop()
        self.helper_timer.stop()
        self.cancel_request()
        self.cleanup_partial()
