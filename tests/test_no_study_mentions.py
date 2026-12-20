"""The repository is the software, not any one study.

Slide names, animal IDs, folder paths and study names from a real study must not
come back into tracked text files: examples use made-up names (AN<number>,
"Demo study"). The list below names the patterns a real study left behind once;
add to it rather than loosen it. Runs under pytest or on its own.
"""
import os
import re
import subprocess
import sys

REPO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
SELF = "tests/test_no_study_mentions.py"

# Built from pieces so this file does not match itself.
DENY = [
    (r"(?<![A-Za-z0-9])" + "L" + r"S\d+(?!\d)", "a real animal ID; use AN<number>"),
    # The second study's slide names (subject + number, then _slide). Only the
    # slide-name shape: a bare "CD8" is a real marker and must stay allowed.
    (r"(?<![A-Za-z0-9])" + "(C" + r"D|P" + r"O|N" + r"D|C" + r"O)\d+_\d", "a real slide name; use BX<number>_<slide>"),
    ("SLIDES " + "HE DEC", "a real slide folder; use a placeholder path"),
    ("LS" + "-analysis", "a real output folder; use D:\\MyStudy\\output"),
    (r"Users[\\/]" + "marti", "a personal folder; use a placeholder path"),
    ("Conta" + "gion", "a real study name; use 'Demo study'"),
    ("Mich" + "aela", "a person's name from a study sheet"),
    (r"(?i)large scale " + "exp", "a real sampling workbook; the study names its own"),
    (r"(?i)slicing ihc " + "july", "a real sampling sheet column"),
    (r"(?i)enviro" + "ment[^\n]{0,40}brackish", "a real sampling sheet design"),
]


def tracked_text_files():
    out = subprocess.run(["git", "ls-files", "-z"], cwd=REPO, capture_output=True).stdout
    for name in out.decode("utf-8").split("\0"):
        if not name or name == SELF or name.startswith("atlas/"):
            continue
        path = os.path.join(REPO, name)
        try:
            with open(path, "rb") as fh:
                data = fh.read()
        except OSError:
            continue
        if b"\0" in data[:8192]:
            continue                     # binary: pictures, PDFs, Office files
        yield name, data.decode("utf-8", "replace")


def find():
    pats = [(re.compile(p), why) for p, why in DENY]
    hits = []
    for name, text in tracked_text_files():
        for n, line in enumerate(text.splitlines(), 1):
            for pat, why in pats:
                m = pat.search(line)
                if m:
                    hits.append(f"{name}:{n}: {m.group(0)!r} - {why}")
    return hits


def test_patterns_catch_ids_but_not_markers():
    pats = [re.compile(p) for p, _ in DENY]
    def caught(text):
        return any(p.search(text) for p in pats)
    for bad in ("L" + "S53", "L" + "S53_2b-_A568.czi", "C" + "D5_1a.czi", "P" + "O12_3.czi"):
        assert caught(bad), bad
    for ok in ("CD8", "CD68", "AN41_2b.czi", "BX5_1a.czi", "PO1"):
        assert not caught(ok), ok


def test_no_study_mentions():
    hits = find()
    assert hits == [], "\n".join(hits[:50])


if __name__ == "__main__":
    test_patterns_catch_ids_but_not_markers()
    hits = find()
    for h in hits[:50]:
        print("FAIL", h)
    print("all passed" if not hits else f"{len(hits)} FAILED")
    sys.exit(1 if hits else 0)
