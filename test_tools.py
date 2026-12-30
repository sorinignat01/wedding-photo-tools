"""python3 test_tools.py   (made-up photos in a temporary folder)"""
import datetime, os, re, shutil, struct, subprocess, sys, tempfile
from pathlib import Path
from copy_ratings import copy_new, plan
from find_missing import find_missing
from sync_times import set_time

HERE = Path(__file__).parent
XMP = """<x:xmpmeta xmlns:x="adobe:ns:meta/">
 <rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">
  <rdf:Description rdf:about=""
    xmlns:xmp="http://ns.adobe.com/xap/1.0/"
   xmp:Rating="5"%s>
  </rdf:Description>
 </rdf:RDF>
</x:xmpmeta>
"""


def raw(camera, when):
    """The smallest TIFF with a camera model and a capture time: enough to stand in for a RAW file."""
    camera, when = camera.encode() + b'\0', when.encode() + b'\0'
    ifd0 = 8; exif = ifd0 + 2 + 24 + 4; data = exif + 2 + 12 + 4
    return (struct.pack('<2sHI', b'II', 42, ifd0) + struct.pack('<H', 2)
            + struct.pack('<HHII', 0x0110, 2, len(camera), data) + struct.pack('<HHII', 0x8769, 4, 1, exif) + struct.pack('<I', 0)
            + struct.pack('<H', 1) + struct.pack('<HHII', 0x9003, 2, len(when), data + len(camera)) + struct.pack('<I', 0) + camera + when)


def run(tool, *args):
    return subprocess.run([sys.executable, HERE / tool, *map(str, args)], capture_output=True, text=True)


def test_find_missing(t):
    a, b = t / 'a', t / 'b'
    for d in (a / 'day', b / 'elsewhere'): d.mkdir(parents=True)
    big = os.urandom(3 << 20)
    (a / 'day/moved.cr2').write_bytes(big); (b / 'elsewhere/renamed.cr2').write_bytes(big)
    (a / 'day/changed.xmp').write_text('five'); (b / 'elsewhere/changed.xmp').write_text('four')  # same name and size
    (a / 'day/lost.jpg').write_text('only here')
    missing, errors, total = find_missing(a, b)
    assert ([p.name for p, _ in missing], errors, total) == (['changed.xmp', 'lost.jpg'], [], 3)
    assert run('find_missing.py', a, b).returncode == 1 and run('find_missing.py', a, a).returncode == 0


def test_copy_ratings(t):
    a, b = t / 'a', t / 'b'; a.mkdir(); b.mkdir()
    for n, there in (('1', raw('C', 'x')), ('2', raw('C', 'x')), ('3', raw('D', 'x'))):  # the third is another photo with the same name
        (a / f'{n}.CR2').write_bytes(raw('C', 'x')); (a / f'{n}.xmp').write_text('mine'); (b / f'{n}.CR2').write_bytes(there)
    (b / '2.xmp').write_text('theirs')
    assert [s for s, _, _ in plan(a, b)] == ['copy', 'different, left as is', 'photo not found']
    run('copy_ratings.py', a, b); assert not (b / '1.xmp').exists()
    assert run('copy_ratings.py', a, b, '--write').returncode == 0
    assert (b / '1.xmp').read_text() == 'mine' and (b / '2.xmp').read_text() == 'theirs' and not (b / '3.xmp').exists()
    try: copy_new(a / '2.xmp', b / '2.xmp'); raise AssertionError('overwritten')
    except FileExistsError: pass


def test_sync_times(t):
    old = '\n   xmp:CreateDate="2026-06-02T10:00:00+02:00"'
    for n, camera, extra in (('1', 'Slow', ''), ('2', 'Slow', old), ('3', 'Good', '')):
        (t / f'{n}.CR2').write_bytes(raw(camera, '2026:06:02 23:59:00')); (t / f'{n}.xmp').write_text(XMP % extra)
    before = {p.name: p.read_bytes() for p in t.iterdir()}
    assert 'changed in the last 15 minutes' in run('sync_times.py', t, '--shift', 'Slow=188', '--write').stderr
    for p in t.glob('*.xmp'): os.utime(p, (0, 0))
    assert 'Slow' in run('sync_times.py', t).stdout and run('sync_times.py', t, '--shift', 'Slow=188').returncode == 0
    assert run('sync_times.py', t, '--shift', 'Typo=1', '--write').returncode == 2
    assert {p.name: p.read_bytes() for p in t.iterdir()} == before
    r = run('sync_times.py', t, '--shift', 'Slow=188', '--write'); assert r.returncode == 0, r.stderr
    one, two = (t / '1.xmp').read_text(), (t / '2.xmp').read_text()
    assert one.count('="2026-06-03T00:02:08"') == 3 and 'xmp:Rating="5"' in one
    assert 'xmp:CreateDate="2026-06-03T00:02:08+02:00"' in two and two.count('xmp:CreateDate') == 1
    assert (t / '3.xmp').read_bytes() == before['3.xmp'] and all((t / f'{n}.CR2').read_bytes() == before[f'{n}.CR2'] for n in '123')
    backup, = t.glob('_xmp-backup-*'); assert (backup / '1.xmp').read_bytes() == before['1.xmp']
    again = set_time(one, datetime.datetime(2026, 6, 3, 0, 2, 8)); assert again == one
    odd = XMP.replace('%s>', '>\n   <xmp:CreateDate>2026-06-02T10:00:00</xmp:CreateDate>')
    try: set_time(odd, datetime.datetime(2026, 6, 3)); raise AssertionError('accepted')
    except ValueError: pass


def test_light_export(t):
    if not shutil.which('sips'): print('light_export skipped: no sips'); return
    a, b = t / 'a', t / 'b'; a.mkdir(); b.mkdir()
    for name, w, h in (('big.jpg', 300, 200), ('small.jpg', 40, 20)):
        bmp = t / 'x.bmp'; pixels = b'\x20\x60\xa0' * w; pixels += b'\0' * (-len(pixels) % 4)
        bmp.write_bytes(struct.pack('<2sIIIIiiHHIIiiII', b'BM', 54 + len(pixels) * h, 0, 54, 40, w, h, 1, 24, 0, 0, 0, 0, 0, 0) + pixels * h)
        subprocess.run(['sips', '-s', 'format', 'jpeg', bmp, '--out', a / name], check=True, capture_output=True)
    (b / 'big.jpg').touch()  # empty, as left by a full disk
    r = run('light_export.py', a, b, '--size', 100); assert r.returncode == 0 and '2 light copies made, 0 still' in r.stdout, r
    size = lambda p: re.findall(r'pixel\w+: (\d+)', subprocess.run(['sips', '-g', 'pixelWidth', '-g', 'pixelHeight', p], capture_output=True, text=True).stdout)
    assert size(b / 'big.jpg')[0] == '100' and size(b / 'small.jpg') == ['40', '20'] and len(list(b.iterdir())) == 2, size(b / 'big.jpg')
    assert run('light_export.py', a, b).stdout.startswith('0 light')


if __name__ == '__main__':
    for name, test in list(globals().items()):
        if name.startswith('test_'):
            with tempfile.TemporaryDirectory() as t: test(Path(t))
            print('ok', name)
