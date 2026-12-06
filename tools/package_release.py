"""Package only source, documentation and freshly built release binaries."""
import hashlib
from pathlib import Path
import zipfile

root = Path(__file__).resolve().parents[1]
version = (root / 'VERSION').read_text().strip()
output = root / 'work' / 'dist'
output.mkdir(parents=True, exist_ok=True)
required = [root / 'prebuilt/firmware' / name for name in
            ('firmware.bin', 'bootloader.bin', 'partitions.bin', 'boot_app0.bin')]
required.append(root / 'sensors/bin-published/CpuSensors.exe')
for path in required:
    if not path.is_file():
        raise SystemExit(f'Missing release binary: {path.relative_to(root)}')
source_dirs = ('monitor', 'firmware/src', 'firmware/include', 'sensors', 'tests', 'tools', 'fonts', 'verification', 'licenses')
source_files = []
for directory in source_dirs:
    for path in (root / directory).rglob('*'):
        relative = path.relative_to(root)
        if path.is_file() and not any(part in ('__pycache__', 'bin', 'obj', 'bin-published') for part in relative.parts):
            source_files.append(path)
source_files += [p for p in root.iterdir() if p.is_file() and p.suffix in ('.ps1', '.cmd', '.pyw', '.md', '.txt', '.json')]
source_files += [root / 'VERSION', root / 'firmware/platformio.ini', root / '.gitignore', root / '.gitattributes']
binary_files = [p for directory in ('prebuilt', 'sensors/bin-published') for p in (root / directory).rglob('*') if p.is_file() and p.suffix != '.pdb']
paths = {}
for kind, files in (('source', source_files), ('windows-x64', source_files + binary_files)):
    archive = output / f'esp32-pc-monitor-{version}-{kind}.zip'
    with zipfile.ZipFile(archive, 'w', compression=zipfile.ZIP_DEFLATED) as target:
        for path in sorted(set(files)):
            target.write(path, 'esp32-pc-monitor/' + path.relative_to(root).as_posix())
    paths[archive.name] = hashlib.sha256(archive.read_bytes()).hexdigest()
    print(f'{archive.name}: {archive.stat().st_size:,} bytes')
(output / 'SHA256SUMS.txt').write_text(''.join(f'{digest}  {name}\n' for name, digest in paths.items()), encoding='ascii')
