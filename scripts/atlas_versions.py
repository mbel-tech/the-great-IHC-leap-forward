"""Maintainer tool: write atlas_version.json into every shipped plate set.

Each shipped set (atlas/<set>/ with a plates.csv) gets a small file recording
the digest of its CSVs now and of every earlier version git has of them. The
app's Update atlas reads it to tell a study's untouched copy of an older
shipped version (safe to refresh) from a copy edited in the study.

    python scripts/atlas_versions.py [--version 2.13]

Run it after changing any CSV of a shipped set (ls_atlas_edit.py
apply-corrections says so). Needs git and the repository's history.
"""

import argparse
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import ls_atlas_edit as E  # noqa: E402


def _git(*args):
    return subprocess.run(["git", "-C", REPO] + list(args), capture_output=True, text=True,
                          check=True).stdout


def history(set_name):
    """Digests of every version git has of this set's CSVs, oldest first."""
    rel = "atlas/%s" % set_name
    commits = _git("log", "--format=%H", "--", *["%s/%s" % (rel, n) for n in E.SET_CSVS]).split()
    out = []
    for c in reversed(commits):
        with tempfile.TemporaryDirectory() as tmp:
            for n in E.SET_CSVS:
                try:
                    data = subprocess.run(["git", "-C", REPO, "show", "%s:%s/%s" % (c, rel, n)],
                                          capture_output=True, check=True).stdout
                except subprocess.CalledProcessError:
                    continue
                with open(os.path.join(tmp, n), "wb") as fh:
                    fh.write(data)
            d = E.digest(tmp)
            if d not in out:
                out.append(d)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--version", default="", help="label for this version (e.g. the release)")
    args = ap.parse_args(argv)
    for name in sorted(os.listdir(E.REPO_ATLAS)):
        d = os.path.join(E.REPO_ATLAS, name)
        if os.path.exists(os.path.join(d, "plates.csv")):
            dig = E.write_version_file(d, args.version or "unreleased", history(name))
            print("%-20s %s" % (name, dig))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
