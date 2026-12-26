"""The pipeline as the operator works through it: screens, plain words, options.

`stages.py` says what the pipeline IS, in the order and the bands of the methods
figure. That order is right for a paper and wrong for a working day: the four
places a person decides are spread among dozens of automatic steps, and the one-time
instrument work sits between QC and the atlas. This file lays the same stages out
by job - Set up, Prepare, Curate, Measure, Results - and says in plain words what
each one is for.

It adds no facts about the pipeline. Which stage needs which, what it leaves
behind and what it reads all stay in `stages.py`; this only decides where a stage
is shown, how it is explained to someone who has not read the methods, and which
of its command-line options are offered as switches.

No Qt here, for the same reason `slides.py` and `naming_build.py` have none: the
judgement is tested without a window (`tests/test_workflow.py`).
"""

import glob
import hashlib
import json
import os
import re

import stages as S

#: The optional steps and whether a study has each on (scripts/ls_steps.py).
ST = S._sibling("ls_steps.py", "_app_ls_steps")
#: Scenes cut in two (scripts/ls_split.py): whether Apply cuts has work to do.
SPLIT = S._sibling("ls_split.py", "_app_ls_split")


# ---------------------------------------------------------------------------
# Screens
# ---------------------------------------------------------------------------

class Screen:
    def __init__(self, sid, title, intro, info, parts=(), role="", subtitle=""):
        self.sid = sid
        self.title = title
        self.intro = intro          # two or three sentences under the screen title
        self.info = info            # the (i) text: what goes in, what comes out
        self.parts = list(parts)    # [(heading, explanation, [stage ids])]
        # "Your part": one sentence on what the person does here, shown in a
        # callout under the intro. The intro says what the screen is; this says
        # what to press, so a new lab member is never left reading a list.
        self.role = role
        # The step list's one line under the title: automatic, or you decide.
        self.subtitle = subtitle

    def visible_parts(self):
        """The parts, keeping only the stage ids the table in use defines."""
        out = []
        for heading, text, ids in self.parts:
            ids = [sid for sid in ids if sid in S.BY_ID]
            if ids:
                out.append((heading, text, ids))
        return out

    def stage_ids(self):
        return [sid for _h, _e, ids in self.visible_parts() for sid in ids]

    def __repr__(self):
        return f"<Screen {self.sid}>"


# Screen.stage_ids() drops any id the stage table does not define, so a part can
# name a stage from a pull request that has not merged yet.
#: Ids named below that the stage table on main does not define (yet). Listed
#: so a typo in a screen part is still caught by the tests.
OTHER_TABLE = set()


HOME = Screen(
    "home", "Project",
    "Where this study stands and what to do next. Every step below shows how far "
    "it has got; the Next up card names the one thing to do now.",
    "<p>A <b>project</b> is one study: its settings, the decisions you made in the "
    "app, and a record of every stage that ran. It lives in one file, which "
    "File &gt; Save writes.</p>"
    "<p>Progress is read from the output folder, so it is right even for work "
    "done outside the app.</p>",
    role="Read the Next up card and press Go. Come back here any time to see where "
         "the study stands.",
    subtitle="Where things stand")

SETUP = Screen(
    "setup", "Set up",
    "Tell the app about this study: where the slides are and how their files are "
    "named, how they were imaged, which atlas to use and how nuclei are counted. "
    "Do the cards in order on a new study; come back to change anything later.",
    "<p>Every setting here is stored in the project file and read by the stages "
    "when they run. Changes are kept in the project as you press <b>Apply</b> and "
    "are saved automatically before any stage runs.</p>"
    "<p>Each field shows a short hint; its (i) button gives the full reasoning "
    "and which stages read it. The reset button beside a field puts it back to its default.</p>",
    role="Check each tab and press Apply on any you change. What the slide files say "
         "is already filled in. Nothing runs yet, so you cannot break anything.",
    subtitle="Tell the app about your slides")

PREPARE = Screen(
    "prepare", "Prepare",
    "The automatic part: read the slides, check them, build the atlas, and turn "
    "every section into a clean, upright, masked image ready for annotation. "
    "Run all remaining does the stages in order and stops where it needs you.",
    "<p><b>Goes in:</b> the slide files and the settings from Set up.</p>"
    "<p><b>Comes out:</b> one standard image per section, the list of sections "
    "that can be measured, and the pages you annotate on.</p>"
    "<p>Prepare runs straight through to ROI annotation, with every section "
    "already turned upright. There you bring back any section the program set "
    "aside in its Review mode.</p>"
    "<p>Every stage can be re-run on its own. Stages skip work already done, so "
    "re-running is cheap.</p>",
    parts=[
        ("Read and check the slides",
         "Reads every slide file, checks it, exports a picture of every section and "
         "measures where the camera saturated.",
         ["manifest", "verify", "czi_selftest", "overviews", "reagent_screen", "contactsheets", "scene_renders", "pair",
          "channel_identity", "saturation_raw", "saturation_map"]),
        ("Build the atlas",
         "Turns the atlas into a set of plates with the regions marked. Only the "
         "stages for the atlas chosen in Set up are used.",
         ["atlas_extract", "atlas_remerge", "atlas_enforce", "atlas_rebuild",
          "atlas_wullimann_plates", "atlas_wullimann_polygons"]),
        ("Make the section images",
         "Masks bubbles and debris in both scans, makes a first standard image of "
         "every section, and sets aside the ones that cannot be measured.",
         ["artifact_pcna", "artifact_perk", "reformat_pcna", "exclusion"]),
        ("Final images",
         "Builds the final images of both scans with the exclusions applied and "
         "sets aside saturated sections.",
         ["censor_pcna", "reformat_pcna_final", "propagate_perk", "censor_perk",
          "reformat_perk_final", "sections_dataset"]),
        ("Get ready for ROI annotation",
         "Orders the annotation queue and makes the colour pictures and Review "
         "thumbnails ROI annotation shows.",
         ["worklist", "rgb_perk", "rgb_pcna", "provenance"]),
    ],
    role="Press Run all remaining. It runs straight through to ROI annotation.",
    subtitle="Automatic: read, check, clean")

CURATE = Screen(
    "curate", "Annotate",
    "The places where you decide (this step was called Curate in earlier versions): "
    "tidy sections, assign plates, draw ROIs. Each tab is one page: work in it, press "
    "its Export button, and the app picks your decisions up from there.",
    "<p>Your work on these pages is saved into the project as you go, so closing "
    "the app loses nothing. <b>Export</b> is what hands the decisions to the "
    "stages that come after.</p>"
    "<p>When ROI annotation is finished, press <b>Done: export and go to "
    "Measure</b> above the page. It exports for you and opens the next phase.</p>"
    "<p>The ROI annotation page's own <b>Review</b> button shows every scanned section and "
    "what happened to it, including the ones the pipeline excluded.</p>",
    parts=[
        ("Decisions", "", ["atlas_reframe", "roi_curator", "split_scenes", "tissue_outlines",
                           "import_curation", "export_outlines", "share_training"]),
    ],
    # 04a turns every section upright, so rotating is no longer a step of its
    # own; the curator's Rotate is there for the odd section it got wrong.
    role="In ROI annotation: bring back any sections that were set aside, place "
         "the regions, then press Done: export and go to Measure. Your work saves "
         "as you go.",
    subtitle="You decide: exclude, mark regions")

MEASURE = Screen(
    "measure", "Measure",
    "Puts your regions back on the original slides, finds every nucleus inside "
    "them and measures the marker in each. Still blind: nothing here knows which "
    "animal is in which group.",
    "<p><b>Goes in:</b> the regions you drew in ROI annotation.</p>"
    "<p><b>Comes out:</b> <code>results/roi_nuclei.csv</code>, one row per nucleus, "
    "and the per-region numbers built from it.</p>"
    "<p>Nucleus detection takes hours and needs StarDist. It can be stopped and "
    "resumed; finished sections are not redone.</p>",
    parts=[
        ("Place the regions on the slides",
         "Maps each region from the annotated image back to the slide's own pixels.",
         ["roi_geometry_verify", "roi_geometry", "roi_area_qc"]),
        ("Count and measure nuclei",
         "Finds nuclei, measures the marker in each, then builds the per-region table.",
         ["tune_detection", "detect", "roi_dataset"]),
        ("Count check",
         "On request: a blind sample of crops to click every nucleus on (Annotate > Count "
         "check), then a report of how well detection agrees with that person, and a "
         "test of other detection settings on those crops (advice for new studies).",
         ["count_check", "count_check_report", "count_check_rerun"]),
        ("Nucleus shape and texture",
         "For the autofluorescence check only, on request: the shape of every nucleus "
         "found and how grainy its stain is. Reads the slides again, never redetects.",
         ["nucleus_features"]),
        ("Autofluorescence flag",
         "On request, with negative reagent controls: flags positive nuclei that look like the "
         "controls' false positives. A flag only, provisional; no count changes.",
         ["af_score"]),
        ("Repairs for older results",
         "Only for a results file written by an older version of the pipeline. "
         "Each one that changes a file backs it up first.",
         ["recensor", "off_tissue", "seg_provenance", "roi_area"]),
    ],
    role="Press Run all remaining and leave it. Detection takes hours; you can stop "
         "and resume.",
    subtitle="Automatic: find and count nuclei")

#: " and figures" while 06e draws them (S.R_FIGURES), else "": Results names
#: only what it makes.
_AND_FIGURES = " and figures" if S.R_FIGURES else ""

RESULTS = Screen(
    "results", "Results",
    "Joins the measurements to the experiment's groups and writes the "
    "spreadsheets%s. The first stage here unblinds the analysis." % _AND_FIGURES,
    "<p><b>Unblinding</b> means the treatment groups are read for the first time. "
    "The app asks you to confirm before it runs that stage.</p>"
    "<p>The spreadsheets themselves stay keyed by animal and can be rebuilt at "
    "any time, including while detection is still running.</p>",
    parts=[
        ("Unblind", "Reads the treatment groups for the first time.", ["join_sampling"]),
        ("Spreadsheets" + _AND_FIGURES,
         "The tables you analyse" + (" and the figures drawn from them."
                                     if S.R_FIGURES else "."),
         ["build_results", "excel_sample", "excel_slide", "refresh_loop"]),
        ("ROI pictures for articles - favourites only",
         "The favourite sections (f in ROI annotation) with their ROIs outlined, before "
         "cell detection: full scan resolution, for an article or poster. Other sections "
         "are not drawn.",
         ["roi_pictures"]),
        ("Check detection", "Pictures of every nucleus found, positives filled in: for checking "
         "the counts by eye, and to use in a paper or poster.",
         ["detection_overlays"]),
    ],
    role="Press Run on Join the experiment once you are sure the regions are "
         "final, then build the spreadsheets.",
    subtitle="Unblind, then tables" + _AND_FIGURES)

INSTRUMENT = Screen(
    "instrument", "Instrument",
    "Measures the microscope rather than the tissue: the tile pattern and the "
    "uneven illumination. Done once per instrument, and already done for the first study "
    "dataset.",
    "<p>None of these numbers reaches a result directly. The tile field built "
    "here is applied by the section export when it exists, and the export works "
    "without it.</p>"
    "<p>One stage needs Fiji, which the app does not drive; run "
    "<code>scripts/run_all.sh</code> steps 3 to 8 for it.</p>",
    parts=[
        ("Tile geometry and illumination",
         "Where the tiles are and how bright each part of a tile comes out.",
         ["tile_geometry", "pick_sections", "fiji_export", "tilefield_build",
          "tilefield_verify", "artifact_before", "artifact_after", "tilefield_raw"]),
    ],
    role="Nothing. This was done once for this microscope and does not need repeating.")

ALL = Screen(
    "all", "All stages",
    "Every stage of the pipeline in the order of the methods figure, with the "
    "same Run, Options and (i) buttons as the other screens. For when you know "
    "exactly which stage you want.",
    "<p>This is the app's previous layout. Stages are grouped by the bands of "
    "Figure 1 in <code>docs/guides/pipeline-methods.md</code>.</p>",
    parts=[(g, "", [st.sid for st in S.in_group(g)]) for g in S.GROUPS],
    role="Only here if you know exactly which stage you want. New to the app? Use the "
         "steps on the left.")

#: The step bar, in order.
STEPS = [HOME, SETUP, PREPARE, CURATE, MEASURE, RESULTS]
#: Reached from the menus rather than the step bar.
EXTRA = [INSTRUMENT, ALL]
SCREENS = {s.sid: s for s in STEPS + EXTRA}

#: Shown on Measure but never part of Run all remaining: each brings a file an
#: older version wrote up to date, and is run by hand when that is the case.
REPAIRS = {"recensor", "off_tissue", "seg_provenance", "roi_area"}

#: Pictures for looking at that nothing downstream reads. Rendering every scene
#: (or drawing every nucleus over it) takes long, so they get their own Run
#: button instead of joining Run all remaining, and they do not count towards
#: a screen's progress.
VIEW_ONLY = {"scene_renders", "detection_overlays", "roi_pictures"}

#: Backfills a later stage asks for, run on request: each re-reads the slides
#: for every measured section, which a study that will never use the result
#: should not pay for on every Run all remaining. 06l's features are read by the
#: autofluorescence score only, and that score (06k) needs reagent controls a
#: study may not have.
ON_REQUEST = {"nucleus_features", "af_score", "count_check", "count_check_report",
              "count_check_rerun"}

#: Sends this study's training examples outside the computer: only ever when a
#: person presses it, after its own confirmation.
SENDS = {"share_training"}

#: Acts on what the operator drew in the ROI curator, and only then: the
#: curator's Apply cuts button runs it with the stages that follow (split_chain).
CUTS = {"split_scenes"}

#: Never planned by Run all remaining.
BY_HAND = REPAIRS | VIEW_ONLY | ON_REQUEST | SENDS | CUTS

#: Stages that exist only when training.save_examples is on.
TRAINING_ONLY = {"share_training"}

#: Run all remaining uses the one-pass Build results stage instead of the
#: spreadsheet stages it already runs. They keep their own Run buttons.
COVERED = {"excel_sample", "excel_slide"}

#: Kept only on All stages: superseded, and not to be used by accident.
HIDDEN = {"level_curator": "Superseded by the ROI annotation page's own plate slider; kept "
                           "for the record. Only listed under View > All stages."}


def screen_of(sid):
    """The step-bar or menu screen a stage is shown on, or None for HIDDEN ones."""
    for scr in STEPS + [INSTRUMENT]:
        if sid in scr.stage_ids():
            return scr.sid
    return None


# ---------------------------------------------------------------------------
# Plain words
# ---------------------------------------------------------------------------

