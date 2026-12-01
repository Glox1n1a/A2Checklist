"""Test, build, sign and exercise the installer locally; NEVER publish."""
import argparse
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def run(*arguments):
    subprocess.run([sys.executable, '-X', 'utf8', *map(str, arguments)], cwd=ROOT, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--private-key', type=Path, default=ROOT / '.update-signing/publisher-private.pem')
    options = parser.parse_args()
    if not options.private_key.is_file():
        raise SystemExit('Restaure a chave privada de assinatura antes de preparar uma atualização.')
    run('-W', 'error::ResourceWarning', '-m', 'unittest', 'discover', '-s', 'tests', '-v')
    run('tools/build_installer.py')
    run('tools/create_update.py', '--private-key', options.private_key)
    run('tools/verify_installer.py', '--private-key', options.private_key)
    print('Preparação e verificações concluídas. A publicação depende de autorização explícita.')


if __name__ == '__main__':
    main()
