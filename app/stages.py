"""The pipeline, as data.

One entry per stage, in the order and the groups of the workflow figure in
docs/guides/pipeline-methods.md (Figure 1). That figure is the authority for what the
pipeline IS; `run_all.sh` is the authority for how the batch part of it is
run; this file is a transcription of both, and `tests/test_stages.py` holds it
to them - every numbered script is either a stage or is named in NOT_LISTED
with a reason, and every box on the figure has a stage id.

Each stage says what it is, how to run it, what it leaves behind, and two
facts the figure encodes in colour and outline:

  reader    which library decoded pixels for it - `pylibCZIrw` for anything
            whose numbers reach a result, `czifile` for instrument
            characterisation only, `fiji` for the one-time tile export, or
            `none` when no pixel is decoded;
  operator  True where a person decides - the red outline on the figure.

`done()` is existence-only: every stage is resumable and re-checks its own
inputs properly when run, so this is a hint for the operator, not a gate.

Stages the app does NOT run are still listed, with `cli_only` and a reason.
Hiding them would turn "we chose not to wrap this" into "this does not exist".
"""

import importlib.util
import os
import re
import sys

READERS = ("pylibCZIrw", "czifile", "fiji", "none")

# scripts/ holds the two facts this file used to restate: which acquisition
# layouts a stage applies to, and what a legacy artifact name is. Loaded rather
# than copied, so the sidebar and run_all.sh cannot disagree about which stages
# a study runs. Neither module reads a config, so importing them here costs
# nothing and cannot fail on an unplugged drive.
_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_SCRIPTS = os.path.join(_REPO, "scripts")


def _sibling(name, module):
    spec = importlib.util.spec_from_file_location(
        module, os.path.join(_SCRIPTS, name))
    mod = importlib.util.module_from_spec(spec)
    added = _SCRIPTS not in sys.path
    if added:
        sys.path.insert(0, _SCRIPTS)
    try:
        spec.loader.exec_module(mod)
    finally:
        if added:
            try:
                sys.path.remove(_SCRIPTS)
            except ValueError:
                pass
    return mod


LY = _sibling("ls_layouts.py", "_app_ls_layouts")
LP = _sibling("ls_paths.py", "_app_ls_paths")

MARKER_TOKEN = re.compile(r"\{marker(\d+)\}")


def fill_markers(text, markers):
    """Replace `{marker0}`, `{marker1}`, ... with the study's declared markers.

    This file is static data: it is imported without a config and must stay
    that way, because the sidebar is drawn before a study is chosen and can be
    re-pointed at a different one while it is open. So the marker POSITIONS are
    written here and the names are filled in by whoever knows the study - the
    runner for argv, the window for output paths.

    A token past the end of the list is left EXACTLY AS WRITTEN rather than
    dropped or filled with something plausible. A two-marker study has no
    `{marker2}`, and an output path with a literal `{marker2}` in it is a
    missing file the operator can see; a silently emptied token is a path that
    happens to exist and a stage that reports done over work never run.
    """
    markers = list(markers or [])

    def one(m):
        i = int(m.group(1))
        return markers[i] if i < len(markers) else m.group(0)

    return MARKER_TOKEN.sub(one, text)


class Art:
    """An output whose name is `ls_paths`' answer, not a literal in this file.

    Four artifacts were renamed out of this study's antibody names, and this
    operator's drive still holds the old ones. Writing both names here as a
    pair would be a second copy of `ls_paths.LEGACY` - and a copy that goes
    stale silently, because a wrong legacy name simply never matches and the
    stage shows as never-run while every `needs=` chain behind it stays
    blocked. So the pair is asked for, per study.

    `marker` is an INDEX into the study's declared markers, not a name: which
    marker each stage handles is a fact about the pipeline's shape, which is
    what this file is for; what that marker is CALLED is a fact about the
    study, which is not.

    `marker` None is one file PER marker, any of which satisfies it: 05a
    writes a pair for each marker its export holds, and a paired study may
    curate its second marker first. Which markers ought to have one is a fact
    about that export, so workflow.outdated asks it of each (export_markers).
    """

    def __init__(self, artifact, marker):
        self.artifact = artifact
        self.marker = marker

    def __repr__(self):
        return f"<Art {self.artifact} marker{self.marker}>"

    def resolve(self, names):
        """`(what to show, [paths that satisfy it])` for one study.

        With no study yet - the sidebar is drawn before one is chosen - the
        token is shown unfilled rather than guessed at, and nothing satisfies
        it. A stage then reads as not-done, which is the honest answer to "has
        this been run?" when nobody has said for which study.
        """
        if self.marker is None:
            # Shown under the first marker's name, as it was before there was
            # a pair per marker; satisfied by any marker's.
            each = [Art(self.artifact, i).resolve(names)
                    for i in range(len(names.markers) if names is not None else 0)]
            if not each:
                return f"{self.artifact} {{marker0}}", []
            return each[0][0], [p for _shown, paths in each for p in paths]
        token = "{marker%d}" % self.marker
        if names is None or self.marker >= len(names.markers):
            return f"{self.artifact} {token}", []
        marker = names.markers[self.marker]
        if self.artifact == "analysis_set":
            # 04j PINS the two pre-rename names rather than adopting them on
            # sight: the first run creates the file, so existence cannot be
            # what decides. Ask the same method 04j writes through.
            current = names.analysis_set_path(marker)
        else:
            current = names.path(self.artifact, marker)
        legacy = names.legacy_path(self.artifact, marker)
        paths = [current] + ([legacy] if legacy and legacy != current else [])
        # Forward slashes: every other entry in this table is written
        # "reformatted/x.csv", and the panel lists them side by side.
        shown = os.path.relpath(current, names.out_root).replace(os.sep, "/")
        return shown, paths