# One or two sentences per stage, for someone who has not read the methods.
# `{m0}` and `{m1}` are the study's first and second marker. The technical
# description stays in stages.py as `blurb` and is shown under it.
PLAIN = {
    "manifest": "Reads the header of every slide file to list the sections on it, without "
                "loading any image. Everything later starts from this list.",
    "verify": "Checks that every slide file was copied or unzipped completely, and can "
              "unzip the slides that are still inside zips.",
    "czi_selftest": "Checks the slide files for the few things that would make every later "
                    "measurement wrong, such as images shifted between zoom levels.",
    "overviews": "Saves a picture of every section at one fixed size and brightness, "
                 "scores each for focus and saturation, and marks where the camera hit "
                 "its maximum.",
    "reagent_screen": "Looks for sections that may be negative reagent controls (stained without the "
                      "primary antibody, or not stained), by the pattern of the stain rather "
                      "than its brightness, and lists them for you to confirm or reject in "
                      "Set up. It never decides for you. It can be stopped and picks up where it was; answering in Set up only re-scores, without reading the slides again. It runs only when the study says it "
                      "is not sure, or says yes but none is confirmed yet. It cannot see isotype "
                      "or pre-adsorbed controls, and cannot tell a missing primary from a failed "
                      "stain or an animal that does not express the marker. When the study "
                      "says its controls are whole slides (the default), it reads 3 sections "
                      "of each slide and the rest only of slides that look like controls.",
    "contactsheets": "Puts each animal's sections side by side in brain order, so you can "
                     "browse the whole dataset quickly.",
    "scene_renders": "A picture of every scene on every slide, drawn from the scan files for "
                     "looking at. Each marker gets two folders: the stain with the nuclei, and "
                     "the stain alone in grey. Nothing is measured from them. For a much "
                     "faster run, Set up > Pictures can draw them from the preview copy "
                     "Zeiss stored in each scan file instead.",
    "roi_pictures": "FAVOURITES ONLY: only the sections you marked f in ROI annotation are "
                    "drawn. A picture of each favourite with its ROIs drawn as outlines "
                    "(no fill), each region in its own colour, before any cell detection, "
                    "to put in an article or on a poster. Full scan resolution, lossless "
                    "PNG, with the pixel size stored in the file. Choose what goes in "
                    "under Set up > ROI pictures for articles: which channels, colour or "
                    "grey, whole section and/or close-ups of each ROI, the strip above "
                    "the picture (name, colour key, scale bar), the scale bar, region "
                    "labels, the tissue outline, and folders by treatment group. All "
                    "favourites share one brightness range per channel so panels can be "
                    "compared; the range is in roi_pictures/index.csv for your methods. "
                    "Saved in roi_pictures/ in the output folder (Open pictures opens it). "
                    "Run it again after a new annotation export: a section that is no "
                    "longer a favourite has its pictures removed.",
    "detection_overlays": "Pictures of your tissue with every nucleus the detector found drawn "
                          "on it, so you can see which cells were counted and which were "
                          "positive. Magenta fill means positive: a counted nucleus whose "
                          "marker signal is above that section's positivity cut (or that has "
                          "clipped pixels). Cyan outline means negative: a counted nucleus "
                          "below the cut. The ROI is a thin white line and the edge of the "
                          "tissue a green line (colours and what is shown: Set up > "
                          "Rendering colours). A strip above each picture gives the counts, "
                          "a colour key and a scale bar. One picture per "
                          "ROI and one per whole scene, lossless at full scan resolution, saved "
                          "in cell_detection_renderings/<marker>/<animal>/ in the output folder (Open "
                          "pictures opens it). They are good enough for a paper or poster "
                          "figure: the (i) says what every colour means and what to write in "
                          "the figure legend. The first run re-runs StarDist once for sections "
                          "measured before outlines were saved, about as long as detection; "
                          "after that, redraws are fast. Each whole-scene picture is roughly "
                          "100 to 500 MB: Skip the whole-scene pictures (--no-scenes) draws "
                          "only the ROI ones.",
    "pair": "Works out which {m0} scan and which {m1} scan show the same physical section.",
    "channel_identity": "Suggests which dye carries which marker from how the signal looks. "
                        "It only reports; it changes no setting.",
    "tile_geometry": "Reads where the microscope's tiles sit on each slide.",
    "pick_sections": "Chooses the sample of sections used to measure the illumination pattern.",
    "fiji_export": "Exports that sample at higher resolution. Needs Fiji, so it is run outside "
                   "the app.",
    "tilefield_build": "Builds a correction for the uneven brightness across each tile.",
    "tilefield_verify": "Applies that correction to the sample so it can be checked.",
    "artifact_before": "Measures how strong the tile pattern is before correction.",
    "artifact_after": "Measures the tile pattern again after correction, for comparison.",
    "tilefield_raw": "A second illumination measurement from the raw tiles, for checking only.",
    "saturation_raw": "Repair for older studies: saves the per-section mask of pixels where the "
                      "camera hit its maximum. New studies get it from the overviews step.",
    "saturation_map": "Tells harmless saturation (edges, debris) apart from saturation inside "
                      "the tissue.",
    "atlas_extract": "Pulls the plate pictures and region markers out of the atlas PDF.",
    "atlas_remerge": "Joins atlas figures the PDF stores as several strips back into one picture.",
    "atlas_reframe": "You draw one box per brain section on each atlas figure; most are "
                     "proposed for you.",
    "atlas_enforce": "Corrects the number of boxes on figures where the automatic count was "
                     "wrong, using the counts in the settings.",
    "atlas_rebuild": "Renders the final atlas plates at full resolution. This is the set the "
                     "ROI annotation shows.",
    "atlas_wullimann_plates": "Builds the plate set from the Wullimann 1996 zebrafish atlas.",
    "atlas_wullimann_polygons": "Turns each Wullimann plate's region outlines into numbered "
                                "shapes and guesses their names. A person reviews the names.",
    "reformat_pcna": "Makes a first standard image of every {m1} section: cleaned, turned "
                     "upright, centred and cropped.",
    "exclusion": "Finds sections that cannot be measured, such as torn or empty ones, "
                 "and sets them aside. You can bring any back in the ROI annotation page's Review.",
    "artifact_pcna": "Finds bubbles, clumps and fibres inside the {m1} sections and masks them "
                     "out. Works on the overviews, so it runs before you annotate.",
    "censor_pcna": "Sets aside {m1} sections with too many saturated pixels and flags the "
                   "rest.",
    "reformat_pcna_final": "The final {m1} images: exclusions applied, artifacts masked, "
                           "saturation flagged.",
    "propagate_perk": "Copies the {m1} exclusions and framing onto the matching {m0} scans.",
    "artifact_perk": "Finds and masks artifacts in the {m0} sections.",
    "censor_perk": "Sets aside {m0} sections with too many saturated pixels and writes the "
                   "list of measurable sections.",
    "reformat_perk_final": "The final {m0} images with the exclusions carried over, ready "
                           "for measuring. Excluded sections are drawn too, for Review.",
    "sections_dataset": "A table of every {m0} section and what happened to it.",
    "worklist": "Orders the ROI annotation queue so that stopping part way still leaves every "
                "animal equally covered.",
    "rgb_perk": "Colour pictures of the {m0} sections (nuclei blue, marker in colour) for "
                "ROI annotation, and the small ones for its Review grid.",
    "rgb_pcna": "The same colour pictures and Review thumbnails for {m1}.",
    "provenance": "Traces every scanned section through every decision, for the annotation page's "
                  "Review mode.",
    "roi_curator": "You match each section to an atlas plate and draw the brain regions to "
                   "measure, plus background spots for comparison.",
    "tissue_outlines": "Draws an outline of the tissue on each section in ROI annotation, "
                       "for you to check and correct there.",
    "import_curation": "Brings ROI annotation exported from a web browser into the app.",
    "split_scenes": "Cuts a scan region that holds two tissue sections into two sections, "
                    "along the line you drew with the ROI annotation page's Scissors, or joins one back. "
                    "The annotation page's Apply cuts button runs it for you.",
    "share_training": "Sends the training examples you saved to the shared dataset, "
                      "after asking. Its owner reviews them before they are added.",
    "export_outlines": "Saves the checked tissue outlines as files Fiji and map viewers "
                       "open, and as training examples when you have switched that on.",
    "level_curator": "An older way of matching sections to plates. Superseded by ROI "
                     "annotation.",
    "roi_geometry_verify": "Checks that regions map back onto the slides accurately before "
                           "anything is measured.",
    "roi_geometry": "Maps every region you drew back onto the original slide.",
    "roi_area_qc": "Warn only: flags a region outline much larger or smaller than the same "
                   "region on the same atlas plate in the other animals, and a region whose "
                   "left and right outline differ a lot. Takes seconds; run it before "
                   "counting nuclei so outlines can still be fixed cheaply.",
    "tune_detection": "Measures how bright, clean and even the signal is on a sample of "
    "sections, then picks the nucleus-detection setting that suits it. One setting for "
    "the whole study; you can override it in Set up.",
    "detect": "Finds every nucleus inside your regions and measures the marker in each. "
              "As each section is done it also draws that section's rendering of cell detection "
              "pictures, one per region, for checking the counts by eye. "
              "Takes hours; can be stopped and resumed.",
    "count_check": "On request: picks a blind sample of small pictures from your regions and "
                   "background, for you to click every nucleus on in Annotate > Count check. "
                   "Your clicks are then compared with what detection found. The sample is "
                   "kept, so running it again changes nothing.",
    "count_check_report": "On request, after you have clicked the count check crops and "
                          "exported: compares your clicks with what detection found, and "
                          "says per marker whether detection finds enough of the nuclei, "
                          "finds few that are not there, and counts neither too many nor "
                          "too few. Nothing is counted again.",
    "count_check_rerun": "On request, after the count check report: runs detection again on "
                         "the crops you clicked only, at its normal size and enlarged, at "
                         "every strictness setting, and says whether the setting in use is "
                         "about the best and whether enlarging would help. Advice for new "
                         "studies only; nothing in this study changes.",
    "recensor": "Recomputes the saturation flag on an older results file.",
    "off_tissue": "Flags nuclei outside the tissue on an older results file.",
    "seg_provenance": "Adds missing detection details to an older results file.",
    "roi_area": "Works out how much of each region is usable tissue, for results "
                "measured before that was recorded, so densities are per area of "
                "tissue. Build the per-region table again afterwards.",
    "roi_dataset": "Turns the nuclei into per-region numbers: how many cells, how many are "
                   "positive, per square millimetre. Still blind.",
    "nucleus_features": "Measures the shape of every nucleus already found, and how grainy "
                        "its marker stain is, for the check that flags autofluorescence. "
                        "It does not look for nuclei again and does not change the "
                        "nucleus table; it can be stopped and picks up where it was.",
    "af_score": "Learns, from the negative reagent controls, what a false-positive nucleus looks "
                "like (unstained and primary-only controls first, else no-primary ones) and flags the "
                "positive nuclei of stained sections that look like one. Nothing is "
                "counted differently: the spreadsheet shows the rate without them beside "
                "the raw rate, as provisional, and a strip of pictures is drawn for "
                "checking the flag by eye.",
    "join_sampling": "Unblinds: joins each animal to its treatment group from the sampling "
                     "workbook.",
    "excel_sample": "The spreadsheet with one row per region per animal."
                    + (" The figures read this one." if S.R_FIGURES else ""),
    "excel_slide": "The same spreadsheet one level finer, per slide.",
    "build_results": "Rebuilds the per-region numbers and both spreadsheets in one go. "
                     "The R figures are switched off for now. Does not unblind; that "
                     "stays its own step.",
    "refresh_loop": "Rebuilds the spreadsheets every hour while detection runs (R figures "
                    "switched off for now). "
                    "Run from refresh_loop.bat.",
}

# The (i) text for a curator tab: what you do there and what Export hands on.
CURATOR_HELP = {
    "count_check": "<p>Enter your name, then click the centre of every nucleus whose "
                   "centre lies inside the frame. Include dim nuclei; skip debris. Click "
                   "a point again to remove it, press <b>z</b> to undo. Tick <b>done</b> "
                   "when a crop is finished, also when it has no nuclei.</p>"
                   "<p>Zoom, brightness and contrast change the display only. The page "
                   "never shows what detection found, or which group an animal is in.</p>"
                   "<p><b>Export</b> writes "
                   "<code>count_check_points_&lt;name&gt;_&lt;date&gt;.csv</code>; a "
                   "second person can count the same crops under their own name.</p>",
    "atlas_reframe": "<p>Each atlas figure may show several brain sections. Draw one box "
                     "around each; boxes are proposed from the tissue bands, so only "
                     "figures with several sections usually need a look.</p>"
                     "<p><b>Export</b> writes <code>atlas/plate_boxes.csv</code>. Then press "
                     "<b>Continue Prepare</b> to render the final plates.</p>",
    "roi_curator": "<p>For each section: choose the matching atlas plate, place the "
                   "numbered landmarks, draw each region as an outline, and place "
                   "background discs. Press <b>Rotate</b> and drag to turn a section "
                   "upright; that only changes the view, never where a region lands. "
                   "The queue is ordered so stopping part way still covers every "
                   "animal.</p>"
                   "<p><b>Review</b> in the page shows every scanned section and every "
                   "decision made about it. <b>Export</b> writes the three CSV files "
                   "Measure reads.</p>"
                   "<p>When you have finished, press <b>Done: export and go to "
                   "Measure</b> above the page: it exports and takes you on.</p>",
}

#: What counts as "you have exported your decisions" for each curator. done()
#: in stages.py only says the PAGE exists; what lets the next stage run is the
#: export, which lands beside the page (or, stamped, under the export folder).
DECISION_FILES = {
    "atlas_reframe": ["atlas/plate_boxes.csv"],
    # 05e's page: one export per annotator and time, filed in a stamped folder.
    "count_check": ["count_check/count_check_points_*.csv",
                    "{export}/count_check_points_*.csv",
                    "{export}/*/count_check_points_*.csv",
                    "{backup}/count_check_points_*.csv",
                    "{backup}/*/count_check_points_*.csv"],
    "roi_curator": ["reformatted/roi_regions*.csv", "reformatted/*/roi_regions*.csv",
                    "{export}/roi_regions*.csv", "{export}/*/roi_regions*.csv",
                    # Saved on this computer when the output folder could not be
                    # written ("Save exports on this computer"); 05a and 04q read it.
                    "{backup}/roi_regions*.csv", "{backup}/*/roi_regions*.csv"],
}

#: Curator stages that only apply to one atlas source.
ATLAS_ONLY = {
    "salmon": {"atlas_extract", "atlas_remerge", "atlas_reframe", "atlas_enforce",
               "atlas_rebuild"},
    "wullimann1996": {"atlas_wullimann_plates", "atlas_wullimann_polygons"},
}

#: The stages that make an atlas's plates. The built-in atlases' plates ship with
#: the app (the repository's atlas/ folder) and are copied into the study when it
#: first needs them, so for those these stages are not part of the study unless
#: Set up > Atlas > Rebuild atlas plates is on.
ATLAS_BUILD = ATLAS_ONLY["salmon"] | ATLAS_ONLY["wullimann1996"]

#: Where the shipped plate sets are; LS_ATLAS_BUNDLE moves them (empty: none ship).
BUNDLED_ATLAS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                             "atlas")


def plates_ship(study):
    """True when the study's atlas plates come ready-made with the app."""
    cfg = getattr(study, "cfg", None) or {}
    if cfg.get("atlas_rebuild_plates"):
        return False
    bundle = os.environ.get("LS_ATLAS_BUNDLE", BUNDLED_ATLAS)
    if not bundle:
        return False
    source = study.atlas_source
    if source == "salmon":
        set_dir = (cfg.get("atlas_plate_set") or {}).get("dir") or "plates_final"
    else:
        import atlas_registry as AR
        entry = AR.BUILTIN.get(source)
        if entry is None:
            return False
        set_dir = entry.set_dir
    return os.path.isfile(os.path.join(bundle, set_dir, "plates.csv"))


# ---------------------------------------------------------------------------
# Options
# ---------------------------------------------------------------------------

class Opt:
    """One command-line option of a stage, offered as a switch or a field.

    `default` is what the app passes when the operator has not touched it - the
    stage table's own argv for a flag already there, otherwise the script's.
    `cli_default` is the script's own default: a value equal to it is left off
    the command line, so an untouched option runs the stage exactly as before.
    """

    def __init__(self, flag, kind, label, help, default=None, cli_default=None,
                 choices=None, minimum=None, maximum=None, zero=None):
        self.flag, self.kind, self.label, self.help = flag, kind, label, help
        self.zero = zero            # what 0 means, shown in place of the number
        self.default = default if default is not None else (False if kind == "bool" else None)
        self.cli_default = cli_default if cli_default is not None else (
            False if kind == "bool" else None)
        self.choices = list(choices or [])
        self.minimum, self.maximum = minimum, maximum

    def coerce(self, value):
        """The value as this option's type, or ValueError."""
        if self.kind == "bool":
            if isinstance(value, str):
                word = value.strip().lower()
                if word in ("1", "true", "yes", "on"):
                    return True
                if word in ("", "0", "false", "no", "off"):
                    return False
                # A typo such as "ture" used to read as off, silently: a
                # --opt force=ture on the command line ran without the redo
                # it asked for.
                raise ValueError(f"{self.label}: say true or false, not {value!r}")
            return bool(value)
        if value is None or value == "":
            return None
        if self.kind == "int":
            v = int(value)
        elif self.kind == "float":
            v = float(value)
        elif self.kind == "choice":
            v = str(value)
            if v not in self.choices:
                raise ValueError(f"{self.label}: choose one of {', '.join(self.choices)}")
            return v
        else:
            v = str(value)
        if self.minimum is not None and v < self.minimum:
            raise ValueError(f"{self.label}: at least {self.minimum}")
        if self.maximum is not None and v > self.maximum:
            raise ValueError(f"{self.label}: at most {self.maximum}")
        return v

    def __repr__(self):
        return f"<Opt {self.flag}>"


def _limit(what="sections"):
    return Opt("--limit", "int", f"Only the first N {what}",
               f"For a quick trial run. 0 means all {what}.", default=0, cli_default=0,
               minimum=0, zero="all")


def _force(what):
    return Opt("--force", "bool", f"Redo {what} already done",
               f"Normally {what} that already exist are skipped, so a re-run only fills "
               "the gaps. Turn this on after changing something that affects them.")


def _workers():
    return Opt("--workers", "int", "Parallel workers",
               "Runs this many sections at once in separate processes. Capped by the "
               "processor cores and the free memory; 1 runs it as before. A run stopped "
               "part-way (Stop, closing the app, or a STOP file in the output folder) "
               "picks up where it was when started again.",
               default=1, cli_default=1, minimum=1, maximum=16)


_RGB = [
    Opt("--scale", "int", "Picture size (x 256 px)",
        "How large the colour pictures are drawn when Set up > Pictures takes "
        "them from the overviews; 3 gives 768 px. Pictures drawn from the scan files "
        "use the resolution set there instead, and ignore this. Only the sampling "
        "changes; the section's frame and rotation stay exactly the same.",
        default=3, cli_default=3, minimum=1, maximum=8),
    Opt("--include-excluded", "bool", "Include excluded sections",
        "Also make pictures of sections the pipeline excluded, so Review can show them "
        "in colour."),
    Opt("--thumb-size", "int", "Thumbnail size (px)", "Edge length of the Review grid "
        "pictures made in the same run.", default=256, cli_default=256, minimum=64,
        maximum=1024),
    _force("pictures"),
    _workers(),
]

