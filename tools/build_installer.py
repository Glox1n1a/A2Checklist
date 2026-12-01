"""Build A2Checklist's Windows installer and the two-file download ZIP."""
import argparse
from datetime import UTC, datetime
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'src'), str(ROOT / 'tools')]
from aion_checklist import __version__
import build_exe


def find_compiler(explicit=None):
    candidates = [explicit, os.environ.get('INNO_SETUP_COMPILER'),
                  ROOT / 'build/tools/inno7/ISCC.exe', shutil.which('ISCC.exe')]
    for base in (os.environ.get('ProgramFiles', ''), os.environ.get('ProgramFiles(x86)', '')):
        candidates += [Path(base) / 'Inno Setup 7/ISCC.exe', Path(base) / 'Inno Setup 6/ISCC.exe']
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return Path(candidate).resolve()
    raise SystemExit('Inno Setup não encontrado. Execute tools/bootstrap_inno.ps1 ou informe --iscc.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--iscc', type=Path)
    parser.add_argument('--skip-runtime-build', action='store_true', help='Reuse an already verified private runtime.')
    options = parser.parse_args()
    compiler = find_compiler(options.iscc)
    if not options.skip_runtime_build:
        build_exe.main()
    elif not (ROOT / 'dist/application/A2Checklist/A2Checklist.exe').is_file():
        raise SystemExit('Build the private runtime first.')
    from aion_checklist.updates.protocol import read_layout
    if read_layout(ROOT / 'dist/application/A2Checklist')['version'] != __version__:
        raise SystemExit('O runtime não corresponde à versão atual. Gere-o novamente.')
    release = ROOT / 'dist/release'
    release.mkdir(parents=True, exist_ok=True)
    result = subprocess.run([str(compiler), '--quiet-progress', '--define=AppVersion=' + __version__,
                             str(ROOT / 'packaging/A2Checklist.iss')],
                            cwd=ROOT, capture_output=True)
    (ROOT / 'build/installer-build.log').write_bytes(result.stdout + result.stderr)
    if result.returncode:
        raise SystemExit('Falha no Inno Setup. Consulte build/installer-build.log.')
    setup = release / 'A2Checklist-Setup.exe'
    readme = release / 'LEIA-ME.txt'
    shutil.copyfile(ROOT / 'packaging/LEIA-ME.txt', readme)
    archive = release / 'A2Checklist.zip'
    with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as zipped:
        zipped.write(setup, setup.name)
        zipped.write(readme, readme.name)
    with zipfile.ZipFile(archive) as zipped:
        assert sorted(zipped.namelist()) == ['A2Checklist-Setup.exe', 'LEIA-ME.txt']
        assert zipped.testzip() is None
    manifest = {'application': 'A2Checklist', 'version': __version__,
                'built_at_utc': datetime.now(UTC).isoformat(),
                'compiler': str(compiler), 'compiler_sha256': sha256(compiler.read_bytes()).hexdigest(),
                'files': [{'filename': path.name, 'bytes': path.stat().st_size,
                           'sha256': sha256(path.read_bytes()).hexdigest()} for path in (setup, archive, readme)]}
    (ROOT / 'build/release-info.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    # Short download paths; these are exact copies of the verified clean release.
    for path in (setup, archive):
        shutil.copyfile(path, ROOT / path.name)
    print(json.dumps(manifest, ensure_ascii=False, indent=2), flush=True)


if __name__ == '__main__':
    main()