class Stage:
    """One pipeline step.

    `outputs` are checked for existence to decide `done`, relative to
    out_root. An entry may be an `Art`, which is satisfied by EITHER the name
    a writer writes today or the pre-rename name this operator's drive still
    holds - exactly as `ls_paths.read()` decides for the stages themselves.
    Without it every renamed stage would show as never-run and every `needs=`
    chain hanging off it would stay blocked.

    `argv` is what follows the script name; `{out_root}`, `{repo}` and
    `{scripts}` are expanded by the runner, and `{marker0}`/`{marker1}` in
    either argv or outputs by `fill_markers`. `cli_only` is a reason string,
    None, or a callable returning either - detection depends on what the
    running interpreter can import.

    `made_from` and `settings` are for a stage whose Done can go stale with
    no output missing: the stage ids whose outputs (or, for a curator, whose
    export) it reads, and the config keys it reads. A run records what they
    held, and a change since shows the stage as out of date (workflow.outdated).
    None - the default - leaves a stage on existence alone, which is right for
    a stage that skips nothing or is cheap and run by hand anyway.
    """

    def __init__(self, sid, title, group, script=None, argv=(), outputs=(),
                 blurb="", cli_only=None, curator=None, needs=(),
                 operator=False, reader="none", unblinds=False, layouts=None,
                 made_from=None, settings=()):
        self.sid = sid
        self.title = title
        self.group = group
        self.script = script
        self.argv = list(argv)
        self.outputs = list(outputs)
        self.blurb = blurb
        self.cli_only = cli_only
        self.curator = curator            # html page, relative to out_root
        self.needs = list(needs)
        self.operator = operator
        self.reader = reader
        self.unblinds = unblinds
        # Which acquisition layouts this stage applies to. None means both -
        # the default has to be "applies", so a new stage cannot vanish from
        # every study by omission.
        self.layouts = tuple(layouts) if layouts else None
        self.made_from = list(made_from) if made_from is not None else None
        self.settings = tuple(settings)

    def applies(self, layout):
        """True when this stage should be offered for a study of this layout."""
        return self.layouts is None or layout in self.layouts

    def cli_reason(self):
        return self.cli_only() if callable(self.cli_only) else self.cli_only

    def _alternatives(self, entry, out_root, names):
        """One declared output as `(what to show, [paths that satisfy it])`.

        Absolute paths, because an `Art` entry is answered by `ls_paths`, which
        speaks in absolute paths and is the only thing that knows whether this
        operator's drive still holds the pre-rename name.
        """
        markers = names.markers if names is not None else ()
        if isinstance(entry, Art):
            return entry.resolve(names)
        shown = fill_markers(entry, markers)
        return shown, [os.path.join(out_root, shown)]

    def output_names(self, out_root="", names=None):
        """What this stage leaves behind, as the operator should see it."""
        return [self._alternatives(e, out_root, names)[0] for e in self.outputs]

    def done(self, out_root, names=None):
        """True when every declared output exists.

        Deliberately existence-only. Reading row counts would be a better
        completeness check but turns a status refresh into disk work across
        thousands of files, and the stages themselves already re-check properly
        when run.
        """
        if not self.outputs:
            return False
        return all(any(os.path.exists(p) for p in paths)
                   for _shown, paths in
                   (self._alternatives(e, out_root, names) for e in self.outputs))

    def missing(self, out_root, names=None):
        """The output NAMES - as `output_names` gives them - that are absent."""
        out = []
        for entry in self.outputs:
            shown, paths = self._alternatives(entry, out_root, names)
            if not any(os.path.exists(p) for p in paths):
                out.append(shown)
        return out

    def __repr__(self):
        return f"<Stage {self.sid} {self.title!r}>"


# The figure's bands, in sidebar order. "Acquisition" is the Add slides screen.
GROUPS = ["Ingest and QC", "Instrument characterisation", "Atlas",
          "Normalisation and annotation", "Quantification", "Beyond blinding",
          "Repair older outputs"]

FIJI_REASON = ("needs Fiji, which the app does not drive. A one-time "
               "instrument characterisation; run scripts/run_all.sh steps "
               "3-8 when starting a new dataset.")

#: Whether 06e draws the R figures. They are switched off in its refresh()
#: (2026-10-15, at the operator's request), and a screen that still promised
#: figures had a person looking for files that are never made. The screens say
#: "figures" only while this is True; tests/test_workflow.py holds it to 06e.
R_FIGURES = False


def detect_cli_reason(frozen=None, has_stardist=None):
    """Why 05c cannot run here, or None when it can.

    StarDist pulls in TensorFlow, which would roughly quadruple the frozen
    build for a stage that runs once per curation pass, so the .exe does not
    carry it. From source the venv the app runs in does, and there is no reason
    to send the operator to a terminal for it.
    """
    if frozen is None:
        frozen = bool(getattr(sys, "frozen", False))
    if has_stardist is None:
        has_stardist = importlib.util.find_spec("stardist") is not None
    if frozen:
        return ("needs StarDist and TensorFlow, which the packaged app does not "
                "carry - they would quadruple its size. Run from source: "
                "work/appenv/Scripts/python.exe scripts/05c_detect_rois.py")
    if not has_stardist:
        return ("StarDist is not installed in this interpreter. "
                "pip install stardist tensorflow csbdeep scikit-image, or run "
                "work/appenv/Scripts/python.exe scripts/05c_detect_rois.py")
    return None


# Numbered scripts that are deliberately not stages. A script missing from
# both this and STAGES fails tests/test_stages.py.
NOT_LISTED = {
    "01_overviews.groovy": "retired: the Python port (01_overviews.py) replaced it "
                           "in 2026-08; kept for the record only.",
    "01a_flatfield.groovy": "retired Fiji flat-field; superseded by 01f/01h.",
    "04b_atlas_match.py": "automatic level assignment, measured to fail on "
                          "this data (LOGS 2026-08-12); kept as evidence.",
    "04c_atlas_match.py": "second automatic level matcher, also measured to "
                          "fail; ROI annotation assigns plates by hand.",
    "04e_register_elastix.py": "elastix registration is QC only - nothing "
                               "downstream reads it (methods section 9).",
    "01i_multisection_review.py": "hand-run review tooling for scenes that may hold "
                                  "more than one brain section: finds candidates, "
                                  "and --fit calibrates the rule on the verdicts. "
                                  "Not part of the app's run order.",
    "01j_build_curator.py": "builds the HTML page where those candidates are "
                            "adjudicated (reads back through 01i --fit). Run by "
                            "hand alongside 01i; not part of the app's run order.",
    "04v_wullimann_extract.py": "one-time cut of the Wullimann 1996 plates out of the "
                                "book's PDF; its output ships in atlas/wullimann1996, "
                                "so a study never runs it.",
    "04v2_teleocichla_plates.py": "one-time cut of the Teleocichla plates (Leao-Reis "
                                  "2025) out of the article's PDF, with their region "
                                  "outlines; its output ships in atlas/plates_teleocichla, "
                                  "so a study never runs it.",
}

REF = "reformatted/"

