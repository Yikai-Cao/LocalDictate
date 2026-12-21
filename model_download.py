"""Download pinned public model files. No account, tokens or audio are used."""
import hashlib
import json
from pathlib import Path
import subprocess
import threading

MANIFEST = json.loads(Path(__file__).with_name('mixed.json').read_text())
FILES = MANIFEST['files']
NAME = MANIFEST['repo'].split('/')[1]
URL = f"https://huggingface.co/{MANIFEST['repo']}/resolve/{MANIFEST['revision']}/"
TOTAL = sum(size for size, digest in FILES.values())


def matches(path, size, digest):
    if not path.is_file() or path.stat().st_size != size:
        return False
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest() == digest


class Download(threading.Thread):
    def __init__(self, folder):
        super().__init__(daemon=True)
        self.folder = folder
        self.cancel = threading.Event()
        self.error = None
        self.done = 0
        self.label = 'Preparing download…'

    def transfer(self, name, part, size, offset):
        if part.exists() and part.stat().st_size >= size:
            part.unlink()
        for attempt in range(5):
            # curl also checks the HTTP redirect body, which can exceed a tiny config.
            args = ['/usr/bin/curl', '-q', '-fsSL', '--proto', '=https',
                    '--connect-timeout', '15', '-Y', '1024', '-y', '45',
                    '--max-filesize', str(max(size, 1024 * 1024)), '-o', str(part)]
            if part.exists() and part.stat().st_size:
                args.extend(['-C', '-'])
            with subprocess.Popen(args + [URL + name], stderr=subprocess.DEVNULL) as proc:
                while proc.poll() is None:
                    if self.cancel.wait(.15):
                        proc.terminate()
                        return
                    if part.exists():
                        self.done = offset + part.stat().st_size
            if proc.returncode == 0:
                return
            if attempt < 4 and proc.returncode in (22, 33, 36) and '-C' in args:
                part.unlink(missing_ok=True)
                continue
            if attempt < 4 and proc.returncode in (5, 6, 7, 16, 18, 22, 28, 35, 52, 55, 56, 92):
                self.label = f'Reconnecting… Attempt {attempt + 1}/4'
                if self.cancel.wait(2**attempt):
                    return
                self.label = 'Downloading ' + name
                continue
            raise RuntimeError(f'Could not download {name} (curl {proc.returncode}). Check free space and your connection to Hugging Face.')

    def run(self):
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            for name, (size, digest) in FILES.items():
                if self.cancel.is_set():
                    return
                dest = self.folder / name
                offset = self.done
                self.label = 'Verifying ' + name
                if not matches(dest, size, digest):
                    part = dest.with_name(name + '.part')
                    self.label = 'Downloading ' + name
                    self.transfer(name, part, size, offset)
                    if self.cancel.is_set():
                        return
                    self.label = 'Verifying ' + name
                    if not matches(part, size, digest):
                        part.unlink(missing_ok=True)
                        raise ValueError(f'{name} failed verification. Try again.')
                    part.replace(dest)
                self.done = offset + size
        except Exception as exc:
            self.error = exc
