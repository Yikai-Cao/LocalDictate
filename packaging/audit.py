"""Fail packaging on incompatible runtimes, external links or personal files."""
from pathlib import Path
import struct
from macholib.MachO import MachO

root = Path('dist/HandsFree Scribe.app').resolve()
versions = []
for p in root.rglob('*'):
    assert p.resolve(strict=True).is_relative_to(root), p
    assert p.name not in ('settings.json', 'vocab.txt', 'model_path.txt', '.running'), p
    assert p.suffix not in ('.safetensors', '.wav', '.aiff', '.log'), p
    if p.is_symlink() or not p.is_file() or p.suffix not in ('', '.so', '.dylib'):
        continue
    try:
        binary = MachO(str(p))
    except (ValueError, struct.error):
        continue
    for header in binary.headers:
        for cmd, data, raw in header.commands:
            if hasattr(data, 'minos'):
                versions.append(data.minos)
                assert data.minos <= 15 << 16, (p, data.minos)
            if cmd.get_cmd_name() == 'LC_LOAD_DYLIB':
                assert raw.startswith((b'@', b'/usr/lib/', b'/System/')), (p, raw)
print('Checked deployment target for', len(versions), 'Mach-O images.')
