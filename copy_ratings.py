#!/usr/bin/env python3
"""Copy Lightroom sidecars (.xmp: stars, labels, edits) next to the same RAW photos in another folder or disk.

    python3 copy_ratings.py FROM TO            shows what it would do
    python3 copy_ratings.py FROM TO --write    does it

It adds missing sidecars only. One that is already there is never overwritten, just reported if different."""
import argparse, os, shutil, sys
from collections import Counter, defaultdict
from pathlib import Path
from find_missing import digest, files, norm

RAW = {'.arw', '.cr2', '.cr3', '.dng', '.nef', '.raf', '.orf', '.rw2'}


def sidecar(photo):
    return next((p for p in (photo.with_suffix('.xmp'), photo.with_suffix('.XMP')) if p.exists()), None)


def plan(source, target):
    """Yields (state, sidecar, destination). A photo is the same if name, size and content match."""
    index = defaultdict(list)
    for path, size in files(target):
        if path.suffix.lower() in RAW: index[norm(path.name), size].append(path)
    for photo, size in sorted(files(source)):
        if photo.suffix.lower() not in RAW or not (xmp := sidecar(photo)): continue
        candidates = index.get((norm(photo.name), size), [])
        mine = digest(photo) if candidates else None
        same = [p for p in candidates if digest(p) == mine]
        if not same: yield 'photo not found', xmp, None
        for p in same:
            there = sidecar(p)
            if not there: yield 'copy', xmp, p.with_suffix('.xmp')
            else: yield 'same' if there.read_bytes() == xmp.read_bytes() else 'different, left as is', xmp, there


def copy_new(source, target):
    """'x' refuses to overwrite, even if the file appeared after the plan was made."""
    data = source.read_bytes()
    with open(target, 'xb') as f: f.write(data); f.flush(); os.fsync(f.fileno())
    shutil.copystat(source, target)
    if target.read_bytes() != data: raise OSError(f'the copy is not identical: {target}')


def main():
    p = argparse.ArgumentParser(description='Copy missing .xmp sidecars next to the same RAW photos elsewhere.')
    p.add_argument('source', type=Path, metavar='FROM'); p.add_argument('target', type=Path, metavar='TO')
    p.add_argument('--write', action='store_true', help='really copy')
    a = p.parse_args()
    for d in (a.source, a.target):
        if not d.is_dir(): p.error(f'not a folder: {d}')
    steps = list(plan(a.source, a.target))
    for state, xmp, there in steps:
        if state.startswith('different'): print('DIFFERENT', xmp, '|', there)
    if a.write:
        for state, xmp, there in steps:
            if state == 'copy': copy_new(xmp, there)
    for state, n in Counter(s for s, _, _ in steps).items():
        print(f'{n:7} {"copied" if state == "copy" and a.write else "to copy" if state == "copy" else state}')
    if not a.write: print('Nothing written. Add --write to copy.')


if __name__ == '__main__': sys.exit(main())
