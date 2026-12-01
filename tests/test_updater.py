"""Updater acceptance tests. No external network, personal profile or publishing."""
import base64
from contextlib import closing, nullcontext
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'src'), str(ROOT / 'tools')]

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from PySide6.QtCore import QIODevice, QObject, QTimer
from PySide6.QtNetwork import QNetworkReply, QNetworkRequest
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from aion_checklist.persistence.settings import SettingsStore
from aion_checklist.persistence.checklist import ChecklistRepository
from aion_checklist.services.checklist_session import ChecklistSession
from aion_checklist.translations import Translator
from aion_checklist.ui.main_window import MainWindow
from aion_checklist.updates.protocol import (APP_ID, HELPER_NAME, INSTALLER_NAME, LAYOUT_NAME,
    MANIFEST_NAME, Release, UpdateError, canonical, digest, safe_relative, verify_envelope,
    verify_installer, verify_layout, version_tuple)
from aion_checklist.updates.controller import UpdateController
from aion_checklist.updates.transaction import backup, load_job, restore, write_json, pending
from aion_checklist.updates.helper import run_job
from aion_checklist.updates.startup import validate_trial, announce_ready, recover_before_open

KEY = Ed25519PrivateKey.generate()


def signed(payload, key=KEY):
    return canonical({'signed': payload, 'signature': base64.b64encode(key.sign(canonical(payload))).decode()})


def manifest(version='2.0.0', installer=b'installer', layout_hash='a' * 64):
    return {'format': 1, 'application': APP_ID, 'version': version, 'platform': 'windows-x64',
            'minimum_schema': 1, 'schema': 5, 'layout_sha256': layout_hash,
            'installer': {'name': INSTALLER_NAME, 'size': len(installer), 'sha256': sha256(installer).hexdigest()}}


def release(version='2.0.0'):
    return {'tag_name': 'v' + version, 'prerelease': False, 'draft': False,
            'assets': [{'name': name, 'browser_download_url': f'https://github.com/Glox1n1a/A2Checklist/releases/download/v{version}/{name}'}
                       for name in (MANIFEST_NAME, INSTALLER_NAME)]}


class ProtocolTests(unittest.TestCase):
    def test_semver_does_not_compare_lexically_or_allow_prereleases(self):
        self.assertGreater(version_tuple('1.10.0'), version_tuple('1.9.0'))
        for invalid in ('1.2', '1.2.3-beta', '../1.2.3', '01.2.3', 1):
            with self.subTest(invalid=invalid), self.assertRaises(UpdateError):
                version_tuple(invalid)
        self.assertIsNone(Release.parse(release('1.0.0'), '1.1.0'))
        self.assertIsNone(Release.parse(release() | {'prerelease': True}, '1.1.0'))

    def test_signature_binds_version_checksum_and_platform(self):
        payload = manifest()
        self.assertEqual(verify_envelope(signed(payload), key=KEY.public_key()), payload)
        for field, value in (('version', '99.0.0'), ('platform', 'linux-x64'), ('application', 'Other')):
            changed = json.loads(signed(payload))
            changed['signed'][field] = value
            with self.subTest(field=field), self.assertRaises(UpdateError):
                verify_envelope(canonical(changed), key=KEY.public_key())
        with self.assertRaises(UpdateError):
            verify_envelope(signed(payload), key=Ed25519PrivateKey.generate().public_key())

    def test_invalid_signed_metadata_and_asset_urls_are_rejected(self):
        for changed in (manifest() | {'platform': 'windows-arm64'}, manifest() | {'schema': True},
                        manifest() | {'minimum_schema': 6}, manifest() | {'installer': {'name': INSTALLER_NAME, 'size': -1, 'sha256': 'a'*64}}):
            with self.subTest(changed=changed), self.assertRaises(UpdateError):
                verify_envelope(signed(changed), key=KEY.public_key())
        for url in ('http://github.com/evil.exe', 'https://evil.example/file.exe',
                    'https://github.com/another/repo/releases/download/v2.0.0/A2Checklist-Setup.exe'):
            value = release()
            value['assets'][1]['browser_download_url'] = url
            with self.subTest(url=url), self.assertRaises(UpdateError):
                Release.parse(value, '1.1.0')

    def test_package_paths_cannot_escape_installation(self):
        for invalid in ('../profile.sqlite3', '/etc/passwd', 'C:/Users/file', 'a\\b', 'a/../b', 'a//b'):
            with self.subTest(invalid=invalid), self.assertRaises(UpdateError):
                safe_relative(invalid)


