#!/usr/bin/env python3
"""Make a light copy of every exported JPEG, for a client gallery or a phone. macOS only: it uses the built-in `sips`.

    python3 light_export.py EXPORT LIGHT --size 2048 --quality 78

Run it again after a problem: it makes only what is missing or empty. The originals are only read."""
import argparse, os, shutil, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


def todo(source, target):
    """JPEGs with no light copy, or an empty one (what a full disk leaves behind)."""
    photos = sorted(p for p in source.iterdir() if p.suffix.lower() in ('.jpg', '.jpeg') and not p.name.startswith('._'))
    return [p for p in photos if not (target / p.name).exists() or not (target / p.name).stat().st_size]


def convert(photo, target, size, quality):
    # sips can leave empty files on external disks: convert on the internal one, then copy and rename
    with tempfile.TemporaryDirectory() as tmp:
        light, part = Path(tmp, photo.name), target / (photo.name + '.part')
        width = subprocess.run(['sips', '-g', 'pixelWidth', '-g', 'pixelHeight', photo], capture_output=True, text=True).stdout
        side = max([int(x) for x in width.split() if x.isdigit()][-2:], default=0)
        resize = ['-Z', str(size)] if side > size else []  # -Z would also enlarge small photos
        r = subprocess.run(['sips', *resize, '-s', 'format', 'jpeg', '-s', 'formatOptions', str(quality), photo, '--out', light],
                           capture_output=True, text=True)
        if r.returncode or not light.exists() or not light.stat().st_size: return f'{photo.name}: {r.stderr.strip() or "no output"}'
        try:
            shutil.copyfile(light, part)
            if part.stat().st_size != light.stat().st_size: raise OSError('incomplete copy')
            os.replace(part, target / photo.name)
        except OSError as e:
            part.unlink(missing_ok=True); return f'{photo.name}: {e}'


def main():
    p = argparse.ArgumentParser(description='Make a light copy of every JPEG in a folder (macOS).')
    p.add_argument('source', type=Path); p.add_argument('target', type=Path)
    p.add_argument('--size', type=int, default=2048, help='longest side in pixels (default: 2048)')
    p.add_argument('--quality', type=int, default=78, choices=range(1, 101), metavar='1-100', help='JPEG quality (default: 78)')
    a = p.parse_args()
    if not shutil.which('sips'): p.error('sips not found: this tool works on macOS only')
    if not a.source.is_dir(): p.error(f'not a folder: {a.source}')
    a.target.mkdir(parents=True, exist_ok=True)
    if a.source.samefile(a.target): p.error('source and target are the same folder')
    photos = todo(a.source, a.target)
    with ThreadPoolExecutor(8) as pool: errors = [e for e in pool.map(lambda x: convert(x, a.target, a.size, a.quality), photos) if e]
    for e in errors: print('FAILED', e, file=sys.stderr)
    print(f'{len(photos) - len(errors)} light copies made, {len(todo(a.source, a.target))} still missing')
    return 1 if errors else 0


if __name__ == '__main__': sys.exit(main())
