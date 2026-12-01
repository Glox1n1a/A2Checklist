"""Independent update supervisor, frozen as a windowless, self-contained EXE."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from . import windows
from .protocol import (INSTALLER_NAME, LAYOUT_NAME, UpdateError, verify_installer,
                       verify_layout, read_layout, version_tuple, public_key)
from .transaction import backup, load_job, restore, state, write_json, inside


class WindowsOperations:
    maintenance = staticmethod(windows.maintenance)
    parent = staticmethod(windows.ParentProcess)

    def install(self, path, root, log):
        return subprocess.run([str(path), '/SILENT', '/SP-', '/SUPPRESSMSGBOXES', '/NORESTART',
                               '/NOCLOSEAPPLICATIONS', '/NOFORCECLOSEAPPLICATIONS', '/NORESTARTAPPLICATIONS',
                               '/RESTARTEXITCODE=3010', '/DIR=' + str(root), '/LOG=' + str(log)],
                              check=False).returncode

    def launch(self, root, profile, job=None):
        args = [str(root / 'A2Checklist.exe'), '--settings-dir', str(profile)]
        if job:
            args += ['--update-job', str(job)]
        return subprocess.Popen(args, cwd=root)

    def healthy(self, trial, path, job, manifest):
        deadline = time.monotonic() + 45
        while time.monotonic() < deadline:
            if trial.poll() is not None:
                return False
            try:
                receipt = json.loads((path.parent / 'health.json').read_bytes())
                if (receipt['nonce'] == job['nonce'] and receipt['version'] == manifest['version']
                        and receipt['schema'] == manifest['schema'] and receipt['pid'] == trial.pid):
                    return True
            except (OSError, ValueError, KeyError):
                pass
            time.sleep(0.1)
        return False

    def stop_trial(self, process):
        # Only the just-created, edit-locked trial process can be terminated.
        if process.poll() is None:
            process.terminate()
            process.wait(timeout=15)


def run_job(path, *, recover=False, operations=None):
    path = Path(path).resolve()
    job, manifest = load_job(path)
    root, profile = Path(job['install_dir']), Path(job['profile'])
    ops = operations or WindowsOperations()
    if recover and job['state'] not in ('backed_up', 'installing', 'awaiting_health', 'restoring'):
        raise UpdateError('No incomplete installation to recover')
    if not recover and job['state'] != 'prepared':
        raise UpdateError('This update job has already been used')
    parent = None
    parent_closed = False
    backed_up = False
    trial = None
    with ops.maintenance(root):
        try:
            if recover:
                if not (path.parent / 'previous/snapshot.json').is_file():
                    raise UpdateError('No complete recovery snapshot')
                parent_closed, backed_up = True, True
                raise UpdateError('Recovering interrupted installation')
            if job['state'] != 'prepared':
                raise UpdateError('This update job has already been used')
            old_layout = read_layout(root)
            if version_tuple(manifest['version']) <= version_tuple(old_layout['version']):
                raise UpdateError('Updates must increase the installed version')
            verify_installer(path.parent / INSTALLER_NAME, manifest)
            parent = ops.parent(job['parent_pid'], root / 'A2Checklist.exe')
            write_json(path.parent / 'helper-ready.json', {'nonce': job['nonce'], 'pid': os.getpid()})
            parent.wait()
            parent_closed = True
            if json.loads(path.read_bytes())['state'] != 'prepared':
                raise UpdateError('Update cancelled before shutdown')
            old_layout = backup(path, job)
            backed_up = True
            state(path, job, 'backed_up')
            # Recheck after the app exits, immediately before executing.
            verify_installer(path.parent / INSTALLER_NAME, manifest)
            state(path, job, 'installing')
            code = ops.install(path.parent / INSTALLER_NAME, root, path.parent / 'installer.log')
            if code != 0:
                # Preparation failures never changed installed payload files.
                if code in (1, 2, 3, 7, 8):
                    backed_up = False
                raise UpdateError(f'Installer returned {code}')
            new_layout = verify_layout(root, manifest)
            for name in old_layout['files'].keys() - new_layout['files'].keys():
                target = inside(root, name)
                if target.is_file():
                    target.unlink()
            state(path, job, 'awaiting_health')
            trial = ops.launch(root, profile, path)
            if not ops.healthy(trial, path, job, manifest):
                raise UpdateError('The new version did not pass startup checks')
            state(path, job, 'complete')
            return True
        except Exception as error:
            if trial is not None:
                ops.stop_trial(trial)
            if backed_up:
                state(path, job, 'restoring', error=str(error))
                restore(path, job, manifest)
                state(path, job, 'rolled_back', error=str(error))
            else:
                state(path, job, 'cancelled', error=str(error))
            if parent_closed:
                # The maintenance mutex is released before launching below.
                pass
            else:
                return False
        finally:
            if parent is not None:
                parent.close()
    if parent_closed:
        ops.launch(root, profile)
    return False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--job', type=Path)
    parser.add_argument('--recover', action='store_true')
    parser.add_argument('--self-test', action='store_true')
    parser.add_argument('--quiet', action='store_true', help=argparse.SUPPRESS)
    options = parser.parse_args()
    if options.self_test:
        public_key()
        return 0
    if options.job is None:
        options.job = Path(sys.executable).parent / 'job.json'
        options.recover = True
    try:
        if run_job(options.job, recover=options.recover):
            return 0
        job, _ = load_job(options.job)
        message = ('Não foi possível concluir a atualização. A versão anterior foi mantida ou restaurada.\n\n'
                   if job.get('language') == 'pt_BR' else
                   'The update could not be completed. The previous version was kept or restored.\n\n')
        if not options.quiet:
            windows.notify(message + str(options.job.parent))
        return 1
    except Exception:
        # Do not hide an incomplete recovery by claiming the app is usable.
        if not options.quiet:
            windows.notify('A2Checklist: não foi possível concluir a recuperação. / Recovery could not be completed.\n\n' + str(options.job.parent))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