OPTIONS = {
    "verify": [
        Opt("--no-unpack", "bool", "Leave zipped slides zipped",
            "The slides folder may hold .czi files, zips of them, or both. Every later step "
            "reads unzipped .czi files, so by default this step unzips each slide that is "
            "only inside a zip into the slides folder, checking every byte against the zip. "
            "That needs as much free space as those slides take once unzipped (more than "
            "the zips, when they are compressed); the step checks for it before writing "
            "anything, and never overwrites a slide already unzipped. Tick this to leave "
            "the zips alone: the step then only says how many slides are still zipped "
            "and how much room there is."),
    ],
    "czi_selftest": [
        Opt("--pixels", "int", "Also read N files' pixels",
            "Besides the header checks, read this many files spread across the dataset "
            "and compare their real brightest pixel with the sensor's limit. 0 reads none.",
            default=0, cli_default=0, minimum=0, zero="none"),
        Opt("--deep", "bool", "Decode every tile",
            "Also decode every tile of every file, to find files damaged in copying or "
            "unzipping before a later step crashes on them. Slow: minutes per file. Each "
            "file's result is remembered, so a stopped run resumes and only new or "
            "changed files are decoded again. A file with damaged tiles fails the step."),
        _limit("files"),
    ],
    "overviews": [_force("sections"), _limit()],
    "reagent_screen": [
        Opt("--force", "bool", "Screen anyway",
            "Normally the screen runs only when the study says it is not sure whether it "
            "has negative reagent controls, or says yes with none confirmed. Turn this on to screen "
            "regardless. It still resumes: a section already read is not read again."),
        Opt("--reread", "bool", "Read every section again",
            "Throw away what earlier runs measured and read every section from the slides "
            "again. This can be stopped too: the next run continues the rereading where it "
            "stopped rather than starting it over."),
        Opt("--every-section", "bool", "Read every section, not 3 per slide",
            "With 'Negative reagent controls are whole slides' on in Set up (the default), the "
            "screen reads 3 sections of each slide and reads the rest only of slides that look "
            "like controls. Turn this on to read every section of every slide for this run, "
            "for example when a control may be a single section among stained ones."),
        Opt("--limit", "int", "Read at most N sections",
            "Stop after reading this many sections; the next run resumes where it stopped. "
            "The list of candidates is written once every section has been read. 0 means "
            "all sections.", default=0, cli_default=0, minimum=0, zero="all"),
    ],
    "nucleus_features": [
        _force("sections"),
        Opt("--limit", "int", "Read at most N sections",
            "Stop after reading this many sections; the next run resumes where it "
            "stopped. 0 means all sections.", default=0, cli_default=0, minimum=0,
            zero="all"),
    ],
    # Folder, resolution and brightness are study settings (Set up > Pictures).
    "scene_renders": [
        _force("pictures"), _limit("scenes"),
    ],
    # --animal is a list of names, which the options form has no field for, and
    # --marker (one marker only) is rarely wanted: both stay on the command line.
    # --marker / --animal narrow a run; rarely wanted, so command line only.
    "roi_pictures": [
        _force("pictures"),
    ],
    "detection_overlays": [
        _force("pictures"),
        Opt("--limit", "int", "Only the first N scenes of each marker",
            "For a quick trial run. Applies to each marker separately. 0 means all "
            "scenes.", default=0, cli_default=0, minimum=0, zero="all"),
        Opt("--no-scenes", "bool", "Skip the whole-scene pictures",
            "The scene pictures are the largest files. Turn this on to draw only the "
            "ROI and background-disc crops."),
        Opt("--no-crops", "bool", "Skip the ROI pictures",
            "Turn this on to draw only the whole-scene pictures."),
        Opt("--workers", "int", "Scene pictures drawn at once",
            "How many whole-scene pictures are drawn side by side. Each starts only "
            "when there is memory free for it. The pictures are the same however "
            "many. 0 means half the computer's cores, at most 4.",
            default=0, cli_default=0, minimum=0, maximum=16, zero="automatic"),
    ],
    "contactsheets": [
        Opt("--kind", "choice", "Which picture",
            "RGB shows nuclei and marker together; MARK only the marker; DAPI only the "
            "nuclei.", default="RGB", cli_default="RGB", choices=["RGB", "MARK", "DAPI"]),
        Opt("--cols", "int", "Sections per row", "How many sections each contact-sheet row "
            "holds.", default=8, cli_default=8, minimum=1, maximum=40),
        Opt("--thumb", "int", "Thumbnail size (px)", "Edge length of each section's picture.",
            default=200, cli_default=200, minimum=50, maximum=1000),
    ],
    "pick_sections": [
        Opt("--n", "int", "Sections in the sample", "How many sections the illumination "
            "measurement uses. More is slower and steadier.", default=96, cli_default=72,
            minimum=4),
        Opt("--scenes-per-file", "int", "At most N per slide file",
            "Spreads the sample across slides instead of taking many from one.",
            default=4, cli_default=4, minimum=1),
    ],
    "tilefield_raw": [
        Opt("--files", "int", "Slide files to sample", "How many files the raw tiles are "
            "taken from.", default=16, cli_default=16, minimum=1),
        Opt("--tiles", "int", "Tiles per file", "How many raw tiles are read from each "
            "file.", default=60, cli_default=60, minimum=1),
    ],
    "saturation_raw": [
        _force("sections"),
        Opt("--native-sample", "int", "Full-resolution check on N sections",
            "Also measures this many sections at full resolution and writes the ratio of "
            "the native to the overview (1/8-level) clipped fraction, to show how much "
            "the overview count understates clipping. Nothing is corrected with it. "
            "0 skips the check.", default=30, cli_default=30, minimum=0,
            zero="skip"),
        _limit(),
    ],
    "saturation_map": [
        Opt("--figures", "int", "Example figures", "How many example sections are drawn "
            "with their saturation marked.", default=8, cli_default=8, minimum=0),
        _workers(),
    ],
    "atlas_remerge": [
        Opt("--dpi", "int", "Render resolution (dpi)", "How finely the atlas pages are "
            "rendered. 300 matches the plates the annotation pages were built on.",
            default=300, cli_default=300, minimum=72, maximum=1200),
    ],
    "atlas_rebuild": [
        Opt("--dpi", "int", "Render resolution (dpi)", "How finely the final plates are "
            "rendered.", default=300, cli_default=300, minimum=72, maximum=1200),
    ],
    "atlas_wullimann_polygons": [
        Opt("--qc", "bool", "Save check pictures", "Writes one picture per plate with the "
            "found outlines drawn on it.", default=True),
        Opt("--keep-reviewed", "bool", "Keep reviewed names",
            "Does not overwrite outlines a person has already reviewed. Turn on when "
            "re-running after a review."),
        Opt("--no-ocr", "bool", "Do not guess names",
            "Leaves every outline unnamed instead of reading names off the plate."),
    ],
    "exclusion": [
        Opt("--montage", "int", "Sections in the proposal sheet",
            "How many proposed exclusions are shown in the summary picture.",
            default=32, cli_default=32, minimum=0),
    ],
    "artifact_pcna": [_limit(), _workers()],
    "artifact_perk": [_limit(), _workers()],
    "censor_pcna": [
        Opt("--tolerance", "float", "Set aside above this saturated fraction",
            "A section with at least this fraction of its tissue saturated is set aside. "
            "0.01 is 1%. Saturated pixels in the sections that stay are flagged, not "
            "removed.", default=0.01, cli_default=0.01, minimum=0.0, maximum=1.0),
    ],
    "censor_perk": [
        Opt("--tolerance", "float", "Set aside above this saturated fraction",
            "A section with at least this fraction of its tissue saturated is set aside. "
            "0.01 is 1%. Saturated pixels in the sections that stay are flagged, not "
            "removed.", default=0.01, cli_default=0.01, minimum=0.0, maximum=1.0),
    ],
    "propagate_perk": [
        _limit(),
        Opt("--rederive-legacy", "bool", "Re-derive old unmarked rows",
            "Rows written before this step marked its own rows are kept when they "
            "differ, since nothing says whether a person wrote them. This replaces "
            "them with a fresh alignment (the old file is backed up first). Rows "
            "marked as hand corrections are never replaced."),
    ],
    "worklist": [
        Opt("--min-sections", "int", "Hold out animals with fewer sections",
            "Animals with fewer measurable sections than this go to the end of the "
            "queue. 0 keeps every animal in the main queue.", default=10, cli_default=10,
            minimum=0, zero="keep all"),
    ],
    "rgb_perk": _RGB,
    "rgb_pcna": _RGB,
    "provenance": [
        Opt("--tissue-masks", "bool", "Build tissue outlines",
            "Draws each section's tissue outline for Review. Slow, since it opens every "
            "section, and only needed once.", default=True),
        _force("tissue outlines"),
    ],
    "roi_curator": [
        Opt("--worklist", "bool", "Use the ordered queue",
            "Orders sections so stopping part way still covers every animal and every "
            "brain level. Off shows them in plain order.", default=True),
        Opt("--rgb", "bool", "Colour pictures",
            "Shows nuclei in blue with the marker in colour. Off shows the grey nuclear "
            "image the geometry was computed on. The frame is the same either way.",
            default=True),
        Opt("--analysis-set", "bool", "Measurable sections only",
            "Leaves out sections set aside for saturation."),
        Opt("--use-auto-polygons", "bool", "Show unreviewed atlas outlines",
            "Wullimann atlas only: also show outlines whose names nobody has checked. "
            "Off by default, because the name becomes the region's label in the results."),
    ],
    "roi_geometry": [
        Opt("--all-sections", "bool", "Every section with a region",
            "Includes sections without a background disc, which the positivity cut "
            "cannot use."),
        _limit(),
    ],
    "tune_detection": [
        Opt("--sections", "int", "Sections to sample",
            "Per marker, spread evenly over the animals.", default=12, cli_default=12,
            minimum=1),
        Opt("--dry-run", "bool", "Report only",
            "Writes the report but does not change the study's settings."),
    ],
    "detect": [
        Opt("--order", "choice", "Order sections are measured in",
            "balanced alternates treatment and control so a partial run is already a "
            "comparison; it reads the group key to do that. uid keeps the run fully "
            "blind. The finished file is the same either way.",
            default="balanced", cli_default="balanced", choices=["balanced", "uid"]),
        Opt("--qc", "bool", "Save check pictures",
            "One picture per region with the found nuclei outlined: green counted, red "
            "found but outside the region."),
        Opt("--no-overlays", "bool", "Do not draw renderings of cell detection",
            "Normally each region's rendering of cell detection (the picture Renderings of cell "
            "detection on Results makes) is drawn as soon as its section is measured, "
            "while the next section is being detected. Turn this on to skip them; the "
            "counts are the same either way."),
        _force("sections"),
        _limit(),
    ],
    "join_sampling": [
        Opt("--xlsx", "file", "Sampling spreadsheet",
            "The experiment's sampling sheet: one row per fish with its tanks and "
            "treatment, as an Excel workbook (.xlsx) or a .csv/.tsv table. Empty uses "
            "the workbook chosen in Set up > Slides."),
    ],
    "recensor": [Opt("--dry-run", "bool", "Report only", "Says what would change and "
                     "writes nothing.")],
    "off_tissue": [Opt("--dry-run", "bool", "Report only", "Says what would change and "
                       "writes nothing.")],
    "seg_provenance": [Opt("--dry-run", "bool", "Report only", "Says what would change and "
                           "writes nothing.")],
}


def options_for(sid):
    return list(OPTIONS.get(sid, ()))


def clean_options(sid, values):
    """Only known options, coerced, and only where they differ from the default.

    What is stored in the project is what the operator changed - nothing else -
    so a default improved later reaches a study that never touched it.
    """
    out = {}
    for opt in options_for(sid):
        if opt.flag not in (values or {}):
            continue
        v = opt.coerce(values[opt.flag])
        if v != opt.default and v is not None:
            out[opt.flag] = v
    return out


def build_argv(stage, values=None):
    """The stage's argv with the chosen options applied.

    Flags the option list manages are taken out of the stage table's argv and
    put back from the options, so switching off a flag the table sets (04l's
    `--rgb`) removes it, and an untouched option leaves the command exactly as
    the table wrote it.
    """
    opts = {o.flag: o for o in options_for(stage.sid)}
    values = values or {}
    base, skip = [], False
    for tok in stage.argv:
        if skip:
            skip = False
            continue
        if tok in opts:
            skip = opts[tok].kind != "bool"
            continue
        base.append(tok)
    extra = []
    for flag, opt in opts.items():
        v = opt.coerce(values[flag]) if flag in values else opt.default
        if opt.kind == "bool":
            if v:
                extra.append(flag)
        elif v is not None and (v != opt.cli_default or flag in stage.argv):
            extra += [flag, str(v)]
    return base + extra


def with_options(stage, values=None):
    """A shallow copy of `stage` whose argv carries the chosen options.

    The runner appends `extra_argv` to the table's argv and cannot take a flag
    away, so a run with options goes through a copy instead.
    """
    import copy
    st = copy.copy(stage)
    st.argv = build_argv(stage, values)
    return st


# ---------------------------------------------------------------------------
# Settings, grouped for Set up
# ---------------------------------------------------------------------------

#: Set up's cards after Slides, and the settings each holds, in display order.
SETTING_SECTIONS = [
    ("folders", "Study and folders",
     "The study's name, where the slide files are, and where every output is written.",
     ["study.name", "source_dir", "out_root", "export_dir", "curator_backup_dir",
      "reagent_controls.declared", "reagent_controls.whole_slides"]),
    ("naming", "Slide file names",
     "How a file name says which animal and slide it is. A file whose name does not "
     "fit is invisible to every stage, so the pattern is checked against the real "
     "files.",
     ["slide_naming.pattern", "slide_naming.example", "slide_naming.case_insensitive",
      "section_order_convention"]),
    ("imaging", "Microscope and channels",
     "How the slides were imaged: pixel size, section thickness, how the markers were "
     "scanned and which channel is which.",
     ["pixel_size_um", "section_thickness_um", "overview_target_um_per_px",
      "acquisition.layout", "display.nuclear_colour", "channels.dapi_index",
      "channels.marker_index"]),
    ("pictures", "Pictures",
     "The pictures Prepare draws for you to look at: the colour pictures in ROI "
     "annotation, and a picture of every scene. Measuring always reads the scan's own "
     "pixels, whatever this says.",
     ["curation_render.source", "curation_render.um_per_px",
      "scene_render.out_dir", "scene_render.um_per_px", "scene_render.source",
      "scene_render.range", "scene_render.scale_bar"]),
    ("overlays", "Rendering colours",
     "The colour of each thing drawn on the renderings of cell detection (Results, Check "
     "detection), and whether it is drawn at all. The colour key above each picture "
     "follows. Nothing counted changes; the next run redraws the pictures.",
     [f"cell_detection_renderings.style.{n}" for n in
      ("positive", "censored", "negative", "outside", "artifact", "off_tissue",
       "roi", "tissue")]),
    ("roi_pictures", "ROI pictures for articles",
     "Favourites only: what the ROI pictures for articles (Results) draw for the sections "
     "marked f in ROI annotation. Nothing counted changes; the next run redraws.",
     ["roi_pictures.channels.counterstain", "roi_pictures.channels.marker",
      "roi_pictures.mode", "roi_pictures.whole_section", "roi_pictures.roi_closeups",
      "roi_pictures.strip", "roi_pictures.scale_bar", "roi_pictures.labels",
      "roi_pictures.tissue", "roi_pictures.line_um", "roi_pictures.closeup_margin_um",
      "roi_pictures.range.counterstain", "roi_pictures.range.marker",
      "roi_pictures.region_colours", "roi_pictures.by_group",
      "roi_pictures.group_column", "roi_pictures.real_group_names"]),
    ("atlas", "Atlas",
     "Which brain atlas the regions come from. Choose a built-in one or import your own.",
     ["atlas_source", "atlas_rebuild_plates", "atlas_pdf", "atlas_polygon_mirror",
      "atlas_region_groups.tuberal",
      "atlas_plate_set.dir", "atlas_figure_sections.two_sections"]),
    ("steps", "Optional steps",
     "Steps a study can do without. A step that is off is left out of Run all "
     "remaining and shows as Off in the stage lists. The first three change what is "
     "measured, so switching one puts the stages after it out of date; the others "
     "are checks that no count depends on.",
     ["steps.mask_artifacts", "steps.censor_clipped", "steps.propose_exclusions",
      "steps.contact_sheets", "steps.marker_identity", "steps.clipping_map",
      "steps.reagent_screen", "steps.tissue_outlines"]),
    ("qc", "Quality checks",
     "Warn-only checks. They flag outlines, regions or counts to look at again; "
     "nothing measured changes.",
     ["qc.roi_area.split_sides", "qc.roi_area.min_peer_animals",
      "qc.roi_area.robust_min_animals", "qc.roi_area.ratio_small_hi",
      "qc.roi_area.ratio_small_lo", "qc.roi_area.z_cut", "qc.roi_area.ratio_hi",
      "qc.roi_area.ratio_lo", "qc.roi_area.strong_hi", "qc.roi_area.strong_lo",
      "qc.roi_area.mad_floor_ln", "qc.roi_area.lr_ratio",
      "qc.merge.enabled", "qc.merge.area_factor", "qc.merge.solidity_min",
      "qc.merge.frac_flag",
      "count_check.crops_per_marker", "count_check.background_crops",
      "count_check.crop_um", "count_check.seed", "count_check.match_tol_frac",
      "count_check.accept.recall_min", "count_check.accept.precision_min",
      "count_check.accept.abs_log_bias_max"]),
    ("training", "Training data",
     "Checked tissue outlines saved as training examples for a model that finds, "
     "turns and places brain sections. Off unless you switch it on; sharing sends "
     "only what you choose, to a dataset nobody can delete from but its owner.",
     ["training.save_examples", "training.share_url", "training.contributor_code"]),
    ("curation", "Annotation",
     "What the Annotate screen counts your annotation against, and whether ROI "
     "annotation proposes ROIs from the atlas.",
     ["curation_coverage.sections_per_level", "roi_proposals.enabled"]),
    ("detection", "Nucleus detection",
     "How nuclei are found and counted inside your regions.",
     ["detection.nucleus_diameter_um", "detection.abercrombie.enabled",
      "detection.stardist.use_auto", "detection.stardist.prob_thresh",
      "detection.stardist.nms_thresh",
      "detection.threshold.mad_k", "detection.threshold.min_area_um2",
      "positivity.fp_target", "positivity.fp_min_nuclei"]),
]

