"""Build the private Windows runtime installed by A2Checklist-Setup.exe."""
from datetime import UTC, datetime
from hashlib import sha256
from importlib import metadata
import json
import os
from pathlib import Path
import platform
import shutil
import struct
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["PYINSTALLER_CONFIG_DIR"] = str(ROOT / "build" / "pyinstaller-cache")


def make_icon(path):
    from PySide6.QtCore import QByteArray, QBuffer, QIODevice, QRectF, Qt
    from PySide6.QtGui import QGuiApplication, QImage, QPainter
    app = QGuiApplication.instance() or QGuiApplication([])
    original = QImage(str(ROOT / "src/aion_checklist/assets/butterfly.png"))
    if original.isNull():
        raise RuntimeError("The original butterfly is missing.")
    # Trim only the empty/very faint outer margin; keep the original raster,
    # colors and embedded glow. No redraw, vectorization or extra effect.
    visible = [(x, y) for y in range(original.height()) for x in range(original.width())
               if original.pixelColor(x, y).alpha() >= 64]
    left = max(0, min(x for x, y in visible) - 3)
    top = max(0, min(y for x, y in visible) - 3)
    right = min(original.width(), max(x for x, y in visible) + 4)
    bottom = min(original.height(), max(y for x, y in visible) + 4)
    butterfly = original.copy(left, top, right - left, bottom - top)
    # Fade the outer three pixels of the cropped halo to transparent so the
    # ICO has no rectangular fringe. The wings and their RGB colors stay intact.
    for y in range(butterfly.height()):
        for x in range(butterfly.width()):
            edge = min(x, y, butterfly.width() - 1 - x, butterfly.height() - 1 - y)
            if edge < 3:
                color = butterfly.pixelColor(x, y)
                if color.alpha() < 128:
                    color.setAlpha(round(color.alpha() * edge / 3))
                    butterfly.setPixelColor(x, y, color)
    images = []
    for size in (16, 24, 32, 48, 64, 128, 256):
        picture = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
        picture.fill(Qt.GlobalColor.transparent)
        fitted = butterfly.scaled(size - 2 if size > 16 else size,
                                  size - 2 if size > 16 else size,
                                  Qt.AspectRatioMode.KeepAspectRatio,
                                  Qt.TransformationMode.SmoothTransformation)
        painter = QPainter(picture)
        painter.drawImage((size - fitted.width()) // 2, (size - fitted.height()) // 2, fitted)
        painter.end()
        encoded = QByteArray()
        buffer = QBuffer(encoded)
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        if not picture.save(buffer, "PNG"):
            raise RuntimeError("Could not encode the application icon.")
        buffer.close()
        images.append((size, bytes(encoded)))
    # ICO entries can carry PNG images directly on supported Windows versions.
    offset = 6 + 16 * len(images)
    entries = []
    for size, encoded in images:
        entries.append(struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(encoded), offset))
        offset += len(encoded)
    path.write_bytes(struct.pack("<HHH", 0, 1, len(images)) + b"".join(entries) + b"".join(data for _, data in images))
    return app


def make_notices():
    target = ROOT / 'build/third-party'
    target.mkdir(parents=True, exist_ok=True)
    lines = ['A2Checklist - bundled third-party components', '']
    for name in ('PySide6', 'shiboken6', 'tzdata', 'PyInstaller', 'cryptography', 'cffi', 'pycparser'):
        distribution = metadata.distribution(name)
        lines.append(f'{name} {distribution.version}')
        for file in distribution.files or ():
            if '/licenses/' in str(file).replace('\\', '/') and distribution.locate_file(file).is_file():
                shutil.copyfile(distribution.locate_file(file), target / (name + '-' + Path(file).name))
    python_license = Path(sys.base_prefix) / 'LICENSE.txt'
    if python_license.is_file():
        shutil.copyfile(python_license, target / 'Python-LICENSE.txt')
    (target / 'COMPONENTS.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')


def make_version(path, version):
    parts = tuple(map(int, version.split(".")))
    file_version = (parts + (0, 0, 0, 0))[:4]
    path.write_text(f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={file_version!r}, prodvers={file_version!r},
    mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[StringFileInfo([StringTable('040904B0', [
    StringStruct('FileDescription', 'A2Checklist'),
    StringStruct('FileVersion', '{version}'),
    StringStruct('InternalName', 'A2Checklist'),
    StringStruct('OriginalFilename', 'A2Checklist.exe'),
    StringStruct('ProductName', 'A2Checklist'),
    StringStruct('ProductVersion', '{version}')
  ])]), VarFileInfo([VarStruct('Translation', [1033, 1200])])]
)
""", encoding="utf-8")


def main():
    if sys.platform != "win32" or struct.calcsize("P") != 8:
        raise SystemExit("Build this release using 64-bit Python on Windows.")
    from aion_checklist import __version__
    import PyInstaller.__main__

    build = ROOT / "build"
    output = ROOT / "dist/application"
    build.mkdir(exist_ok=True)
    icon_app = make_icon(ROOT / "src/aion_checklist/assets/app.ico")
    make_version(build / "windows-version.txt", __version__)
    make_notices()
    helper_output = ROOT / 'dist/helper'
    PyInstaller.__main__.run([
        str(ROOT / 'tools/run_update_helper.py'), '--noconfirm', '--clean',
        '--onefile', '--windowed', '--name', 'A2Checklist-Updater',
        '--paths', str(ROOT / 'src'), '--exclude-module', 'PySide6',
        '--add-data', str(ROOT / 'src/aion_checklist/updates/publisher.pub') + ';aion_checklist/updates',
        '--icon', str(ROOT / 'src/aion_checklist/assets/app.ico'),
        '--version-file', str(build / 'windows-version.txt'),
        '--distpath', str(helper_output), '--workpath', str(build / 'helper-work'),
        '--specpath', str(build / 'helper-spec'),
    ])
    PyInstaller.__main__.run([
        str(ROOT / "Aion2Checklist.spec"), "--noconfirm", "--clean",
        "--distpath", str(output), "--workpath", str(build / "pyinstaller"),
    ])
    executable = output / "A2Checklist/A2Checklist.exe"
    shutil.copy2(helper_output / 'A2Checklist-Updater.exe', executable.parent / 'A2Checklist-Updater.exe')
    layout = {'application': 'Glox.A2Checklist', 'version': __version__,
              'files': {path.relative_to(executable.parent).as_posix(): sha256(path.read_bytes()).hexdigest()
                        for path in sorted(executable.parent.rglob('*')) if path.is_file() and path.name != 'installation-files.json'}}
    (executable.parent / 'installation-files.json').write_text(json.dumps(layout, sort_keys=True, indent=2), encoding='utf-8')
    digest = sha256(executable.read_bytes()).hexdigest()
    packages = {name: metadata.version(name) for name in (
        "PyInstaller", "pyinstaller-hooks-contrib", "PySide6", "shiboken6", "tzdata",
    )}
    manifest = {
        "application": "A2Checklist", "version": __version__,
        "executable": executable.name, "sha256": digest, "size_bytes": executable.stat().st_size,
        "built_at_utc": datetime.now(UTC).isoformat(),
        "python": platform.python_version(), "architecture": platform.machine(),
        "dependencies": packages,
        "private_runtime_size_bytes": sum(path.stat().st_size for path in executable.parent.rglob('*') if path.is_file()),
    }
    (build / "build-info.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"\nExecutable: {executable}\nSize: {executable.stat().st_size / 1024 / 1024:.1f} MiB\nSHA-256: {digest}", flush=True)


if __name__ == "__main__":
    main()
