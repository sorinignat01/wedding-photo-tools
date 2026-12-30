#!/usr/bin/env python3
"""List the files of SOURCE that are not in BACKUP, even if they were moved or renamed there. Only reads.

    python3 find_missing.py /Volumes/Work /Volumes/Backup --list missing.tsv"""
import argparse, hashlib, os, sys, unicodedata
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SKIP_DIRS = {'$RECYCLE.BIN', '.Spotlight-V100', '.TemporaryItems', '.Trashes', '.fseventsd', 'System Volume Information'}
BLOCK = 256 << 10


def norm(name):
    """macOS and Windows disks can store the same accented name in two ways."""
    return unicodedata.normalize('NFC', str(name)).lower()


def files(root):
    """(path, size) of every regular file, without links and system files."""
    def fail(error): raise error  # an unreadable folder must not look like an empty one
    for folder, dirs, names in os.walk(root, onerror=fail):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in names:
            path = Path(folder, name)
            if not name.startswith('._') and name != '.DS_Store' and not path.is_symlink(): yield path, path.stat().st_size


def digest(path, full=False):
    """Hash of the content. Above 2 MB, unless full, only the start, middle and end are read."""
    h, size = hashlib.blake2b(), path.stat().st_size
    with open(path, 'rb') as f:
        if full or size <= 2 << 20:
            while block := f.read(1 << 20): h.update(block)
        else:
            for start in (0, size // 2, size - BLOCK): f.seek(start); h.update(f.read(BLOCK))
    return h.digest()


def find_missing(source, backup, full=False):
    """Returns (missing [(path, size)], errors [text], number of files checked)."""
    by_size, cache = defaultdict(list), {}
    for path, size in files(backup): by_size[size].append(path)

    def backup_digest(path):
        if path not in cache: cache[path] = digest(path, full)
        return cache[path]

    def check(item):
        path, size = item
        try:
            same = by_size.get(size, [])
            if size == 0: return None if any(norm(p.name) == norm(path.name) for p in same) else 'missing'
            if not same: return 'missing'
            mine = digest(path, full)
            # same name first: it is nearly always the right one
            for p in sorted(same, key=lambda p: norm(p.name) != norm(path.name)):
                if backup_digest(p) == mine: return None
            return 'missing'
        except OSError as e: return f'{path}: {e}'

    todo = sorted(files(source))
    with ThreadPoolExecutor(8) as pool: results = list(pool.map(check, todo))
    return [t for t, r in zip(todo, results) if r == 'missing'], [r for r in results if r and r != 'missing'], len(todo)


def main():
    p = argparse.ArgumentParser(description='List the files of SOURCE that are not in BACKUP. Only reads.')
    p.add_argument('source', type=Path); p.add_argument('backup', type=Path)
    p.add_argument('--full', action='store_true', help='compare every byte of large files (slow)')
    p.add_argument('--list', type=Path, help='save the missing files here, as path and size separated by a tab')
    a = p.parse_args()
    for d in (a.source, a.backup):
        if not d.is_dir(): p.error(f'not a folder: {d}')
    missing, errors, total = find_missing(a.source, a.backup, a.full)
    folders = defaultdict(lambda: [0, 0])
    for path, size in missing:
        x = folders[path.parent.relative_to(a.source)]; x[0] += 1; x[1] += size
    for folder, (n, size) in sorted(folders.items(), key=lambda x: -x[1][1]): print(f'{n:7} files {size / 1e9:9.2f} GB  {folder}')
    if a.list:
        with open(a.list, 'w', encoding='utf-8') as f:
            f.writelines(f'{path.relative_to(a.source)}\t{size}\n' for path, size in missing)
    for e in errors: print('NOT CHECKED', e, file=sys.stderr)
    print(f'{total} files checked, {len(missing)} missing, {len(errors)} errors')
    return 1 if missing or errors else 0


if __name__ == '__main__': sys.exit(main())
