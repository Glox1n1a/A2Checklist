"""Real Windows QA: separate AppId, workspace installation and synthetic profile.

Exercises the frozen helper, signed installer, restart handshake and rollback.
Never installs over the user's real installation or opens their profile.
"""
import argparse
from contextlib import closing
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import uuid
import winreg

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'src'), str(ROOT / 'tools')]
from aion_checklist import __version__
from aion_checklist.persistence.settings import SettingsStore
from aion_checklist.persistence.checklist import ChecklistRepository
from aion_checklist.services.checklist_session import ChecklistSession
from aion_checklist.updates.protocol import HELPER_NAME, INSTALLER_NAME, LAYOUT_NAME, digest
from aion_checklist.updates.transaction import write_json
from build_installer import find_compiler
from create_update import envelope_for

QA_KEY = r'Software\Microsoft\Windows\CurrentVersion\Uninstall\{BFC68180-85BA-4C19-9F37-058B76B913A5}_is1'


def wait_for(check, seconds=90):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        value = check()
        if value:
            return value
        time.sleep(.1)
    raise RuntimeError('Tempo limite no ensaio do instalador.')


def close_window(pid):
    user = ctypes.windll.user32
    posted = []
    user.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
    user.PostMessageW.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def visit(hwnd, unused):
        owner = wintypes.DWORD()
        user.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid and user.IsWindowVisible(hwnd):
            user.PostMessageW(hwnd, 0x10, 0, 0)  # WM_CLOSE, never force-close an existing app.
            posted.append(hwnd)
        return True
    user.EnumWindows(visit, 0)
    return bool(posted)


def pid_alive(pid):
    lib = ctypes.WinDLL('kernel32', use_last_error=True)
    lib.OpenProcess.restype = wintypes.HANDLE
    lib.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    lib.CloseHandle.argtypes = (wintypes.HANDLE,)
    handle = lib.OpenProcess(0x100000, False, pid)
    if not handle:
        return False
    try:
        return lib.WaitForSingleObject(handle, 0) == 258
    finally:
        lib.CloseHandle(handle)


def stop_qa_process(pid, expected, work):
    # Cleanup only a process whose live image is inside this generated QA tree.
    expected = Path(expected).resolve()
    assert expected.is_relative_to(work.resolve())
    lib = ctypes.WinDLL('kernel32', use_last_error=True)
    lib.OpenProcess.restype = wintypes.HANDLE
    lib.QueryFullProcessImageNameW.argtypes = (wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD))
    lib.TerminateProcess.argtypes = (wintypes.HANDLE, wintypes.UINT)
    lib.CloseHandle.argtypes = (wintypes.HANDLE,)
    handle = lib.OpenProcess(0x1001, False, int(pid))
    if not handle:
        return
    try:
        name, size = ctypes.create_unicode_buffer(32768), wintypes.DWORD(32768)
        if lib.QueryFullProcessImageNameW(handle, 0, name, ctypes.byref(size)) and Path(name.value).resolve() == expected:
            lib.TerminateProcess(handle, 1)
    finally:
        lib.CloseHandle(handle)


