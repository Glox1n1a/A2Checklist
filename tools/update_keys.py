"""Initialize the publisher key ONCE. Never publish the private PEM file."""
import argparse
import base64
from pathlib import Path
import sys

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--initialize', action='store_true', required=True)
    args = parser.parse_args()
    private = ROOT / '.update-signing/publisher-private.pem'
    public = ROOT / 'src/aion_checklist/updates/publisher.pub'
    if private.exists() or public.exists():
        raise SystemExit('A chave já existe. Não substitua a identidade do atualizador.')
    key = Ed25519PrivateKey.generate()
    private.parent.mkdir(exist_ok=True)
    private.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    public.write_bytes(base64.b64encode(key.public_key().public_bytes_raw()) + b'\n')
    print('Chave pública preparada. Guarde uma cópia segura de .update-signing/publisher-private.pem fora do projeto.')


if __name__ == '__main__':
    main()