class Reply(QNetworkReply):
    def __init__(self, request, body, status, parent):
        super().__init__(parent)
        self.data = body
        self.setUrl(request.url())
        self.setAttribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute, status)
        self.open(QIODevice.OpenModeFlag.ReadOnly)
        QTimer.singleShot(0, self.finish)

    def readData(self, maximum):
        data, self.data = self.data[:maximum], self.data[maximum:]
        return data

    def bytesAvailable(self):
        return len(self.data) + super().bytesAvailable()

    def isSequential(self):
        return True

    def abort(self):
        self.setError(QNetworkReply.NetworkError.OperationCanceledError, 'cancelled')
        self.setFinished(True)
        self.finished.emit()

    def finish(self):
        if self.isFinished():
            return
        self.readyRead.emit()
        self.setFinished(True)
        self.finished.emit()


class Network(QObject):
    def __init__(self, responses):
        super().__init__()
        self.responses, self.urls = list(responses), []

    def get(self, request):
        self.urls.append(request.url().toString())
        body, status = self.responses.pop(0)
        return Reply(request, body, status, self)


class NetworkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.profile = Path(self.directory.name)

    def controller(self, responses):
        network = Network(responses)
        controller = UpdateController(self.profile, 5, manager=network, key=KEY.public_key())
        self.addCleanup(controller.shutdown)
        return controller, network

    def test_no_release_and_offline_failure_leave_checklist_available(self):
        for status in (404, 403, 429, 500):
            with self.subTest(status=status):
                client, network = self.controller([(b'{}', status)])
                errors = []
                client.failed.connect(errors.append)
                client.check()
                QTest.qWait(30)
                self.assertEqual(client.state, 'idle')
                self.assertFalse(errors)  # Automatic checks never block with a dialog.
                self.assertEqual(len(network.urls), 1)

    def test_one_check_per_session_and_manual_check(self):
        client, network = self.controller([(b'{}', 404), (b'{}', 404)])
        client.check()
        QTest.qWait(30)
        client.check()
        self.assertEqual(len(network.urls), 1)
        client.check(force=True)
        QTest.qWait(30)
        self.assertEqual(len(network.urls), 2)

    def test_valid_release_download_and_corrupt_download(self):
        for data, expected in ((b'installer', 'ready'), (b'corrupted', 'available')):
            with self.subTest(data=data):
                client, network = self.controller([(canonical(release()), 200), (signed(manifest()), 200), (data, 200)])
                client.check(force=True)
                QTest.qWait(40)
                self.assertEqual(client.state, 'available')
                client.download()
                QTest.qWait(40)
                self.assertEqual(client.state, expected)
                self.assertFalse((client.job_dir / 'installer.part').exists())
                self.assertEqual((client.job_dir / INSTALLER_NAME).exists(), expected == 'ready')

    def test_wrong_signature_schema_and_version_never_offer_update(self):
        for envelope in (signed(manifest(), Ed25519PrivateKey.generate()), signed(manifest('3.0.0')),
                         signed(manifest() | {'minimum_schema': 6, 'schema': 6})):
            with self.subTest(envelope=envelope[:30]):
                client, network = self.controller([(canonical(release()), 200), (envelope, 200)])
                client.check(force=True)
                QTest.qWait(40)
                self.assertEqual(client.state, 'idle')

    def test_manual_failure_is_localized_and_partial_download_is_removed(self):
        client, _ = self.controller([(b'', 500)])
        errors = []
        client.failed.connect(errors.append)
        client.check(force=True)
        QTest.qWait(30)
        self.assertEqual(errors, ['update_network_error'])
        client.job_dir = client.cache / 'partial'
        client.job_dir.mkdir()
        client.output = (client.job_dir / 'installer.part').open('wb')
        client.output.write(b'partial')
        client.shutdown()
        self.assertFalse((client.job_dir / 'installer.part').exists())


class TransactionTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.base = Path(self.directory.name)
        self.root, self.profile = self.base / 'installed', self.base / 'profile'
        self.root.mkdir()
        with SettingsStore(self.profile / 'settings.sqlite3') as store:
            store.set('language', 'pt_BR')
            session = ChecklistSession(ChecklistRepository(store))
            self.cid = session.add('Sorcerer', 'Mage Lord').id
            session.set_value(self.cid, 'stacked_energy', 1234)
            session.set_value(self.cid, 'daily_dungeon_bonus', 17)
        self.old_files = {'A2Checklist.exe': b'old app', HELPER_NAME: b'old helper', '_internal/old.dll': b'old library'}
        self.new_files = {'A2Checklist.exe': b'new app', HELPER_NAME: b'new helper', '_internal/new.dll': b'new library'}
        self.old_layout = self.put_layout('1.0.0', self.old_files)
        self.new_layout = {'application': APP_ID, 'version': '2.0.0', 'files': {name: sha256(data).hexdigest() for name, data in self.new_files.items()}}
        self.job_dir = self.profile / 'updates' / ('a' * 32)
        self.job_dir.mkdir(parents=True)
        self.path = self.job_dir / 'job.json'
        self.manifest = manifest(layout_hash=sha256(canonical(self.new_layout)).hexdigest())
        (self.job_dir / INSTALLER_NAME).write_bytes(b'installer')
        (self.job_dir / 'manifest.json').write_bytes(signed(self.manifest))
        self.job = {'application': APP_ID, 'state': 'prepared', 'nonce': self.job_dir.name,
                    'install_dir': str(self.root), 'profile': str(self.profile), 'parent_pid': os.getpid(), 'language': 'en'}
        write_json(self.path, self.job)
        trust = patch('aion_checklist.updates.protocol.public_key', return_value=KEY.public_key())
        trust.start()
        self.addCleanup(trust.stop)
        self.untouched = self.profile / 'another-profile.sqlite3'
        self.untouched.write_bytes(b'not the active profile')
        self.user_file = self.root / 'user-notes.txt'
        self.user_file.write_text('keep')

    def put_layout(self, version, files):
        for name, data in files.items():
            file = self.root / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(data)
        data = {'application': APP_ID, 'version': version, 'files': {name: sha256(value).hexdigest() for name, value in files.items()}}
        (self.root / LAYOUT_NAME).write_bytes(canonical(data))
        return data

    def operations(self, *, code=0, healthy=True, database_change=False):
        case = self
        class Parent:
            def wait(self): pass
            def close(self): pass
        class Ops:
            calls = []
            def maintenance(self, root): return nullcontext()
            def parent(self, pid, expected): self.calls.append('verified parent'); return Parent()
            def install(self, path, root, log):
                self.calls.append('install')
                case.put_layout('2.0.0', case.new_files)
                if database_change:
                    with closing(sqlite3.connect(case.profile / 'settings.sqlite3')) as db, db:
                        db.execute('PRAGMA user_version=99')
                        db.execute('DELETE FROM characters')
                return code
            def launch(self, root, profile, job=None): self.calls.append('trial' if job else 'old restart'); return object()
            def healthy(self, *args): return healthy
            def stop_trial(self, process): self.calls.append('stop edit-locked trial')
        return Ops()

    def assert_profile_preserved(self):
        with SettingsStore(self.profile / 'settings.sqlite3') as store:
            session = ChecklistSession(ChecklistRepository(store))
            self.assertEqual(session.characters[0].id, self.cid)
            self.assertEqual(session.characters[0].custom_name, 'Mage Lord')
            self.assertEqual(session.get_value(self.cid, 'stacked_energy'), 1234)
            self.assertEqual(session.get_value(self.cid, 'daily_dungeon_bonus'), 17)
            self.assertEqual(store.get('language'), 'pt_BR')
        self.assertEqual(self.untouched.read_bytes(), b'not the active profile')
        self.assertEqual(self.user_file.read_text(), 'keep')

    def test_success_checks_installed_files_then_commits_health(self):
        ops = self.operations()
        self.assertTrue(run_job(self.path, operations=ops))
        self.assertEqual(json.loads(self.path.read_bytes())['state'], 'complete')
        self.assertEqual(ops.calls, ['verified parent', 'install', 'trial'])
        self.assertFalse((self.root / '_internal/old.dll').exists())
        self.assert_profile_preserved()
        with self.assertRaises(UpdateError):
            run_job(self.path, recover=True, operations=ops)
        self.assertEqual(json.loads(self.path.read_bytes())['state'], 'complete')

    def test_installer_or_startup_failure_restores_files_database_and_settings(self):
        ops = self.operations(healthy=False, database_change=True)
        self.assertFalse(run_job(self.path, operations=ops))
        self.assertEqual(json.loads(self.path.read_bytes())['state'], 'rolled_back')
        self.assertEqual((self.root / 'A2Checklist.exe').read_bytes(), b'old app')
        self.assertFalse((self.root / '_internal/new.dll').exists())
        self.assertIn('stop edit-locked trial', ops.calls)
        self.assertEqual(ops.calls[-1], 'old restart')
        self.assert_profile_preserved()

    def test_installer_partial_failure_and_power_loss_recovery(self):
        backup(self.path, self.job)
        self.put_layout('2.0.0', self.new_files)
        self.job['state'] = 'installing'
        write_json(self.path, self.job)
        self.assertEqual(pending(self.profile, self.root), self.path)
        self.assertFalse(run_job(self.path, recover=True, operations=self.operations()))
        self.assert_profile_preserved()
        self.assertEqual((self.root / 'A2Checklist.exe').read_bytes(), b'old app')

    def test_invalid_installer_never_closes_app_or_starts_installation(self):
        (self.job_dir / INSTALLER_NAME).write_bytes(b'altered')
        ops = self.operations()
        self.assertFalse(run_job(self.path, operations=ops))
        self.assertFalse(ops.calls)
        self.assert_profile_preserved()

    def test_corrupt_backup_refuses_to_overwrite_valid_data(self):
        backup(self.path, self.job)
        (self.job_dir / 'previous/profile.sqlite3').write_bytes(b'damaged')
        with self.assertRaises(UpdateError):
            restore(self.path, self.job, self.manifest)
        self.assert_profile_preserved()

    def test_backup_failure_never_executes_installer_and_restarts_old_app(self):
        ops = self.operations()
        with patch('aion_checklist.updates.helper.backup', side_effect=PermissionError('test disk error')):
            self.assertFalse(run_job(self.path, operations=ops))
        self.assertEqual(ops.calls, ['verified parent', 'old restart'])
        self.assert_profile_preserved()

    def test_backup_includes_committed_wal_values(self):
        with closing(sqlite3.connect(self.profile / 'settings.sqlite3')) as writer:
            writer.execute('PRAGMA journal_mode=WAL')
            writer.execute("UPDATE character_values SET value=888 WHERE field_id='stacked_energy'")
            writer.commit()
            self.assertTrue((self.profile / 'settings.sqlite3-wal').is_file())
            backup(self.path, self.job)
            with closing(sqlite3.connect(self.job_dir / 'previous/profile.sqlite3')) as copy:
                self.assertEqual(copy.execute("SELECT value FROM character_values WHERE field_id='stacked_energy'").fetchone()[0], 888)

    def test_corrupt_cached_helper_is_never_launched_for_recovery(self):
        backup(self.path, self.job)
        self.job['state'] = 'installing'
        write_json(self.path, self.job)
        (self.job_dir / HELPER_NAME).write_bytes(b'not the original helper')
        with patch('aion_checklist.updates.startup.spawn_helper') as launch, self.assertRaises(UpdateError):
            recover_before_open(self.root, self.profile)
        launch.assert_not_called()

    def test_profile_inside_installation_and_escaping_layout_are_refused(self):
        bad = self.job | {'profile': str(self.root / 'profile')}
        write_json(self.path, bad)
        with self.assertRaises(UpdateError):
            load_job(self.path)
        layout = self.new_layout | {'files': self.new_layout['files'] | {'../private.pem': 'a' * 64}}
        (self.root / LAYOUT_NAME).write_bytes(canonical(layout))
        with self.assertRaises(UpdateError):
            verify_layout(self.root, self.manifest | {'layout_sha256': digest(self.root / LAYOUT_NAME)})