STAGES = [
    # ---- Ingest and QC -----------------------------------------------------
    Stage("manifest", "00  Read slide headers", "Ingest and QC",
          script="00_manifest.py",
          outputs=["manifest/manifest_files.csv", "manifest/manifest_scenes.csv"],
          blurb="Parses every CZI header without decoding a pixel, reconstructs "
                "the slide layout and renders the slide maps under five "
                "mounting conventions."),

    Stage("verify", "00b  Verify extraction", "Ingest and QC",
          script="00b_verify_extraction.py",
          outputs=["qc/extraction_status.csv"],
          needs=["manifest"],
          blurb="Checks extracted CZIs against the zip central directories: size "
                "and content (CRC, each file read once and remembered). "
                "--size-only skips the content check. It first extracts every "
                "slide that is only inside a zip (compressed or not, in a "
                "folder or not) into source_dir; --no-unpack leaves them zipped. With no zips there is nothing "
                "to check against; 00d --deep checks loose CZIs."),

    Stage("czi_selftest", "00d  CZI self-test", "Ingest and QC",
          script="00d_czi_selftest.py", reader="pylibCZIrw",
          outputs=["qc/czi_selftest.csv"],
          needs=[],
          blurb="Checks the four assumptions every pixel stage makes about the "
                "CZIs: scene-rectangle overlap, stored pyramid levels, sensor "
                "bit depth, and whether the pyramid and layer-0 frames share an "
                "origin. Gates on drifted frames and bad bit-depth metadata; "
                "scene overlap and pyramid levels are reported, not gated - "
                "they are true of real Axioscan data. See scripts/czi_read.py."),

    Stage("overviews", "01  Export section overviews", "Ingest and QC",
          script="01_overviews.py", reader="pylibCZIrw",
          outputs=["overviews", "qc/focus.csv"],
          needs=["manifest"],
          # No settings: this stage records no inputs (made_from None), so a
          # list here would track nothing. When the confirmed reagent controls
          # change, the confirm list says to run it again (reagent_dialog).
          blurb="Every section at exactly 5.2 um/px with a frozen display "
                "range, plus per-section QC including clipping measured on the "
                "raw plane. Writes the raw clipping masks 04j censors from in "
                "the same read, so 01k has nothing left to do. Applies the "
                "tile field if one exists."),

    Stage("reagent_screen", "01m  Screen for negative reagent controls", "Ingest and QC",
          script="01m_reagent_screen.py", reader="pylibCZIrw",
          outputs=["qc/reagent_screen.csv"],
          needs=["overviews"],
          made_from=["overviews"],
          # It screens only while the study is unsure (or says yes with nothing
          # confirmed), and never proposes what is confirmed or rejected.
          settings=["reagent_controls.declared", "reagent_controls.files",
                    "reagent_controls.scenes", "reagent_controls.rejected",
                    "reagent_controls.whole_slides"],
          blurb="Proposes sections that look like negative reagent controls (no primary, "
                "unstained) from 12 native tiles each: nuclear spot enrichment, "
                "similarity between markers and tail spread, all blind to brightness. "
                "With 'Negative reagent controls are whole slides' on (the default) it "
                "reads 3 sections per slide and every section only of slides that look "
                "control-like. Never assigns: you confirm or reject in Set up. Runs only "
                "when the study says unsure, or yes with nothing confirmed; otherwise skips."),

    Stage("contactsheets", "01d  Contact sheets and gallery", "Ingest and QC",
          script="01d_contactsheets.py",
          outputs=["contactsheets"],
          needs=["overviews"],
          # No settings: this stage records no inputs (made_from None), so a
          # list here would track nothing. When the confirmed reagent controls
          # change, the confirm list says to run it again (reagent_dialog).
          blurb="Per-animal montages in rostro-caudal order, plus an HTML gallery."),

    Stage("scene_renders", "01l  Pictures of every scene, for viewing", "Ingest and QC",
          script="01l_scene_renders.py", reader="pylibCZIrw",
          outputs=["qc/scene_renders.csv"],
          needs=["manifest"],
          # No settings: this stage records no inputs (made_from None), so a
          # list here would track nothing. When the confirmed reagent controls
          # change, the confirm list says to run it again (reagent_dialog).
          blurb="Every scene of every slide drawn from the CZI, read in bands "
                "so memory stays small, several slides at once while free RAM "
                "allows. Two folders per marker: the stain over "
                "the counterstain, and the stain alone in grey. The folder, "
                "resolution (2.6 um/px by default, 0.65 at the finest) and "
                "brightness are study settings (scene_render). For looking at "
                "only; nothing downstream reads them."),

    Stage("pair", "02  Pair the two marker passes", "Ingest and QC",
          script="02_pair_passes.py",
          layouts=LY.layouts_for("02_pair_passes.py"),
          outputs=["pairs.csv"],
          needs=["overviews"],
          blurb="Matches AF568 and AF488 scans onto the same physical sections "
                "via stage coordinates. Yields the canonical section identity."),

    Stage("channel_identity", "00c  Infer marker identity", "Ingest and QC",
          script="00c_channel_identity.py",
          outputs=["qc/channel_identity"],
          needs=["overviews"],
          blurb="Infers which fluorophore carries which marker from spatial "
                "signature. Reports the call; does not commit it to config."),

    # ---- Instrument characterisation --------------------------------------
    Stage("tile_geometry", "01e  Tile geometry from the CZI directory",
          "Instrument characterisation",
          script="01e_tile_geometry.py",
          outputs=["qc/tile_geometry.csv"],
          needs=["manifest"],
          blurb="Reads exact tile origins and pitch from the subblock directory "
                "- no pixel decoded. The pitch the field is folded at."),

    Stage("pick_sections", "01b  Pick the tile-field sample",
          "Instrument characterisation",
          script="01b_pick_sections.py", argv=["--n", "96", "--scenes-per-file", "4"],
          outputs=["qc/tilefield_sample.csv"],
          needs=["manifest"],
          blurb="Chooses the sections the tile-field characterisation measures."),

    Stage("fiji_export", "01b  Export the sample at 2.6 um/px (Fiji)",
          "Instrument characterisation",
          script="01b_export_section.groovy", reader="fiji",
          cli_only=FIJI_REASON,
          outputs=["qc/test_sections"],
          needs=["pick_sections"],
          blurb="Exports the sample sections as TIFFs for the tile-field build."),

    Stage("tilefield_build", "01f  Build the tile-correction field",
          "Instrument characterisation",
          script="01f_tilefield.py", argv=["build"],
          outputs=["qc/flatfield/tilefield_c0.npy", "qc/flatfield/tilefield_c1.npy"],
          needs=["fiji_export", "tile_geometry"],
          blurb="Divides each stitched sample section by a smooth anatomy "
                "baseline, folds it at the tile pitch and takes the mean of the "
                "ratios (0.4-2.5 kept) per field cell: anatomy averages out, "
                "illumination remains. "
                "01_overviews applies it, and works without it."),

    Stage("tilefield_verify", "01f  Apply the field to the sample",
          "Instrument characterisation",
          script="01f_tilefield.py", argv=["verify"],
          outputs=["qc/test_sections_corrected"],
          needs=["tilefield_build"],
          blurb="Writes corrected copies of the sample so the artifact can be "
                "measured after correction."),

    Stage("artifact_before", "01c  Measure the tile artifact before correction",
          "Instrument characterisation",
          script="01c_measure_tile_artifact.py",
          # Each run's own summary, named by the folder it measured: both runs
          # plot into qc/tile_artifact, so the folder ticked both.
          outputs=["qc/tile_artifact/test_sections_summary.json"],
          needs=["fiji_export"],
          blurb="Peak-to-trough of the folded tile profile as a percentage of "
                "mean signal: how much more a detection near a tile centre sees."),

    Stage("artifact_after", "01c  Measure the tile artifact after correction",
          "Instrument characterisation",
          script="01c_measure_tile_artifact.py",
          argv=["{out_root}/qc/test_sections_corrected/*.tif"],
          outputs=["qc/tile_artifact/test_sections_corrected_summary.json"],
          needs=["tilefield_verify"],
          blurb="The same measurement on the corrected sample. Compare with "
                "the run before correction."),

    Stage("tilefield_raw", "01h  Illumination field from raw tiles",
          "Instrument characterisation",
          script="01h_tilefield_raw.py", reader="czifile",
          # A file only 01h writes. qc/flatfield is also where 01f builds, so
          # the folder ticked this the moment 01f ran.
          outputs=["qc/flatfield/tilefield_raw_DAPI.npy"],
          needs=["manifest"],
          blurb="Per-pixel median across up to 960 raw, unstitched tiles "
                "(16 files x 60 tiles by default), "
                "mapped to the stitched domain. Instrument only - no value "
                "here reaches a result. Not promoted over 01f automatically."),

    Stage("saturation_raw", "01k  Clipping on the raw plane",
          "Instrument characterisation",
          script="01k_saturation_raw.py", reader="pylibCZIrw",
          outputs=["qc/saturation_raw.csv", "qc/censor_raw"],
          needs=["overviews"],
          blurb="Backfill: 01 now writes the raw clipping masks itself, so "
                "this only measures sections exported before it did, plus the "
                "native-resolution dilution check. Pixels at the 16-bit "
                "ceiling BEFORE the tile field; the post-correction count was "
                "a 2x undercount."),

    Stage("saturation_map", "01g  Where the clipping falls",
          "Instrument characterisation",
          script="01g_saturation_map.py",
          outputs=["qc/saturation/saturation_{marker0}.csv"],
          needs=["saturation_raw"],
          blurb="Separates cosmetic clipping (edges, debris) from consequential "
                "clipping (parenchyma) per section: in-tissue fraction, edge "
                "affinity, blob size, tissue coverage."),

    # ---- Atlas --------------------------------------------------------------
    Stage("atlas_extract", "04a  Extract atlas plates and seeds", "Atlas",
          script="04a_atlas_extract.py",
          outputs=["atlas/plates/plates.csv", "atlas/plates/seeds.csv"],
          blurb="Pulls every plate image and region seed point out of the atlas "
                "PDF. Markers found by size, not colour. 101 raw plates."),

    Stage("atlas_remerge", "04a2  Merge image strips into whole figures", "Atlas",
          script="04a2_atlas_remerge.py", argv=["--dpi", "300"],
          outputs=["atlas/plates_merged/plates.csv"],
          needs=["atlas_extract"],
          blurb="The PDF stores one figure as several strips; this renders each "
                "figure whole and remaps the seeds exactly. 101 strips -> 47 "
                "figures."),

    Stage("atlas_reframe", "04a3  Reframe figures into plates", "Atlas",
          script="04a3_plate_reframe.py",
          outputs=["atlas/plate_reframe.html"],
          curator="atlas/plate_reframe.html", operator=True,
          needs=["atlas_remerge"],
          blurb="Draw one box per section on each figure. Boxes are proposed "
                "from the tissue bands; only multi-section figures need a look. "
                "Export writes atlas/plate_boxes.csv."),

    Stage("atlas_enforce", "04a3b  Enforce the declared section counts", "Atlas",
          script="04a3b_enforce_sections.py", argv=["--apply"],
          outputs=["atlas/plate_boxes.prev.csv"],
          needs=["atlas_reframe"],
          blurb="Where the band detector mis-counts (touching sections, internal "
                "white bands), config.atlas_figure_sections is the authority. "
                "Merges or splits the boxes to match it."),

    Stage("atlas_rebuild", "04a4  Render the final plate set", "Atlas",
          script="04a4_plate_rebuild.py", argv=["--dpi", "300"],
          outputs=["atlas/plates_final/plates.csv", "atlas/plates_final/seeds.csv"],
          needs=["atlas_enforce"],
          blurb="Re-renders each box from the PDF at full resolution and carries "
                "the seeds across. This is the set ROI annotation uses "
                "(config.atlas_plate_set)."),
    Stage("atlas_wullimann_plates", "04w  Build the Wullimann plate set", "Atlas",
          script="04w_wullimann_plates.py",
          outputs=["atlas/plates_wullimann/plates.csv"],
          blurb="Alternative to the salmon atlas (config.atlas_source = "
                "wullimann1996): arranges the extracted Wullimann 1996 cross "
                "sections into a plate set, ids zero-padded so they sort "
                "rostral to caudal, plus a micrograph half for registration."),

    Stage("atlas_wullimann_polygons", "04x  Region outlines to numbered polygons", "Atlas",
          script="04x_wullimann_polygons.py", argv=["--qc"],
          outputs=["atlas/plates_wullimann/polygons.csv"],
          needs=["atlas_wullimann_plates"],
          blurb="Finds the enclosed regions in each Wullimann plate's drawing and "
                "writes them as polygons, numbered in the pipeline's reading "
                "order. Names are read by OCR and are guesses until a person "
                "reviews them; 04l shows reviewed polygons only."),
    # ---- Normalisation and curation ----------------------------------------
    # 04g reads only the overviews, so both markers are masked first, before
    # anything waits on the operator.
    Stage("artifact_pcna", "04g  Mask artifacts - PCNA", "Normalisation and annotation",
          script="04g_artifact_mask.py", argv=["--include-excluded"],
          outputs=["artifacts/artifact_summary.csv"],
          needs=["overviews"],
          blurb="Bright objects strictly inside the tissue - bubbles, aggregates, "
                "fibres - masked rather than excluded. Detected on DAPI at "
                "overview resolution, on every scanned section, so it needs no "
                "reformat."),

    Stage("artifact_perk", "04g  Mask artifacts - pERK", "Normalisation and annotation",
          script="04g_artifact_mask.py", argv=["--marker", "{marker0}", "--include-excluded"],
          outputs=[Art("artifact_summary", 0)],
          needs=["overviews"],
          blurb="The same detector on the pERK scan's DAPI. The two scans image "
                "different fields, so artifacts are not propagated."),

    Stage("reformat_pcna", "04a  Reformat PCNA sections", "Normalisation and annotation",
          script="04a_reformat.py",
          outputs=[REF + "reformat_index.csv"],
          needs=["overviews", "atlas_extract"],
          blurb="Debris removed, rotated onto the principal axis, centred, "
                "cropped, padded square, 256 px - all on DAPI. The frame every "
                "later coordinate lives in. First pass, for the exclusion "
                "proposals."),

    Stage("exclusion", "04f  Propose unmeasurable sections", "Normalisation and annotation",
          script="04f_exclusion_candidates.py",
          outputs=[REF + "exclusion_candidates.csv"],
          needs=["reformat_pcna"],
          blurb="Conservative proposals only: no tissue worth the name, or no "
                "resolvable nuclear detail. Every call carries its numbers and "
                "is applied by the final reformat; the ROI annotation page's Review "
                "mode reinstates any it got wrong."),

    Stage("censor_pcna", "04j  Censor clipped pixels - PCNA", "Normalisation and annotation",
          script="04j_censor_clipped.py", argv=["--marker", "{marker1}"],
          outputs=[Art("analysis_set", 1)],
          needs=["saturation_raw", "exclusion"],
          blurb="Sections above the 1% clipped tolerance are set aside with a "
                "flag; surviving clipped pixels are right-censored, not masked. "
                "AF488 clips rarely but measurably."),

    Stage("reformat_pcna_final", "04a  Reformat PCNA - masked and censored",
          "Normalisation and annotation",
          script="04a_reformat.py",
          argv=["--apply-overrides", "--mask-artifacts", "--censor"],
          outputs=[REF + "sections"],
          needs=["artifact_pcna", "censor_pcna"],
          blurb="The analysis frame for PCNA: annotation applied, artifact pixels "
                "blanked, censor masks carried into the 256 px frame, and the "
                "exclusions recorded in excluded_sections.csv. The one reformat "
                "after annotation. Run again whenever a mask or the annotation "
                "changes."),

    Stage("propagate_perk", "04i  Carry the annotation onto the pERK scans",
          "Normalisation and annotation",
          script="04i_propagate_to_perk.py",
          layouts=LY.layouts_for("04i_propagate_to_perk.py"),
          outputs=[Art("overrides", 0)],
          needs=["pair", "reformat_pcna_final"],
          blurb="Exclusions you made transfer directly through pairs.csv; ones "
                "04f proposed are checked again on the pERK scan itself, which "
                "stays in unless it fails too. Rotations are re-derived by "
                "aligning the pERK silhouette onto the annotated PCNA one, "
                "because the scan boxes differ."),

    Stage("censor_perk", "04j  Censor clipped pixels - pERK", "Normalisation and annotation",
          script="04j_censor_clipped.py",
          outputs=[Art("analysis_set", 0), "censor"],
          needs=["saturation_raw", "propagate_perk"],
          blurb="The 1000 ms AF568 exposure pins pixels at the ceiling on a "
                "third of sections. Writes perk_analysis_set.csv - the "
                "measurable set - and the per-section censor mask."),

    Stage("reformat_perk_final", "04a  Reformat pERK - masked and censored",
          "Normalisation and annotation",
          script="04a_reformat.py",
          argv=["--marker", "{marker0}", "--apply-overrides", "--mask-artifacts",
                "--censor", "--render-excluded"],
          outputs=[Art("index", 0), Art("sections", 0)],
          needs=["artifact_perk", "censor_perk"],
          blurb="The analysis frame for pERK, with the propagated annotation "
                "applied. 05c reads the censor and artifact masks this writes. "
                "Excluded sections are rendered unmasked in the same pass, for "
                "the annotation page's Review mode, and never get an index row."),

    Stage("sections_dataset", "04m  Every pERK section and its fate",
          "Normalisation and annotation",
          script="04m_sections_dataset.py",
          layouts=LY.layouts_for("04m_sections_dataset.py"),
          outputs=[Art("sections_dataset", 0)],
          needs=["reformat_perk_final"],
          blurb="One row per pERK section - analysis set, censored out, or "
                "excluded and why - joined to its PCNA partner. The exclusion "
                "rate per animal is a result to check at unblinding."),

    Stage("worklist", "04n  Order the ROI queue", "Normalisation and annotation",
          script="04n_roi_worklist.py",
          outputs=[REF + "roi_worklist.csv"],
          # Paired, it reads 04m's table; multiplex has no 04m (no partner
          # pass) and reads the reformat index and the analysis set instead,
          # so that need does not apply there and holds nothing.
          needs=["reformat_perk_final", "sections_dataset"],
          blurb="Orders annotation so any prefix is a usable dataset: every animal "
                "advanced to the same fraction, spread across each brain."),

    Stage("rgb_perk", "04o  Colour composites - pERK", "Normalisation and annotation",
          script="04o_section_rgb.py", reader="pylibCZIrw",
          argv=["--marker", "{marker0}", "--all", "--thumbs"],
          # Per-marker directories in every layout - see "sections_rgb" in
          # ls_paths. Built from the section directory with "_rgb" on the end,
          # these were one directory for both markers under multiplex.
          outputs=[Art("sections_rgb", 0), Art("sections_rgb_thumb", 0)],
          needs=["reformat_perk_final"],
          blurb="DAPI blue plus the marker, in the reformatted frame, so the "
                "annotation page shows the channel being quantified, and the 256 px "
                "thumbnails of them for the Review grid in the same run."),

    Stage("rgb_pcna", "04o  Colour composites - PCNA", "Normalisation and annotation",
          script="04o_section_rgb.py", reader="pylibCZIrw",
          argv=["--marker", "{marker1}", "--all", "--thumbs"],
          outputs=[Art("sections_rgb", 1), Art("sections_rgb_thumb", 1)],
          needs=["reformat_pcna_final"],
          blurb="The same for the PCNA channel."),

    Stage("provenance", "04p  Trace every scanned section", "Normalisation and annotation",
          script="04p_section_provenance.py", argv=["--tissue-masks"],
          outputs=[REF + "section_provenance.csv", "tissue"],
          needs=["reformat_pcna_final", "reformat_perk_final"],
          blurb="One row per scanned section - all 2,572, including the excluded "
                "ones no other table carries - joining what 04f proposed, what "
                "the operator decided, what 04g masked and what 04j censored. "
                "Feeds the ROI annotation page's Review mode."),

    Stage("roi_curator", "04l  ROI annotation", "Normalisation and annotation",
          script="04l_roi_curator.py",
          argv=["--marker", "{marker0}", "--worklist", "--rgb"],
          outputs=[REF + "roi_curator.html"],
          curator=REF + "roi_curator.html", operator=True,
          needs=["worklist", "rgb_perk", "rgb_pcna", "atlas_rebuild"],
          blurb="Assign a plate, place numbered landmarks and background discs, "
                "draw each region as a polygon against its hull on the plate, "
                "export the three CSVs. Review mode shows every prior decision."),

    Stage("tissue_outlines", "04r  Tissue outlines", "Normalisation and annotation",
          script="04r_tissue_outlines.py",
          outputs=["outlines/auto"],
          needs=["roi_curator"],
          blurb="Draws an outline of the tissue on every section ROI annotation "
                "carries, at the annotation picture's own resolution, for you to "
                "check and correct in the annotation page's Outline mode (key t). "
                "Measures nothing."),

    Stage("import_curation", "04q  Import the annotation exports",
          "Normalisation and annotation",
          script="04q_import_curation.py",
          # No paths: 04q finds the newest complete export itself - in the
          # output folder, the exports folder, or the backup folder on this
          # computer that "Save exports on this computer" records.
          argv=["--write"],
          outputs=["curation/ls_roi_curator_v1.json"],
          needs=["roi_curator"],
          blurb="Turns roi_plates / roi_landmarks / roi_regions back into the "
                "annotation page's seed state, so work exported from a browser reaches "
                "the app. Takes the newest export, and looks in the backup "
                "folder on this computer when the output folder has none. Merges: sections the export does not hold are kept, "
                "and the previous seed is kept beside it as a dated backup."),

    Stage("export_outlines", "04s  Export tissue outlines",
          "Normalisation and annotation",
          script="04s_export_outlines.py",
          outputs=["outlines/outlines.csv"],
          needs=["roi_curator"],
          blurb="Carries the tissue outlines of the newest annotation export to the "
                "slide: a GeoJSON file in slide micrometres and a Fiji ROI zip in "
                "the scene's own pixels for each section, plus outlines.csv. When "
                "Set up > Training data is on, also saves each checked or corrected "
                "outline as a versioned training example. Runs by itself after "
                "Done: export and go to Measure."),

    Stage("share_training", "04t  Share with the training dataset",
          "Normalisation and annotation",
          script="04t_share_training.py",
          # The app asks first, in its own dialog; --yes only skips the
          # script's own y/n prompt, which a window cannot answer.
          argv=["--yes"],
          outputs=["training/shared.csv"],
          needs=["export_outlines"],
          blurb="Sends the training examples saved since the last share to the "
                "shared dataset, through its upload relay, with this study's "
                "contributor code. Only the slide file's name leaves the computer. "
                "The relay can only propose additions, which the dataset's owner "
                "reviews; it cannot change or delete anything. Never part of Run "
                "all remaining."),

    Stage("split_scenes", "04y  Cut scenes in two", "Normalisation and annotation",
          script="04y_split_scenes.py",
          argv=["--apply"],
          outputs=["manifest/scene_splits.json"],
          needs=["roi_curator"],
          blurb="Makes the cuts you drew with the ROI annotation page's Scissors: a scan "
                "region that holds two tissue sections becomes two sections, "
                "<scene>-1 and <scene>-2, each annotated on its own and measured on "
                "the same CZI scene. Also joins a cut scene back together. The "
                "annotation page's Apply cuts button runs it, then the preparation stages "
                "for the new sections. Never part of Run all remaining."),

    Stage("roi_pictures", "04u  ROI pictures for articles (favourites only)",
          "Normalisation and annotation",
          script="04u_roi_pictures.py", reader="pylibCZIrw",
          outputs=["roi_pictures/index.csv"],
          needs=["roi_curator"],
          made_from=["roi_curator"],
          settings=["roi_pictures.channels.counterstain", "roi_pictures.channels.marker",
                    "roi_pictures.mode", "roi_pictures.whole_section",
                    "roi_pictures.roi_closeups", "roi_pictures.strip",
                    "roi_pictures.scale_bar", "roi_pictures.labels", "roi_pictures.tissue",
                    "roi_pictures.line_um", "roi_pictures.closeup_margin_um",
                    "roi_pictures.range.counterstain", "roi_pictures.range.marker",
                    "roi_pictures.region_colours", "roi_pictures.by_group",
                    "roi_pictures.group_column", "roi_pictures.real_group_names"],
          blurb="FAVOURITE SECTIONS ONLY (marked f in ROI annotation). Pictures of "
                "each favourite with its ROIs drawn as outlines, before any cell "
                "detection, for articles and posters: the scan's own pixels, "
                "lossless PNG with the pixel size in the file. What is drawn is Set "
                "up > ROI pictures for articles: channels, colour or grey, whole "
                "section and/or ROI close-ups, a strip above the picture with name, "
                "colour key and scale bar, region labels, the tissue outline, and "
                "folders by treatment. One brightness range per channel for every "
                "favourite, written in roi_pictures/index.csv. Measures nothing; "
                "run on request only."),

    Stage("level_curator", "04k  Plate matching (superseded)", "Normalisation and annotation",
          script="04k_level_curator.py",
          outputs=[REF + "level_curator.html"],
          curator=REF + "level_curator.html", operator=True,
          needs=["reformat_pcna_final", "atlas_extract"],
          blurb="Anchor a few sections to plates and interpolate the rest. "
                "Superseded by the ROI annotation page's own plate slider; kept for "
                "the record. Reads config.atlas_plate_set like 04l."),

    # ---- Quantification (blind) --------------------------------------------
    Stage("roi_geometry_verify", "05a  Verify the inverse transform", "Quantification",
          script="05a_roi_geometry.py", argv=["--verify"], reader="pylibCZIrw",
          outputs=[],
          needs=["reformat_perk_final"],
          blurb="Pushes coordinate planes through the real reformat and compares "
                "with the affine: expect 0.04-0.15 px. A check, not a product."),

    Stage("roi_geometry", "05a  Place the ROIs on the slide", "Quantification",
          script="05a_roi_geometry.py",
          outputs=[Art("roi_geometry", None), Art("roi_boxes", None)],
          needs=["roi_curator"],
          made_from=["roi_curator"],
          settings=["pixel_size_um", "acquisition.markers"],
          blurb="One affine per section and one CZI-pixel box per annotated disc. "
                "Reads the newest roi_regions.csv export. Per marker, so a PCNA "
                "run cannot overwrite the pERK boxes."),

    Stage("roi_area_qc", "05d  Check ROI areas per atlas plate", "Quantification",
          script="05d_roi_area_qc.py",
          outputs=["results/qc/roi_area_qc.csv"],
          needs=["roi_geometry"],
          made_from=["roi_geometry"],
          settings=["qc.roi_area.split_sides", "qc.roi_area.min_peer_animals",
                    "qc.roi_area.robust_min_animals", "qc.roi_area.ratio_small_hi",
                    "qc.roi_area.ratio_small_lo", "qc.roi_area.z_cut",
                    "qc.roi_area.ratio_hi", "qc.roi_area.ratio_lo",
                    "qc.roi_area.strong_hi", "qc.roi_area.strong_lo",
                    "qc.roi_area.mad_floor_ln", "qc.roi_area.lr_ratio",
                    "atlas_region_groups.tuberal"],
          blurb="Warn only, takes seconds: compares each drawn region outline "
                "with the same region on the same atlas plate in the other "
                "animals (each counts once) and flags one far larger or "
                "smaller, and a region whose left and right outline on one "
                "section differ a lot. Writes results/qc/roi_area_qc.csv and a "
                "plot. Run it before 05c to fix outlines cheaply; nothing "
                "measured changes."),

    Stage("tune_detection", "05b  Check signal quality and tune detection",
          "Quantification",
          script="05b_tune_detection.py", reader="pylibCZIrw",
          outputs=["qc/detection_tuning.md"],
          needs=["roi_geometry"],
          # No settings: this stage records no inputs (made_from None), so a
          # list here would track nothing. When the confirmed reagent controls
          # change, the confirm list says to run it again (reagent_dialog).
          # positivity.fp_target and reagent_controls.paired_with change its
          # output only for an own-channel marker with a usable no-primary
          # control (the PCNA constraint); a changed cut then reaches 05c
          # through detection.auto, which 05c tracks.
          blurb="Samples ROIs from sections spread over every animal, measures "
                "background, signal, noise, signal-to-noise, contrast and "
                "saturation on the plane detection uses, and picks StarDist's "
                "probability cut where the nucleus count is most stable. One "
                "setting per marker for the whole study, written to "
                "detection.auto; detection.stardist overrides it."),

    Stage("detect", "05c  Detect and measure nuclei", "Quantification",
          script="05c_detect_rois.py", reader="pylibCZIrw",
          outputs=["results/roi_nuclei.csv"],
          needs=["roi_geometry", "tune_detection"],
          # Not 05b's report: what 05b decides for 05c is the chosen cut in
          # detection.auto, and re-running the check with the same cut must
          # not cost hours of detection.
          made_from=["roi_geometry"],
          settings=["pixel_size_um", "acquisition.layout", "acquisition.channels",
                    "acquisition.marker_segmentation", "channels.dapi_index",
                    "channels.marker_index", "detection.nucleus_diameter_um",
                    "detection.threshold.mad_k", "detection.threshold.min_area_um2",
                    "detection.stardist.prob_thresh", "detection.stardist.nms_thresh",
                    "detection.stardist.use_auto", "detection.auto",
                    # Which sections are reagent controls: 05c measures them
                    # first. Only these two - the rejected names, the patterns
                    # and the declared answer change nothing it measures, and
                    # each would put hours of detection out of date. The
                    # pairing picks a control's borrowed range, and a resume
                    # re-detects just those controls (workflow.NOT_TRACKED).
                    "reagent_controls.files", "reagent_controls.scenes"],
          cli_only=detect_cli_reason,
          blurb="Reads each box at 0.65 um/px, segments nuclei on DAPI with "
                "StarDist, measures the marker under each nuclear mask. One row "
                "per nucleus; hours, resumable per section."),

    # After 05d (and 05c, which it needs). On request, never in Run all
    # remaining (workflow.ON_REQUEST); its page is a Curate tab once built.
    Stage("count_check", "05e  Count check", "Quantification",
          script="05e_count_check.py", reader="pylibCZIrw",
          curator="count_check/count_check.html",
          outputs=["results/qc/count_check_sample.csv", "count_check/count_check.html"],
          needs=["detect"], operator=True,
          blurb="Draws a blind sample of crops per marker (36 in regions, 4 in "
                "background discs by default, spread over animals, regions and "
                "detected density), cuts each at native pixels, and builds a page "
                "to click every nucleus on. The sample is kept between runs. The "
                "page shows no detections and no groups; 06m scores the saved "
                "detections against the clicks."),

    Stage("roi_dataset", "06a  Per-ROI dataset", "Quantification",
          script="06a_roi_dataset.py",
          outputs=["results/roi_measurements.csv", "results/detector_specificity.csv"],
          needs=["detect"],
          # 05a's boxes too: 06a joins each nucleus to the CURRENT roi_boxes.
          made_from=["roi_geometry", "detect"],
          settings=["pixel_size_um", "section_thickness_um",
                    "acquisition.marker_segmentation", "detection.abercrombie.enabled",
                    "reagent_controls.files", "reagent_controls.scenes",
                    "reagent_controls.paired_with", "positivity.cut_k",
                    "positivity.fp_target", "positivity.fp_min_nuclei",
                    "atlas_region_groups.tuberal",
                    "qc.merge.enabled", "qc.merge.area_factor", "qc.merge.solidity_min",
                    "qc.merge.frac_flag"],
          blurb="Positivity cut from each section's own background discs "
                "(median + k x 1.4826 x MAD, k = positivity.cut_k, 3 by default), "
                "the detector's false-positive "
                "rate, two densities, Abercrombie. Still keyed by animal only."),

    Stage("nucleus_features", "06l  Per-nucleus shape and texture", "Quantification",
          script="06l_nucleus_features.py", reader="pylibCZIrw",
          outputs=["results/nucleus_features.csv"],
          needs=["detect"],
          # The outlines 05c saved and the boxes they sit on. No settings: the
          # planes it reads (and, under multiplex, which other marker) are in
          # each section's fingerprint, so a changed channel setting re-reads
          # exactly the sections it changes on the next run.
          made_from=["detect"],
          blurb="Roundness, solidity, the marker's coefficient of variation above "
                "the box's non-nuclear pixels and its spot count, for every nucleus in "
                "roi_nuclei.csv, from the outlines 05c saved and the marker plane "
                "re-read under them; under multiplex also the other marker's median. "
                "Never runs StarDist; roi_nuclei.csv is unchanged. For the "
                "autofluorescence score. Resumable per section."),

    Stage("af_score", "06k  Autofluorescence flag", "Quantification",
          script="06k_af_score.py", reader="pylibCZIrw",
          outputs=["results/af_scores.csv"],
          needs=["roi_dataset", "nucleus_features"],
          # 06a's cuts and nuclei, 06l's features. The confirmed reagent
          # controls decide which sections are the labelled class.
          made_from=["roi_dataset", "nucleus_features"],
          settings=["reagent_controls.files", "reagent_controls.scenes"],
          blurb="A flag only, provisional: scores each above-cut nucleus of a stained "
                "section by how much it looks like the above-cut nuclei of the "
                "unstained and primary-only negative reagent controls (the autofluorescence "
                "baseline; else the no-primary ones, never both; at "
                "least 200 per marker), by a logistic regression on section-relative "
                "size, shape, DAPI, marker level and texture. No count changes; 06c "
                "shows the positive rate without the flagged nuclei beside the raw one. "
                "Draws a review strip of 24 top and 24 random flagged nuclei for "
                "hand-labelling. "
                "The pixels read are for the strip only. Exit 1 when no marker reaches "
                "the training gate means not enough control nuclei to train, not a "
                "crash: it says how many it had."),

    # On request after 05e, once someone has exported points (workflow.ON_REQUEST).
    Stage("count_check_report", "06m  Count check report", "Quantification",
          script="06m_count_check_report.py", reader="pylibCZIrw",
          outputs=["results/qc/count_check_summary.csv"],
          needs=["count_check"],
          blurb="Scores the saved detections against the count check's clicks (newest "
                "export per person): per crop true and false positives, misses, merges "
                "and split candidates; per marker and region recall, precision, the "
                "Bland-Altman bias of the log count ratio, its slope on density, recall "
                "by intensity tertile and background false positives per mm2; agreement "
                "between two people. Pass/fail against the criteria fixed when the "
                "sample was drawn. Never re-detects; no count changes."),

    # On request after 06m (workflow.ON_REQUEST). StarDist, so cli_only like 05c.
    Stage("count_check_rerun", "06n  Count check: threshold and scale test", "Quantification",
          script="06n_count_check_rerun.py", reader="pylibCZIrw",
          outputs=["results/qc/count_check_rerun.csv"],
          needs=["count_check_report"],
          cli_only=detect_cli_reason,
          blurb="Re-runs StarDist on the count check's hand-counted crops only, at "
                "native size and upsampled 1.5x and 2x (never downsampled), and scores "
                "every probability cut of the tuning grid against the clicks with 06m's "
                "matcher. Says whether the cut in force is within 0.02 F1 of the best and "
                "whether upsampling gains more than 0.03, and how many crops the re-run "
                "reproduced. Advice for new studies only: writes no settings, no count "
                "changes."),

    # ---- Beyond blinding ----------------------------------------------------
    Stage("join_sampling", "06b  Join the experiment", "Beyond blinding",
          script="06b_join_sampling.py", unblinds=True,
          outputs=["results/roi_dataset.csv", "results/animal_metadata.csv"],
          needs=["roi_dataset"],
          made_from=["roi_dataset"],
          # Which columns are the animal and the treatment: choosing again
          # changes the groups, so the joined tables are out of date. And the
          # group key: an animal blank in the sheet passes only when it names
          # it. The workbook's content is fingerprinted too (workflow._extra_inputs).
          settings=["sampling", "groups.by_animal"],
          blurb="THE UNBLINDING STEP - the first stage permitted to read a group "
                "label. Joins each animal to its row of the sampling workbook, by "
                "the columns chosen in Set up > Slides > Match the sheet. Stops if "
                "any animal has no row or more than one, if one row matches two "
                "animals, or if a treatment is blank and no fill rule or "
                "groups.by_animal gives it a group."),

    Stage("excel_sample", "06c  Spreadsheet - per sample", "Beyond blinding",
          script="06c_excel_dataset.py",
          outputs=["results/roi_dataset.xlsx"],
          needs=["roi_dataset"],
          # No settings: this stage records no inputs (made_from None), so a
          # list here would track nothing. When the confirmed reagent controls
          # change, the confirm list says to run it again (reagent_dialog).
          blurb="One row per ROI per sample, plus per-disc, per-section and "
                "coverage sheets. A row here is one animal, which is why the "
                "per-ROI figures read this one. Buildable mid-run."),

    Stage("excel_slide", "06d  Spreadsheet - per slide", "Beyond blinding",
          script="06d_excel_by_slide.py",
          outputs=["results/roi_dataset_by_slide.xlsx"],
          needs=["roi_dataset"],
          # No settings: this stage records no inputs (made_from None), so a
          # list here would track nothing. When the confirmed reagent controls
          # change, the confirm list says to run it again (reagent_dialog).
          blurb="The same table one level finer, so within-animal spread is "
                "visible. plot_by_slide.R draws that spread; the per-ROI "
                "figures and their statistics read 06c's per-animal sheet."),

    Stage("build_results", "06e  Build results: datasets, spreadsheets, figures",
          "Beyond blinding",
          script="06e_refresh_loop.py", argv=["--once"],
          # Not the two workbooks: those are 06c's and 06d's outputs too, so
          # running either ticked this and "Run all remaining" skipped it.
          outputs=["results/build_results_pass.json"],
          needs=["detect"],
          # It runs 06a, 06c and 06d, so it reads what they read.
          made_from=["roi_geometry", "detect"],
          settings=["pixel_size_um", "section_thickness_um",
                    "acquisition.marker_segmentation", "detection.abercrombie.enabled",
                    "groups.order", "groups.by_animal",
                    "reagent_controls.files", "reagent_controls.scenes",
                    "reagent_controls.paired_with", "positivity.cut_k",
                    "positivity.fp_target", "positivity.fp_min_nuclei",
                    "atlas_region_groups.tuberal",
                    "qc.merge.enabled", "qc.merge.area_factor", "qc.merge.solidity_min",
                    "qc.merge.frac_flag"],
          blurb="06a, 06c and 06d in one run, then the figures for every "
                "measured marker - the same pass the hourly loop makes, made "
                "once. 06b, the unblinding join, stays its own step. The R "
                "figures are switched off for now (06e), so this builds the "
                "spreadsheets only."),

    Stage("refresh_loop", "06e  Refresh datasets and figures hourly", "Beyond blinding",
          script="06e_refresh_loop.py",
          outputs=["results/ROI_plots"],
          needs=["roi_dataset"],
          cli_only="a long-running loop, not a one-shot stage - it would hold "
                   "the app's runner open for hours. Run: refresh_loop.bat",
          blurb="Rebuilds both spreadsheets and re-draws the figures every hour "
                "while detection runs, then stops when every section is measured."),

    Stage("detection_overlays", "06i  Renderings of cell detection", "Beyond blinding",
          script="06i_detection_overlays.py", reader="pylibCZIrw",
          # No --marker: the script draws every marker that has measured
          # sections, so one button covers the whole study.
          outputs=["cell_detection_renderings/index.csv"],
          needs=["roi_dataset"],
          made_from=["detect", "roi_dataset"],
          # Its colours are 06a's cuts. A new multiplier puts it out of date at
          # once, not only after 06a has run again with it.
          settings=["positivity.cut_k"] + [
              f"cell_detection_renderings.style.{n}" for n in
              ("positive", "censored", "negative", "outside", "artifact",
               "off_tissue", "roi", "tissue")],
          blurb="Pictures of every nucleus 05c found, over the marker channel in "
                "grey: positives filled magenta, negatives outlined cyan, nuclei "
                "outside the ROI yellow, artifact orange, off tissue blue, censored "
                "positives outlined white, the ROI a 1-px white line, the tissue "
                "edge (05c.tissue_inside) a 2-px green line under them. Above each picture a black strip with identity, counts, "
                "colour key and scale bar. Writes cell_detection_renderings/<marker>/"
                "<animal>/<marker>_<uid>_scene.png, _roi<NN>_<region>.png and "
                "_bg<NN>.png, plus index.csv (counts, um_per_px). Native pixels, "
                "lossless PNG, linear 1st-99.8th percentile display stretch per "
                "section: usable as publication figures. "
                "Counts drawn are 06a's; a section that disagrees is not drawn. "
                "The first run re-runs StarDist once for every section measured "
                "before outlines were saved, about as long as detection; later "
                "runs are fast. Scene pictures are roughly 100-500 MB each; "
                "--no-scenes draws only the crops. "
                "Needs 06a's output; run on request only."),

    # ---- Repair older outputs ----------------------------------------------
    # Not part of a run. Each brings a file written by an older version of a
    # stage up to what that stage writes today.
    Stage("recensor", "06f  Recompute the censored flag", "Repair older outputs",
          script="06f_recensor_nuclei.py",
          outputs=["results/_pre_06f_backup"],
          needs=["detect", "saturation_raw"],
          blurb="Repair for a roi_nuclei.csv whose censored flag came from the "
                "coarse 256 px mask: re-samples each stored nucleus against the "
                "raw clipping mask without re-running StarDist. Backs up "
                "roi_nuclei.csv first."),

    Stage("off_tissue", "06g  Flag nuclei off the section", "Repair older outputs",
          script="06g_flag_off_tissue.py",
          outputs=["results/_pre_06g_backup"],
          needs=["detect"],
          blurb="Backfills off_tissue onto a roi_nuclei.csv written before 05c "
                "recorded it: nuclei outside the DAPI silhouette, which drag a "
                "background disc's cut down."),

    Stage("seg_provenance", "06h  Backfill segmentation provenance", "Repair older outputs",
          script="06h_backfill_provenance.py",
          outputs=["results/_pre_06h_backup"],
          needs=["detect"],
          blurb="Backfills segmented_on / backend / nucleus_shaped onto a "
                "roi_nuclei.csv written before 05c recorded them. Every row in "
                "such a file is nuclear / stardist / nucleus-shaped - there was "
                "no other route - and 06a's Abercrombie gate reads them."),

    Stage("roi_area", "06j  Backfill the usable area of each ROI", "Repair older outputs",
          script="06j_backfill_roi_area.py",
          outputs=["results/roi_box_status.csv"],
          needs=["detect"],
          blurb="For sections measured before 05c recorded it: the share of "
                "each ROI's outline that is on the tissue and off the artifact "
                "mask, which 06a divides the counts by. Reads no CZI. Run 06a "
                "again afterwards."),

]

BY_ID = {s.sid: s for s in STAGES}


def in_group(group):
    return [s for s in STAGES if s.group == group]


def blocked_by(stage, out_root, names=None):
    """Stage ids this stage needs that are not done yet.

    Advisory, not enforced: the stages themselves fail with a clear message when
    an input is missing, and that message is better than anything guessed here.

    `names` is this study's `ls_paths.Names`, and it has to reach `done()` or a
    prerequisite whose output was renamed reads as never-run and every stage
    behind it is reported blocked for a file that is sitting on the drive.
    """
    return [n for n in stage.needs
            if n in BY_ID and not BY_ID[n].done(out_root, names)]