#: The multiplier a marker not named in positivity.cut_k is cut at
#: (ls_overlay.CUT_K; not imported, since that module brings numpy).
CUT_K_DEFAULT = 3.0
#: Defaults (ls_config) that hash as unset when written out, for the same
#: reason as above.
SETTING_DEFAULTS = {"positivity.fp_target": 0.01, "positivity.fp_min_nuclei": 50}


def cut_k_rows(cfg):
    """[(label, k)] for Set up's read-only multiplier table: "*" first, then
    every marker of the study, then any marker the map names that the study
    does not have. Each k is the one ls_overlay.cut_k gives that marker."""
    table = ((cfg or {}).get("positivity") or {}).get("cut_k")
    table = table if isinstance(table, dict) else {}
    star = float(table.get("*", CUT_K_DEFAULT))
    import ls_channels                      # the layout decides where the names are
    markers = list(ls_channels.marker_names(cfg or {}))
    markers += [m for m in table if m != "*" and m not in markers]
    return [("every marker (*)", star)] + [(m, float(table.get(m, star))) for m in markers]


#: Sub-headings inside a card, shown before the key they name: (heading, one line).
SECTION_HEADINGS = {
    "curation_render.source": (
        "Annotation pictures",
        "How sharp the colour pictures in ROI annotation are, and where their pixels "
        "come from. Pictures already made keep their old look until the colour "
        "pictures run again with Redo."),
    "positivity.fp_target": (
        "Positivity cut",
        "The multiplier each marker's positivity cut is formed at is shown below; "
        "the negative reagent control check suggests one, and nothing changes it by itself."),
    "scene_render.out_dir": (
        "Scene pictures",
        "Where the pictures of every scene go, how sharp they are, where their "
        "pixels come from and how they are brightened."),
}

OTHER_SECTION = ("other", "Other settings",
                 "Settings not yet sorted into a card above.")

#: The settings Set up asks every study for. Everything else either has one right
#: answer the slide files give (pixel size, how files are named, the channels:
#: see autodetect.py), lives under the output folder by default, or is a method
#: choice with a sound default - and sits under "Show advanced settings". A
#: setting that is required and still empty is shown whatever this says, so
#: hiding never hides something Set up is waiting for.
BASIC = {
    "source_dir", "out_root",
    "slide_naming.pattern",
    "section_thickness_um",
    "atlas_source",
    # Beside the atlas, not under advanced: with Wullimann's one-sided outlines
    # it decides whether the curator numbers one hemisphere or both.
    "atlas_polygon_mirror",
    # Salmon only: pools the four tuberal nuclei as TN, in the curator and results.
    "atlas_region_groups.tuberal",
    # Every optional step: a switch nobody can see is not a switch.
    "steps.mask_artifacts", "steps.censor_clipped", "steps.propose_exclusions",
    "steps.contact_sheets", "steps.marker_identity", "steps.clipping_map",
    "steps.reagent_screen", "steps.tissue_outlines",
    # The one QC switch a person is likely to want; the thresholds are advanced.
    "qc.roi_area.split_sides",
    # The rendering colours: asked for as simple switches beside the pictures.
    "cell_detection_renderings.style.positive", "cell_detection_renderings.style.censored",
    "cell_detection_renderings.style.negative", "cell_detection_renderings.style.outside",
    "cell_detection_renderings.style.artifact", "cell_detection_renderings.style.off_tissue",
    "cell_detection_renderings.style.roi", "cell_detection_renderings.style.tissue",
    # ROI pictures for articles: tick boxes the owner asked to see (2026-12-04).
    "roi_pictures.channels.counterstain", "roi_pictures.channels.marker",
    "roi_pictures.mode", "roi_pictures.whole_section", "roi_pictures.roi_closeups",
    "roi_pictures.strip", "roi_pictures.scale_bar", "roi_pictures.labels",
    "roi_pictures.tissue", "roi_pictures.line_um", "roi_pictures.closeup_margin_um",
    "roi_pictures.range.counterstain", "roi_pictures.range.marker",
    "roi_pictures.region_colours", "roi_pictures.by_group",
    "roi_pictures.group_column", "roi_pictures.real_group_names",
}


def is_basic(path):
    return path in BASIC


def setting_sections(fields, advanced=True, empty=()):
    """[(sid, title, intro, [Key])] for the given dialog fields; unsorted keys go last.

    A key added to ls_config.SPEC appears in Set up without anyone editing this
    file: it lands in Other settings until it is placed.

    With `advanced` False only the BASIC settings are offered, plus any key named
    in `empty` (required ones with no value yet); a card left with nothing to
    show is left out.
    """
    by_path = {k.path: k for k in fields}
    placed, out = set(), []
    for sid, title, intro, paths in SETTING_SECTIONS:
        keys = [by_path[p] for p in paths if p in by_path]
        placed.update(k.path for k in keys)
        if not advanced:
            keys = [k for k in keys if is_basic(k.path) or k.path in empty]
        if keys:  # a card whose settings this ls_config does not have yet stays hidden
            out.append((sid, title, intro, keys))
    rest = [k for k in fields if k.path not in placed]
    if not advanced:
        rest = [k for k in rest if k.path in empty]
    if rest:
        out.append(OTHER_SECTION + (rest,))
    return out


# ---------------------------------------------------------------------------
# The study, as the screens need it
# ---------------------------------------------------------------------------

class Study:
    """What the screens ask about the open study, resolved once per refresh."""

    def __init__(self, out_root, names=None, cfg=None):
        self.out_root = out_root or ""
        self.names = names
        self.cfg = cfg or {}

    @property
    def markers(self):
        return list(getattr(self.names, "markers", None) or [])

    @property
    def layout(self):
        return getattr(self.names, "layout", None)

    @property
    def atlas_source(self):
        return self.cfg.get("atlas_source") or "salmon"

    @property
    def export_root(self):
        return self.cfg.get("export_dir") or os.path.join(self.out_root, "exports")

    @property
    def backup_root(self):
        """Where curator exports were saved on this computer instead, or None."""
        try:
            import ls_config as LC
            return LC.backup_dir(self.cfg)
        except Exception:                                   # noqa: BLE001
            return None

    def marker_label(self, i):
        """The name a person knows marker i by: its confirmed antibody, else the dye."""
        ms = self.markers
        if i >= len(ms):
            return f"marker {i + 1}"
        ident = self.cfg.get("marker_identity") or {}
        name = ident.get(ms[i]) if isinstance(ident, dict) else None
        return name if isinstance(name, str) and name else ms[i]

    def words(self, text):
        return (text or "").replace("{m0}", self.marker_label(0)).replace(
            "{m1}", self.marker_label(1))


def split_title(title):
    """("04a", "Reformat PCNA sections") from the table's "04a  Reformat ..."."""
    if "  " in title:
        code, rest = title.split("  ", 1)
        return code.strip(), rest.strip()
    return "", title.strip()


#: The names the step screens use where the stage table's is the pipeline's own
#: shorthand (self-test, reformat, censor). The table's name stays what the log,
#: the guide and All stages say, so `technical=True` gives it back.
BASIC_TITLES = {
    "verify": "Check every slide file is complete",
    "czi_selftest": "Check the slide files for faults",
    "reformat_pcna": "Standard image of every PCNA section",
    "censor_pcna": "Leave out over-bright pixels - PCNA",
    "reformat_pcna_final": "Final PCNA images, cleaned",
    "censor_perk": "Leave out over-bright pixels - pERK",
    "reformat_perk_final": "Final pERK images, cleaned",
    "roi_geometry_verify": "Check the regions land back on the slides",
    "build_results": "Build results: datasets, spreadsheets"
                     + (", figures" if S.R_FIGURES else ""),
    "refresh_loop": "Refresh datasets%s hourly" % _AND_FIGURES,
}


def display_title(stage, study=None, technical=False):
    """The stage's name without its script number, in this study's marker names.

    The table spells the first study's markers out (pERK is the first marker, PCNA the
    second); a study with other markers sees its own. Plain words from
    BASIC_TITLES unless `technical`, which is the advanced view's name.
    """
    _code, name = split_title(stage.title)
    if not technical:
        name = BASIC_TITLES.get(stage.sid, name)
    if study is not None and study.markers:
        # With one marker the "PCNA" stages that still run work on that marker:
        # there is no marker 2 to name.
        second = "{m0}" if len(study.markers) == 1 and applies(stage, study)[0] else "{m1}"
        name = name.replace("pERK", "{m0}").replace("PCNA", second)
        name = study.words(name)
    return name


def log_title(stage, study=None):
    """The stage's heading in the run log: its script number and its technical
    name, in this study's marker names. The stage table spells the first study's markers
    out, so a pERK-only study's log said "04a  Reformat PCNA sections"."""
    code, _name = split_title(stage.title)
    name = display_title(stage, study, technical=True)
    return f"{code}  {name}" if code else name


#: Second-marker stages that, in a one-marker study, write exactly what their
#: first-marker twin writes: there is one pass, so both are unsuffixed. Run,
#: they only repeat the twin's work (and the twin then overwrites theirs).
ONE_MARKER_TWINS = {"artifact_pcna": "artifact_perk",
                    "reformat_pcna_final": "reformat_perk_final"}


def sampling_sheet(study):
    """The sampling workbook 06b would read, or "" when there is none on disk.

    Treatment groups and the sheet are optional: without one 06b has nothing to
    join (it stops with "no workbook"), while 06c, 06d and 06e build the results
    with the treatment left blank. So 06b is Not used rather than a step Results
    can never finish. Same file _extra_inputs fingerprints.
    """
    if not study.cfg:
        return ""
    import ls_sampling as SAMPLING
    opts = (((study.cfg.get("project") or {}).get("stage_options") or {})
            .get("join_sampling"))
    book = SAMPLING.workbook_path(study.cfg, opts)
    return book if book and os.path.isfile(book) else ""


#: Stages that compare markers with each other, and how many they need. Their
#: argv names no `{markerN}` token, so marker_slots cannot see it: 00c reads
#: every marker channel and makes NO CALL unless there are exactly two, and on
#: a one-marker study it fails ("no sections could be analysed") instead.
MARKERS_COMPARED = {"channel_identity": 2}


def plain(stage, study=None):
    text = PLAIN.get(stage.sid) or stage.blurb
    if stage.sid == "detection_overlays":
        text = overlay_words(text, study.cfg if study is not None else None)
    return study.words(text) if study is not None else text


def overlay_words(text, cfg):
    """06i's plain words with the study's own rendering colours named: the
    defaults are written into PLAIN; a study that changed one gets its own."""
    st = overlay_style(cfg)
    for k, phrase in (("positive", "Magenta fill"), ("negative", "Cyan outline"),
                      ("roi", "a thin white line"), ("tissue", "a green line")):
        if st[k] == OVERLAY_DEFAULTS[k]:
            continue
        word = "hidden" if st[k] == "off" else colour_word(st[k])
        if phrase.startswith("a "):
            new = "not drawn" if st[k] == "off" else f"a thin {word} line" if k == "roi" \
                else f"a {word} line"
        else:
            shape = phrase.split(" ", 1)[1]
            new = f"A {shape} (hidden here)" if st[k] == "off" else f"{word.capitalize()} {shape}"
        text = text.replace(phrase, new)
    return text


def step_off(stage, study):
    """The optional step that switches this stage off in this study, or None."""
    name = ST.BY_STAGE.get(stage.sid)
    if name is None or study is None:
        return None
    return None if ST.enabled(study.cfg, name, study.out_root) else name


def steps_to_ask(study):
    """The optional steps an older study must be asked about, as [name].

    The three that change what is measured, where the study's file is silent
    and the step is on only because the study already ran it (ls_steps). Empty
    once each has an answer written, so the question is put once.
    """
    if study is None or not ST.reachable(study.out_root):
        return []
    return [n for n in ST.MEASURED if ST.kept_from_before(study.cfg, n, study.out_root)]


def steps_to_write(study, answer=None):
    """{step: on} to write into a study whose file does not say - the older-study rewrite.

    Every optional step the file is silent about is written as the study stands
    (ls_steps): a check it never switched, on; one of the measured three it
    never ran, off. The ones it DID run (steps_to_ask) take the person's
    `answer` ({step: keep on}), and are left unwritten while there is none -
    "ask me later" - so they stay on, from their files, and are asked again.

    Nothing here changes what an untouched study does: each value written is
    the one ls_steps already answered. Only an answer of "off" changes it. And
    only the `steps` block is added: an older version of the app reads the
    file as before, ignores the block and runs every step.
    """
    # An output folder that cannot be reached (an unplugged or network drive, a
    # study file copied to another computer) says nothing about what the study
    # ran: writing from it would switch off for good every step it did run.
    if study is None or not ST.reachable(study.out_root):
        return {}
    ask = set(steps_to_ask(study))
    out = {}
    for name in ST.STEPS:
        if ST.explicit(study.cfg, name) is not None:
            continue
        if name in ask:
            if answer and name in answer:
                out[name] = bool(answer[name])
        else:
            out[name] = ST.enabled(study.cfg, name, study.out_root)
    return out


def auto_steps(study):
    """[(stage title, why)] for the stages this study leaves out by its own shape.

    Its layout, its markers, its atlas, its sampling sheet: nothing to switch,
    but Set up > Optional steps lists them so every stage that is not running
    has its reason in one place. Not the switched-off ones (they have a switch)
    nor the hidden or by-hand stages.
    """
    out = []
    for st in S.STAGES:
        if st.sid in HIDDEN or st.sid in BY_HAND or st.sid in ST.BY_STAGE:
            continue
        ok, why = applies(st, study)
        if not ok:
            out.append((display_title(st, study), why))
    return out


def applies(stage, study):
    """(True, "") or (False, why) - whether this study uses the stage at all."""
    off = step_off(stage, study)
    if off:
        return False, ("Switched off for this study. Turn on \"%s\" in Set up > "
                       "Optional steps to use it." % ST.label(off))
    if study is not None and study.layout and not stage.applies(study.layout):
        return False, f"Not part of this study: it is for {' and '.join(stage.layouts)} " \
                      f"acquisition, and this study is {study.layout}."
    if (stage.sid in TRAINING_ONLY and study is not None
            and not ((study.cfg or {}).get("training") or {}).get("save_examples")):
        return False, ("Off: training examples are not saved in this study. Turn on "
                       "Set up > Training data > Save training examples to use it.")
    if study is not None:
        for source, ids in ATLAS_ONLY.items():
            if stage.sid in ids and study.atlas_source != source:
                return False, f"Not used with the {study.atlas_source} atlas."
        if stage.sid in ATLAS_BUILD and plates_ship(study):
            return False, ("Not needed: this atlas's plates come ready-made with the app. "
                           "Turn on Set up > Atlas > Rebuild atlas plates to make them again.")
        if stage.sid == "join_sampling" and not sampling_sheet(study):
            return False, ("Not used in this study: no sampling sheet is loaded, so the "
                           "results are built without treatment groups. Load one in "
                           "Set up > Slides to join the groups.")
        need = marker_slots(stage)
        if study.markers and need > len(study.markers):
            n = len(study.markers)
            return False, (f"Not used in this study: it is for marker {need}, and this "
                           f"study has {'one marker' if n == 1 else f'{n} markers'}.")
        least = MARKERS_COMPARED.get(stage.sid)
        if least and study.markers and len(study.markers) < least:
            n = len(study.markers)
            return False, ("Not used in this study: it tells %d markers apart, and this "
                           "study has %s." % (least, "one marker" if n == 1 else f"{n} markers"))
        twin = ONE_MARKER_TWINS.get(stage.sid)
        if twin and len(study.markers) == 1:
            return False, ("Not used in this study: with one marker, \"%s\" does the "
                           "same work." % split_title(S.BY_ID[twin].title)[1]
                           .replace("pERK", study.markers[0]))
    return True, ""