def run_case(work, root, profile, installer, private_key, *, failing=False):
    # Simulate the prior layout version only; use the real frozen app/runtime,
    # Inno installer and helper. The mismatch case must restore the old snapshot.
    layout = json.loads((root / LAYOUT_NAME).read_bytes())
    layout['version'] = '0.9.0'
    write_json(root / LAYOUT_NAME, layout)
    job_dir = profile / 'updates' / uuid.uuid4().hex
    job_dir.mkdir(parents=True)
    shutil.copy2(installer, job_dir / INSTALLER_NAME)
    shutil.copy2(root / HELPER_NAME, job_dir / HELPER_NAME)
    target = '99.0.0' if failing else __version__
    (job_dir / 'manifest.json').write_bytes(envelope_for(installer, ROOT / 'dist/application/A2Checklist', private_key, version=target))
    native_env = {k: v for k, v in os.environ.items() if not k.startswith('QT_') and k not in ('PYTHONPATH', 'PYTHONHOME', 'VIRTUAL_ENV')}
    app = subprocess.Popen([str(root / 'A2Checklist.exe'), '--settings-dir', str(profile), '--no-update-check'], cwd=root, env=native_env)
    lock = profile / 'checklist.lock'
    wait_for(lock.is_file)
    pid = int(lock.read_text(encoding='utf-8').splitlines()[0])
    # onedir application uses one process; keep the actual PID from its own lock.
    file = job_dir / 'job.json'
    write_json(file, {'application': 'Glox.A2Checklist', 'nonce': job_dir.name, 'state': 'prepared',
               'parent_pid': pid, 'install_dir': str(root), 'profile': str(profile), 'language': 'en'})
    helper = subprocess.Popen([str(job_dir / HELPER_NAME), '--job', str(file), '--quiet'], env=native_env)
    wait_for(lambda: (job_dir / 'helper-ready.json').is_file() or helper.poll() is not None)
    if not (job_dir / 'helper-ready.json').is_file():
        raise RuntimeError('O auxiliar congelado não iniciou: ' + file.read_text())
    wait_for(lambda: close_window(pid), seconds=30)
    app.wait(timeout=30)
    helper.wait(timeout=180)
    result = json.loads(file.read_bytes())
    expected = 'rolled_back' if failing else 'complete'
    if result['state'] != expected:
        raise RuntimeError('Falha no ensaio de atualização: ' + str(result))
    restarted = int(wait_for(lambda: lock.read_text(encoding='utf-8').splitlines()[0] if lock.exists() else None))
    wait_for(lambda: close_window(restarted), seconds=30)
    wait_for(lambda: not pid_alive(restarted))
    if lock.exists():
        wait_for(lambda: not lock.exists())
    return {'expected': expected, 'actual': result['state'], 'version_fixture': '0.9.0',
            'real_payload_version': __version__, 'restarted': True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--private-key', type=Path, default=ROOT / '.update-signing/publisher-private.pem')
    options = parser.parse_args()
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, QA_KEY):
            raise SystemExit('Já existe uma instalação QA. Preserve-a e resolva antes de repetir o ensaio.')
    except FileNotFoundError:
        pass
    artifacts = ROOT / 'artifacts/updater'
    artifacts.mkdir(parents=True, exist_ok=True)
    report = {}
    with tempfile.TemporaryDirectory(prefix='installer-', dir=artifacts, ignore_cleanup_errors=True) as directory:
        work = Path(directory).resolve()
        assert work.is_relative_to(artifacts.resolve())  # Bound every cleanup to the generated QA workspace.
        root, profile = work / 'installed', work / 'profile'
        installed = False
        try:
            result = subprocess.run([str(find_compiler()), '--quiet-progress', '--define=AppVersion=' + __version__,
                '--define=TestInstall=1', '--define=ReleaseDir=' + str(work), str(ROOT / 'packaging/A2Checklist.iss')], capture_output=True)
            (artifacts / 'qa-compile.log').write_bytes(result.stdout + result.stderr)
            result.check_returncode()
            installer = work / INSTALLER_NAME
            subprocess.run([str(installer), '/VERYSILENT', '/SP-', '/SUPPRESSMSGBOXES', '/NORESTART',
                            '/DIR=' + str(root), '/TASKS=', '/LOG=' + str(work / 'install.log')], check=True)
            installed = True
            with SettingsStore(profile / 'settings.sqlite3') as store:
                store.set('language', 'en')
                session = ChecklistSession(ChecklistRepository(store))
                character = session.add('Sorcerer', 'Mage QA')
                session.set_value(character.id, 'stacked_energy', 1234)
                session.set_value(character.id, 'daily_dungeon_bonus', 17)
                cid = character.id
            clean_env = {k: v for k, v in os.environ.items() if k not in ('PYTHONPATH', 'PYTHONHOME', 'VIRTUAL_ENV', 'QT_QPA_PLATFORM', 'QT_PLUGIN_PATH')}
            clean_env['PATH'] = str(Path(os.environ['WINDIR']) / 'System32')
            subprocess.run([str(root / HELPER_NAME), '--self-test'], env=clean_env, check=True, timeout=30)
            subprocess.run([str(root / 'A2Checklist.exe'), '--settings-dir', str(profile), '--smoke-test', '--no-update-check'],
                           env=clean_env, check=True, timeout=30)
            report['without_system_python'] = True
            report['update'] = run_case(work, root, profile, installer, options.private_key)
            report['rollback'] = run_case(work, root, profile, installer, options.private_key, failing=True)
            with SettingsStore(profile / 'settings.sqlite3') as store:
                session = ChecklistSession(ChecklistRepository(store))
                assert session.characters[0].id == cid
                assert session.characters[0].custom_name == 'Mage QA'
                assert session.get_value(cid, 'stacked_energy') == 1234
                assert session.get_value(cid, 'daily_dungeon_bonus') == 17
                assert store.get('language') == 'en'
            before = digest(profile / 'settings.sqlite3')
            subprocess.run([str(root / 'unins000.exe'), '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART'], check=True)
            installed = False
            assert not (root / 'A2Checklist.exe').exists()
            assert digest(profile / 'settings.sqlite3') == before
            report['uninstall_preserved_profile'] = True
            report['separate_app_id'] = True
        finally:
            # Never let cleanup hide the initial error or leave QA processes
            # holding private DLLs. No real installation/PID is touched.
            candidates = []
            lock = profile / 'checklist.lock'
            if lock.exists():
                try:
                    candidates.append((int(lock.read_text(encoding='utf-8').splitlines()[0]), root / 'A2Checklist.exe'))
                except (OSError, ValueError, IndexError):
                    pass
            for ready in (profile / 'updates').glob('*/helper-ready.json'):
                candidates.append((json.loads(ready.read_bytes())['pid'], ready.parent / HELPER_NAME))
            for pid, expected in candidates:
                if pid_alive(pid):
                    stop_qa_process(pid, expected, work)
                    wait_for(lambda: not pid_alive(pid), seconds=10)
            if installed and (root / 'unins000.exe').exists():
                # Only our explicit QA directory and separate AppId can be removed.
                assert root.resolve().is_relative_to(work)
                subprocess.run([str(root / 'unins000.exe'), '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART'], check=False)
    (artifacts / 'installer-verification.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
