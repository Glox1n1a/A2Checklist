"""Create locally signed Release assets. This tool never uploads or publishes."""
import argparse
import base64
import json
from pathlib import Path
import sys

from cryptography.hazmat.primitives.serialization import load_pem_private_key
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from aion_checklist import __version__
from aion_checklist.persistence.migrations import MIGRATIONS
from aion_checklist.updates.protocol import (APP_ID, INSTALLER_NAME, LAYOUT_NAME, MANIFEST_NAME,
    canonical, digest, public_key, verify_envelope, verify_layout)


def envelope_for(installer, payload, key_path, *, version=__version__):
    key = load_pem_private_key(Path(key_path).read_bytes(), password=None)
    if not isinstance(key, Ed25519PrivateKey) or key.public_key().public_bytes_raw() != public_key().public_bytes_raw():
        raise ValueError('A chave privada não corresponde à identidade pública do aplicativo.')
    data = {'format': 1, 'application': APP_ID, 'version': version, 'platform': 'windows-x64',
            'minimum_schema': 1, 'schema': MIGRATIONS[-1][0],
            'installer': {'name': INSTALLER_NAME, 'sha256': digest(installer), 'size': Path(installer).stat().st_size},
            'layout_sha256': digest(Path(payload) / LAYOUT_NAME)}
    envelope = canonical({'signed': data, 'signature': base64.b64encode(key.sign(canonical(data))).decode('ascii')})
    verify_envelope(envelope)
    return envelope


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--private-key', type=Path, default=ROOT / '.update-signing/publisher-private.pem')
    options = parser.parse_args()
    release = ROOT / 'dist/release'
    installer = release / INSTALLER_NAME
    payload = ROOT / 'dist/application/A2Checklist'
    if sys.platform == 'win32':
        from aion_checklist.updates.windows import file_version
        if file_version(installer) != __version__:
            raise SystemExit('O instalador não corresponde à versão atual. Gere-o novamente antes de assinar.')
    envelope = envelope_for(installer, payload, options.private_key)
    manifest = verify_envelope(envelope)
    verify_layout(payload, manifest)
    target = release / MANIFEST_NAME
    target.write_bytes(envelope + b'\n')
    (release / 'SHA256SUMS.txt').write_text(''.join(f'{digest(path)}  {path.name}\n' for path in (installer, target)), encoding='utf-8')
    (release / 'PUBLICACAO.txt').write_text(
        f'A2Checklist {__version__}\nTag: v{__version__}\n\n'
        f'Após autorização explícita, anexe {INSTALLER_NAME}, {MANIFEST_NAME} e SHA256SUMS.txt a uma Release estável.\n'
        'Não publique o diretório de build, a chave privada, perfis, bancos ou backups.\n'
        'Não substitua os assets de uma versão já publicada; gere uma nova versão aprovada.\n', encoding='utf-8')
    print(f'Arquivos assinados preparados em {release}. Nada foi publicado.')


if __name__ == '__main__':
    main()