def marker_slots(stage):
    """How many markers the stage needs the study to declare: 1 + its highest index.

    Read from the `{markerN}` tokens in its argv and the markers its outputs
    belong to. A stage written for the second marker run in a one-marker study
    would reach its script as a literal `--marker {marker1}` (fill_markers
    leaves a token past the end as written), which argparse rejects with
    status 2 before the stage does anything.
    """
    idx = [int(m) for a in stage.argv for m in S.MARKER_TOKEN.findall(a)]
    idx += [e.marker for e in stage.outputs
            if isinstance(e, S.Art) and e.marker is not None]
    return max(idx) + 1 if idx else 0


#: 05a's copy of the export it read, `reformatted/roi_regions_used_<marker>.csv`
#: (its record of where the boxes came from). The name matches roi_regions*.csv
#: and the copy is written after the export, so it is always the newest match -
#: and it is not an export: no roi_plates sits beside it, so taking it would
#: lose every exclusion. Same name 05a's find_regions_csv skips.
USED_COPY = re.compile(r"roi_regions_used_[^.]+\.csv\Z")


def _exports(sid, study):
    """Every export of curator `sid` on disk, 05a's used copies left out."""
    found = []
    for pat in DECISION_FILES.get(sid, ()):
        if pat.startswith("{export}"):
            full = os.path.join(study.export_root, pat[len("{export}/"):])
        elif pat.startswith("{backup}"):
            if not study.backup_root:
                continue
            full = os.path.join(study.backup_root, pat[len("{backup}/"):])
        else:
            full = os.path.join(study.out_root, pat)
        found += [p for p in glob.glob(full) if not USED_COPY.match(os.path.basename(p))]
    return found


def decided(sid, study):
    """True when the curator `sid` has an export the next stages can read."""
    if not DECISION_FILES.get(sid):
        return True
    return bool(_exports(sid, study))


def decision_file(sid, study):
    """The newest export for curator `sid`, or None."""
    found = _exports(sid, study)
    return max(found, key=os.path.getmtime) if found else None


_ROWS = {}


def _rows(path):
    """The rows of a small CSV as lists, or None when there is no file.

    Kept per (size, mtime), like _content's hashes: the status asks on every
    refresh, and the files here (the worklist, an export, 05c's done log) are a
    row per section, not per nucleus.
    """
    try:
        info = os.stat(path)
    except OSError:
        return None
    stamp = (info.st_size, info.st_mtime_ns)
    hit = _ROWS.get(path)
    if hit and hit[0] == stamp:
        return hit[1]
    import csv
    try:
        with open(path, newline="", encoding="utf-8") as fh:
            rows = list(csv.reader(fh))
    except (OSError, UnicodeDecodeError, csv.Error):
        return None
    _ROWS[path] = (stamp, rows)
    return rows


def _column(path, name, where=None):
    """The set of `name` values in a CSV with a header (rows passing `where`), or None."""
    rows = _rows(path)
    if not rows or name not in rows[0]:
        return None
    head = rows[0]
    i = head.index(name)
    return {r[i] for r in rows[1:] if len(r) > i and r[i]
            and (where is None or where(dict(zip(head, r))))}


def _first(stage_id, artifact, study):
    """The path of a stage's `artifact` output for marker 0 that exists, or None."""
    for e in S.BY_ID[stage_id].outputs:
        if isinstance(e, S.Art) and e.artifact == artifact:
            # Marker 0's own, even from an output any marker satisfies.
            mine = S.Art(artifact, 0).resolve(study.names)[1]
            return next((p for p in mine if os.path.exists(p)), None)
    return None


def export_markers(study):
    """The indices of the markers the newest ROI export holds rows for.

    What 05a places, read the way it reads it: each row's own `marker`, and an
    export naming none (one from before the curator stamped it) is taken whole
    as the first marker's. A marker the study does not declare is one 05a
    refuses, so it is not asked after. No export: every marker with boxes,
    since there is nothing to say which should have them.
    """
    regions = decision_file("roi_curator", study)
    if not regions:
        return [i for i, m in enumerate(study.markers)
                if any(os.path.exists(p) for p in
                       S.Art("roi_boxes", i).resolve(study.names)[1])]
    named = {m.strip() for m in (_column(regions, "marker") or ())} - {""}
    if not named:
        return [0] if study.markers else []
    return [i for i, m in enumerate(study.markers) if m in named]


def second_pass(study):
    """The index of the marker curated as a pass of its own, or None.

    Under `paired` the second marker's scans are separate physical sections
    with their own uids, curated independently in the same ROI curator page
    (04l: "nothing about a pERK section reaches its PCNA partner"), so its
    curation is work of its own. Under `multiplex` one scan carries every
    marker and one curation covers them all.
    """
    if study.layout == "paired" and len(study.markers) > 1:
        return 1
    return None


def _queue(study, marker=0):
    """{scene uid: animal} of the sections pass `marker` curates, or None.

    The first marker's is 04n's worklist, the order the curator opens it in.
    The second marker's is every section of its reformat index: 04l offers it
    on its full set, since the worklist is keyed on the first marker's uids.
    """
    if marker == 0:
        path = os.path.join(study.out_root, "reformatted", "roi_worklist.csv")
        uid, keep = "scene_uid", None
    else:
        if marker != second_pass(study):
            return None
        path = study.names.path("index", study.markers[marker])
        uid, keep = "id", (lambda r: r.get("kind") == "section")
    rows = _rows(path)
    if not rows or uid not in rows[0]:
        return None
    head = rows[0]
    out = {}
    for r in rows[1:]:
        d = dict(zip(head, r))
        if d.get(uid) and (keep is None or keep(d)):
            out[d[uid]] = d.get("animal", "")
    return out or None


def _exported(study):
    """({curated uid: plate id}, {excluded uid}) from the newest ROI export.

    Curated is a region in roi_regions; excluded is excluded=1 in the
    roi_plates.csv beside it, as 05a reads it. The plate is the one roi_plates
    says the section was placed on. Both markers are in every export, and
    their uids never collide (04l), so the caller's uids pick its own marker.
    """
    regions = decision_file("roi_curator", study)
    if not regions:
        return {}, set()
    plates = os.path.join(os.path.dirname(regions),
                          os.path.basename(regions).replace("roi_regions", "roi_plates"))
    level, excluded = {}, set()
    rows = _rows(plates) or []
    head = rows[0] if rows else []
    for r in rows[1:]:
        d = dict(zip(head, r))
        if d.get("excluded") == "1":
            excluded.add(d.get("scene_uid"))
        else:
            level[d.get("scene_uid")] = d.get("plate_id", "")
    curated = {u: level.get(u, "") for u in (_column(regions, "scene_uid") or ())}
    return curated, excluded


def curated_sections(study, marker=0):
    """(sections decided, sections to curate) for one ROI curator pass, or None.

    Decided is curated or excluded in the curator (_exported). None when there
    is nothing to count against (no worklist from 04n, or for the second
    marker no reformat index or no second pass): then the export alone is all
    there is to go on.
    """
    queue = _queue(study, marker)
    if not queue:
        return None
    curated, excluded = _exported(study)
    return len(queue.keys() & (curated.keys() | excluded)), len(queue)


def curation_passes(study):
    """[(marker index, (decided, total))] for every ROI curator pass that can be counted."""
    out = []
    for m in (0, second_pass(study)):
        count = curated_sections(study, m) if m is not None else None
        if count is not None:
            out.append((m, count))
    return out


def coverage_target(study):
    """Set up's target of curated sections per animal and level (default 1)."""
    value = (study.cfg.get("curation_coverage") or {}).get("sections_per_level")
    return value if isinstance(value, int) and value >= 1 else 1


def _level_key(level):
    # plate_9 before plate_10: the plates' own numbers, not their spelling.
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", level)]


def coverage(study, marker=0):
    """Curated sections per animal and brain level for one pass, or None.

    {"animals": [...], "levels": [...], "counts": {(animal, level): n},
     "target": n, "under": [(animal, level)] below target}. The animals are
    every animal in the pass's queue, curated or not, so one with nothing yet
    shows as a row of gaps. The levels are the plates curated sections were
    placed on: what is still uncurated has no level yet, so a level no animal
    has reached is not listed. Excluded sections are decisions, but not
    coverage: nothing is measured on them.
    """
    queue = _queue(study, marker)
    if not queue:
        return None
    curated, _excluded = _exported(study)
    counts = {}
    for uid, level in curated.items():
        if uid in queue and level:
            key = (queue[uid], level)
            counts[key] = counts.get(key, 0) + 1
    animals = sorted(set(queue.values()), key=_level_key)
    levels = sorted({lv for _a, lv in counts}, key=_level_key)
    target = coverage_target(study)
    under = [(a, lv) for a in animals for lv in levels if counts.get((a, lv), 0) < target]
    return {"animals": animals, "levels": levels, "counts": counts,
            "target": target, "under": under}


def curator_finished(sid, study):
    """True when curator `sid` is exported and, for the ROI curator, every
    section of every pass (the second marker's too, under `paired`) is curated
    or excluded."""
    if not (decided(sid, study) and S.BY_ID[sid].done(study.out_root, study.names)):
        return False
    if sid != "roi_curator":
        return True
    return all(n >= m for _i, (n, m) in curation_passes(study))


def incomplete(stage, study):
    """'640 of 1,980 sections' when a stage's outputs exist but cover only part
    of what it measures, else None.

    Any stage whose newest recorded run failed is incomplete too, outputs or
    not: some outputs are written by another stage as well (01 writes 01k's
    saturation table and mask folder), so a stage that refused the study read
    as done and Run all remaining went on past it.

    By section, only 05c today: roi_nuclei.csv exists after its first section, and it resumes
    by section. Measured is what its done log (05c DONE_LOG) holds for marker 0,
    the marker the app runs it for; the total is the sections of 05a's boxes,
    the curated sections it will measure. A log with no `marker,*` line predates
    the log, and 05c trusts such rows, so nothing is counted against them.
    """
    if stage.sid != "detect":
        # Full runs only. A `--limit` trial writes beside the real outputs
        # (.trialN), so whether it passed says nothing about them - and a
        # passing trial after a failed full run used to clear "its last run
        # failed", leaving the partial table the full run wrote reading as
        # done.
        rec = last_run((study.cfg or {}).get("project"), stage.sid, full_only=True)
        if (rec is not None and not rec.get("ok")
                and stage.done(study.out_root, study.names)):
            return "its last run failed"
        return None
    if not study.markers or not stage.done(study.out_root, study.names):
        return None
    boxes = _first("roi_geometry", "roi_boxes", study)
    want = _column(boxes, "scene_uid") if boxes else None
    log = _rows(os.path.join(study.out_root, "results", "roi_nuclei_sections_done.csv"))
    if not want or log is None:
        return None
    mine = {r[1] for r in log if len(r) >= 2 and r[0] == study.markers[0]}
    if "*" not in mine:
        return None
    done_ = len(want & mine)
    return None if done_ >= len(want) else "%s of %s sections" % (
        format(done_, ","), format(len(want), ","))


def state(stage, study, running=None):
    """One word for a stage's status on screen.

    running / failed   from this session
    notused            this study does not use it
    manual             the app cannot run it here (cli_only)
    done / todo        from the output folder
    outdated           done, but made from something that has changed since
    todo               also when its outputs cover only part of the job (incomplete)
    """
    running = running or {}
    if running.get(stage.sid) in ("running", "failed", "queued"):
        return running[stage.sid]
    ok, _why = applies(stage, study)
    if not ok:
        # "off" is a choice somebody can change in Set up; "notused" is a fact
        # about the study (its layout, its markers, its atlas).
        return "off" if step_off(stage, study) else "notused"
    if stage.cli_reason():
        return "manual"
    if not stage.done(study.out_root, study.names):
        return "todo"
    if outdated(stage, study):
        return "outdated"
    return "todo" if incomplete(stage, study) else "done"


#: Prepare's parts Apply cuts runs again after 04y: everything that works one
#: section at a time from the slide pictures on. Reading the slides (and
#: measuring saturation) is not among them - 04y writes the halves' rows and
#: pictures from the parent's, with no CZI read - nor is building the atlas.
SPLIT_PARTS = ("Make the section images", "Final images", "Get ready for ROI annotation")


def split_chain(study):
    """The stages Apply cuts runs, in order: 04y, then pairing (a paired study)
    and the Prepare parts in SPLIT_PARTS that this study uses, then the ROI
    curator page and the tissue outlines, so the halves are sections of their own."""
    ids = ["pair"] + [sid for heading, _t, part in PREPARE.visible_parts()
                      if heading in SPLIT_PARTS for sid in part]
    ids += ["roi_curator", "tissue_outlines"]
    out = ["split_scenes"]
    for sid in ids:
        st = S.BY_ID.get(sid)
        if st is None or sid in out or st.cli_reason():
            continue
        if applies(st, study)[0]:
            out.append(sid)
    return out


def cuts_pending(out_root):
    """Whether the ROI curator holds a cut or a join 04y has not made yet."""
    try:
        return SPLIT.pending(out_root)
    except Exception:                                  # noqa: BLE001
        return False


def auto_cuts(out_root, seen):
    """(run now?, what was seen) for a cut just confirmed in the ROI curator.

    The curate screen calls this each time the page saves the cuts key. It says
    run when there is a cut asked for that 04y has neither made nor refused and
    that was not already seen, so the halves arrive without a press of Apply
    cuts. A refused cut, a join and the same asks saved again wait for the button.
    """
    try:
        rec = SPLIT.load(out_root)
        made, refused = SPLIT.cuts(rec), rec.get("refused") or {}
        want = {}
        for parent, a in sorted(SPLIT.read_asks(out_root).items()):
            if (a or {}).get("ask") != "cut" or parent in refused:
                continue
            clicks = SPLIT._clicks(a)
            if (made.get(parent) or {}).get("clicks") != clicks:
                want[parent] = clicks
    except Exception:                                  # noqa: BLE001
        return False, seen
    key = json.dumps(want, sort_keys=True) if want else None
    return bool(want) and key != seen, key


def screen_stages(screen_sid, include_curator_pages=True):
    """The stage ids Run all remaining works through on a screen: its own, and on
    Prepare the curator pages too (see run_plan)."""
    wanted = set(SCREENS[screen_sid].stage_ids())
    if include_curator_pages and screen_sid == "prepare":
        wanted |= {st.sid for st in S.STAGES if st.curator and st.sid not in HIDDEN}
    return wanted


def run_plan(screen_sid, study, include_curator_pages=True):
    """(stages to run, in order; {stage id: what it waits for}) for Run all remaining.

    A stage is planned when it is used by this study, the app can run it, its
    outputs are missing or out of date, and everything it needs is done (and
    current) or planned ahead of it. A stage that needs a curator you have not exported yet is held, along
    with everything behind it, and named in the second value so the screen can
    say what it is waiting for. Prepare also builds the curator PAGES whose
    inputs are ready, because building a page is automatic - only using it is
    yours.
    """
    wanted = screen_stages(screen_sid, include_curator_pages)
    plan, held, planned = [], {}, set()
    for st in S.STAGES:
        if st.sid not in wanted or st.sid in HIDDEN or st.sid in BY_HAND | COVERED:
            continue
        # Unblinding is always a person's decision, made with its own Run and a
        # confirmation. No stage needs it, so leaving it out holds nothing back.
        if st.unblinds:
            continue
        ok, _ = applies(st, study)
        if not ok or st.cli_reason():
            continue
        if (st.done(study.out_root, study.names) and not outdated(st, study)
                and not incomplete(st, study)):
            continue
        waits = waits_for(st, study, planned, held)
        if waits:
            held[st.sid] = waits
            continue
        plan.append(st.sid)
        planned.add(st.sid)
    return plan, held


def waits_for(st, study, planned=(), held=None):
    """The stage id `st` waits for, or None: run_plan's hold, for one stage.

    A need waits when it is a curator whose decisions are not exported yet, or
    when it is not done, out of date or only partly done and not `planned`
    ahead of `st`. A need held itself (`held`, run_plan's {id: what it waits
    for}) passes its wait on. Needs this study does not use never hold.
    """
    held = held or {}
    for need in st.needs:
        n = S.BY_ID.get(need)
        if n is None:
            continue
        if need in held:
            return held[need]
        n_ok, _ = applies(n, study)
        if not n_ok:
            # A step switched off still stands in the run order: what it waited
            # for, the stage behind it waits for (04f off, the final reformat
            # still follows the first one). A stage the study's shape leaves
            # out holds nothing, as before.
            if step_off(n, study):
                through = waits_for(n, study, planned, held)
                if through:
                    return through
            continue
        if n.operator and not decided(need, study):
            return need
        # An out-of-date need this plan does not run (05c where StarDist is
        # missing) holds what is made from it, as a missing one does.
        if need not in planned and (not n.done(study.out_root, study.names)
                                    or outdated(n, study) or incomplete(n, study)):
            return need
    return None


