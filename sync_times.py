#!/usr/bin/env python3
"""Line up the clocks of several cameras by correcting the capture time in Lightroom sidecars (.xmp). RAW files are never touched.

    python3 sync_times.py FOLDER                                        lists the cameras
    python3 sync_times.py FOLDER --shift "Canon EOS 5D Mark IV=-9"      shows what it would do
    python3 sync_times.py FOLDER --shift "Canon EOS 5D Mark IV=-9" --write

The shift is in seconds: 188 if that camera is 188 seconds behind the reference one, -9 if it is 9 seconds ahead.
It is always added to the time in the RAW file, so running it twice does not shift twice."""
import argparse, datetime, re, sys, time
import xml.etree.ElementTree as ET
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

RAW = {'.arw', '.cr2', '.cr3', '.dng', '.nef', '.raf', '.orf', '.rw2'}
NS = {'exif': 'http://ns.adobe.com/exif/1.0/', 'photoshop': 'http://ns.adobe.com/photoshop/1.0/', 'xmp': 'http://ns.adobe.com/xap/1.0/'}
FIELDS = ('exif:DateTimeOriginal', 'photoshop:DateCreated', 'xmp:CreateDate')
KEYS = {f'{{{NS[p]}}}{n}' for p, n in (f.split(':') for f in FIELDS)}
DESCRIPTION = '{http://www.w3.org/1999/02/22-rdf-syntax-ns#}Description'


def read_raw(path):
    """(path, camera, capture time, fraction of a second); camera is None if the file cannot be read."""
    import exifread
    try:
        with open(path, 'rb') as f: tags = exifread.process_file(f, details=False)
        when = datetime.datetime.strptime(str(tags['EXIF DateTimeOriginal']), '%Y:%m:%d %H:%M:%S')
        fraction = str(tags.get('EXIF SubSecTimeOriginal', '')).strip()
        return path, str(tags['Image Model']).strip(), when, fraction if fraction.isdigit() else ''
    except Exception as e: return path, None, f'{type(e).__name__}: {e}', ''


def content(text):
    """Everything in the sidecar except the three dates, to prove that nothing else changed."""
    return [(e.tag, sorted((k, v) for k, v in e.attrib.items() if k not in KEYS), (e.text or '').strip()) for e in ET.fromstring(text).iter()]


def set_time(text, when, fraction=''):
    """The sidecar text with the new capture time. Raises ValueError if the file has a shape we don't know."""
    root = ET.fromstring(text)
    first = root.find('.//' + DESCRIPTION)
    if first is None: raise ValueError('no rdf:Description')
    if any(e.tag in KEYS or (e is not first and KEYS & set(e.attrib)) for e in root.iter()):
        raise ValueError('the date is written in an unusual place')
    m = re.search(r'<rdf:Description\b', text)
    if not m: raise ValueError('no rdf:Description')
    end = text.index('>', m.end()); head = text[m.end():end]
    value, added = when.strftime('%Y-%m-%dT%H:%M:%S') + ('.' + fraction if fraction else ''), ''
    for field in FIELDS:
        old = re.search(rf'\b{field}="([^"]*)"', head)
        if old:
            zone = re.search(r'(Z|[+-]\d\d:\d\d)$', old[1])
            head = head[:old.start(1)] + value + (zone[0] if zone else '') + head[old.end(1):]
        else: added += f'\n   {field}="{value}"'
    spaces = ''.join(f'\n    xmlns:{p}="{u}"' for p, u in NS.items() if f'xmlns:{p}=' not in head)
    new = text[:m.end()] + spaces + added + head + text[end:]
    if content(new) != content(text) or not KEYS <= set(ET.fromstring(new).find('.//' + DESCRIPTION).attrib):
        raise ValueError('the change would touch something else')
    return new


def shift(text):
    camera, _, seconds = text.rpartition('=')
    if not camera: raise argparse.ArgumentTypeError('write it as "Camera model=seconds"')
    return camera.strip(), int(seconds)


def main():
    p = argparse.ArgumentParser(description='Correct the capture time in .xmp sidecars, camera by camera.')
    p.add_argument('folder', type=Path)
    p.add_argument('--shift', type=shift, action='append', default=[], metavar='"CAMERA=SECONDS"')
    p.add_argument('--write', action='store_true', help='really write, after a backup of every sidecar')
    a = p.parse_args()
    if not a.folder.is_dir(): p.error(f'not a folder: {a.folder}')
    photos = sorted(f for f in a.folder.rglob('*') if f.suffix.lower() in RAW and not f.name.startswith('._'))
    with ProcessPoolExecutor() as pool: shots = list(pool.map(read_raw, photos, chunksize=20))
    cameras = defaultdict(list)
    for path, camera, when, _ in shots:
        if camera: cameras[camera].append(when)
        else: print(f'NOT READ {path}: {when}', file=sys.stderr)
    for camera, times in cameras.items(): print(f'{len(times):7} {camera}   {min(times)} to {max(times)}')
    shifts = dict(a.shift)
    if unknown := set(shifts) - set(cameras): p.error('no photos from: ' + ', '.join(sorted(unknown)))
    if not shifts: return 0

    plan, skipped = [], []
    for path, camera, when, fraction in shots:
        if camera not in shifts: continue
        xmp = path.with_suffix('.xmp')
        try:
            old = xmp.read_bytes()
            if time.time() - xmp.stat().st_mtime < 900: raise ValueError('changed in the last 15 minutes, close Lightroom and wait')
            new = set_time(old.decode('utf-8'), when + datetime.timedelta(seconds=shifts[camera]), fraction).encode('utf-8')
            if new != old: plan.append((xmp, old, new))
        except (OSError, ValueError, ET.ParseError) as e: skipped.append(f'{xmp.name}: {e}')
    for s in skipped[:20]: print('SKIPPED', s, file=sys.stderr)
    print(f'{len(plan)} sidecars to change, {len(skipped)} skipped')
    if not a.write:
        print('Nothing written. Add --write to do it.'); return 0
    if not plan: return 1 if skipped else 0

    backup = a.folder / datetime.datetime.now().strftime('_xmp-backup-%Y%m%d-%H%M%S')
    for xmp, old, _ in plan:
        copy = backup / xmp.relative_to(a.folder); copy.parent.mkdir(parents=True, exist_ok=True); copy.write_bytes(old)
    if any((backup / xmp.relative_to(a.folder)).read_bytes() != old for xmp, old, _ in plan): sys.exit('Backup failed, nothing changed.')
    for xmp, old, new in plan:
        if xmp.read_bytes() != old: sys.exit(f'{xmp} changed meanwhile, stopped. Backup in {backup}')
        xmp.write_bytes(new)
        if xmp.read_bytes() != new: sys.exit(f'{xmp} was not written correctly. Backup in {backup}')
    print(f'{len(plan)} sidecars changed. Backup in {backup}')
    return 1 if skipped else 0


if __name__ == '__main__': sys.exit(main())
