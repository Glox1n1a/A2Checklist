"""Durable update journal, owned-file backup and SQLite recovery.

All paths originate locally; downloaded metadata can describe checksums, never
commands, profile locations, installer arguments or arbitrary filesystem paths.
"""
from contextlib import closing
import json
import os
from pathlib import Path
import shutil
import sqlite3
import time

from .protocol import (APP_ID, INSTALLER_NAME, LAYOUT_NAME, HELPER_NAME, UpdateError,
                       digest, read_layout, safe_relative, verify_envelope, verify_installer)

TERMINAL = {'complete', 'rolled_back', 'cancelled'}


def write_json(path, value):
    path = Path(path)
    temporary = path.with_suffix('.tmp')
    with temporary.open('w', encoding='utf-8') as output:
        json.dump(value, output, ensure_ascii=True, sort_keys=True)
        output.flush()
        os.fsync(output.fileno())
    for attempt in range(25):
        try:
            temporary.replace(path)
            return
        except PermissionError:
            # Windows readers may briefly hold the old journal without share-delete.
            if attempt == 24:
                raise
            time.sleep(.02)


def load_job(path):
    path = Path(path).resolve()
    if path.name != 'job.json' or path.stat().st_size > 16384:
        raise UpdateError('Invalid update job')
    try:
        job = json.loads(path.read_bytes())
        root, profile = Path(job['install_dir']).resolve(), Path(job['profile']).resolve()
        if (job['application'] != APP_ID or len(job['nonce']) != 32 or type(job['parent_pid']) is not int
                or root == Path(root.anchor) or root == Path.home() or profile.is_relative_to(root)
                or path.is_relative_to(root) or path.parent.parent != profile / 'updates'):
            raise UpdateError('Unsafe update paths')
        manifest = verify_envelope((path.parent / 'manifest.json').read_bytes())
        return job, manifest
    except (KeyError, TypeError, ValueError, OSError) as error:
        raise UpdateError('Invalid update job') from error


def state(path, job, value, **extra):
    job.update(state=value, **extra)
    write_json(path, job)


def inside(root, name):
    safe_relative(name)
    target = Path(root) / name
    if not target.resolve().is_relative_to(Path(root).resolve()) or target.is_symlink():
        raise UpdateError('Unsafe installed path')
    return target


def backup(path, job):
    root = Path(job['install_dir'])
    layout = read_layout(root)
    destination = path.parent / 'previous'
    destination.mkdir(exist_ok=False)
    names = set(layout['files']) | {LAYOUT_NAME}
    # Files created by Inno belong to this installation too. Never include
    # other user-created files or sweep directories with recursive deletion.
    names.update(p.name for p in root.glob('unins[0-9][0-9][0-9].*') if p.suffix in ('.exe', '.dat', '.msg'))
    if (root / 'LEIA-ME.txt').is_file():
        names.add('LEIA-ME.txt')
    checksums = {}
    for name in sorted(names):
        source = inside(root, name)
        if not source.is_file():
            raise UpdateError('An installed file is missing')
        if name in layout['files'] and digest(source) != layout['files'][name]:
            raise UpdateError('An installed file is damaged; repair before updating')
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        checksums[name] = digest(target)
    db = Path(job['profile']) / 'settings.sqlite3'
    with closing(sqlite3.connect(db.resolve().as_uri() + '?mode=ro', uri=True)) as source, closing(sqlite3.connect(destination / 'profile.sqlite3')) as target:
        source.backup(target)
        if target.execute('PRAGMA quick_check').fetchone()[0] != 'ok':
            raise UpdateError('The profile backup failed')
    write_json(destination / 'snapshot.json', {'version': layout['version'], 'files': checksums,
                                              'database_sha256': digest(destination / 'profile.sqlite3')})
    return layout


def restore(path, job, manifest):
    root = Path(job['install_dir'])
    source = path.parent / 'previous'
    snapshot = json.loads((source / 'snapshot.json').read_bytes())
    # Verify the complete snapshot before changing either code or data.
    for name, checksum in snapshot['files'].items():
        if digest(inside(source, name)) != checksum:
            raise UpdateError('The recovery snapshot is damaged')
    if digest(source / 'profile.sqlite3') != snapshot['database_sha256']:
        raise UpdateError('The recovery database is damaged')
    try:
        current = read_layout(root, expected_hash=manifest['layout_sha256'])
    except UpdateError:
        current = {'files': {}}
    for name in current['files'].keys() - snapshot['files'].keys():
        target = inside(root, name)
        if target.is_file():
            target.unlink()
    for name in snapshot['files']:
        target = inside(root, name)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source / name, target)
    # Backup API restores coherently, including a database that used WAL.
    database = Path(job['profile']) / 'settings.sqlite3'
    with closing(sqlite3.connect(source / 'profile.sqlite3')) as saved, closing(sqlite3.connect(database)) as live:
        saved.backup(live)
    if os.name == 'nt':
        import winreg
        key_name = r'Software\Microsoft\Windows\CurrentVersion\Uninstall\{EAD1ABF9-02C7-4127-87E1-FDDCD47316DD}_is1'
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_name, 0, winreg.KEY_READ | winreg.KEY_WRITE) as key:
                location = Path(winreg.QueryValueEx(key, 'InstallLocation')[0]).resolve()
                if location == root.resolve():
                    winreg.SetValueEx(key, 'DisplayVersion', 0, winreg.REG_SZ, snapshot['version'])
        except FileNotFoundError:
            pass


def pending(profile, install_dir):
    for file in sorted((Path(profile) / 'updates').glob('*/job.json')):
        try:
            job, manifest = load_job(file)
            if Path(job['install_dir']).resolve() == Path(install_dir).resolve() and job['state'] in ('backed_up', 'installing', 'awaiting_health', 'restoring'):
                return file
        except (UpdateError, OSError):
            continue
    return None