def waiting_words(need, study):
    """What a held stage says it is waiting on: your export, or a stage to finish."""
    n = S.BY_ID.get(need)
    if n is not None and n.operator:
        if need == "roi_curator":
            return "Waiting for your ROI export"
        return f"Waiting for your export from {display_title(n, study)}"
    if need == "detect":
        return "Needs detection to finish first"
    return (f"Needs {display_title(n, study)} to finish first" if n is not None
            else "Waiting for an earlier stage")


def progress(screen_sid, study):
    """(done, total) over the stages of a screen that this study uses and the app runs.

    Over the same stages as run_plan, so Prepare's count includes the curator
    pages it builds: counted apart, "0 of 20 stages" sat beside "21 stages left
    to run". A page counts once it is built; the export is Curate's to count.
    """
    done = total = 0
    own = set(SCREENS[screen_sid].stage_ids())
    for sid in screen_stages(screen_sid):
        st = S.BY_ID[sid]
        if sid in BY_HAND or not applies(st, study)[0] or st.cli_reason():
            continue
        total += 1
        if st.operator and sid in own:
            done += decided(sid, study) and st.done(study.out_root, study.names)
        else:
            done += (st.done(study.out_root, study.names) and not outdated(st, study)
                     and not incomplete(st, study))
    return done, total


def _curate_by_section(study):
    """True when Curate's progress is the ROI curator's sections: every other
    curator is finished and there is a worklist to count against."""
    sids = required_curators(study)
    return ("roi_curator" in sids and curated_sections(study) is not None
            and all(curator_finished(s, study) for s in sids if s != "roi_curator"))


def step_progress(screen_sid, study):
    """(done, total) for a step, as the step list and Project show it.

    Curate counts curators exported rather than stages: building a curator's
    page is Prepare's work, and what Curate asks of you is the export. Once only
    the ROI curator is left, it counts sections against the worklist instead:
    an export of five sections is an export, and it is not the curation done.
    Under `paired` the second marker's own pass is added in (second_pass).
    """
    if screen_sid == "curate":
        if _curate_by_section(study):
            counts = [c for _m, c in curation_passes(study)]
            return sum(n for n, _m in counts), sum(m for _n, m in counts)
        sids = required_curators(study)
        done = sum(1 for sid in sids
                   if decided(sid, study) and S.BY_ID[sid].done(study.out_root, study.names))
        return done, len(sids)
    return progress(screen_sid, study)


#: Set up's first tab, which holds no settings of its own: what it still needs
#: is said as whole phrases (slides_left), not as settings with no value.
SLIDES_CARD = "Slides"

#: The names a marker has before anyone has named it: the template's Marker1,
#: the Channel2 a header read gives a channel with no name, marker_label's
#: "marker 1". Any of these in a workbook or a folder name is a marker nobody
#: will recognise later.
_PLACEHOLDER_MARKER = re.compile(r"^(marker|channel)\s*\d*$", re.IGNORECASE)


def slides_left(cfg, read, files):
    """What the Slides card still needs, as plain phrases; [] when it is done.

    A folder being set is not the card being done. A file whose name the rule
    misses is invisible to every stage, and a marker still called Marker1 ends
    up as Marker1 in every output, so Set up said Done over both. `read` is
    whether this folder's headers were read (by New study, Read settings from
    the slides, or Prepare's manifest); `files` the slide file names in it.
    """
    import ls_channels as CH
    import naming_build as B
    if not cfg.get("source_dir"):
        return ["choose the slides folder"]
    out = []
    if not read:
        out.append("read the slides (Read settings from the slides)")
    naming = cfg.get("slide_naming") or {}
    if naming.get("pattern") and files:
        failed = B.preview(files, naming["pattern"],
                           bool(naming.get("case_insensitive")))["failed"]
        if failed:
            out.append("%d file name%s fit the rule (Slide file names)"
                       % (failed, "s don't" if failed != 1 else " doesn't"))
    ident = cfg.get("marker_identity")
    ident = ident if isinstance(ident, dict) else {}
    markers = CH.marker_names(cfg)
    labels = [ident.get(m) if isinstance(ident.get(m), str) and ident.get(m) else m
              for m in markers]
    if not labels or any(_PLACEHOLDER_MARKER.match(str(n).strip()) for n in labels):
        out.append("name the markers (Microscope and channels > Channels and markers...)")
    return out


def progress_words(screen_sid, done, total, study=None):
    """'5 of 6 cards', '10 of 19 stages', '0 of 1 exported', or 'Done'.

    With `study`, Curate's count is said in sections when step_progress counted
    sections: '640 of 1,980 sections curated'.
    """
    if not total:
        return "Nothing to do"
    if done >= total:
        return "Done"
    if screen_sid == "curate" and study is not None and _curate_by_section(study):
        return f"{done:,} of {total:,} sections annotated"
    unit = {"setup": "cards", "curate": "exported"}.get(screen_sid, "stages")
    return f"{done} of {total} {unit}"


#: Curate tabs that are checks, not decisions the pipeline waits on: shown
#: once their page is built, and never counted in Curate's progress or named
#: as the next thing to do.
OPTIONAL_CURATORS = ("count_check",)


def curators(study):
    """The Curate tabs this study uses, in order."""
    return ([sid for sid in ("atlas_reframe", "roi_curator")
             if applies(S.BY_ID[sid], study)[0]]
            + [sid for sid in OPTIONAL_CURATORS
               if applies(S.BY_ID[sid], study)[0] and study is not None
               and os.path.exists(os.path.join(study.out_root, S.BY_ID[sid].curator))])


def required_curators(study):
    """curators(study) without the optional checks: what Curate's progress counts."""
    return [sid for sid in curators(study) if sid not in OPTIONAL_CURATORS]


#: Stages that finish successfully with some items left undone, and the line in
#: their output that says how many. 01l skips a scene that does not fit in free
#: memory (or whose CZI is missing) and carries on, so its exit code alone
#: would read as a full run.
SHORTFALL = {
    "scene_renders": (re.compile(r"^\s*(\d+) not drawn:", re.M), "scene", "not drawn"),
    # 06i: a section whose outlines do not agree with 06a's counts is not drawn.
    "detection_overlays": (re.compile(r"^\s*(\d+) not drawn:", re.M), "scene", "not drawn"),
    # 06l: a section with no saved outlines, or whose outlines disagree with
    # roi_nuclei.csv, has no features; the run still finishes.
    "nucleus_features": (re.compile(r"^\s*(\d+) section\(s\) not done", re.M),
                         "section", "not done"),
    # Not 04o (rgb_perk / rgb_pcna): a kept section it cannot build fails the
    # run ("!! N ... NOT BUILT"), so its "N not built:" list never ends a
    # finished run; an excluded section with no composite is not a shortfall
    # (04a --render-excluded's rule, also not listed here).
}


#: More for a stage's (i) card than its PLAIN words: a function of the study's
#: config giving ready HTML, shown under them. For the stages whose output
#: people look at closely, where the row's one or two sentences cannot say
#: what they are looking at.
_SW = "<span style='color:{c};font-weight:700'>&#9632;</span>&nbsp;"

#: The rendering colours (ls_overlay.DEFAULT_STYLE; not imported, since that
#: module brings numpy) and the names the help gives them.
OVERLAY_DEFAULTS = {"positive": "#ff00ff", "censored": "#ffffff", "negative": "#00ffff",
                    "outside": "#ffff00", "artifact": "#ff8000", "off_tissue": "#4080ff",
                    "roi": "#ffffff", "tissue": "#00ff00"}
_COLOUR_WORDS = {"#ff00ff": "magenta", "#ffffff": "white", "#00ffff": "cyan",
                 "#ffff00": "yellow", "#ff8000": "orange", "#4080ff": "blue",
                 "#00ff00": "green", "#ff0000": "red", "#0000ff": "blue",
                 "#000000": "black"}


def overlay_style(cfg):
    """{element: "#rrggbb" or "off"} as this study draws its overlays."""
    got = (((cfg or {}).get("cell_detection_renderings") or {}).get("style") or {})
    out = {}
    for k, d in OVERLAY_DEFAULTS.items():
        v = str(got.get(k) or d).strip().lower()
        out[k] = v if v == "off" or re.fullmatch(r"#[0-9a-f]{6}", v) else d
    return out


def colour_word(hexcode):
    return _COLOUR_WORDS.get(hexcode, hexcode)


def _overlay_more(cfg):
    st = overlay_style(cfg)

    def row(k, shape, meaning, swatch=None):
        if st[k] == "off":
            return (f"<tr><td style='color:#888'>(hidden)</td><td style='color:#888'>"
                    f"{meaning}</td></tr>")
        c = swatch or st[k]
        return (f"<tr><td>{_SW.format(c=c)}{colour_word(st[k])} {shape}</td>"
                f"<td>{meaning}</td></tr>")
    pos = colour_word(st["positive"]) if st["positive"] != "off" else "positive-colour"
    rows = "".join([
        row("positive", "fill and outline",
            "positive: a counted nucleus whose median marker signal is above the "
            "section's positivity cut"),
        row("censored", f"outline, {pos} fill",
            "positive because it has clipped (saturated) marker pixels, whatever its "
            "signal"),
        row("negative", "outline",
            "negative: a counted nucleus whose median marker signal is at or below the cut"),
        row("outside", "outline", "in the picture but outside the ROI: not counted in it"),
        row("artifact", "outline", "on an artifact: not counted"),
        row("off_tissue", "outline", "off the tissue: not counted"),
        row("roi", "thin line", "the ROI (or background disc) you placed"),
        row("tissue", "line", "the edge of the tissue: the outline nuclei were judged on "
            "or off the tissue against"),
    ])
    changed = any(st[k] != d for k, d in OVERLAY_DEFAULTS.items())
    return (
        "<p><b>What each colour means.</b> The image underneath is the marker channel "
        "in grey." + (" These are this study's colours (Set up &gt; Rendering colours)."
                      if changed else " You can change any colour, or hide any of these, "
                      "in Set up &gt; Rendering colours.") +
        "</p><table cellspacing='0' cellpadding='2'>" + rows + "</table>"
        "<p><b>Counted</b> means the nucleus's centre is inside the ROI, and it is "
        "neither on an artifact nor off the tissue. The <b>positivity cut</b> is set "
        "per section from the nuclei in its background discs: their median signal "
        "plus k times their spread (1.4826 x the median absolute deviation), with k "
        "= 3 unless Set up says otherwise. The tissue edge follows the "
        "tissue mask made at about 5 um per pixel, so it moves in small steps. "
        "Hiding something changes the picture only, never a count. "
        "The black strip above each picture repeats "
        "this key and gives the animal, slide, scene and ROI, the counts (the same numbers "
        "as in the spreadsheets) and a scale bar. A section with too few background nuclei "
        "has no cut, so nothing in it is called positive and the strip says so.</p>"
        "<p><b>Where they are saved.</b> In the study's output folder, under "
        "<code>cell_detection_renderings/&lt;marker&gt;/&lt;animal&gt;/</code>:<br>"
        "<code>&lt;marker&gt;_&lt;scene&gt;_roi&lt;NN&gt;_&lt;region&gt;.png</code>: one per ROI;<br>"
        "<code>&lt;marker&gt;_&lt;scene&gt;_bg&lt;NN&gt;.png</code>: one per background disc;<br>"
        "<code>&lt;marker&gt;_&lt;scene&gt;_scene.png</code>: the whole scene, every ROI numbered.<br>"
        "<code>cell_detection_renderings/index.csv</code> lists every picture with its counts and "
        "pixel size. Nothing asks you to save them: running this step writes them all. "
        "Detection (05c) already writes the ROI pictures as each section is measured. "
        "After a colour change, the next run redraws every picture.</p>"
        "<p><b>Using them in a figure.</b> They are PNG, lossless, at the scan's own pixels: "
        "nothing is resampled or smoothed, so you can crop and zoom in a figure without losing "
        "detail. The ROI pictures are usually the right size for a figure panel; the "
        "whole-scene pictures are very large (open them in Fiji and crop there). If you cut "
        "the strip off, add your own scale bar: the pixel size is in the <code>um_per_px</code> "
        "column of index.csv. The default magenta and cyan stay apart for most colour-blind "
        "readers. For "
        "the figure legend: grey is the marker channel, with brightness stretched linearly for "
        "display (1st to 99.8th percentile of the section, the same for all of that section's "
        "pictures); nuclei were found by StarDist; a nucleus is positive when its marker "
        "signal is above that section's cut, set from the background discs, or when it has "
        "clipped pixels. Many journals also ask for the image without drawings: the scene "
        "pictures on Prepare show the same scans unmarked.</p>")


MORE = {"detection_overlays": _overlay_more}


def more(stage, study=None):
    """The extra (i) HTML for `stage` in this study, or ""."""
    fn = MORE.get(stage.sid)
    return fn(study.cfg if study is not None else None) if fn else ""

#: Stages whose real output is a folder of pictures to look through, and where
#: that folder is. The scene pictures may sit outside the study (Set up says).
FOLDERS = {
    "scene_renders": ("Open pictures", lambda cfg: _scene_dir(cfg)),
    "detection_overlays": ("Open pictures",
                           lambda cfg: os.path.join(cfg["out_root"], "cell_detection_renderings")),
    "roi_pictures": ("Open pictures", lambda cfg: os.path.join(cfg["out_root"], "roi_pictures")),
    "overviews": ("Open pictures", lambda cfg: os.path.join(cfg["out_root"], "overviews")),
    "contactsheets": ("Open sheets", lambda cfg: os.path.join(cfg["out_root"], "contactsheets")),
    "build_results": ("Open results", lambda cfg: os.path.join(cfg["out_root"], "results")),
}


def _scene_dir(cfg):
    import ls_config as LC
    return LC.scene_render_dir(cfg)


def _rel(path, root):
    """`path` relative to `root`, or None when it is outside (or on another drive)."""
    try:
        rel = os.path.relpath(path, root)
    except ValueError:                                      # another drive (Windows)
        return None
    return None if rel == ".." or rel.startswith(".." + os.sep) or rel.startswith("../") else rel


def output_folders(cfg, names=None):
    """{name: absolute folder} for everywhere this study writes. {} without out_root.

    The settings that name a folder, resolved (an unset export_dir is
    out_root/exports), the curation folder, and the top folder of every output a
    stage declares - so a new stage's folder is listed without being added here.
    """
    out_root = (cfg or {}).get("out_root")
    if not out_root:
        return {}
    import ls_config as LC
    out = {"out_root": out_root,
           "export_dir": LC.export_dir(cfg),
           "scene_render.out_dir": LC.scene_render_dir(cfg),
           "curation": os.path.join(out_root, "curation")}
    backup = LC.backup_dir(cfg)
    if backup:
        out["curator_backup_dir"] = backup
    if names is None:
        try:
            names = S.LP.for_config(cfg)
        except Exception:                                   # noqa: BLE001
            names = None
    for stage in S.STAGES:
        for entry in stage.outputs:
            try:
                _shown, paths = stage._alternatives(entry, out_root, names)
            except Exception:                               # noqa: BLE001
                continue
            for p in paths:
                rel = _rel(p, out_root)
                if rel is None:
                    continue
                top = rel.replace("\\", "/").split("/")[0]
                if top and top != rel and "{" not in top:
                    out.setdefault(top, os.path.join(out_root, top))
    for sid, (_label, where) in FOLDERS.items():
        try:
            folder = where(cfg)
        except Exception:                                   # noqa: BLE001
            continue
        if folder and _rel(folder, out_root) is None:
            out.setdefault(sid, folder)
    # A template placeholder ("<ABSOLUTE PATH ...>") or an unset value is not a folder.
    return dict(sorted((k, v) for k, v in out.items()
                       if isinstance(v, str) and os.path.isabs(v)))


def output_folder(sid, cfg):
    """(button label, folder) for a stage in FOLDERS, else None."""
    entry = FOLDERS.get(sid)
    if not entry or not cfg or not cfg.get("out_root"):
        return None
    folder = entry[1](cfg)
    return (entry[0], folder) if folder else None


def shortfall(sid, output):
    """'3 scenes not drawn' when a finished stage left some undone, else None."""
    rule = SHORTFALL.get(sid)
    if not rule or not output:
        return None
    m = rule[0].search(output)
    if not m:
        return None
    n = int(m.group(1))
    return "%d %s%s %s" % (n, rule[1], "" if n == 1 else "s", rule[2])


#: Stages whose real output is a report to read, and where it is in out_root.
REPORTS = {
    "tune_detection": ("Open report", os.path.join("qc", "detection_tuning.md")),
    "roi_area_qc": ("Open plot", os.path.join("results", "qc", "roi_area_qc.png")),
    "count_check_report": ("Open report", os.path.join("results", "qc",
                                                      "count_check_report.md")),
    "count_check_rerun": ("Open report", os.path.join("results", "qc",
                                                     "count_check_rerun.md")),
}