class UpdateUiTests(unittest.TestCase):
    def test_hidden_button_translation_and_failed_save_does_not_close(self):
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as directory, SettingsStore(Path(directory) / 'settings.sqlite3') as store:
            session = ChecklistSession(ChecklistRepository(store))
            cid = session.add('Ranger', 'Luna').id
            tr = Translator('pt_BR')
            window = MainWindow(session, store, tr)
            window.show()
            self.assertTrue(window.update_button.isHidden())
            updater = UpdateController(directory, 5, manager=Network([]), key=KEY.public_key())
            window.attach_updater(updater)
            updater.state, updater.manifest = 'available', manifest()
            updater.changed.emit()
            self.assertEqual(window.update_button.text(), 'Atualizar')
            self.assertFalse(window.update_button.isHidden())
            for language, name in (('en', 'Update'), ('pt_BR', 'Atualizar')):
                tr.set_language(language)
                window.build_ui()
                self.assertEqual(window.update_button.text(), name)
            editor = window.dashboard.cells[(cid, 'stacked_energy')].editor
            editor.setText('2001')
            with patch.object(updater, 'launch') as launch:
                window.prepare_update()
                launch.assert_not_called()
            self.assertFalse(window._closed)
            self.assertTrue(window.centralWidget().isEnabled())
            self.assertEqual(session.get_value(cid, 'stacked_energy'), 0)
            editor.setText('10')
            store.connection.execute('PRAGMA query_only=ON')
            with patch.object(updater, 'launch') as launch:
                window.prepare_update()
                launch.assert_not_called()
            self.assertFalse(window._closed)
            store.connection.execute('PRAGMA query_only=OFF')
            window.close()


if __name__ == '__main__':
    unittest.main()
