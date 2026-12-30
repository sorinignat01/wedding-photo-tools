# Wedding Photo Tools

Four small tools for the boring part of a wedding: thousands of RAW files, more than one camera and copies on several disks. They work next to Lightroom, from the terminal.

| Tool | What it does | Changes files? |
|---|---|---|
| `sync_times.py` | Lines up cameras whose clocks disagree, so photos sort in the right order | Only `.xmp` sidecars, after a backup |
| `copy_ratings.py` | Copies stars, labels and edits to the same photos on another disk | Adds missing `.xmp` files, never overwrites |
| `find_missing.py` | Lists what is not in your backup, even if it was moved or renamed there | No |
| `light_export.py` | Makes light JPEGs for a gallery or a phone, and redoes missing or empty ones | Creates new files only |

RAW files are never modified. `sync_times.py` and `copy_ratings.py` show what they would do and write only with `--write`.

## Install

You need Python 3.9 or newer.

```bash
git clone https://github.com/sorinignat01/wedding-photo-tools.git
cd wedding-photo-tools
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

Only `sync_times.py` needs the install step. `light_export.py` works on macOS only, because it uses the built-in `sips`.

## Line up the cameras

First, list the cameras in the folder:

```bash
.venv/bin/python sync_times.py ~/Photos/wedding
```

Find a moment that two cameras both caught, such as the kiss or the first toast, and compare the times. If the second camera shows 188 seconds less than the reference one:

```bash
.venv/bin/python sync_times.py ~/Photos/wedding --shift "Canon EOS 5D Mark III=188"
```

Use a negative number for a camera that is ahead, and repeat `--shift` for more cameras. Check the result, then add `--write`.

- Save the metadata to file in Lightroom first, so that each photo has its `.xmp`. Then close Lightroom: sidecars changed in the last 15 minutes are skipped.
- Afterwards, select the photos and use **Metadata > Read Metadata from Files**.
- The old sidecars are kept in a `_xmp-backup-...` folder next to the photos.
- Two bodies of the same model share one shift. If their clocks differ, keep them in separate folders.

## Copy the ratings

```bash
python3 copy_ratings.py /Volumes/Work/wedding /Volumes/Backup/wedding
```

Photos are matched by name, size and content, so the folders can be organised differently. If a photo already has a different sidecar, it is reported and left alone.

## Check a backup

```bash
python3 find_missing.py /Volumes/Work /Volumes/Backup --list missing.tsv
```

For files over 2 MB it compares the start, the middle and the end, which is much faster. Add `--full` to compare every byte before you delete anything.

## Make a light export

```bash
python3 light_export.py export/hq export/light --size 2048 --quality 78
```

Small photos are not enlarged. If it stops halfway, run it again.

## Test

```bash
.venv/bin/python test_tools.py
```

The tests use made-up photos in a temporary folder.

These tools grew out of scripts used on real weddings, then rewritten for sharing. Try them on a copy first. [MIT license](LICENSE).
