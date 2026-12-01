"""Small signed update protocol shared by the app, helper and build tools."""
import base64
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
import re
from urllib.parse import urlsplit

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

APP_ID = 'Glox.A2Checklist'
REPOSITORY = 'Glox1n1a/A2Checklist'
RELEASES_API = f'https://api.github.com/repos/{REPOSITORY}/releases/latest'
MANIFEST_NAME = 'A2Checklist-update.json'
INSTALLER_NAME = 'A2Checklist-Setup.exe'
LAYOUT_NAME = 'installation-files.json'
HELPER_NAME = 'A2Checklist-Updater.exe'
MAX_INSTALLER = 512 * 1024 * 1024
MAX_METADATA = 2 * 1024 * 1024


class UpdateError(Exception):
    """A failed update must not affect normal checklist operation."""


def version_tuple(value):
    if not isinstance(value, str) or not re.fullmatch(r'(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)', value):
        raise UpdateError('Invalid stable version')
    return tuple(map(int, value.split('.')))


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode('utf-8')


def public_key():
    try:
        return Ed25519PublicKey.from_public_bytes(base64.b64decode(
            Path(__file__).with_name('publisher.pub').read_bytes().strip(), validate=True))
    except (OSError, ValueError) as error:
        raise UpdateError('Missing publisher key') from error


def asset_url(url, tag, filename):
    parsed = urlsplit(url)
    expected = f'/{REPOSITORY}/releases/download/{tag}/{filename}'
    if (parsed.scheme != 'https' or parsed.netloc != 'github.com' or parsed.path != expected
            or parsed.query or parsed.fragment):
        raise UpdateError('Unexpected release asset URL')
    return url


def safe_relative(value):
    if not isinstance(value, str) or '\\' in value or ':' in value:
        raise UpdateError('Invalid package path')
    path = PurePosixPath(value)
    if path.is_absolute() or not path.parts or any(part in ('', '.', '..') for part in value.split('/')):
        raise UpdateError('Invalid package path')
    return value


def digest(path):
    result = sha256()
    with Path(path).open('rb') as source:
        for block in iter(lambda: source.read(1024 * 1024), b''):
            result.update(block)
    return result.hexdigest()


def hash_value(value):
    if not isinstance(value, str) or not re.fullmatch('[a-f0-9]{64}', value):
        raise UpdateError('Invalid SHA-256')
    return value


def verify_envelope(data, *, key=None):
    try:
        if len(data) > MAX_METADATA:
            raise UpdateError('Oversized metadata')
        envelope = json.loads(data)
        payload = envelope['signed']
        (key or public_key()).verify(base64.b64decode(envelope['signature'], validate=True), canonical(payload))
        if payload['format'] != 1 or payload['application'] != APP_ID or payload['platform'] != 'windows-x64':
            raise UpdateError('Incompatible update')
        version_tuple(payload['version'])
        installer = payload['installer']
        if installer['name'] != INSTALLER_NAME or type(installer['size']) is not int or not 0 < installer['size'] <= MAX_INSTALLER:
            raise UpdateError('Invalid installer metadata')
        hash_value(installer['sha256'])
        hash_value(payload['layout_sha256'])
        if type(payload['schema']) is not int or payload['schema'] < 1:
            raise UpdateError('Invalid schema metadata')
        if type(payload['minimum_schema']) is not int or not 1 <= payload['minimum_schema'] <= payload['schema']:
            raise UpdateError('Invalid schema compatibility')
        return payload
    except (KeyError, TypeError, ValueError, InvalidSignature) as error:
        raise UpdateError('Invalid update signature or metadata') from error


def verify_installer(path, manifest):
    path = Path(path)
    if path.is_symlink() or path.stat().st_size != manifest['installer']['size'] or digest(path) != manifest['installer']['sha256']:
        raise UpdateError('Installer verification failed')


def read_layout(root, *, expected_hash=None):
    root = Path(root).resolve()
    file = root / LAYOUT_NAME
    try:
        if file.stat().st_size > MAX_METADATA or (expected_hash and digest(file) != expected_hash):
            raise UpdateError('Package layout verification failed')
        layout = json.loads(file.read_bytes())
        if layout['application'] != APP_ID:
            raise UpdateError('Wrong installation')
        version_tuple(layout['version'])
        files = layout['files']
        if not isinstance(files, dict) or not {'A2Checklist.exe', HELPER_NAME} <= files.keys():
            raise UpdateError('Incomplete installation')
        for name, checksum in files.items():
            safe_relative(name)
            hash_value(checksum)
            target = root / name
            if not target.resolve().is_relative_to(root) or target.is_symlink():
                raise UpdateError('Package path escapes installation')
        return layout
    except (OSError, KeyError, ValueError, TypeError) as error:
        raise UpdateError('Invalid installation layout') from error


def verify_layout(root, manifest):
    layout = read_layout(root, expected_hash=manifest['layout_sha256'])
    if layout['version'] != manifest['version']:
        raise UpdateError('Wrong installed version')
    if any(not (Path(root) / name).is_file() or digest(Path(root) / name) != checksum
           for name, checksum in layout['files'].items()):
        raise UpdateError('Incomplete installed files')
    return layout


@dataclass(frozen=True)
class Release:
    tag: str
    version: str
    assets: dict

    @classmethod
    def parse(cls, data, current):
        try:
            if data.get('draft') or data.get('prerelease'):
                return None
            tag = data['tag_name']
            version = tag.removeprefix('v')
            if version_tuple(version) <= version_tuple(current):
                return None
            assets = {item['name']: item['browser_download_url'] for item in data['assets']}
            for name in (MANIFEST_NAME, INSTALLER_NAME):
                asset_url(assets[name], tag, name)
            return cls(tag, version, assets)
        except (KeyError, TypeError, ValueError, AttributeError) as error:
            raise UpdateError('Incomplete release') from error