def report_file(sid, study):
    """The report a stage in REPORTS wrote, or None while there is none."""
    entry = REPORTS.get(sid)
    if not entry or not study.out_root:
        return None
    path = os.path.join(study.out_root, entry[1])
    return path if os.path.isfile(path) else None


def _signal_checks(study):
    """[(marker as a person knows it, verdict, reasons)] from 05b's detection.auto.

    Only the study's own markers: a marker dropped from the study keeps its old
    entry in the file, and it is no reason to hold anything.
    """
    det = study.cfg.get("detection") if isinstance(study.cfg, dict) else None
    auto = det.get("auto") if isinstance(det, dict) else None
    if not isinstance(auto, dict):
        return []
    ident = study.cfg.get("marker_identity") or {}
    out = []
    for m in study.markers or list(auto):
        e = auto.get(m)
        if not isinstance(e, dict) or not e.get("verdict"):
            continue
        name = ident.get(m) if isinstance(ident, dict) else None
        out.append((name if isinstance(name, str) and name else m,
                    e["verdict"], [str(r) for r in e.get("reasons") or ()]))
    return out


def signal_words(study):
    """'AF568 signal poor, AF488 good' for the signal check's row, or None."""
    checks = _signal_checks(study)
    if not checks:
        return None
    return ", ".join(("%s signal %s" if i == 0 else "%s %s") % (name, verdict)
                     for i, (name, verdict, _r) in enumerate(checks))


def run_hold(done_sid, queue, study):
    """(title, message) when Run all remaining should stop after `done_sid`, else None.

    A "poor" signal check means dim nuclei will be missed whatever the settings,
    and detection after it takes hours. So a run that would go straight on into
    detection stops here for a person to read the report. The check itself has
    finished and its settings are written: it is a pause, not a failure, and
    pressing Run on detection carries on anyway.
    """
    if done_sid != "tune_detection" or "detect" not in queue:
        return None
    poor = [(name, reasons) for name, verdict, reasons in _signal_checks(study)
            if verdict == "poor"]
    if not poor:
        return None
    check = display_title(S.BY_ID["tune_detection"], study)
    detect = display_title(S.BY_ID["detect"], study)
    lines = "\n".join("  %s: %s" % (name, "; ".join(reasons) or "no reason given")
                       for name, reasons in poor)
    names = " and ".join(name for name, _r in poor)
    return ("Stopped before detection: weak signal",
            "The signal check found weak signal for %s:\n%s\n\n"
            "Detection takes hours, so the run stopped before it. Read the report "
            "(Open report on the \"%s\" row) and the QC pictures first. To carry on "
            "anyway, press Run on \"%s\"." % (names, lines, check, detect))


#: When the ROI fixes reached main (PRs #21 and #24, 2026-10-14 12:37 UTC): 05c
#: decides `censored` on the native pixels, and 05a/05c move curated shapes half
#: a grid pixel onto pixel centres. Nuclei measured before then keep the old
#: flag and the old boundary until ROI placement and detection run again.
ROI_FIX_AT = 1791981478   # 2026-10-14T12:37:58Z

#: Code changes that made a stage's earlier results wrong: {stage id: (when the
#: fix reached main, what to say)}. Results older than the fix are out of date,
#: like results older than what they read. Read off the outputs' age: nothing
#: inside them says which version wrote them, and a file copied since then would
#: hide an old run, so this is a reminder, not a guarantee.
FIXED_AT = {
    "roi_geometry": (ROI_FIX_AT, "placed before the 14 Oct fix that moves regions half "
                                 "a pixel onto where you drew them"),
    "detect": (ROI_FIX_AT, "measured before the 14 Oct fixes to region placement and to "
                           "the saturated-nucleus flag (now read from the scan's own pixels)"),
}

#: Settings a tracked stage's script reads that do NOT put it out of date, and why.
#: tests/test_workflow.py holds every other setting ls_config says a tracked stage
#: reads to that stage's `settings`, so a new one cannot be missed by omission.
NOT_TRACKED = {
    "cell_detection_renderings.style.positive": "05c reads it only to colour its overlay crops; 06i "
        "redraws every crop drawn in other colours",
    "cell_detection_renderings.style.censored": "05c reads it only to colour its overlay crops; 06i "
        "redraws every crop drawn in other colours",
    "cell_detection_renderings.style.negative": "05c reads it only to colour its overlay crops; 06i "
        "redraws every crop drawn in other colours",
    "cell_detection_renderings.style.outside": "05c reads it only to colour its overlay crops; 06i "
        "redraws every crop drawn in other colours",
    "cell_detection_renderings.style.artifact": "05c reads it only to colour its overlay crops; 06i "
        "redraws every crop drawn in other colours",
    "cell_detection_renderings.style.off_tissue": "05c reads it only to colour its overlay crops; 06i "
        "redraws every crop drawn in other colours",
    "cell_detection_renderings.style.roi": "05c reads it only to colour its overlay crops; 06i "
        "redraws every crop drawn in other colours",
    "cell_detection_renderings.style.tissue": "05c reads it only to colour its overlay crops; 06i "
        "redraws every crop drawn in other colours",
    "steps.mask_artifacts": "tracked by steps_reason against the switches each run records, not as a "
                            "setting: unset and an explicit value can mean the same study, and the "
                            "older-study rewrite must not put a finished stage out of date",
    "steps.censor_clipped": "tracked by steps_reason against the switches each run records, not as a "
                            "setting: unset and an explicit value can mean the same study, and the "
                            "older-study rewrite must not put a finished stage out of date",
    "steps.propose_exclusions": "tracked by steps_reason against the switches each run records, not as a "
                                "setting: unset and an explicit value can mean the same study, and the "
                                "older-study rewrite must not put a finished stage out of date",
    "source_dir": "where the slides are, not what is measured from them; moving "
                  "them to another drive changes no result",
    "export_dir": "where the annotation page's exports are; the export itself is what is "
                  "compared",
    "curator_backup_dir": "where the annotation page's exports were saved when the output "
                          "folder could not be written; the export itself is what "
                          "is compared",
    "groups.by_animal": "05c reads it only for the order it measures sections in, "
                        "and the finished file is the same either way",
    "reagent_controls.paired_with": "05c reads it only to pick the stained section "
                                    "a no-primary control of an own-channel marker "
                                    "borrows its range from, and on a resume "
                                    "re-detects just the controls whose range "
                                    "source changed (roi_normalisation.csv's "
                                    "range_from), never every section",
    "positivity.cut_k": "05c reads it only to colour its overlay crops; 06a's cuts "
                        "are what count, and 06i redraws every crop whose cut "
                        "differs from 06a's",
    "positivity.cut_k_source": "06c reads it only to say on the Negative reagent controls "
                               "sheet that a k was applied after unblinding; the "
                               "apply that writes it changes positivity.cut_k too, "
                               "which is tracked",
}


def script_codes(stage):
    """The script numbers ls_config's `consumers` name a stage by: ("05c",)."""
    if stage.sid == "build_results":
        return ("06a", "06c", "06d", "06e")    # one pass of all three, then the figures
    return (split_title(stage.title)[0],) if stage.script else ()


_HASHES = {}


def _content(path):
    """A short hash of a file's bytes, or None when there is no file.

    By content rather than date: saving the same export again, or 05a writing the
    same boxes again, must not cost hours of detection. Kept per (size, mtime), so
    a status refresh hashes only what has changed since the last one.
    """
    try:
        info = os.stat(path)
    except OSError:
        return None
    if os.path.isdir(path):
        return "folder"
    # ctime too: a file rewritten to the same size with its old date put back is
    # still a different file.
    stamp = (info.st_size, info.st_mtime_ns, info.st_ctime_ns, info.st_ino)
    hit = _HASHES.get(path)
    if hit and hit[0] == stamp:
        return hit[1]
    h = hashlib.sha256()
    try:
        with open(path, "rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                h.update(chunk)
    except OSError:
        return None
    _HASHES[path] = (stamp, h.hexdigest()[:16])
    return _HASHES[path][1]


def _input_groups(need, study):
    """{fingerprint key: [files]} a stage reads from stage `need`.

    One key, `need`, for a curator's newest export or a stage's outputs. 05a's
    outputs are a pair PER MARKER (Art marker None), and what reads them reads
    every marker's: 06a joins each marker's nuclei to its own roi_boxes. So each
    marker the export holds gets a key of its own, `need:<marker>`, and
    re-placing the second marker's regions alone changes one. The first marker
    keeps the plain key, hashed over the same files as before there was a key
    per marker, so a run recorded then still matches (see _files_changed).
    """
    n = S.BY_ID[need]
    if n.operator:
        f = decision_file(need, study)
        return {need: [f] if f else []}
    groups = {need: []}
    for entry in n.outputs:
        if isinstance(entry, S.Art) and entry.marker is None and study.markers:
            for i in sorted({0, *export_markers(study)}):
                key = need if i == 0 else "%s:%s" % (need, study.markers[i])
                paths = S.Art(entry.artifact, i).resolve(study.names)[1]
                groups.setdefault(key, []).extend(
                    [p for p in paths if os.path.exists(p)][:1])
            continue
        _shown, paths = n._alternatives(entry, study.out_root, study.names)
        groups[need] += [p for p in paths if os.path.exists(p)][:1]
    return groups


def _extra_inputs(sid, study):
    """{fingerprint key: [files]} stage `sid` reads that are not a `made_from` stage's outputs.

    06b reads the sampling workbook, which no stage writes. The results (06e:
    06a, 06c, 06d) read it too, and take their groups from 06b's
    animal_metadata.csv (06c resolve_groups), so re-running 06b with other
    groups must put them out of date. Only that table, under 06b's own key:
    06b's roi_dataset.csv is its copy of 06a's numbers, which the results
    rebuild themselves, so hashing it would make every 06b run after new
    measurements cost one more pointless rebuild. 06b is not in their
    `made_from` for the same reason: 06b goes out of date whenever 06a's table
    changes, and that alone says nothing about the groups.
    """
    out = {}
    if sid in ("join_sampling", "build_results") and study.out_root:
        import ls_sampling as SAMPLING
        opts = (((study.cfg.get("project") or {}).get("stage_options") or {})
                .get("join_sampling"))
        book = SAMPLING.workbook_path(study.cfg, opts)
        out["workbook"] = [book] if book and os.path.isfile(book) else []
    if sid == "build_results" and study.out_root:
        meta = os.path.join(study.out_root, "results", "animal_metadata.csv")
        out["join_sampling"] = [meta] if os.path.exists(meta) else []
    return out


def _input_paths(need, study):
    """The files a stage reads from stage `need`: a curator's newest export, else its outputs."""
    return [p for paths in _input_groups(need, study).values() for p in paths]


def _setting(cfg, key):
    node = cfg
    for part in key.split("."):
        if not isinstance(node, dict) or part not in node:
            return None
        node = node[part]
    if key == "positivity.cut_k" and isinstance(node, dict) and all(
            isinstance(v, (int, float)) and not isinstance(v, bool)
            and float(v) == CUT_K_DEFAULT for v in node.values()):
        # Every marker at the default multiplier is the cut every study had
        # before the key: Set up writes the default out when it saves, and that
        # must not put 06a out of date for a cut that has not moved.
        return None
    if key in SETTING_DEFAULTS and isinstance(node, (int, float)) and \
            not isinstance(node, bool) and float(node) == SETTING_DEFAULTS[key]:
        # The same for the reagent k check's target and minimum count: the
        # default written out is what every study had, and changes no file.
        return None
    if key == "reagent_controls.whole_slides" and node is True:
        # On is the default, what a study without the key gets: Set up writing
        # it out must not put 01m out of date for a screen it ran the same way.
        return None
    if key.startswith("atlas_region_groups.") and node is False:
        # Off is what every study had before the switch: Set up writing it out
        # must not put 06a out of date for regions nobody pooled.
        return None
    if key == "detection.auto" and isinstance(node, dict):
        # 05b writes its whole report here (the date, the count curve), but 05c
        # takes only the chosen cut from it; a marker with none uses the model's own.
        node = {m: e["chosen"] for m, e in node.items()
                if isinstance(e, dict) and e.get("chosen")} or None
    return node


def _hash(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str).encode()).hexdigest()[:16]


def fingerprint(sid, study):
    """What stage `sid` reads, as it is now: {"files": {need: hash}, "settings": {key: hash}}.

    None for a stage that is not tracked (its `made_from` is None).
    """
    st = S.BY_ID[sid]
    if st.made_from is None:
        return None
    files = {key: _hash([_content(p) for p in paths])
             for need in st.made_from if applies(S.BY_ID[need], study)[0]
             for key, paths in _input_groups(need, study).items()}
    files.update({key: _hash([_content(p) for p in paths])
                  for key, paths in _extra_inputs(sid, study).items()})
    settings = {k: _hash(_setting(study.cfg, k)) for k in st.settings}
    return {"files": files, "settings": settings}


def run_inputs(sid, values, study):
    """The fingerprint a run of `sid` with these options records, or None.

    Taken when the run STARTS, because that is what it reads: an export made while
    detection runs for hours is not in its results. A trial run of the first N
    sections records nothing, so it cannot make the whole stage look current.
    """
    if (values or {}).get("--limit"):
        return None
    return fingerprint(sid, study)


def _last_ok(study, sid):
    """The newest ok FULL run of `sid`: the record that says what its results were made from.

    A `--limit` trial is recorded ok with no inputs (run_inputs); taken as the
    last ok run it sent the status back to file dates, which a setting change
    does not move, so a stage put out of date by a setting read Done after a
    5-section trial. A narrowed run is never that proof (as last_run's
    full_only).
    """
    for rec in reversed(((study.cfg or {}).get("project") or {}).get("runs") or []):
        if rec.get("stage") == sid and rec.get("ok") and not (
                (rec.get("options") or {}).get("--limit")):
            return rec
    return None


def _changed_from(need, study):
    if need == "workbook":
        return "the sampling workbook"
    need, _, marker = need.partition(":")
    if marker:
        return "%s for %s" % (_changed_from(need, study), study.marker_label(
            study.markers.index(marker)) if marker in study.markers else marker)
    n = S.BY_ID[need]
    if need == "roi_curator":
        return "your ROI export"
    if n.operator:
        return "your export from %s" % display_title(n, study)
    return "the output of %s" % display_title(n, study)


def _own_files(st, study):
    """(why one is missing, or None; `st`'s outputs that exist, the first of each)."""
    mine = []
    for e in st.outputs:
        if isinstance(e, S.Art) and e.marker is None:
            # One file per marker the export holds (05a's pair per marker): each
            # must be there, and the oldest decides, so re-placing one marker
            # cannot vouch for another's. Asked before the run record, which
            # holds the export but not which markers that run managed to place.
            for i in export_markers(study):
                p = next((p for p in S.Art(e.artifact, i).resolve(study.names)[1]
                          if os.path.exists(p)), None)
                if p is None:
                    return ("your ROI export has %s regions that are not placed yet"
                            % study.marker_label(i)), mine
                mine.append(p)
            continue
        mine += [p for p in st._alternatives(e, study.out_root, study.names)[1][:1]
                 if os.path.exists(p)]
    return None, mine


def _made_at(st, study):
    """When `st`'s oldest output was written, or None when it has none."""
    return min((os.path.getmtime(p) for p in _own_files(st, study)[1]), default=None)


def _fixed_reason(st, study):
    """FIXED_AT's words when `st`'s results predate the fix that made them wrong."""
    made = _made_at(st, study)
    fixed = FIXED_AT.get(st.sid)
    if fixed and made is not None and made < fixed[0]:
        return fixed[1]
    return None


def _settings_changed(st, study):
    """The settings `st` reads that differ from its last recorded run's, in order.

    A setting the record holds no hash for was not read by that run (it was
    recorded before the stage read it: 06b and groups.by_animal). That is no
    change only while the setting is still UNSET now - the run read nothing
    and nothing is there. Counted as a change regardless, adding a setting to
    a stage put every study's run of it out of date at once; counted as none
    regardless, a value set since (a group key typed in after 06b ran) never
    put the stage out of date at all.
    """
    rec = _last_ok(study, st.sid)
    then = rec.get("inputs") if rec else None
    if not isinstance(then, dict):
        return []
    now = fingerprint(st.sid, study)
    was = then.get("settings") or {}
    return [k for k, h in now["settings"].items()
            if (_differs(h, was[k]) if k in was else h not in _UNSET_HASHES)]


#: What an unset setting hashes to: absent (None), or an empty value.
_UNSET_HASHES = {_hash(v) for v in (None, {}, [], "")}


def _differs(now, was):
    """Two setting hashes that say different things.

    Absent and empty are the same nothing: the app writes some keys out empty
    when it saves (reagent_controls.scenes as {}, .rejected as []), and a run
    recorded before that read the same nothing. Counted as a change, 2.8 put
    the reagent screen out of date and its Redo re-screened every section.
    """
    return now != was and not (now in _UNSET_HASHES and was in _UNSET_HASHES)


