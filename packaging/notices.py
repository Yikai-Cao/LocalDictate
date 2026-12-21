"""Collect third-party license text from the clean build environment."""
from importlib.metadata import distributions
from pathlib import Path
import sysconfig

dest = Path('.build/NOTICE.txt')
with dest.open('w') as out:
    def include(path):
        out.write(path.read_text(encoding='utf-8', errors='replace') + '\n')
    out.write('HandsFree Scribe • Third-party notices\n\nPython\n')
    include(Path(sysconfig.get_path('stdlib')) / 'LICENSE.txt')
    for d in sorted(distributions(), key=lambda x: x.name.lower()):
        out.write(f'\n{d.name} {d.version}\n')
        out.write((d.metadata.get('License-Expression') or d.metadata.get('License') or '') + '\n')
        for f in d.files or ():
            if f.name.lower().startswith(('license', 'copying', 'notice', 'thirdpartynotices')):
                if f.suffix in ('', '.md', '.txt', '.rst'):
                    include(d.locate_file(f))
