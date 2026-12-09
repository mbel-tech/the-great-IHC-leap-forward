"""Set up's "Check workbook": 06b's join to the sampling workbook, run early.

06b first read the workbook at Unblind, the end of a study, so a renamed
column or a fish nobody typed in was found there. This runs the same join
(ls_sampling, which 06b calls) on the fish the study has so far, and writes
nothing: it says how many fish and slides would get a group, which fish have
no row, and which rows have a blank group no tank recovers.

The fish come from where 06b would take them once it can: the measurements
when there are some, else Prepare's manifest, else the slide file names read
with the study's naming rule.

An animal whose every section is a reagent control (a slide stained without
the primary, kept under a made-up ID such as RC1) has no workbook row and
needs none: 06b exempts it, so it is not listed as missing here either. Which
sections are controls comes from the study's `reagent_controls`, never from
the manifest's display-only column.

The workbook may be on a network drive or OneDrive, so the check runs on a
plain daemon thread, as slide_read does (a QThread still running when its
owner goes away aborts the app).
"""

import copy
import csv
import os
import threading

from PySide6.QtCore import QObject, Signal

import ls_sampling as SAMPLING


def workbook_path(cfg, options):
    """The workbook 06b would read: its --xlsx (empty when the study has not chosen one)."""
    return SAMPLING.workbook_path(cfg, options)


def _csv_rows(path):
    try:
        with open(path, newline="", encoding="utf-8") as fh:
            return list(csv.DictReader(fh))
    except (OSError, ValueError, csv.Error):
        return None


def _control_only_from_manifest(cfg):
    """Animals every one of whose manifest scene x marker rows is a reagent control."""
    import ls_reagent_controls as RC
    if not RC.entries(cfg)["files"] and not RC.entries(cfg)["scenes"]:
        return set()
    import ls_channels as CH
    acq = cfg.get("acquisition") or {}
    markers = (CH.marker_names(cfg)
               if acq.get("layout", CH.LAYOUT_MULTIPLEX) == CH.LAYOUT_MULTIPLEX else ())
    try:
        rows = RC.manifest_rows(cfg, markers)
    except (OSError, ValueError, KeyError, csv.Error):
        return set()
    lookup = RC.expand(cfg, rows)
    seen, stained = set(), set()
    for r in rows:
        a = r.get("animal")
        if not a:
            continue
        seen.add(a)
        if not RC.is_control(lookup, r["scene_uid"], r["marker_channel"]):
            stained.add(a)
    return seen - stained


def study_animals(cfg):
    """({animal: slide files}, where they were read from) for the open study.

    An animal that is only reagent controls is left out (see the top)."""
    cfg = cfg or {}
    out_root = cfg.get("out_root") or ""
    manifest = _csv_rows(os.path.join(out_root, "manifest", "manifest_files.csv")) \
        if out_root else None
    slides = {}
    for r in manifest or []:
        if r.get("animal"):
            slides[r["animal"]] = slides.get(r["animal"], 0) + 1
    meas = _csv_rows(os.path.join(out_root, "results", "roi_measurements.csv")) \
        if out_root else None
    if meas:
        return ({a: slides.get(a, 0) for a in {r["animal"] for r in meas if r.get("animal")}},
                "measurements")
    if slides:
        for a in _control_only_from_manifest(cfg):
            slides.pop(a, None)
        return slides, "manifest"
    import autodetect as AD
    import ls_naming as NM
    naming = cfg.get("slide_naming") or {}
    try:
        pattern = NM.compile_pattern(naming)
    except (NM.NamingError, TypeError, ValueError, KeyError):
        return {}, "slide file names"
    import ls_reagent_controls as RC
    import ls_channels as CH
    confirmed = RC.entries(cfg)["files"]
    every = set(CH.marker_names(cfg))
    stained = set()
    for name in AD.slide_files(cfg.get("source_dir") or ""):
        parsed = NM.parse_name(name, pattern)
        if parsed and parsed.get("subject"):
            slides[parsed["subject"]] = slides.get(parsed["subject"], 0) + 1
            # A file confirmed for only some markers still carries stained rows.
            ent = confirmed.get(name)
            if ent is None or (ent.get("markers") and not every <= set(ent["markers"])):
                stained.add(parsed["subject"])
    if confirmed:
        slides = {a: n for a, n in slides.items() if a in stained}
    return slides, "slide file names"


def run(cfg, path, mapping=None):
    """The report (ls_sampling.check), with where the animals were read from.

    `mapping` is a choice not saved yet (the Match window's); None uses the
    study's `sampling` block."""
    animals, where = study_animals(cfg)
    rep = SAMPLING.check(path, animals, mapping if mapping is not None
                         else (cfg or {}).get("sampling"))
    rep["from"] = where
    return rep


class WorkbookCheck(QObject):
    """Runs `run` off the window's thread; `finished(report)` when done."""

    finished = Signal(object)
    _done = Signal(int, object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._n = 0
        self._running = None
        self._done.connect(self._on_done)

    @property
    def busy(self):
        return self._running is not None

    def start(self, cfg, path, mapping=None):
        """Check `path` against `cfg`'s animals; a check still running is dropped."""
        self._n += 1
        self._running = self._n
        threading.Thread(target=self._run, args=(self._n, copy.deepcopy(cfg), path,
                                                 copy.deepcopy(mapping)),
                         daemon=True, name="workbook-check").start()

    def _run(self, n, cfg, path, mapping=None):
        try:
            rep = run(cfg, path, mapping)
        except Exception as exc:                            # noqa: BLE001 - say why
            rep = {"error": "%s: %s" % (type(exc).__name__, exc)}
        try:
            self._done.emit(n, rep)
        except RuntimeError:            # the window went away; nobody to tell
            pass

    def _on_done(self, n, rep):
        if n != self._running:
            return
        self._running = None
        self.finished.emit(rep)