def _files_changed(st, study, now, was, made):
    """The fingerprint keys whose files differ from the run record's, in order.

    A marker's key the record does not hold - a run recorded before each
    marker had a key of its own, or one made before the export held that
    marker - is judged by date, as a run with no record is: newer than `st`'s
    results is a change. By hash it would put every such study out of date at
    once, though nothing it reads had changed. The same for an input added
    since the run was recorded (_extra_inputs: the workbook, 06b's table).
    """
    out = []
    extra = _extra_inputs(st.sid, study)
    for k, h in now.items():
        if k in was or (":" not in k and k not in extra):
            if h != was.get(k):
                out.append(k)
        elif made is not None and any(
                os.path.getmtime(p) > made
                for p in (extra[k] if k in extra
                          else _input_groups(k.partition(":")[0], study).get(k, ()))):
            out.append(k)
    return out


def _own_reason(st, study):
    """Why `st`'s own results no longer follow from what it reads, or None."""
    missing, _ = _own_files(st, study)
    if missing:
        return missing
    made = _made_at(st, study)
    fixed = _fixed_reason(st, study)
    if fixed:
        return fixed
    rec = _last_ok(study, st.sid)
    then = rec.get("inputs") if rec else None
    if isinstance(then, dict):
        now = fingerprint(st.sid, study)
        was = then.get("files") or {}
        files = _files_changed(st, study, now["files"], was, made)
        if files:
            return "%s changed since it ran" % " and ".join(
                _changed_from(k, study) for k in files)
        keys = _settings_changed(st, study)
        if keys:
            import ls_config as LC
            label = {k.path: k.label for k in LC.SPEC}
            return "a setting it reads changed since it ran: %s" % ", ".join(
                label.get(k, k) for k in keys)
        return None
    # Run before runs recorded what they read, or outside the app: fall back on
    # file dates, which can say an input is newer but not what a setting was.
    if made is None:
        return None
    for need in st.made_from:
        if applies(S.BY_ID[need], study)[0] and any(
                os.path.getmtime(p) > made for p in _input_paths(need, study)):
            return "%s is newer than its results" % _changed_from(need, study)
    for key, paths in _extra_inputs(st.sid, study).items():
        if any(os.path.getmtime(p) > made for p in paths):
            return "%s is newer than its results" % _changed_from(key, study)
    return None


def _groups_reason(study):
    """Why 06b's groups no longer follow from the workbook and the choice, or None.

    Only what decides the groups: the workbook's content and the settings 06b
    reads, not 06a's table (06b goes out of date whenever 06e re-runs 06a, and
    that changes no group). The results take their groups from 06b's table, so
    while this holds they are out of date too, whatever their own record says:
    run alone after a workbook change, Build results recorded the new workbook
    beside the old groups and read Done.
    """
    st = S.BY_ID["join_sampling"]
    if not applies(st, study)[0] or not st.done(study.out_root, study.names):
        return None
    # An animal measured since 06b ran has no group at all: running only
    # Build results after a new animal was measured used to read Done, with
    # that animal in no comparison.
    new = _unjoined_animals(study.out_root)
    if new:
        return "%d measured animal(s) have no row in its table: %s" % (
            len(new), ", ".join(new[:5]) + (" ..." if len(new) > 5 else ""))
    made = _made_at(st, study)
    rec = _last_ok(study, st.sid)
    then = rec.get("inputs") if rec else None
    if isinstance(then, dict):
        now = fingerprint(st.sid, study)
        if "workbook" in _files_changed(st, study, now["files"], then.get("files") or {}, made):
            return "the sampling workbook changed since it ran"
        keys = _settings_changed(st, study)
        if keys:
            import ls_config as LC
            label = {k.path: k.label for k in LC.SPEC}
            return "a setting it reads changed since it ran: %s" % ", ".join(
                label.get(k, k) for k in keys)
        return None
    if made is not None and any(os.path.getmtime(p) > made
                                for p in _extra_inputs(st.sid, study).get("workbook", ())):
        return "the sampling workbook is newer than its results"
    return None


def _unjoined_animals(out_root):
    """Animals in 06a's roi_measurements.csv with no row in 06b's animal_metadata.csv.

    Empty when either file is missing or has no `animal` column: that is not
    this check's question (06b's own status answers whether it ran).
    """
    import csv as _csv
    res = os.path.join(out_root, "results")

    def animals(name):
        try:
            with open(os.path.join(res, name), newline="", encoding="utf-8") as fh:
                rd = _csv.DictReader(fh)
                if "animal" not in (rd.fieldnames or []):
                    return None
                return {(r.get("animal") or "").strip() for r in rd} - {""}
        except (OSError, UnicodeDecodeError, _csv.Error):
            return None

    measured = animals("roi_measurements.csv")
    joined = animals("animal_metadata.csv") if measured else None
    if not measured or joined is None:
        return []
    return sorted(measured - joined)


#: The stages whose results depend on an optional step's switch (ls_steps), and
#: which. A run records the switches it ran under (ls_project.record_run), and a
#: switch that differs now puts the stage out of date. The stages a switch turns
#: off are not here: off, they are not part of the study at all.
STEP_READERS = {
    "reformat_pcna_final": ("mask_artifacts", "censor_clipped", "propose_exclusions"),
    "reformat_perk_final": ("mask_artifacts", "censor_clipped", "propose_exclusions"),
    "sections_dataset": ("censor_clipped", "propose_exclusions"),
    "worklist": ("censor_clipped",),
    "provenance": ("mask_artifacts", "censor_clipped", "propose_exclusions"),
    "roi_geometry": ("mask_artifacts", "censor_clipped"),
    "detect": ("mask_artifacts", "censor_clipped"),
}


def steps_reason(stage, study):
    """Why `stage` is out of date because an optional step was switched, or None.

    Against the switches its last full run recorded. A run from before runs
    recorded them was made when every step always ran, so the only change
    there can be is a step switched OFF since - and only where the step's own
    files show it was really used (ls_steps.ran): a stage finished outside the
    app in a study that never ran the step has nothing to redo.
    """
    names = STEP_READERS.get(stage.sid)
    if not names:
        return None
    rec = _last_ok(study, stage.sid)
    was = rec.get("steps") if rec else None
    for name in names:
        now = ST.enabled(study.cfg, name, study.out_root)
        if isinstance(was, dict) and name in was:
            changed = bool(was[name]) != now
        else:
            changed = not now and ST.ran(name, study.out_root)
        if changed:
            return "\"%s\" was switched %s since it ran" % (
                ST.label(name), "on" if now else "off")
    return None


def outdated(stage, study, _seen=None):
    """Why a finished stage's results no longer match what they were made from, or None.

    Its own inputs or settings changed since its last run, a fix since made its
    results wrong (FIXED_AT), or a stage it is made from is out of date itself - so
    a re-export marks 05a, 05c, 06a and the results at once, and Run all remaining
    runs them again in order. Only the status and the plan change: nothing is
    deleted, and the outputs stay where they are until the stage runs.
    """
    if not study.out_root:
        return None
    if stage.made_from is None:
        # Not tracked by what it reads, but a switch flipped since it ran
        # still makes its results the wrong ones.
        if stage.sid in STEP_READERS and stage.done(study.out_root, study.names):
            return steps_reason(stage, study)
        return None
    seen = {} if _seen is None else _seen
    if stage.sid in seen:
        return seen[stage.sid]
    seen[stage.sid] = None
    why = None
    if stage.done(study.out_root, study.names):
        why = _own_reason(stage, study) or steps_reason(stage, study)
        for need in stage.made_from if why is None else ():
            n = S.BY_ID[need]
            if applies(n, study)[0] and outdated(n, study, seen):
                why = "%s is out of date" % display_title(n, study)
                break
        if why is None and stage.sid == "build_results":
            groups = _groups_reason(study)
            if groups:
                why = "%s is out of date: %s" % (
                    display_title(S.BY_ID["join_sampling"], study), groups)
    seen[stage.sid] = why
    return why


def run_values(sid, values, study):
    """The options a run of `sid` uses: the saved ones, plus Redo when it is out of date.

    A stage that skips finished work would otherwise run, change nothing and
    record itself current. So an out-of-date run redoes everything, which is what
    the old advice to switch Redo on said by hand. The saved options are not
    changed.

    EXCEPT 05c WHEN ONLY ITS BOXES CHANGED. It logs each section with what it was
    measured on and its own resume re-measures exactly the sections whose boxes
    changed, so Redo there turned a curator's few moved discs into hours of
    StarDist over every section. It still gets Redo when the whole dataset is
    wrong (detect_needs_redo): a setting it reads changed, a fix since, or
    sections it cannot check.
    """
    values = dict(values or {})
    st = S.BY_ID[sid]
    if any(o.flag == "--force" for o in options_for(sid)) and outdated(st, study) and (
            sid != "detect" or detect_needs_redo(study)):
        values["--force"] = True
    return values


def detect_needs_redo(study):
    """Why 05c must re-measure every section rather than resume, or None.

    Its thresholds and the other settings it reads apply to every section at
    once, and 05c refuses to add sections measured one way to rows measured
    another; a fix (FIXED_AT) is the same. Otherwise its resume decides per
    section - from the fingerprint in its done log, or for a section logged
    before those from the shape recorded in roi_measured_geometry.csv - and a
    section with neither cannot be checked, so while any exists the old rule
    stands and everything is redone, as every re-export did before.
    """
    st = S.BY_ID["detect"]
    fixed = _fixed_reason(st, study)
    if fixed:
        return fixed
    keys = _settings_changed(st, study)
    if keys:
        return "a setting it reads changed"
    if not study.markers or not study.out_root:
        return "no marker to check"
    res = os.path.join(study.out_root, "results")
    log = _rows(os.path.join(res, "roi_nuclei_sections_done.csv"))
    m0 = study.markers[0]
    mine = [r for r in (log or []) if len(r) >= 2 and r[0] == m0]
    if not any(r[1] == "*" for r in mine):
        # No log, or rows that predate it: 05c trusts them and cannot check them.
        return "sections measured before 05c logged them"
    bare = {r[1] for r in mine if r[1] != "*" and not (len(r) >= 3 and r[2])}
    if bare:
        shaped = _column(os.path.join(res, "roi_measured_geometry.csv"), "scene_uid",
                         where=lambda r: r.get("marker") == m0) or set()
        if bare - shaped:
            return "sections measured before 05c recorded what they were measured on"
    return None


def limitation_text(out_root):
    """The positivity limitation the Results page quotes: 06c's own words
    (ls_reagent_report.limitation_text) over results/reagent_controls.csv when
    06a has written it, else the text for a study with no no-primary control."""
    import csv
    import ls_reagent_report as LR          # numpy, through ls_overlay: only when asked
    rows = []
    path = os.path.join(out_root or "", "results", LR.REPORT_CSV)
    if out_root and os.path.isfile(path):
        try:
            with open(path, newline="", encoding="utf-8") as fh:
                rows = list(csv.DictReader(fh))
        except (OSError, ValueError, csv.Error):
            rows = []
    return LR.limitation_text(rows)


def cut_check_view(out_root, cfg):
    """What the Results page says about the reagent k check, or None without
    results/reagent_cut_check.csv: {"lines": [one per marker, suggested k
    against the k in force], "markers": [markers whose suggestion differs from
    the k in force, which the button can apply], "why": why the button cannot
    apply anything, or "", "ks": {marker: suggested k}, "now": {marker: k in
    force}, "sha": the checksum of the check these were read from}. The apply
    is handed "ks" and "sha" (cut_apply.apply_suggested_k), so it applies only
    what was shown. Provisional, as the check is."""
    import cut_apply as CA                  # numpy, through ls_overlay: only when asked
    check, sha = CA.read_check(out_root)
    rows = CA.summary_of(check, cfg)
    if not rows:
        return None
    lines, markers, whys = [], [], []
    for mk, k, now, why in rows:
        if k is None:
            lines.append(f"{mk}: no suggested k, k in force {now:g}")
            whys.append(why)
        elif k == now:
            lines.append(f"{mk}: suggested k {k:g}, already in force")
            whys.append(f"{mk}: the suggested k {k:g} is already in force")
        else:
            lines.append(f"{mk}: suggested k {k:g}, k in force {now:g}")
            markers.append(mk)
    return {"lines": lines, "markers": markers,
            "why": "" if markers else "; ".join(whys),
            "ks": {mk: k for mk, k, _n, _w in rows if k is not None},
            "now": {mk: now for mk, _k, now, _w in rows}, "sha": sha}


def notices(screen_sid, study):
    """Warnings a screen shows above its stages.

    None today: the one there was (results older than the 14 Oct fixes) is now the
    stages' own Out of date status, through FIXED_AT.
    """
    return []


def next_up(study, setup_ok=True, setup_missing=()):
    """(screen id, what to say, stage id or None) - the single next thing to do.

    `setup_missing` is [(card title, [settings with no value])], so the words
    can say which settings rather than only that some are missing. The Slides
    card's entries are already whole phrases (slides_left), said as they are.
    """
    if not setup_ok:
        if not setup_missing:
            return "setup", "Finish Set up: some required settings are missing.", None
        gaps = "; ".join("; ".join(keys) if title == SLIDES_CARD
                         else "%s needs %s" % (title, ", ".join(keys))
                         for title, keys in setup_missing)
        return "setup", "Finish Set up: %s." % gaps, None
    plan, held = run_plan("prepare", study)
    if plan:
        return "prepare", "Run Prepare. It goes straight through to ROI annotation.", None
    for sid in required_curators(study):
        st = S.BY_ID[sid]
        if not st.done(study.out_root, study.names):
            continue
        if not decided(sid, study):
            if sid == "roi_curator":
                return "curate", ("Check what was set aside, place the regions, "
                                  "then export from ROI annotation."), sid
            return "curate", "Annotate: work through %s and export your decisions." % \
                display_title(st, study), sid
    if held:
        waits = sorted(set(held.values()))
        names = ", ".join(display_title(S.BY_ID[w], study) for w in waits if w in S.BY_ID)
        return "curate", "Prepare is waiting for: %s." % names, waits[0]
    m_plan, _ = run_plan("measure", study)
    part = incomplete(S.BY_ID["detect"], study) if "detect" in m_plan else None
    if part:
        # Run all remaining resumes it: 05c skips every section in its done log.
        return "measure", "Detection %s, resume." % part, None
    if m_plan:
        return "measure", "Run Measure: %d stage%s left." % (
            len(m_plan), "" if len(m_plan) == 1 else "s"), None
    # Run all remaining leaves unblinding out, so it is named here on its own.
    for sid in SCREENS["results"].stage_ids():
        st = S.BY_ID[sid]
        if st.unblinds and applies(st, study)[0] and (
                not st.done(study.out_root, study.names) or outdated(st, study)):
            return "results", "Measurements are in. Unblind and build the results.", sid
    r_plan, _ = run_plan("results", study)
    if r_plan and not S.R_FIGURES:
        # 06e draws no figures while they are switched off: name only the tables.
        return "results", "Build the spreadsheets on Results.", None
    if r_plan:
        return "results", "Build the spreadsheets and figures on Results.", None
    # Measuring part of the worklist is allowed (04n orders it so any prefix is
    # a dataset), so this holds nothing above; it only stops "everything done"
    # being said over a curation that is not.
    count = curated_sections(study) if "roi_curator" in curators(study) else None
    if count and count[0] < count[1]:
        n, m = count
        return "curate", (f"{n:,} of {m:,} sections annotated. Annotate or exclude the rest "
                          "in ROI annotation."), "roi_curator"
    # The second marker's pass, under `paired`. No stage the app runs reads
    # it (05c is run for the first marker), so like the above it holds nothing;
    # it is the next thing to do once the first marker's curation is.
    second = second_pass(study)
    count = (curated_sections(study, second)
             if second is not None and "roi_curator" in curators(study) else None)
    if count and count[0] < count[1]:
        n, m = count
        other = study.marker_label(second)
        return "curate", (f"{study.marker_label(0)} annotation is done. {n:,} of {m:,} "
                          f"{other} sections annotated: choose {other} in the ROI "
                          "annotation page's Channel and annotate or exclude them."), "roi_curator"
    return "home", "Everything the app can run is done.", None


def last_run(project_block, sid, full_only=False):
    """The newest run record for a stage, or None.

    `full_only` skips trial runs - records whose options carry `--limit` -
    which narrow the stage on purpose and leave its real outputs alone.
    """
    for rec in reversed((project_block or {}).get("runs") or []):
        if rec.get("stage") != sid:
            continue
        if full_only and ((rec.get("options") or {}).get("--limit")):
            continue
        return rec
    return None


def duration_words(rec):
    """'took 3 min' from a run record's ISO times, or ''."""
    import datetime
    try:
        a = datetime.datetime.fromisoformat(rec["started"])
        b = datetime.datetime.fromisoformat(rec["ended"])
    except (KeyError, TypeError, ValueError):
        return ""
    secs = max(0, int((b - a).total_seconds()))
    if secs < 60:
        return f"took {secs} s"
    if secs < 3600:
        return f"took {secs // 60} min"
    return f"took {secs / 3600:.1f} h"
