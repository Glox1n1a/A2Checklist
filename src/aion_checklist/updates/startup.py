"""Startup gating and recovery, before opening/migrating the active profile."""
import json
import os
from pathlib import Path
import subprocess

from aion_checklist import __version__
from .protocol import APP_ID, HELPER_NAME, UpdateError, digest
from .transaction import load_job, pending, write_json
from .windows import maintenance_active


def spawn_helper(file, job, *, recover=False):
    args = [str(file), '--job', str(job)]
    if recover:
        args.append('--recover')
    return subprocess.Popen(args, cwd=Path(file).parent,
                            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))


def validate_trial(job_path, root, profile):
    job, manifest = load_job(job_path)
    if (job['state'] != 'awaiting_health' or Path(job['install_dir']).resolve() != root.resolve()
            or Path(job['profile']).resolve() != profile.resolve() or manifest['version'] != __version__):
        raise UpdateError('Wrong update startup')
    return job, manifest


def recover_before_open(root, profile):
    if maintenance_active(root):
        raise UpdateError('An update is still in progress')
    interrupted = pending(profile, root)
    if interrupted:
        helper = interrupted.parent / HELPER_NAME
        try:
            snapshot = json.loads((interrupted.parent / 'previous/snapshot.json').read_bytes())
        except (OSError, ValueError):
            raise UpdateError('Recovery snapshot is unavailable') from None
        if not helper.is_file() or digest(helper) != snapshot['files'][HELPER_NAME]:
            raise UpdateError('Recovery helper missing')
        spawn_helper(helper, interrupted, recover=True)
        return True
    return False


def announce_ready(file, job, store):
    if store.connection.execute('PRAGMA quick_check').fetchone()[0] != 'ok':
        raise UpdateError('Database validation failed')
    if store.connection.execute('PRAGMA foreign_key_check').fetchone() is not None:
        raise UpdateError('Database references are invalid')
    schema = store.connection.execute('PRAGMA user_version').fetchone()[0]
    write_json(Path(file).parent / 'health.json', {'nonce': job['nonce'], 'version': __version__,
               'schema': schema, 'pid': os.getpid()})
