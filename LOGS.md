# Change log

Newest first. One entry per substantive change: **what changed, why, what it cost**, and what it
reverses.

This file exists because several decisions here were reversed after measurement. The reasoning is
the part that will not be reconstructable from the code six months from now — the code only shows
where things landed, not which plausible-looking route was tried and abandoned, or why.

---

## 2026-12-04 - Rerunning one study: a copied folder, and two runs at once

**Changed:** opening a study whose `study.json` was copied with its output folder, while the original
folder still exists, now asks *Use this copy* or *Keep the original*, and saves the answer
(`Project.copied_from`, `Project.follow_copy`, `project_session.resolve_copy`). While a step runs the
window keeps `.running.json` in the output folder (`app/run_marker.py`), touched every minute; a run
started while another window or computer holds a fresh note (under 10 minutes old) is asked about first.

**Why:** a copy's settings still named the original output folder, and `reanchor` only re-points
paths that no longer exist, so every step run from the copy wrote into the original without a word.
Nothing warned about two runs writing into one folder at once.

**Compatibility:** studies whose file lives outside the output folder (older layout) carry no `out_root`
in the portable record and are never asked; a study pointed at another output folder on purpose loses
that record at its next save. A stale note (crash, closed laptop) is ignored. Command-line runs
(`python -m app --run/--stage`) neither write nor check the note.

---

## 2026-12-03 - Tissue outlines, checked in the curator, kept as training data

**Changed:** a new stage, 04r, draws an outline of the tissue on every section the ROI curator carries,
at the curation picture's resolution (about 2.6 um per pixel, not the 20 um tissue mask), with 04a's own
log-Otsu rule, its smoothing scaled to mean the same in micrometres. It is traced on a 16-bit counterstain
04o now keeps beside each colour picture (`sections_<marker>_rgb_nuc/`), so marker signal is never traced
as tissue. The curator has an Outline mode (key `t`): accept, drag corners, redraw a stretch, add or remove
pieces. Its export writes `tissue_outlines.csv`; 04q imports it; a new stage, 04s, run by Done, carries the
outlines to the slide with 05a's own geometry (`section_frame`, extracted from 05a's loop) as GeoJSON in
slide um and Fiji ROI zips. With `training.save_examples` (off by default), each checked or corrected
outline becomes a versioned training example; 04t and a **Share with the dataset** button send new ones to
an upload relay (`relay/`, a Hugging Face Space) that can only open pull requests on a private dataset.

**Why:** the first step of a dataset for a model that finds sections, turns them, places them on a plate
and puts the regions on them. The outlines are useful on their own too (area, QuPath, Fiji).

**Not done:** no outline is measured from or used to limit detection; holes in a section are not kept.
A token in the app was considered for sharing and rejected: the source is public and Hugging Face does not
document a token limited to opening pull requests, so the token lives only in the relay.

**Tests:** the new suites run as plain scripts like the rest (`tests/_plainrun.py`, no pytest needed).


## 2026-11-28 - The Shotgun groups are asked for, not left to be found

**Changed:** matching the sampling sheet in Set up is followed by a window that asks which treatment
groups the Shotgun deck compares: the treatment column to compare by, and the groups to show, left to
right, or **I am not using Shotgun**. It cannot be closed without one of the two answers. The same window
opens once when a study with no answer is opened (one made before this, or a copy shared as blinded, which
carries the answer and not the groups), and **Shotgun groups…** in Set up, which replaces **Load the groups
for Shotgun**, opens it again; a study that has answered may then cancel. The answer is the study's new
`shotgun` block (`use`, `column`, `order`, `by_animal`). Choosing groups also writes `groups.order` /
`groups.by_animal` as the old button did, into a study that has none: a key already there is left as it is. The deck draws one panel per group: two groups are the two
halves as before, to the EMU; three or more get a third or a quarter of the slide each, with three, two
or one sections across at the same cell size, and the window warns that the layout may look cramped. At
most six. The page says "off: not used in this study" for a study that answered no.

**Why:** a study could be curated to the end and reach the Shotgun button to find it off, with the remedy
a button on another screen that nothing had led to. And the deck could only draw two groups: every group
after the first was drawn on top of the right half.

**Not in `groups.by_animal`:** the deck's column and the groups picked are kept apart from the study's key
on purpose. 06c reads `groups.by_animal` as each animal's treatment and stops when it disagrees with what
06b joined, 05c balances its run by it, and the app takes a filled one to mean the study is unblinded. One
column of two, or three groups of four, written there would have been a different key.

**Cost / limits:** choosing groups unblinds the study in the app's sense from the moment the sheet is
matched (a cut changed afterwards has to be confirmed), which is what the old button did later; the window
says so, and "not using Shotgun" keeps the study blind. A study with no `shotgun` block still gets its deck
from `groups.*`, so nothing turns off on update, but it is asked once on opening. Nothing can be asked when
the workbook cannot be read on this machine; the groups line in Set up says so. Nor while the tutorial
or a stage is running. The check a study's opening starts for this is silent: it leaves the workbook
line and the log alone, so a study with no workbook does not open to a red line. The ROI curator page is
not marked out of date by a new answer: Build page still has to be pressed. Animals scanned after the
answer are not in it until Shotgun groups… is used again.

---

## 2026-11-28 - A section curated without moving the plate keeps its plate identity

**Changed:** the ROI curator stamps `plate_id` / `plate_fp` / `plate_px` the first time plate work is done
on a record that is not flagged and does not already name the plate on screen: a landmark, a drawn
region, or "no ROI" (`ownPlate`). That also covers an identity left by previous/next on a section that was
then drawn on under another plate, which the next load used to move back to the stepped plate. Until now only moving the plate did (slider, previous/next, Assign plate). And a record with
no plate work at all (a favourite, a tilt, an exclusion, a background disc) no longer carries a
`verified` verdict after a load, so it is not counted in the "need their plate re-confirming" notice.
`verifyPlate` and `resolvePlate` answer what they answered; the verdict is dropped in `initState`.
Shotgun says why it is off beside the button, in a few words ("off: no treatment groups loaded", "off:
page opened from disk", "building..." during a build).

**Why:** reported from a study where every reagent control came back as needing re-confirming. The slider
does not follow the section, so on serial sections the plate is usually already right and the operator
only draws. Those records were saved with no identity and the next load read them as `by_index`
("recorded before plate ids were kept"), with their landmarks withheld from the fit. The same report read a switched-off Shotgun as broken: the
reason was only at the foot of the tool column, off screen on a laptop.

**Cost / limits:** records already saved that way stay flagged, because nothing in them tells them apart
from records that really predate plate ids; Assign plate on each one clears it. A flagged record is
never stamped by added work, so a flagged record is still released only by the operator
choosing its plate. The Shotgun line beside the button is the short form only; the full reason and its
remedy are still at the foot of the tool column and on hover.

---

## 2026-11-21 - Single stages from the command line; steps wait out a dropped drive

**Changed:** `python -m app --stage <id> <study.json>` runs one stage as the window's Run button does (saved
options, Redo when out of date, run recorded) and refuses, with the window's reason and exit 2, what the
window would hold unless `--force`; `--list` prints every stage's state. The stages that read slides
(00, 00b, 01, 01l, 05b, 05c, 06i and others) pause when a drive drops and carry on when it is back, redoing
only the unit they were on; so do the writes to the output folder that go through `ls_io` (the atomic CSV,
JSON and image writes), 05c's tables and the run record in the study file; stages that read CZI pixels run in a supervised child process so
a native crash on a lost drive cannot close the window. The window shows an amber banner and a notification
after 10 s, with Stop now; a terminal prints a line when it pauses and when it resumes. The Windows bundle
gains `ihc.cmd` (console Python, so exit codes reach the prompt) and an optional, unticked installer task
that adds the install folder to the user's Path.

**Why:** an overnight run on a USB or network drive that vanished for seconds ended as a failed stage or a
closed window, and a single stage could only be run from the window.

**Cost / limits:** a drive that returns under a different letter is not found; the run has to be stopped and
the folder corrected. The in-app updater does not carry `ihc.cmd` (it is written by the build, not part of the
repository), so the app writes it itself at start-up on an installed Windows copy when it is missing or
differs (`update_apply.ensure_console_launcher`); adding it to PATH still needs the installer task. The Mac app has no launcher; the docs give the bundled Python's path.

## 2026-11-21 - Reagent controls: how the lab marks them in file names

**Changed:** New study and the confirm list ask "How does your lab mark reagent controls in file names?":
nothing special, a trailing `-` (preset `trailing_dash`), or other text matched as a whole token. The
choice is one entry in `reagent_controls.extra_patterns` (with `preset` or `token`; `ls_config` checks
both); other hand-written patterns are kept. **Why:** a new study names its no-primary slides
`LS45_3a-.czi`, but in LS a trailing `-` marks a re-scan, so it cannot be built in. **Cost / limits:**
the row's highlight tints the first `-` in the path, which is not always the matched one.

## 2026-11-20 - Reagent controls: final review fixes

**Changed:** a confirmed reagent control can no longer silently vanish. 02 carries a control scan as its
own entry (its `#rc` series) instead of dropping it when it shares a slide with a stained scan; 01d keeps
it; 04n queues controls first and never holds them out; 06a lists every confirmed control with nothing
measured as a row with blank measures and a note saying why. Pairing considers only stained sections with
05a boxes. The level curator (04k) interpolates each control in its own series. In the confirm list,
Decide later leaves a confirmed entry untouched and Un-confirm removes it; Save lists the stages to run
again. 01 records which sections set the display ranges and samples them again when one is now a
control. 05c tracks only which sections are controls, not the pairing or the declared answer. The
limitation text names the markers a measured no-primary control covers.

**Why:** the final review found routes by which a control was never measured and never reported (02's
variant choice, 04n's underpowered tier), pairing that locked onto sections that would never get a cut,
an answer ("Decide later") that un-confirmed silently, and settings declared on stages that record no
inputs, so a late confirmation was tracked by nothing.

**Cost / limits:** the operator still re-runs 00, 02, 01, 04n and 05b by hand after a late confirmation;
the app lists them but does not mark them out of date. A display_ranges.json written before this change
cannot be checked and asks for `--force`.

---

## 2026-11-20 - Reagent controls: declared, kept out, measured, reported (docs)

**Changed:** the pipeline now has a notion of a **reagent control**: a section stained without the
primary antibody (or secondary only), with an isotype IgG, with a pre-adsorbed antibody, or unstained.
New study asks No / Yes / Not sure; the slide file names are scanned (`ls_reagent_controls`): each
top-level `.czi` in the slides folder, and each `.zip` archive's name with the `.czi` member inside it
(`<zip>/<member>`), but not the names of sub-folders. The operator confirms each match, its kind and
its markers (config `reagent_controls`). Confirmed controls
leave the display ranges, the 05b tuning sample and the experimental rows of 06a-06d, get a series of
their own in stage 04, and are measured first by 05c. 06a writes `results/reagent_controls.csv` and
`results/reagent_control_cuts.csv`; 06c has a "Reagent controls" sheet. Part A is the rule's positive
rate on the control under its own cut, beside the paired stained sections'. Part B scores the control
against each paired section's own cut (median and min-max, never one pooled cut) and is left empty,
with a note, under study-wide pairing. Stage 01m screens for unlabelled candidates with three offset-
and gain-invariant features (nuclear spot enrichment, between-marker Spearman, tail spread; candidate
when every available robust z is at least 3 and at least two features exist) and only proposes. README,
wiki, user guide, pipeline guide and methods guide (§12.1) say so; REFERENCES.md has Burry 2011,
Hewitt 2014, Torlakovic 2014 and Wizenty 2018.

**Why:** the pipeline said absolute positivity was not defensible without no-primary controls and could
not use one when a study had it; a control also entered the group data as an animal with very low
signal. Absolute level and tissue/background contrast were ruled out as screen features, because
LOGS 2026-08-12 found a ~2x AF568 background split between animal batches, which such a feature would
flag instead of controls.

**Cost / limits:** the "no no-primary controls" statements are unchanged for a study without controls;
a background disc is still not a negative control. The screen cannot see isotype or pre-adsorbed
controls and cannot tell a no-primary section from a failed stain or a non-expressing animal. Its
z >= 3 threshold is provisional until it is run on a study with known controls (plan Task 8, waiting
for the operator's data); on LS, which has none, it must give zero candidates.

---

## 2026-11-20 - Slide manifest: slides per animal, checked against the workbook (app / tests / docs)

**Changed:** Set up > Slides has a **Slide manifest…** button. It lists each animal in the slides
folder (read with the study's naming rule; Prepare's `manifest_files.csv` when the folder cannot be
read) with its slide count (distinct slide numbers, so `10a` + `10b` is one), file count, files,
treatment and a status: OK, in the workbook with no slides, slides with no workbook row, on two
workbook rows, sharing a row, or fewer slides / files than the most common count in the study.
Unrecognised file names are listed apart. **Save as CSV** writes `manifest/slide_manifest.csv`
(atomically). The logic is Qt-free in `app/slide_manifest.py`, tested by
`tests/test_slide_manifest.py`; the window is `app/slide_manifest_dialog.py`.

**Why:** there was no single place to see how many animals and slides a study has and what is
missing against the sampling workbook; Check workbook gave one line of text. The workbook join is
`ls_sampling.check`, the one Check workbook and Unblind use, so the three never disagree.

**Cost:** the window and the CSV show each animal's treatment, by the operator's choice, which the
Slides tab otherwise never does. The CSV is not one of the files a study bundle carries
(`ls_bundle.OPERATOR_PATTERNS`), so a blinded bundle still has no key.

---

## 2026-11-16 - Final review fixes: stages that could never pass (04o / 04g / 05a / app / tests / docs)

**Changed:** 04o takes its sections from `focus.csv` the way 04a does (`frames_for`): under
`multiplex` every row, not only those whose `marker_channel` is the marker being built, and the
overview folder from each row's own `marker_channel`. 04g and 04o list an EXCLUDED section
(reached through `--include-excluded`) that cannot be masked or composited apart, by name, and do
not fail the run for it - 04a `--render-excluded`'s rule; a kept section still fails it, reason
last. 05a fails the run (`!! N <marker> ROI row(s) REFUSED (no shape ...`, last line) on a ROI row
with neither `sec_r` nor `sec_poly`, as it does on a crossed polygon; the boxes it placed are
written. The app's dead `SHORTFALL` entries for `rgb_perk` / `rgb_pcna` are gone.
`tests/test_roi_dataset.py` skips 06c only when `openpyxl` is missing; any other load error fails
the suite. `tests/test_rgb_per_marker.py`'s multiplex study writes `focus.csv` as 00 does (one row
per scan) and checks the run's return code, not only that nothing was raised. The technical guide
says twenty-two placeholders and that `not_carried` is as of the last page build; the R figures'
blank-environment stop says to run 06b, then 06c.

**Why:** the final whole-branch review. Since "a skipped section fails the run", two stages could
fail for good with nothing the operator could do, and stop Run all remaining each time: 04o for
every multiplex marker but the first (focus.csv names one marker per scan, so every section was
"not in focus.csv"), and 04g/04o on an excluded section with no tissue (the app always passes
`--include-excluded`, and excluding it again changes nothing). The test fixture wrote a focus row
per marker, which no study has, and hid the first. A shapeless ROI row was curated work silently
not measured with the run reading done. Five broad `except Exception` guards turned a broken 06c
into five "skip" lines.

**Cost:** under `multiplex`, every marker's overview-route composite uses the scan's one
`_MARK.png` (the first marker's plane) until the owner decides per-marker overview naming; the CZI
route reads each marker's own plane. An excluded section with no mask or composite no longer fails
anything - its absence from Review mode is said in the run's output, not as a failure. An old
export carrying a shapeless row now fails 05a until the region is redrawn.

## 2026-11-16 - Loose ends from the reviews (00 / 00b / 01c / 02 / 04g / 04i / 04o / 04q / 05a / 06c / app)

**Changed:** The in-sample false-positive rate is called in-sample, and the leave-one-disc-out rate
named as the independent check, in the pipeline guide, the methods, the nuclei-detection note and
the R figure caption (which now quotes the leave-one-disc-out median beside it). 04q: a report-only
run says "would keep", `--replace` without `--write` says it needs `--write`, and an unreadable
stored file is named before it is backed up and replaced. `app.import_exports` takes 04q's
timestamped backup before it writes. 04g `--limit` never removes a real mask. 05a's closing line
names the placed markers only if there are any. 04o `--verify` ends with "does not reproduce" or
"could not be checked", whichever it was. 04i reads `source` stripped and case-blind, and its
`--rederive-legacy` wording says unmarked rows with no derivation are kept. 00 and 02 refuse a
`chosen_variants.csv` missing a column by name. 00 and 00b share `source_files` matching
(`scripts/ls_sources.py`), and 00b now fails on a named CZI found nowhere (its zip unreadable).
01c's partial-run line says what to do. The guides say pixel stages read extracted CZIs. 06c takes
`environment` from 06b's `animal_metadata.csv` by animal (`ls_sampling.fish_id` removed). In the
app: the results are out of date while a measured animal has no row in 06b's table; a setting
missing from an old run record is a change when it is set now; the sheet-match join fault names
its exception type and logs the traceback; a stale lock is put back without overwriting; a swap
clears an old journal's `.tries`; on a stale page the radius, ROI choice and added ROIs are
reported, a failed disk write of them clears once a later save succeeds, and two stale loads keep
separate set-aside files (`<key>.json`, `<key>.2.json`, ...). The Task 13 entry's re-run list now
names 04e and 04j.

**Why:** each was parked by a task review (Tasks 6-16): wording that overstated a check, messages
that described a run as having done what it had not, a trial run that could delete a real mask
under a stage still reading done, 06c reading a different sheet than 06b's join, two copies of one
matching rule, and app states that read current or quiet when they were not.

**Cost:** 06c's environment column is blank until 06b has run (and says so); before, it was filled
from the default workbook whatever 06b read. 00b fails a subset study whose named CZI is in no
readable archive, where it used to pass. A study whose `groups.by_animal` was set after 06b's last
recorded run sees 06b out of date once. Stale-page set-asides are one file per page load, not one
per key.

## 2026-11-16 - Curator exports and review decisions reach the pipeline (04l / 04a / 05a / app)

**Changed:** `exportCsv` in `04l_roi_curator.py` writes every section the saved state holds work
for, not only the sections in this build (`DATA`). A section outside the build takes animal,
marker and order from the embedded provenance table and is divided by the frame stamped on its
record; its `subset` is `outside_build`, and the status line says how many came from outside. One
with no provenance row, or with positions and no stored frame, is named in a red header line
(`expWarn`) and left out. 04a's `apply_review` reads the newest `section_review*.csv` from
`reformatted/`, the export folder (one dated folder deep) or the download folder (this study's
sections only), found the way 05a finds `roi_regions*` (`find_review_csv`); `reformatted/section_review.csv`
is still a candidate. The page refuses an outline that crosses itself (`ringCrosses`): it is not
closed, a corner drag that makes one is put back, a corner removal that would is refused, and a red
header line (`polyWarn`) says why. 05a refuses such a polygon from an older export by section and
region (`ring_crosses`, listed under `REFUSED`) instead of measuring it. The download fallback
spaces the files of one export `EXP_GAP_MS` (800 ms) apart and lists each, with the count to
expect, as a link that downloads it again. The app's "Open in browser" button is removed.
Review fixes: the build is a set of (scene_uid, marker), and under multiplex (`ACQ_LAYOUT`, now
embedded) an outside section is written for every declared marker the build lacks, which also
covers a `--worklist` build narrowed on the first marker only; a section no reformat_index carries
(`CARRIED`, embedded from every marker's index; not 04p's ranked `status`, which says `measured`
for ever once a section was measured) goes out with a new appended `not_carried=1` column, not
`excluded=1` - `excluded` is the operator's and both importers store it, so a derived state there
would outlive its reason - and 05a's analysis set (and `--all-sections`) leaves it out under its
own reason; Shotgun expects its two files; the crossing messages say "crosses or touches"; 05a exits 1 on a refused crossed polygon, after writing the boxes it placed, with the
count as its last line; each export keeps its own stamp and counts while queued behind another
(`expCur`); the crossing test runs before the area floor, which now says why; a stored crossed
region is named when its section is shown; 04a prints its review counts even when zero.

**Why:** After a rebuild with a different subset, the next export silently left out curated
sections, and 05a takes the newest export. Review decisions never reached 04a: the page writes a
stamped file into the export folder and 04a read only `reformatted/section_review.csv`, while the
page's confirmation said 04a would act on it. A bowtie has shoelace area 0 in 05a and an even-odd
area in 05c, so its density was inflated or infinite. Three back-to-back downloads trip the
browser's multiple-download prompt, and refusing it lost two files with nothing saying how many
there should be. "Open in browser" opened the page on the app's per-run port in a browser that
does not mirror to disk, so work done there never reached the curation files; nothing depended on
it, so removing it was the smaller change than a notice.

**Cost:** A section curated in an older build is exported only if its record carries a frame;
records imported by 04q and never shown again in an `--rgb` build do not, and are named until the
page is rebuilt with them. Out-of-build sections take the marker from 04p's provenance row; under
multiplex the scene is written under every declared marker instead. A 05a run with a refused
crossed polygon fails until the region is redrawn and exported again (a shapeless row still only
warns). An export
in the fallback takes about 1.6 s longer. Blob URLs for the re-download links are not revoked.

## 2026-11-16 - The ROI curator does not lose work (04l / app)

**Changed:** `save()` in `04l_roi_curator.py` writes per section. Each tab keeps, per section,
what the key held (`SEEN`) and what its own record was (`BASE`) when it last synced; a save
writes only the sections whose record moved from `BASE`, on top of what the key holds now, and
takes in, through `resolvePlate`, the sections another tab saved. A `storage` listener does the
same between saves and redraws the section on screen if it was one of them. A section both tabs
changed is kept by the later save, which tells the other tab on a `BroadcastChannel`; that tab
says so in the header (`syncNote`), once. The listener redraws the section on screen without
saving it (`showPlate`), since `select()` writing the slider's plate made two tabs answer each
other's saves for ever, and drops this tab's undo snapshots of the sections it took. An idle tab's autosave now writes nothing. `save()` catches
a refused write, shows a red NOT SAVED line with the browser's reason (`saveWarn`) until a save
succeeds, and retries on the next change (a section stays changed until it is written);
"saved HH:MM:SS" is only claimed for a save that happened. `hasPlateWork` (assigned, a
landmark, or a drawn region) is the one rule for "the plate is a decision", used by `select()`,
`exportCsv` and Shotgun, and `hasRoiWork` is built on it, and the strip's plate-only colour and count use it too; Review's Clear keeps any record
`hasDecision` keeps and takes an undo mark, as do Reinstate, Drop and Reject mask, and `u`
in Review undoes the last change to the section shown and says what it undid. `roiRestoreBackup` goes through `initState`, and `adoptSeed` through
`resolvePlate`. Polygons record the plate
they were drawn on (`pl`) and `usedRois` counts them on that plate only (an older polygon counts
when the plate's ROI of that number names its region). ADD ROI names, scene uids and animal ids
go through `esc`, now declared beside `el`. In the app, the injected `setItem` mirror catches the
browser's refusal, writes to disk anyway (`Bridge.saveFromRefused`) and shows the curator's
banner, saying the file has it and the page does not. The key is then `behind`
(`SaveGuard`): every load seeds it from the file over localStorage, and a load where even that
is refused sends its saves of it aside (`saveFromStale`, `from_stale_page`), never over the
newer file; a save the page's storage accepts ends it. Such a stale load is told so as it
loads (`loadStale`), in its own box, and its banner says the decisions are set aside in
`from_stale_page`, not written, and will not come back after a reload; a stale page of a project
closed since sets aside under that project's folder. A refused snapshot (`_backup`), radius,
ROI choice or added-ROI list is written but raises no warning (those are saved only when their
own control is used, so the warning could never clear), and the warning stays until every
failing key has saved. Checks in `tests/lost_work.test.js` (a new
page suite, so 23 of 23) and `tests/test_curation_save.py`.

**Why:** found on review. A second tab's 60 s autosave or unload save wrote the store it loaded
over everything the other tab had saved since. A section curated only with polygons moved onto
the slider's plate when revisited and exported as a favourite with no plate. Review's Clear
deleted a reinstated section's polygons with no undo. A full browser store threw out of the
click with nothing on screen, and the app's mirror, reached only after the browser's write
returned, never saw those saves. A restored snapshot kept a stale `verified: "ok"`. After a
plate change the guided walk skipped a region whose ROI number an old polygon had used. A
region name typed into ADD ROI went into the page as markup.

**Cost:** each save compares every record in the tab with its last synced copy (one
`JSON.stringify` pass over the store), and reads the key once more when another tab has written
it. Polygons carry one more field. The app's mirror still rethrows the browser's refusal after
the disk write, so the page sees it as it would without the app, and says NOT SAVED too. While a
key is behind, every refused save rebuilds the injected seed script (a read of every key).
Not addressed: a polygon-only section whose plate the old `select()` already moved keeps that
plate and now exports it as `plate_only`; re-check polygon-only sections curated before this.

## 2026-11-16 - The study file and the installed app survive concurrency and crashes (project / app / updates)

**Changed:** the partial writers of the study file (`write_curation`, `_mark_synced`,
`record_run`) compare the stamp they hold with the one on disk before they read it. If it moved,
they compare what is there with the last save minus what they own (`_settings_view`: curation,
`project.runs`, `project.synced`, `project.id`/`created`, `detection.auto`). Only those moved:
memory takes them in and nothing is asked. Anything else moved: the write still goes ahead (only
its own keys) and `_foreign` makes the next full save raise `ProjectConflict` until a reload or a
forced save. A full save that finds only those moved (05b's `detection.auto` during a run) takes
them in and saves without asking; a forced save takes them in first too, so "save over it" never
erases the other copy's curation decisions, marks or run rows. The conflict box offers "Discard my changes and reload"
(its own label, not Qt's platform one), which reads the file again (`ProjectSession.reload`); Revert only went back to this copy's save. File > Save As, and a Save that would change `out_root`, ask the window's run guard
(`ProjectSession.idle_for`, wired to `MainWindow._idle_for`) and are refused with the same
message as Open/New while a stage runs. `update_apply` writes `updates/swap-journal.json` before
moving anything and removes it when the swap is settled; `recover()` puts every part back from
a leftover journal (skipped while the helper that wrote it is alive), under an exclusive
`swap-journal.lock`, at most once per process, retried on later starts and given up after three
failures (never while `app/` is missing: nothing else could recover it then); the count is kept
in the journal or a side file; a stale lock is renamed aside, never deleted from under its
new owner; a malformed journal is set aside. `app/__main__.py` runs it before the app starts; the
bundled runtime's `sitecustomize.py` (Windows and macOS) runs it only when `app/` is missing,
because every stage and worker interpreter passes through there. The replaced version
is filed as `previous` by moving the old `previous` aside first; when that fails `parked` is
kept, the old undo copy is put back whole, and the start-up message names the folder. Checks in
`tests/test_project.py`, `tests/test_project_session.py`, `tests/test_updates.py`.

**Why:** found on review. Each partial writer took the stamp on disk as its own, so B saving a
setting, then A recording one curation decision, then A saving, lost B's change without a word.
Save As rebound the runner and re-rooted the curator under a running stage. A helper that died
between moving `app` out and the new one in left an install with no `app` folder, which nothing
looked for; and a hand-over to `previous` that failed on a locked file was logged and then the
only copy of the replaced version (`parked`) was deleted.

**Cost:** a second copy of the app saving the study file now makes this copy's next Save ask
"The file changed on disk"; so does anything else writing the file while the app has it open
(`00c_channel_identity.py --accept` from a terminal writes `marker_identity`, which the next Save
used to drop silently once a run or a curation decision had refreshed the stamp). Recovery when `app/` itself is gone needs
the new `sitecustomize.py`, which only a fresh install brings (the runtime is not updated in
place), and the journal only exists from the second update after this one, because the helper
that runs an update is the copy from the version being replaced. An update cut short is reversed,
not finished: the person runs it again.

## 2026-11-16 - One sheet row is one animal; 06b's groups and workbook date the results (06b / app)

**Changed:** `ls_sampling.join` reports each sheet row two or more animals match (`shared`, from
`shared_rows`), joins none of them, and 06b stops naming both, as it stops on an animal on two
rows; Check workbook and Match the sheet say so too, and Match the sheet will not save. By number
only a cell with a single run of digits is a number (`_number`), so "Tank 3 fish 1" matches
nobody. A fill rule's `is` given as one string is that one value. 06b stops, naming the animals,
on a blank treatment no rule fills, unless `groups.by_animal` gives the animal a group or the study
has no groups at all (no group in the sheet and `groups.by_animal` empty, the "no key" case 05c
keeps). `workflow.fingerprint` takes the sampling workbook's content for `join_sampling` and
`build_results`, and `animal_metadata.csv` for `build_results` under 06b's key
(`_extra_inputs`); a key a run record lacks is judged by date, as the per-marker keys are.
While 06b is out of date for its workbook or a setting it reads, the results are too
(`_groups_reason`), so re-running Build results alone after a workbook change no longer reads
Done. `groups.by_animal` is a setting of `join_sampling`; a setting a run record holds no hash
for is not a change (`_settings_changed`), so adding it did not put every 06b run out of date.
`fish_id` follows `_number`'s one-run-of-digits rule. Check workbook shows a shared row or an
animal on two rows in red, and Load the groups lists them as left out.
`_last_ok` skips `--limit` trial runs. The study picker no longer opens `<repo>/config.json`
unasked when the last study is gone and none is active (`ensure_study`); LS_CONFIG naming it
still does. `workbook_path` moved to `ls_sampling` so the app's check and its out-of-date test
name the same file. Checks in `tests/test_sampling_text.py`, `tests/test_join_metadata.py`,
`tests/test_workflow.py` and `tests/test_studies.py`.

**Why:** found on review. Under the number rule LS1 and LS01 both joined row 1 and LS22 and LS22b
both joined row 22, and 06b wrote one row's group for both animals and exited 0; "Tank 3 fish 1"
read as 31; a rule written `"is": "303"` matched tanks 3 and 0. Blank treatments were written as
"" with exit 0, so the animals fell out of every comparison silently. Re-running 06b with other
groups left the results reading Done, though 06c takes its groups from 06b's table, and a changed
workbook changed nothing on screen. A 5-section trial was taken as the last ok run, so a stage put
out of date by a setting read Done. And the picker's fallback opened whatever `config.json` lay in
the checkout as the study (REVIEW.md rule 6).

**Cost:** a sheet whose IDs only matched because digits were glued together, or that numbered two
animals alike, now stops 06b until it is fixed. A study whose sheet leaves some treatments blank
must fill them, add a rule, or list them in `groups.by_animal`. Results built before 06b last ran
(06b's table newer than them) show out of date once. IDs with two runs of digits
(`Fish 22 (rep 2)`, `2025-03-01`, `22.5`, `T1F22`) now match nobody by number: those animals
read as missing and 06b stops, loudly, where before they could join the wrong row. 06c still reads the environment column from
the default workbook path, not `--xlsx`; unchanged here.

## 2026-11-16 - Section order survives a re-scan; resumed QC rows are current (00 / 01 / 01k)

**Changed:** `00_manifest` numbers `section_order` per (animal, marker), not per (animal, marker,
replicate letter) (`assign_section_order`). Each slide owns a block of places, as long as the scan
Stage 2 will use for it (the `chosen_variants.csv` override, else most scenes, then the earlier
letter - `02_pair_passes.choose_variants`' rule, so 00 now reads that file too), and every scan of
the slide is numbered inside it by its position on the slide. The chosen scans run 1..N with no gap
whatever letter each one has; a scan not chosen shares its slide's numbers. On resume, 01 and 01k
copy `section_order`, `slide` and `variant` of every kept `focus.csv` / `saturation_raw.csv` row
from the current manifest and drop rows whose uid is no longer in it, printing how many of each
(`01_overviews.refresh_identity`, `--force` runs included). Checks in
`tests/test_rescan_order.py`.

**Why:** found on review. A slide scanned again under another letter (`8c` beside `1b..9b`) was a
series of its own and numbered 1..k, colliding with slide 1; 01d sorts by `section_order` then
slide and 04b by `section_order` alone, so the two slides interleaved on the contact sheets and in
the atlas match. And 01 resumed past rows exactly as written, so after 00 was re-run (mounting
convention confirmed, overrides changed) `focus.csv` and `saturation_raw.csv` kept the old order
and identity, and a section gone from the manifest kept its row for good.

**Cost:** `section_order` changes for every study with a re-scanned slide (a slide with two
replicate letters for one marker, or a slide whose only scan has a letter the rest of the animal
does not): every section from that slide on is renumbered. Such a study must re-run 00, then 01
(which now refreshes `focus.csv` and `saturation_raw.csv` without re-exporting) and everything
after it that copies the column - 01d, 01g, 01l, 04a (`reformat_index`), 04b/04c, 04e (the
registration report), 04f, 04g, 04j (its analysis rows take `section_order` from `focus.csv`), 04m,
04n and 04p. Curator exports already saved (`atlas_levels.csv`,
`roi_plates.csv`, `roi_landmarks.csv`) keep the old numbers in their `section_order` column; they
join by `scene_uid`, but anything reading their order should be checked. Studies with no re-scan
get the same numbers as before. A person who overrides `chosen_variants.csv` after 00 has run gets
a gap or overlap at that slide until 00 is run again; a scan not chosen that has more scenes than
the chosen one runs past its slide's block into the next slide's numbers (02 uses only the chosen scan, and 01d drops the other once 02 has
run; 04b still matches both, as before).

## 2026-11-16 - Ingest tells the truth (00 / 00b / 01c / 01d / 01f / 01g / 01h / 01k)

**Changed:** `00_manifest` exits 1 and writes neither `manifest_files.csv` nor
`manifest_scenes.csv` when it finds no CZI, or when any file cannot be read: a name outside the
grammar, no Scenes block, a Scenes block that disagrees with `SizeS` (was only printed), an archive
that will not open (was skipped uncounted), or a `source_files` name found nowhere. `source_files`
may now name a CZI inside a zip; it was matched against the zip's own name, so the whole archive
was skipped. The paired marker check, which sat after `return 0`, now runs after the tables are
written. A QC table with no rows (`slide_layout_review.csv`, and 04a's `gaps.csv`) is written
header-only instead of leaving last run's file. 00b exits 1 on a corrupt, missing or still
extracting file or an unreadable archive. 01f exits 1 on a channel with no usable section (build) or
a section with no field (verify); 01h on a channel with too few tiles or a file it could not read,
and counts manifest files not on disk; 01c on no sections or nothing measurable, and then writes no
summary; 01k on any section it could not measure, not only those with an earlier row, with a
sentence rather than a row of `=` as its last line; 01g on sections with no overview pair, writing
no census when nothing was measured; 01d on focus.csv sections with no overview PNG, counted. Each
prints its reason last. Checks in `tests/test_manifest_checks.py`, `test_empty_guards.py` and
`test_atomic_outputs.py`.
After review: 00 compares the scene count with `SizeS` only when the header states one (ZEN
leaves it out of a single-scene file); its last line names the first files that failed and the
remedy for each cause; and a refused run draws no slide maps. 00b honours `source_files` with 00's
matching, so a subset study is not failed on slides outside it. 01c counts a named section that is
not there and exits 1 when any section was not measured; 01h says how many manifest files were
absent when it collected no tile. The technical guide gives 01c, 01d, 01f, 01g and 01h their
failure behaviour (01g's old line said it refused without raw masks; it falls back to the proxy).

**Why:** found on review (REVIEW.md rules 2 and 3). Each of these printed its problem and exited
0, so the app showed the step done; a partial 00 left the two manifest tables describing different
runs, and a stale review list read as this run's.

**Cost:** a slides folder holding one CZI the grammar does not fit now stops 00 until it is
renamed or left out with `source_files`. 01c's FAIL verdict is still a successful run: the
before-correction measurement is expected to find the artifact.

## 2026-11-15 - Study-agnostic stages that fail honestly (04a / 04e / 04f / 04g / 04i / 04o / 05a)

**Changed:** no stage converts an overview area with a literal pixel size any more.
`04a_reformat.overview_um_px` gives a section's own `um_px` from `qc/focus.csv`, else the config's
`overview_target_um_per_px`; 04f (tissue areas), 04g (object gates, now `MIN_OBJ_MM2`, and the
summary's areas) and 04i (the shared physical grid, now `PHYS_UM`, which each pass reaches from its
own scale) use it. 04e finds a section in whichever marker's section directory holds it
(`section_dirs`, the same rule as 05c and 06g). A run that skipped work it was asked to do now
names it and returns 1 with the reason as its last line, 05c's pattern: 04a (a kept section lost
or unaccounted), 04e (missing picture or plate, elastix / transformix failure, no seeds), 04f
(overview unreadable), 04g (overview missing or no tissue; the section's old `_artifact.png` is
removed), 04o (a composite not built; a marker with no colour) and 05a (a section with ROIs it
could not place, angle mismatch included). A `--limit` trial counts only the sections it was told
to do. Checks in `tests/test_section_review.py`, `test_partial_runs.py`,
`test_proposed_exclusions.py`, `test_propagate_frames.py`, `test_rgb_per_marker.py`,
`test_roi_geometry.py` and `test_wullimann_registration.py`.
After review: a 05a run over several markers ends with one line naming the markers that
failed, so a clean marker placed after a failed one no longer leaves its separator as the reason;
04g's tissue-core gate is an area (`MIN_CORE_MM2`); 04f, 04g and 04i say how many sections took
the config's overview scale for want of a `um_px`; 04f keeps the previous row of a section it
could not read, marked in a new `carried` column (`unreadable`, and `excluded` for the
already-excluded rows); `04o --verify` exits 1 on a mismatch or a section it cannot check, and no
longer writes a 256 px render over the composite when there is no greyscale to compare; and the
app's "its last run failed" is judged from full runs only, so a passing `--limit` trial cannot
clear a failed full run (`tests/test_failed_run.py`).

**Why:** found on review (REVIEW.md rules 2 and 6). Under `paired`, 04e looked in `sections/`
only, so the second marker's landmark export ended "nothing refined". `UM_PX = 5.20e-3` in 04f and
04g, and 04i's equal downsampling of both passes, put every area gate in the wrong place for a
study exported at another overview scale. Each of the skips above ended in success, so the app
showed the stage done; 04g also left a stale mask from an earlier run that 04a and 05c read as
current.

**Cost:** Run all remaining now stops at these stages when a section is skipped, where it went on
before; on the LS drive 04e's plain run fails for the 17 plate ids that have no reformatted image
(QC only, not a stage). At the LS scale every number is unchanged: the 15 px object minimum is
the same cut as 0.0004 mm2, and 04i still strides by 4.

## 2026-11-15 - The curation chain keeps hand decisions (04a / 04f / 04i)

**Changed:** `04i_propagate_to_perk` keeps hand corrections in the overrides file. Each row now
carries `source` (`derived` / `manual`) and `derived_as` (the pairing, rotation, flip and exclusion
04i wrote); a full run keeps a row marked manual, or one whose values no longer equal its
`derived_as`, in place of the derived row, says how many it kept, and copies the old file to
`<name>.<YYYYMMDD-HHMMSS>.backup` (04q's `backup_path`, imported) before changing it. A run that
changes nothing does not rewrite the file. In a file written before these columns, a row that
differs from this run's derivation, or that 04i did not derive, is kept as manual. 04i also carries
the curated section's `manual_flip`: the goal mask is mirrored after rotating, as 04a does, the
target is aligned mirrored and the angle turned back, the derived row gets `flip` = 1, and
`final_iou_256` reformats the partner with the flip. `04f_exclusion_candidates` carries the
previous row, unchanged, for a section in `excluded_sections.csv` that is no longer in
`reformat_index.csv`, and says how many. `04a_reformat --render-excluded` reports an excluded
section that cannot be rendered in its own count, not in `lost_sections`. Checks in
`tests/test_propagate_frames.py`, `tests/test_proposed_exclusions.py` and
`tests/test_section_review.py`.
After review: a kept unmarked (legacy) row stays unmarked, and the new `04i --rederive-legacy`
(also an option on the stage) replaces such rows by today's derivation after the backup, never a
row marked manual. Kept hand rows whose flip differs from their partner's `manual_flip` are listed
by name and written to `<overrides stem>_flip_mismatch.csv` (header-only when none); the flip count
is of rows written, not derivations. An exclusion carried from the partner is applied on top of a
hand row (rotation and flip kept); a hand row excluding a section whose partner is kept is listed.
`backup_path` moved to `ls_io` (04q keeps the name). 04f says why when an existing exclusions or
candidates file cannot be read. 04a removes a stale `lost_sections` file when nothing was lost.

**Why:** found on review (REVIEW.md rule 4). A full 04i run rewrote `perk_overrides.csv` from
derived rows only, so a correction typed into it was lost; a section the operator flipped got a
partner in the mirror frame (hemispheres swapped between the passes) and its `final_iou_256` was
measured against the flipped mask unflipped. After a final 04a, a re-run of 04f dropped the
excluded sections from `exclusion_candidates.csv`, and for a study with no override file the next
final reformat put them back into the analysis. 04a called an excluded section's failed picture a
kept section that "did not survive".

**Cost:** two more columns in the overrides file, and one more report file beside it. A legacy
file's rows that differ from today's derivation are kept (stale or hand-made, the code cannot tell)
until someone deletes them or runs `--rederive-legacy`; the run prints the count, and any in the
mirror frame of their partner by name.
A carried 04f row is not re-measured, so a changed threshold does not reach it.

## 2026-11-15 - Boxes carry the marker they were placed for; multiplex bookkeeping per marker

**Changed:** `05a_roi_geometry` stamps each box and geometry row with the marker the run is placing
under `multiplex`, instead of `focus.csv`'s `marker_channel`; under `paired` it still stamps
`marker_channel`, which is the section's own marker. `04p_section_provenance` keys the 04j analysis
set, the disc count and the nuclei count by (scene_uid, marker) and reads each row's values for that
row's marker. `06c_excel_dataset`'s coverage sheet counts a section as measured for a marker only
when 06a has rows for that (section, marker). New checks: a multiplex section placed for two
markers in `tests/test_roi_geometry.py` (through 05a and 06a), the per-marker verdict and counts in
`tests/test_section_provenance.py`, and per-marker coverage in `tests/test_roi_dataset.py`.
After review: under `multiplex`, 05a's `all_boxes` and 05c stop on a `roi_boxes_<m>.csv` whose
rows name another marker (a file written before this fix) and say to re-run 05a for that marker.
05c's resume counts only `--marker`'s own rows as measured, so the second marker's first run
measures every section instead of inheriting the first marker's. 06c no longer calls a section that
06a reports with zero nuclei (measured and found empty) inconsistent. 04p counts discs by each
row's marker, as 06a does. Covered in `tests/test_detect_resume.py` too.

**Why:** found on review (REVIEW.md rule 5). A multiplex scan has one `focus.csv` row, whose
`marker_channel` is the first marker, so every marker's `roi_boxes_<m>.csv` said the first marker on
every row. 06a then put both files' boxes in one group and stopped on the second marker's nuclei as
having no discs. 04p showed the last marker's 04j verdict on every row and added both markers'
discs and nuclei together. 06c reported a marker 05c had never run on as fully measured.

**Cost:** under multiplex 04p still writes one row per scan, labelled with the manifest's marker, so
that row now shows only that marker's verdict and counts. The other markers' verdicts are not in
the table; a row per (scan, marker) would need 04l's Review pane, which looks rows up by scene_uid
alone, to change as well. 04o is unchanged: under multiplex it still finds sections for the first
marker only (see the task report). A multiplex study placed before this fix has to re-run 05a
for every marker but the first before 06a, 06c or 05c will read its boxes.

## 2026-11-15 - Partial and trial runs never replace a complete output

**Changed:** a narrowed run no longer writes over the stage's complete table. `05a --limit N`
writes `roi_geometry_<marker>.trialN.csv` / `roi_boxes_<marker>.trialN.csv` beside the real pair
and archives no export; `04g --limit N` writes `artifact_summary[_<marker>].trialN.csv`; `04n --tier
X` writes `roi_worklist.X.csv` (and `--tier` now only accepts the three tier names, because it is
part of a file name). `01_overviews` and `01k_saturation_raw` read their existing rows on every run,
`--force` included, and a section measured now replaces only its own row, so `--force --limit N`
keeps every other section in `focus.csv` / `saturation_raw.csv`. Kept is not done: `focus.csv` rows
now carry `display_ranges_id` (a short hash of the ranges the PNGs were drawn with) and
`saturation_raw.csv` rows `ceiling` (the clip ceiling measured against), and a plain run resumes past
a row only while its stamp matches, so a forced run that resampled the ranges or applied a new
ceiling and stopped part way is finished by the next plain run. Rows from before the stamp are blank
and count as current, so an existing study is not re-exported wholesale. A section that fails keeps
its row marked `failed` and is retried by the next run (01 keeps it in `overview_failures.csv`, 01k
exits 1). `01 --force --limit N` no longer resamples the study-wide `display_ranges.json`.
`05a --limit` lists skipped sections like a full run. The trial names are registered in
`file_formats.json`. None of the trial names is one the app's Done check looks for. New suite
`tests/test_partial_runs.py` drives all five stages (stand-ins for the CZI reader, the reformat and
the detector).

**Why:** found on review (REVIEW.md rule 4). Each of these atomically replaced the full table with
the subset, and the stage then read as done on a fraction of the study: 05c measured N sections'
boxes, 04j called every section missing from `saturation_raw.csv` unmeasured, and a one-tier
worklist dropped the held-out sections from the record 04l and 04o filter themselves. 04i's
`--limit` already wrote a `.trialN` file; this applies the same rule.

**Cost:** a trial no longer moves the stage forward: after a trial the stage still shows as not
done until a full run. A forced 01/01k run whose section fails now keeps that section's earlier row
(marked `failed`, retried next run) instead of dropping it, so 04j keeps censoring it with the
earlier measurement until it is measured again. Two new columns. A first review of this change
caught the original version keeping rows that then read as done.

## 2026-11-15 - The curator page suites run without a study, and so in CI

**Changed:** new `tests/_curator_study.py` writes a small synthetic study (six animals LS101-LS106,
a paired AF568/AF488 layout, per-marker reformat indexes and 1x1 section, composite and thumbnail
PNGs, `roi_worklist.csv`, `section_provenance.csv`; the atlas is the shipped `plates_final`, seeded
by 04l itself). With no `config.json`, `tests/run.sh` builds the two pages from it, running the real
`04l_roi_curator.py --worklist --rgb --no-seed` and `04k_level_curator.py`, and runs every page
suite against them. A suite that can only pass against the real study goes in run.sh's
`NEEDS_REAL_STUDY` with its reason and is reported as not run (none today). The last line now
counts page suites from the files and says how many ran, against which study, and how many did
not; the hard-coded "16" is gone. A `config.json` that is present behaves as before, and an
`LS_BUILD_CONFIG` that names a missing file still skips. `.github/workflows/tests.yml` sets up
Node 22 and its header says the page suites run there.

**Why:** found on review. The page suites cover the tools hours of hand curation are made in, and
they were skipped on every machine without a study, CI included. Running them there found that
`wullimann_review.test.js` builds its page with `04x_wullimann_polygons.py` without naming a
config, so on a clone with no `config.json` it could not build and failed; it only ever passed on
machines with the operator's config, and built against that study. It now writes its own study
config through `tests/_fixture.py` and names it with `LS_CONFIG`, as `wullimann_level.test.js`
does; no assertion changed.

**Cost:** under a second here to write the study and build both pages, most of it copying the
172 MB shipped plate set into a temporary folder (removed when run.sh exits). The
synthetic study reuses the marker names and the LS-style animal ids the suites already assert on,
so they run unedited; a suite that needs a different shape of study extends the constants at the top
of the builder.

---

## 2026-11-15 - Statistics that do not depend on term order, and a multiplicity column

**Changed:** `analysis/roi_stats.R` reads every F line from `emmeans::joint_tests()` for both `lm`
and `lmer` fits (marginal, Type III-style tests; lmer df asked for as Satterthwaite explicitly),
in place of `anova()`. The caption format, the `df too low to interpret` flag and the `p`
attribute are unchanged; F, df1 and df2 now ride along as attributes too. In `stat_group4()` the
overall p used for the two-group asterisk is the omnibus F of `value ~ group4` (the fit the letters
already came from) instead of the smallest of the three term p values. Where a group has no animals
the full fit is rank-deficient and `joint_tests()` errors. With three groups present the two main
effects are then read from the additive model `treatment + environment`, the interaction line says
"not estimable" and one caption line says the main effects came from the additive model. With only
two diagonal groups (treatment fixes phase) the factors cannot be separated, so only the one-way
`group` line is printed, with the reason. A denominator df that is not finite is not printed and
the line is flagged. `analysis/plot_roi_figures.R`
walks each measure twice: once to collect every ROI's tests, then BH-adjusts them per term across
the ROIs of that series, measure and marker (`p.adjust(p, "BH")`), and draws each caption with the
adjusted p beside the raw one (`p = 0.012, BH-adjusted 0.048`). The tests are written to
`results/ROI_plots/roi_tests_<series><marker suffix>.csv` (roi, measure, term, model, F, df, p,
p_bh; `model` is full, additive or oneway) via a temp file and rename, registered in
`docs/guides/file_formats.json`. New check: `Rscript analysis/tests/test_roi_stats.R`.

**Why:** found on review. `anova()` on an `lm` is sequential, so on the 3/2/3/3 cells the F for
treatment in `treatment * environment` changed with the order of the terms, while the `lmer` branch
(lmerTest) was already Type III, so the two branches were testing different hypotheses. A minimum of
three p values is not the p value of any test. And nothing accounted for the number of regions
tested.

**Cost:** treatment and production-phase p values in the four-group figures change wherever cells
are unbalanced, and ROIs with an empty group now report additive-model main effects where they used
to report sequential ones (or, with two diagonal groups, a single group test). The asterisk still uses the raw p. The figure pass now fits every model
twice; with a dozen rows per ROI this is negligible. `joint_tests()` rounds F to four significant
figures, so the F column in the CSV is rounded too (p is not). The R figures stay switched off in the
app.

---

## 2026-11-15 - An out-of-sample false-positive rate

**Changed:** `detector_specificity.csv` (06a) gains three columns after `false_positive_rate`:
`loo_false_positives`, `loo_nuclei` and `loo_false_positive_rate` (4 decimals). For a (section,
marker) with two or more background discs that each hold at least `CUT_MIN_NUCLEI` (5) usable
nuclei - kept and not censored - each such disc in turn is counted against the cut
(`ls_overlay.section_cut`) formed from the usable values of the section's other background discs,
by `ls_overlay.is_positive`, censored nuclei positive and in the denominator as in the in-sample
rate; the counts are summed over discs. Blank with fewer than two such discs, or where
`false_positive_rate` is withheld (a marker segmented on itself). 06a's console prints, per marker,
the median leave-one-disc-out rate and on how many sections it was formed. The module docstring and
the README "Quantification" section now say the existing rate is in-sample. No existing number
changes.

**Why:** found on review. `false_positive_rate` counts a section's background nuclei above a cut
fitted to those same nuclei, so it describes the tail of their own distribution; the README and
06a's docstring called it the only independent check on the cut, which it is not.

**Cost:** the out-of-sample rate exists only on sections with two adequately populated background
discs, so it may be blank on many; the console says how many. A disc with fewer than 5 usable
nuclei is never left out itself but still feeds the cuts the other discs are counted against.

---

## 2026-11-15 - Early stages write atomically and fail honestly

**Changed:** these stage outputs, which were written in place with `open(path, "w")` now go through
`ls_io.atomic_write_csv` (a temp file swapped in by `os.replace`): `qc/tile_geometry.csv` (01e),
`saturation_<marker><suffix>.csv` (01g), 01b's pick list, 01i's review sheet, 04a's lost-sections
file, `plate_boxes.csv` (04a3b, still copied to the `_prev` file first), 04a_atlas_extract's
`plates.csv`, `seeds.csv`, `text_labels.csv`, `legend_by_page.csv` and `gaps.csv`,
`atlas_proposals.csv` (04b), `roi_regions_refined.csv` and `registration_quality.csv` (04e), and
05b's `detection_tuning.csv`; 05b's `detection_tuning.md` goes through `ls_io.atomic_save`. Columns,
column order and row order are unchanged. `01e_tile_geometry.py` returns 1 when it measured
nothing and 0 on success, and ends `raise SystemExit(main())`. `01k_saturation_raw.py` returns 1
when no section has a raw clipping record after the run (every CZI missing or failing), 0 otherwise,
and ends the same way. A new suite, `tests/test_atomic_outputs.py`, walks the AST of these eleven
scripts and fails on any text-mode `open(..., "w")` not on its allow-list (04b's curator HTML,
04e's elastix point files in a temp directory).

**Why:** found on review (REVIEW.md rules 2 and 3). The app's done check trusts these files'
presence, so a crash mid-write left a truncated CSV that read as a finished stage. 01e printed
"nothing measured" and returned None, and 01k printed "is the source drive mounted?" and returned
None, so an unmounted drive was recorded as a successful run.

**Cost:** a run of 01e or 01k against an absent drive now shows as failed in the app rather than
done. A stray `<file>.tmp` can be left beside an output if the process is killed mid-write; the
previous output is untouched.

---

## 2026-11-15 - Importing curator exports never discards curation

**Changed:** `04q_import_curation.py --write` merges into this study's entry in
`curation/ls_roi_curator_v1.json`: a section the export holds takes the export's record, a section
only the stored state holds is kept as it was, and the report counts and names the kept ones (ten,
then "and N more"). A new `--replace` drops them, as `--write` used to; the app's Import does not
pass it. Each write that changes an existing file first copies it to
`ls_roi_curator_v1.json.<YYYYMMDD-HHMMSS>.backup` (a counter on a clash); nothing overwrites or
prunes those. An import that changes nothing writes nothing and adds no backup. The file is written
through `ls_jsonio.write_json_atomic`. Other studies' entries are carried through, as before.

**Why:** found on review (REVIEW.md rule 4). The app's **Bring in browser exports** runs 04q with
`--write`, which replaced the study's whole entry with the export: sections a browser session had
not touched were printed as "ONLY ON DISK, would be lost" and then lost. The single `.backup` was
overwritten by the next import, and the file was written in place, so a crash could truncate it.

**Cost:** an import that is meant to forget sections now needs `--replace` on the command line.
Backups accumulate in `curation/` until someone removes them. The seed is now written indented with
each study's records on one line, instead of as a single line; every reader parses it as JSON.

---

## 2026-11-15 - 05c exits non-zero when it skipped sections

**Changed:** `05c_detect_rois.py` returns 1 when any section was skipped for want of a tissue mask
(`<uid>_mask.npy`) or of a shared intensity range, after writing, closing and reporting everything
as before. Its last line says how many sections were not measured and that the stage is not
complete. Measured sections stay measured and logged done; a resume measures only what is left.
ROIs not segmented inside a measured section (`roi_box_status.csv`) do not fail the run.

**Why:** found on review (REVIEW.md rule 2). The app runs stages in process and shows a stage done
on 0, so a run that left sections unmeasured looked complete, with the warning scrolled past in the
log. `app/runner.py` shows the last printed line as the failure message.

**Cost:** a run with skipped sections now shows as failed in the app and stops **Run all
remaining** at 05c, where it used to carry on to 06a with those sections missing. Nothing else
calls 05c's `main()` for a measuring run: 06j uses `--backfill-status`, which returns before this,
and 06e only counts sections on disk.

---

## 2026-11-15 - The positivity cut is per (section, marker)

**Changed:** 06a keys a section's background values, its positivity cut and its background level by
`(scene_uid, marker)` instead of `scene_uid`. Every row's `section_positivity_cut`,
`section_bg_level`, `section_bg_spread`, `section_bg_nuclei` and `n_positive`, the Abercrombie h of a
marker segmented on its own channel, `positivity_cuts.csv` and `detector_specificity.csv` now read
that marker's own cut, and `detector_specificity.csv` has one row per (section, marker) with a cut,
from that marker's background discs only. 06c's `by_section` sheet is one row per (section, marker)
with that marker's cut and counts. 05c's crop drawing, 06d and 06i already worked per marker.

**Why:** found on review. Under `multiplex` both markers share the section's uid, so their background
nuclei were pooled into one cut. With one marker's background near 100 and the other's near 5,000
the cut came out above 13,000 for both, and nuclei of either marker that their own background calls
positive were counted negative. The specificity row lumped both markers under the first one's name,
and 06c showed whichever marker's cut came last.

**Cost:** none under `paired`, where a section has one marker and every number is unchanged. A
`multiplex` study's positive counts, cuts and specificity change once 06a and 06c are re-run.

---

## 2026-11-15 - Densities are per area of usable tissue; an unsegmented ROI is not a zero

**Changed:** 05c writes `results/roi_box_status.csv`, one row per ROI: whether the box was segmented,
and the share of its outline that is on the tissue and off the artifact mask
(`usable_area_fraction`). 06a multiplies the ROI area by that share, adds `roi_outline_area_um2` and
`roi_usable_area_fraction` to `roi_measurements.csv`, and leaves a box 05c did not segment out of the
dataset. `06j_backfill_roi_area.py` (Measure > Repairs for older results) adds the area for sections
already measured, from the masks, without reading a CZI.

**Why:** two things found on review. 06a dropped every nucleus flagged `artifact` or `off_tissue` and
then divided what was left by the whole outline, so a disc half over a ventricle or under a masked
fold read at about half its density. The bias is region-correlated - Vv, Vd and POA are
periventricular - which is the kind that survives into a result looking like anatomy. And a box 05c
skipped before segmenting (under 8 px a side, a crop with no intensity range) wrote no rows, exactly
as a box segmented and found empty does, so 06a published it as n = 0 and a density of 0.0.

**How the area is taken:** points on a regular grid of native pixels over the box (at most 250,000),
each mapped to the grid and tested against the ROI shape by the rule that counts a nucleus, then
against the tissue and artifact masks by the lookups that flag one: the overview-frame mask at the
point's own position where there is one, the 256 copy where not. `area_judged_on` says which.

**Cost:** every density in an existing study changes once 06j and 06a are re-run, upward, and only
for ROIs that overlap glass, a ventricle or an artifact mask. Until 06j is run 06a divides by the
whole outline as before and says how many discs that applies to. The backfill uses the masks as they
are now, not as they were when the section was measured, and cannot say whether an old box was
segmented: that column is blank on backfilled rows and such a box stays a zero until re-measured.

---

## 2026-10-14 - One rotation step: the rotation curator is removed

**Changed:** removed `scripts/04d_rotation_curator.py`, `scripts/04h_symmetry_axis.py` and their
stages. `scripts/04a_reformat.py` (`proposed_exclusions`, `load_overrides`) applies 04f's proposals
as `auto` exclusions when the source pass has no `rotation_overrides.csv`. `app/stages.py`,
`app/workflow.py`, `app/screens.py`: Prepare runs straight through to the ROI curator. New suite:
`tests/test_proposed_exclusions.py`.

**Why.** The operator asked for one rotation step, the one inside the ROI curator. Orientation in
the 256 px frame never reaches a measurement: 05a maps every ROI back to the slide through the
frame's own affine, so a frame turned a few degrees differently measures the same pixels. The ROI
curator's Rotate is a viewing aid that leaves every coordinate in the reformatted frame, so it
cannot move an ROI either.

**What it keeps.** A study curated in 04d keeps its `rotation_overrides.csv`, read exactly as
before, and 04f is not consulted for it, so no existing frame, exclusion or ROI moves. The 04f
proposals were already applied by default in 04d; overruling one now happens in the ROI curator's
Review mode (`section_review.csv`), which 04a already merged.

**What it costs.** A new study gets no symmetry-axis pre-rotation and no flip, only 04a's
principal-axis angle. A section mounted face down now shows mirrored in the ROI curator, which
has no flip.

---

## 2026-10-14 - PCNA has no usable DAPI: segment the marker, report positive density

**Changed:** `scripts/ls_channels.py` (`paired_overrides`, validation), `scripts/ls_config.py`
(`acquisition.marker_segmentation`), `scripts/ls_segment.py` (`percentile_range`, `norm=`),
`scripts/05c_detect_rois.py` (own-channel route, per-section range, `roi_normalisation.csv`),
`scripts/06a_roi_dataset.py`, `06c_excel_dataset.py`, `06d_excel_by_slide.py`
(`denominator_withheld_reason`, positive-object `h`, `bg_false_positives_per_mm2`),
`analysis/plot_roi_figures.R` (caption fallback), `docs/nuclei-detection-after-roi-curation.md`
section 4.8. New suites: `tests/test_detect_own_marker.py`, `tests/test_marker_segmented_density.py`.

**Why.** On the AF488 (PCNA) scans the green channel obliterates the nuclear counterstain: the DAPI
plane is noise at native resolution (it is still fine at 5.2 um/px, so rotations, exclusions,
artifact masks and the 05a geometry are all unaffected). 05c segments DAPI with StarDist, so the
PCNA pass would have segmented noise. The PCNA pass had not been run, so no existing number moves.

**Decision.** A paired study can now declare a marker `segment: own` (StarDist on its own channel).
The agreed readout is PCNA+ **density**, not a fraction. The argument in 4.5 against segmenting on
the marker is relaxed for this one marker because PCNA is nuclear, and the costs it lists are
handled in the output: no fraction, no total cell density, `h` from positive objects, a per-area
false-positive count in place of a rate, and one intensity range per section instead of per crop
(a per-crop stretch makes a background disc's noise look like signal and hides dim nuclei in bright
zones). The range is recorded in `results/roi_normalisation.csv` rather than as new columns of
`roi_nuclei.csv`, to avoid a header migration on a 900k-row shared file.

**What it cost / what is NOT known.** Synthetic tests only: the plumbing is pinned, not whether
StarDist finds PCNA+ nuclei. The pilot in 4.8 (overlays, a hand count in about six ROIs, the size
check) has not been run. `plot_roi_figures.R` was edited but R is not available in the build
environment, so the edit is unexecuted. pERK output is unchanged: its rows, header and `h` are
checked byte-for-byte by the existing suites.

---

## 2026-09-04 - An ROI is an area: the atlas numbers areas, and the curator draws them

**Changed:** `04l_roi_curator.py` - ROI numbering in `region_hulls` plus `tag_rois`; the guided
walk rewritten over ROIs (`roisOf`, `usedRois`, `firstUnusedRoi`, `gRoi`, `skipRoi`); polygon
editing (`grabVertex`, `dropCorner`, `vDrag`); `secRegions` and `regionKey` repointed at polygons.
`04q` imports `roi_n`. `04a5_atlas_regions.py`, the registration path, `tests/registered.test.js`
and the `atlas_regions` stage all deleted. `guided`, `polygon` and `background` suites rewritten.

**Why.** The unit was wrong. A region is one continuous area and the atlas's dots are samples of
it, but every dot had its own number and its own disc, so Dl on a section was five or six small
circles and the plate read "seed 1 ... seed 30". Now every dot of one region on one side of the
brain carries that region's ROI number, the plate draws the ROI as a shaded area, and the operator
outlines it. 356 seeds become **134 ROIs** - a median of 4 to draw per plate against 11 to click.

**The numbering is derived, not invented.** ROIs are ordered by their lowest seed, which makes the
ROI order the same traversal `number_seeds` already establishes - down each column, columns left to
right. On plate_013 it runs Dl-left, Dm-left, Vd, Vv, Vl, then crosses the midline and back to
Dl-right.

**The seeds keep their own numbers, and that is the decision that made this tractable.**
`P.seeds[n-1]` is how three places resolve a number back to a seed, and the operator's store holds
268 curated sections whose pairs carry per-seed numbers. Renumbering the seeds themselves would
have re-labelled every one of those through a scheme with a third as many values, and nothing would
have errored. Only what is DISPLAYED and what a polygon RECORDS is the ROI number. The
seed-ordering assertions in `guided.test.js` and the partition assertion in `polygon.test.js`
therefore survive unchanged, and there is no migration.

**`commitPoint`'s guided branch was deleted rather than adapted.** It pushed a pair whose plate
coordinate was the seed's own position, `sd.xf*P.w`. Under ROI numbering there is no single `sd` -
an ROI is three to six dots - and picking a representative would have quietly changed what the
affine and the spline are fitted to. Landmarks are placed free now, section then plate.

**Two things the tests caught that review would not have.**

*Background mode became unreachable.* The guided branch in `secDown` intercepted every click, and
guided is the default, so the press-drag-release that places a background disc could never fire.
`background.test.js` reported the disc simply not stored.

*The claim machinery was dead and had to go.* `claimedSeeds`, `polySeeds`, `nearPoly`, `EDGE_TOL`
and `seed_ns` existed to stop a polygon and the discs beneath it measuring the same tissue twice.
With anatomical discs gone and landmarks carrying no seed number, `polySeeds` could only ever
return an empty list. A guard that cannot fire is worse than no guard, because it reads as one.

**Four rendering faults, found in a browser and not by any suite** - canvas calls are swallowed by
the stub, so this is the third time in this series that opening the page has been the only way to
see them. The ROI number was being drawn once per dot, printing "1" six times across Dl; the region
name collided with it at the same centroid; the polygon fill was a tint rather than a shade; and
the footer legend and the size slider still described walking numbered seeds and sizing ROIs.

**What the export says now.** `roi_regions.csv` gains `roi_n` and loses `seed_ns` and `roi_source`.
Polygon rows carry the ROI number, the region, the lobe and the vertex list, with `seed_n` and
`sec_r` blank. **No anatomical disc row is produced at all**; `roi_kind = background` rows keep
their radius and are the only circles left. `05a` drops the `roi_source` column it briefly carried.

**Reverses** the 2026-09-04 atlas-tracing entry above, which is kept: that work was measured and
built, and the reason it is not wanted is that annotating the atlas is not the workflow. The
polygon feature it was built on top of stays.

**Still outstanding:** the 130 measured sections carry 1,483 disc ROIs. They need re-drawing as
areas, after which 05a, 05c and 06a must be re-run - 05c is StarDist over every ROI and is the
expensive one. A disc is not an area and deriving one from the other would invent a boundary nobody
drew, so nothing is converted automatically. The operator's call.

---

## 2026-09-04 - Regions traced once on the atlas, registered onto every section, and refused where the fit cannot reach

**Changed:** new `04a5_atlas_regions.py` and `tests/registered.test.js`;
`04l_roi_curator.py` gains `load_region_outlines`, `REG_TOL`, `registered()`, `lmHull()`,
`nearPoly()`, `polyArea()` and an Atlas layer (`t`); `04q` refuses to import a registered
row; `05a` carries `roi_source`. `load_seeds`/`number_seeds` factored out of 04l's `main`
so 04a5 numbers seeds identically.

**Why.** Drawing a region on every section is one anatomical judgement made hundreds of
times. Tracing it once on the plate and carrying it through the operator's own landmarks is
what SHARCQ automates, and the last part of its workflow this pipeline had not rebuilt.

**This is the overlay that was removed, and the difference is a gate.** The old one warped
every atlas seed through the fit and drew them all - "ten placed ROIs produced thirty on
screen and twenty-seven in the export ... They looked like measurements." Three refusals
now stand between an outline and a row, and every one fails silently if it stops working:

*Not traced.* 04a5 proposes a convex hull for every part; only `source=traced` registers.
Running `--propose` therefore changes nothing about what 04l exports. The chain lights up
when a person traces, and not before.

*Out of reach.* Measured before it was built, over the 115 curated sections, taking each
region hull dilated 25% about its centroid as a stand-in for a traced boundary and asking
how far outside the convex hull of that section's own clicked plate points it reaches:

| | median | p90 | max |
|---|---|---|---|
| region carries a placed landmark | 0.027 | 0.049 | 0.195 |
| region carries none | 0.359 | - | 0.621 |

An order of magnitude apart. `REG_TOL = 0.08` of the plate admits 96.8% of the first and
refuses 89% of the second, and 0.08 and 0.10 behave identically - a plateau, not a
knife-edge. **It is a distance, not a containment test**, and that is the whole design: a
traced boundary lies outside its own seeds by construction, so "inside the landmark hull"
would have refused nearly every traced region. What is being asked is whether the warp there
is a short step past the fitted points or a leap.

A refusal names the region and the seed that would fix it, because a refusal nobody can act
on is just a missing region.

*No area.* A hull of three near-collinear seeds is a sliver, and warping does not give it an
interior; refused rather than exported as a region 06a would divide by.

**A registered region claims its landmarks, and that needed a tolerance.** Until a part is
traced its outline IS the hull of its own seeds, so the warped vertices land exactly on the
landmarks that produced them - and a strict point-in-polygon test calls a vertex outside.
Every registered region would have claimed nothing and its seeds would have exported their
discs alongside it: the same tissue measured twice, silently, on every section. `nearPoly`
counts within 2 canonical px (about 50 um) as inside. Caught by `background.test.js`
reporting four region rows where three were placed.

**A drawn region beats a registered one.** The operator looked at this section; the
registration only looked at the plate. And `04q` will not import a registered row - it is
derived, recomputed every load, and a frozen copy would outrank every later registration
including one from a better-traced atlas.

**What the tracing costs.** 30 seeded plates, 134 region parts. 71 of those (53%) carry
fewer than three seeds and have no proposal to adjust - Rm, Vl, Vd, Vc, Vs and the posterior
tuberculum have none at all - 29 open as a bare triangle, and only 34 as a usable polygon.
It is bounded and it is one-time, but it is drawing rather than nudging for half of them.

**Still outstanding:** nothing traced yet, so nothing registers yet. When it is, 05a, 05c
and 06a must be re-run over the 130 measured sections - a dataset mixing discs with traced
regions cannot be pooled - and 05c is StarDist over every ROI. The operator's call.

---

## 2026-09-03 - Regions are drawn as polygons; the atlas shows them as hulls, not dots

**Changed:** `04l_roi_curator.py` gains `convex_hull`, `region_hulls`, a `Region` mode
(`e`) and a hull toggle (`h`); `04q_import_curation.py` round-trips the shapes;
`05a_roi_geometry.py` gains `parse_poly` and `outline_area`; `05c_detect_rois.py` gains
`point_in_poly`; `06a_roi_dataset.py` reads the measured area. New `tests/polygon.test.js`.

**Why.** A region was a scatter of discs. Dl carries 142 seeds and Dm 114 across their
plates, so guided placement put five or six small circles on a continuous structure and
measured those circles. The atlas pane showed the same region as five or six numbered
dots, leaving its extent to be inferred.

**The lobe split is the load-bearing part, not the hull.** These regions are bilateral, and
a hull over all of a region's seeds spans the midline gap - the failure
`04f_exclusion_candidates.py` already documents for section solidity, and rejected that
metric over. Measured on this atlas: without the split the widest hull covers **0.896** of a
plate (Dl on plate_013, reaching from one hemisphere to the other) and 17 hulls exceed half
a plate. Splitting a region's seeds at every x-gap wider than `COL_SPAN` first, the widest
is **0.198** and none exceed half. Dl and Dm come out in two parts on all 17 of their
plates; POA stays in one on the plates where it is midline, which is the check that the rule
reads the data rather than cutting everything in half. 356 seeds become 134 hulls.

`COL_SPAN` is reused rather than a new threshold. It is already tuned to sit between the two
real scales - wide enough to hold a strip that drifts sideways as it descends (plate_013's
left lateral arc runs x = 0.05 to 0.13), narrow enough that a strip cannot chain across the
midline (plate_013's bilateral partners sit at 0.05 and 0.94). Both constants moved to module
level so the reuse is visible rather than coincidental.

**A polygon claims the seeds it encloses**, and that is the whole of the decoupling. The
enclosed pairs stay landmarks - the affine and the spline see every correspondence they
always did, and `guided.test.js` passes unchanged - but they stop emitting a disc row,
because the region drawn over them measures that tissue. Exporting both would count the same
nuclei twice, and the double count would grow with how carefully the section was landmarked.
The claim is derived from the geometry on every read rather than stored, so dragging a vertex
off a landmark stops claiming it.

**Nothing is warped onto the section.** The docstring, the epilogue, `app/stages.py` and
`docs/pipeline-methods.md` all still promised a live warped overlay that was removed months
ago for producing thirty ROIs on screen from ten placed. Four stale copies of one claim, now
corrected. The hull is shown on the ATLAS pane only; the operator answers it by eye.

**Three things it turned out not to need.** `05a` already mapped a disc as a 128-point
outline before bounding it, precisely because mapping a radius assumes a similarity - so a
polygon takes the same path with its own vertices. `05c` already decided membership by
mapping the centroid back to the 256 grid, so only the test changed. And `analysis_set`
already keys on `roi_kind`, which a polygon keeps, so the background-disc gate counts drawn
regions without being touched.

**What is new in the files.** `roi_regions.csv` gains `roi_shape`, `part`, `sec_poly` and
`seed_ns`, appended so a reader indexing by header is unaffected. A polygon row carries its
centroid in `sec_x`/`sec_y` - 06a's nucleus join is positional - and a BLANK `sec_r`, because
a polygon has no radius and an equivalent-area one would be a number that reads as a
measurement. `roi_boxes_<MARKER>.csv` gains `area_um2` (pi*a*b for a disc, the shoelace over
the mapped vertices for a region), `roi_shape` and `sec_poly`; `axis_a_um`/`axis_b_um` are
blank on polygon rows because they describe an ellipse. Verified that a mapped polygon's area
is |det A| times its grid area at 0, 30, 45 and 137 degrees - the polygon's version of the
`ellipse_axes` bug, which was right only at multiples of 90.

**Still outstanding:** the hull is the shape of the seed cloud, not of the anatomy. Three
seeds per lobe support a convex hull and nothing better. Tracing the real region boundary once
per plate would give a true reference shape and could be reused across every section at that
level; it is a separate curation pass and is not started here.

---

## 2026-09-03 - 04i was subtracting angles from two different frames

**Changed:** `04i_propagate_to_perk.py` converts between `04a`'s per-scan squashed frame and the
physical grid before combining angles, and writes a new `final_iou_256` column. New
`tests/test_propagate_frames.py`. `perk_overrides.csv` on disk is now stale, and so is everything
built from it - NOT re-run, see below.

**The bug.** `04a` resizes every overview to a 400x400 square *before* measuring the principal
axis, and that resize is anisotropic for any non-square scan box - `04a` says so itself in the
`report` note. So every angle `04a` reports or consumes is in a frame that belongs to that one
scan. `04i`'s `align()` measures on the isotropic physical grid. The old code did
`target = rotate(m488_physical, total488)` with a squashed-frame `total488`, and
`extra = deg - a568` with a physical `deg` and a squashed `a568`. Scan boxes here run 0.44-1.99
in aspect and paired scans differ by a median of 12%, so the two errors do not cancel. And
`align_iou` is computed *before* the mix, so it was 0.98 on sections where the delivered angle was
15 degrees off - the confidence column could not see the thing it was meant to guard.

**What the conversion is.** `ndimage.rotate(img, A)` sends a direction at angle `a` to `a - A`,
which is why `04a` rotates by `principal_angle` and not its negative. The invariant across frames
is therefore *the direction that ends up horizontal*, and a direction's angle transforms through
the resize as `atan2(w sin t, h cos t)` (physical -> squashed). Checked against `04a`'s own
`principal_angle` on a thin bar, not trusted: agrees to 0.01 degrees, the inverse map misses by 9.
A principal axis of a *blob* does not transform this way - eigenvectors do not survive anisotropic
scaling - which is why the first version of that check failed by 4 degrees on the section shape
and had to be rewritten with a bar. Only a shape that is a direction can be the probe.

**What the fix cannot do, and this is the more important finding.** The review asked for the two
256-px masks to reach IoU 0.95. They cannot. The squash survives `04a`'s crop and square-pad, so
the curated PCNA mask and the propagated pERK mask are one shape squashed two different ways, and
brute force over the full circle puts the ceiling at **0.65-0.81** on synthetic sections with
realistic box pairs. The angle fix reaches that ceiling (within 2 degrees and 0.025 IoU on all
three test cases, from 10-15 degrees off before); it does not raise it. The test gates on the
ceiling, and pins that the ceiling is below 0.95, so nobody tightens it into a gate no code passes.
`final_iou_256` is reported per section and NOT gated, for the same reason: it is comparable
between neighbours, not against a number.

**Measured on the real data before re-running anything** (12 random paired sections, read-only):
the corrected `extra_rotation` differs from the stored one by a **median of 1.0 degree, max 5.4**,
and the 256-px IoU moves by +-0.02 either way. Real sections leave `04a` near-horizontal in both
frames, which is where the two frames agree; the 37-degree synthetic case is the worst of it, not
the typical. Since `04l` curates the two channels independently and `05a` inverts each scan's own
geometry, the bug was a few-degree tilt of the pERK *picture* the operator saw, not a coordinate
error in any measurement.

**Consequence, and why nothing was re-run.** `perk_overrides.csv`, the pERK reformat
(`04a --marker AF568 ...`), `reformat_index_AF568.csv`, `sections_AF568/`, and every stage after
them are stale until `04i` and `04a` are re-run. Re-running rotates the pERK pictures by those
1-5 degrees under the **130 sections already landmarked against the current frames**, which would
move every one of those landmarks. Whether a median 1-degree tilt is worth re-curating 130
sections, or the fix is carried forward for sections not yet curated, is the operator's call, so
the files were left as they are.

---

## 2026-09-03 - Export scale is per section, and CSV fields are quoted

**Changed:** `scripts/04l_roi_curator.py` (JS: `frameOf`/`frameIn`/`syncFrame`/
`stampFrame`, per-section `K` in `exportCsv`, `csvq` on every cell in `dl`),
`tests/harness.js` (per-src Image size via `env.imgSize`),
`tests/export_frame.test.js` (new).

Landmarks are stored in the pixels of the image the section was shown with, and
that is not one number per page: a section with a colour composite is shown at
768, one 04o has not built yet falls back to the 256 greyscale, and both kinds
sit on one page. Export read `secImg.naturalWidth` once - the image on screen -
and divided every row by it, so on a mixed page the rows of whichever kind was
not active were three times too large or too small. Nothing on screen said so,
and no suite saw it because the harness's Image was 768 for everything.

The frame is now stamped on the section's record when a pair is stored, export
divides each section by its own frame, and a record with no frame is read in
the frame its rgb flag implies - the same rule 04q_import_curation.py uses when
it rebuilds a store. A store written without --rgb and opened under --rgb has
its pairs lifted into the 768 frame on draw, so it no longer lands in the
top-left ninth of the composite. The CSVs are canonical 256-px units either
way; columns unchanged.

dl() also joined with "," and quoted nothing - csvq existed but only
exportReview used it. Region names like "Rm (Raphe) ??" were one comma away
from shifting every column after them. Every cell of the three ROI exports now
goes through csvq; plain fields are byte-identical.

roi_regions_used_AF568.csv on disk is unaffected: all 153 landmarked pERK
sections had a composite (dated 2026-08-24) before the export, so K was 3 for
every row, and no field contains a comma. app/import_exports.py still assumes
k=3 for every section - unchanged in meaning by this, but it would mis-scale a
greyscale-only section on rebuild; noted for the Tier 3 plan.

---

## 2026-09-03 - Three quiet ways roi_nuclei.csv could go wrong on a resume

**Changed:** `05c_detect_rois.py` gains `check_header()` and `drop_rows()`; a resume onto a
file with a different header stops and names `06g_flag_off_tissue.py`, and `--force` drops
only the sections it is about to redo. `06a_roi_dataset.py` gains `check_join()`, which
verifies the positional nucleus-to-disc join before anything is computed. New
`tests/test_detect_resume.py`; `tests/test_roi_dataset.py` now tests 05c's real helpers
instead of a copy of its rewrite block, and adds the join check.

**Why.** All three are the same failure shape as 2026-09-02: nothing errors, the numbers
look fine, and the dataset is wrong.

**Header mismatch on resume.** COLUMNS gained `off_tissue` on 2026-09-02, and 05c appends
positionally. A resume against a file written before that put 21-field rows under a
20-field header. csv.DictReader maps the extra field to key `None`, so in 06a every NEW
nucleus read `off_tissue` as None - indistinguishable from absent - and 06g cannot backfill
a file that is half old and half new. 05c now compares the file's header to COLUMNS before
touching it, order included: a permuted header would take every appended row scrambled.
The current file is already the 21-column one, so this changes nothing today; it is the
next column that would have found this.

**`--force --limit N`.** The force path dropped every row of the marker and then
re-measured N sections. `--force --limit 5` on pERK would have silently discarded 125
sections of detection while printing that it had kept the PCNA rows. The drop is now scoped
to the todo list - exactly the sections whose rows are about to be replaced - and runs after
`load_model()`, so a model that fails to load leaves the file as it was. One consequence:
plain `--force` no longer removes rows for a section that has since left the box file. 06a
reports those instead of skipping them silently, which is the better place to notice.

**The positional join.** A nucleus names its disc by `roi_index`, its row position in
`roi_boxes_<marker>.csv` for that section, and 05a rewrites that file from the newest
export. Insert or remove a disc on a section after 05c has run and every later index on it
shifts: the background disc's nuclei are summed under an ROI, with a count and a density
that look entirely plausible. Nuclei rows carry `roi_kind` and `region`, so 06a now checks
that the box at each index agrees on both and refuses with the list of sections and the two
ways out - restore the box file the nuclei were measured against, or re-run 05c `--force`
for those uids. Sections in the nuclei file with no boxes anywhere are reported, not fatal.
Against today's 895,548 nuclei and 130 sections the check passes in 0.21 s.

**The test that was a copy.** `force_check` mirrored 05c's rewrite block on the belief that
05c could not be imported without StarDist. That import is lazy inside `load_model()`, so
the module loads fine and the tests now call the real `drop_rows`. A copy tests that the
copy still works.

---

## 2026-09-03 - 04j section gate decided on tissue, not on the frame

**Changed:** `scripts/04j_censor_clipped.py` - the section-level 1% tolerance is
now applied to `censored_fraction_in_tissue`, measured against the pipeline's own
tissue mask (`tissue/<uid>_tissue.png` from 04p `--tissue-masks`, else rebuilt
with `04a_reformat.tissue_mask` the way 04p builds it). `censored_fraction`
(frame) stays as a column; a new `gate` column says which fraction decided
(`tissue`, or `frame` when no mask could be built - counted and printed). New
`tests/test_censor_gate.py`. Column names and file names unchanged.

**Why.** "Tissue" in 04j was `DAPI overview > 0`. The overview is stretched from
the frame's 1st percentile (`01_overviews.py`, `LO_PCT = 1.0`), so `> 0` is the
frame minus its darkest percent: 81-93% of the frame on five sections checked,
against 23-41% for the real mask. `censored_fraction_in_tissue` was therefore a
second copy of the frame fraction (ratio median 1.17 on disk) and never used for
the verdict anyway - `in_analysis_set` gated on the frame. Measured against the
04p masks, **96.6% of censored pixels lie outside the tissue**, on the PAP pen
ring. A section was being set aside for clipping that no nucleus in it will ever
see, while the nuclei that will be measured sat under a mask 04p had already
written for exactly this purpose and 04j never read.

The rebuild path is byte-identical to 04p's masks on the sections checked, so
there is still one definition of tissue in the pipeline, not a fourth.

**Consequence - the analysis set changes.** Recomputed read-only against the
existing `qc/censor_raw` masks, 184 of 718 pERK sections move from set-aside to
kept (450 -> 634); none move the other way. LS53 goes from 0 measurable sections
to 9, LS85 from 3 to 45 - the two animals the 2026-08 entry said could not
support a per-animal estimate. Per animal (old -> new in set): LS37 67 -> 85,
LS45 55 -> 70, LS69 24 -> 45, LS105 25 -> 65, LS136 27 -> 36, LS138 16 -> 44;
LS22, LS61, LS87, LS120 essentially unchanged. The unevenness of censoring
across animals, which the 04m entry flagged as a biology-unrelated axis, shrinks
accordingly. Pixel-level censoring is untouched: a clipped pixel on tissue is
right-censored exactly as before.

One thing this does not settle: the 1% figure was chosen (2026-08-12) while the
denominator was the frame. It now divides by tissue pixels, which is the
quantity the rule was always meant to bound, but whether 1% of tissue is the
right tolerance is a fresh decision, and the bimodality argument in the
2026-08-12 entry should be re-checked on the new column before it is kept.

Nothing has been re-run. To take effect: `04j_censor_clipped.py` (both markers),
then `04m_sections_dataset.py`, `04n_roi_worklist.py`, and the pERK final
reformat (`04a_reformat --censor --marker AF568`) so `05c` reads a mask set that
matches the new analysis set. That is the operator's call, because it changes
n per animal.

---

## 2026-09-03 - Refresh loop tells R where results/ is; SAT flags read the raw clipping; level curator reads the configured plate set

**Changed:** `scripts/06e_refresh_loop.py`, `scripts/01d_contactsheets.py`,
`scripts/04g_artifact_mask.py`, `scripts/04k_level_curator.py`; new
`tests/test_small_fixes.py`. Three independent fixes from the 2026-09-03 review.

**06e.** The loop called all three figure scripts with no argument, and every one
falls back to `RESULTS_DEFAULT <- "D:/LS-analysis/results"`. On this machine that
happens to be the right directory, which is the only reason it worked; on any
other `out_root` the loop would rebuild the workbooks in one place and draw the
figures from another, and report success. The R side already read
`commandArgs(trailingOnly = TRUE)[1]`, so the fix is entirely on the caller: a
new `r_command()` passes `<out_root>/results`, and the test pins it as the last
argv element.

**01d and 04g.** `qc/focus.csv` now measures clipping twice: `saturated_fraction`
after the tile-field correction and `saturated_fraction_raw` before it. Clipping
is a camera event, so only the raw count says how many pixels were lost; the
corrected column undercounts by about 2x because dividing by a gain above 1
pulls clipped values back under the ceiling (2026-09-02 entry). Both the
contact-sheet SAT tag and the artifact summary were judging on the corrected
number. `saturation(row)` prefers the raw column and falls back to the old one,
so an older focus.csv still works; the summary keeps the old column and adds
the raw one so nothing joining on it breaks.

**04k.** The path was hard-coded to `atlas/plates/` while config has said
`plates_final` since 2026-08-19, and plate ids collide between the sets. A level
anchored here was therefore a `plate_NNN` naming a different image from the one
the ROI curator works on, and no file recorded which. `PLATE_SET` now comes from
`atlas_plate_set.dir` as in 04l and 04e; the page shows the original plate from
the configured set (04a's DAPI-polarity copies in `reformatted/plates/` exist
only for the old set), with `invert(1)` added to the overlay filter so it still
reads as before; the exported `atlas_levels.csv` gains a `plate_set` column.

---

## 2026-09-03 - The ROI ellipse was measured along the wrong axes

**Changed:** `05a_roi_geometry.py` gains `ellipse_axes(M, sr)` and `anisotropy(M)`;
the `anisotropy` column of `roi_geometry_<MARKER>.csv` and the `axis_a_um` /
`axis_b_um` columns of `roi_boxes_<MARKER>.csv` now come from them. Column names
are unchanged; `axis_a_um` is now always the larger. `tests/test_roi_geometry.py`
pins the rotated case.

**Why:** 05a described the ellipse a curator circle becomes on the slide by the
norms of the two columns of the linear part of the grid-to-CZI matrix. The columns
are the images of the grid's unit vectors, and their lengths are the semi-axes only
while they stay orthogonal - at a rotation of 0, 90, 180 or 270 degrees, which is
where every fixture in the test suite sat. Sections are rotated by whatever angle
the mask decided (296, 320, 314 degrees on the first three checked), and at any
other angle the two columns are the same length regardless of how stretched the
section is: at 45 degrees on a 944x1632 box both norms are 5.21 px, `anisotropy`
read 1.00 - "a circle stays a circle" - and the product of the two axes came out
15.4% larger than the ellipse's true area. The semi-axes are the singular values of
the linear part, 6.375 and 3.6875 px per grid px for that box at every angle, and
their product is |det A|, which is what the area has to be.

Measured by building the same tall box at angle 0 and 45 through the module's own
`grid_to_overview` and comparing column norms against `np.linalg.svd`: identical at
0, disagreeing at 45 by the numbers above. The new test asserts both.

**What moves:** every `axis_a_um`, `axis_b_um` and `anisotropy` value written so far,
by an amount that depends on the section's angle. `06a_roi_dataset.py` takes the ROI
area as pi*a*b from those two columns, so densities per ROI were off by the same
per-section factor. 05a and 06a must be re-run - the operator's call, not done here.
05c need not: membership is decided per nucleus by mapping the centroid back to the
256 grid, and the bounding box comes from the mapped 128-point outline, neither of
which ever read the axes.

---

## 2026-09-03 - The app covers the workflow figure; stages find config through LS_CONFIG

**Changed:** `app/stages.py` rewritten to the bands of Figure 1; `app/runner.py`,
`app/main_window.py`, `app/curator_view.py`, `app/state.py`; every stage's
`CONFIG_PATH`; `scripts/run_all.sh`; new `tests/test_stages.py`,
`tests/test_runner.py`, `tests/test_config_resolver.py`.

**The frozen build could not run a single stage.** Every script located
`config.json` as `dirname(dirname(__file__))/config.json`. From source that is
the repo root. Frozen, the scripts ship in `_internal/scripts/` and `config.json`
sits beside the executable, so the path resolved to `_internal/config.json`,
which `lsapp.spec` never bundles (only `config.example.json`). Every stage failed
at import; the self-test did not notice because it loads a curator page and runs
nothing. `LS_CONFIG` now names the file and the file-relative path is the
fallback, in all 34 scripts that read config at import; the runner exports it,
and `run_all.sh` already did for the Groovy stages, so one variable now reaches
everything.

**The sidebar covered 15 of the figure's 27 boxes.** It was a transcription of
`run_all.sh` plus the ROI-curation chain and stopped there: 04f, 04g, 04j, 06f,
06g, 04i, 04h, 04m, 04q, the atlas chain 04a2-04a4 and most of 01c-01k had no
row, and 01k - now a hard input to 04j and 01g - was run by nothing, not even
`run_all.sh`. Two listed rows could never show done, because their declared
outputs were the product of commands they did not run: "reformat" ran the PCNA
default and declared the pERK index, "atlas_extract" declared `plates_final`,
which only 04a4 writes. 05c was CLI-only unconditionally, though `work/appenv`
- the interpreter `run_app.bat` uses - has StarDist; only the .exe lacks it.

The list now mirrors the figure's bands, one row per invocation actually used to
build this dataset (three reformat passes per marker, because that is what the
`--apply-overrides` / `--mask-artifacts` / `--censor` history in this file
records), with `operator` and `reader` carried as data and shown in the window.
`tests/test_stages.py` pins it: every numbered script is a stage or in
`NOT_LISTED` with a reason (04b, 04c, 04e and the two retired Groovy files), every
row's script exists and has `main()`, every figure box has an id, no row needs a
later row.

**Three smaller things found on the way.**

  * `run_all.sh` built step 4's list and step 8's glob under `$ROOT` - the repo -
    while every stage writes under `config.out_root`. Fiji was handed a list
    that did not exist, 01c a glob that matched nothing, and `|| true` hid it.
    Both now use `out_root`, read from `LS_CONFIG`; 01k is step 10.
  * The runner's log tee emitted only on `\n`; the stages report progress with
    `\r` and `end=""`, so a 12-minute export showed nothing and then one line.
  * Export downloads all landed in `reformatted/`; the plate reframer's
    `plate_boxes.csv` belongs in `atlas/`, where 04a3b and 04a4 look. Exports now
    land beside the page. Settings changes re-root the server and the curation
    store, which used to keep serving the old tree; `ls_roi_curator_v1_size` is
    seeded back so the landmark radius survives a reload.

Verified: the three new suites and `test_config_example` pass; `python -m app
--self-test` passes with the new list (window, server, 55 rows, a curator page
rendered). Nothing under `out_root` was touched.

---

## 2026-09-02 - Nuclei were being quantified off the section

**Changed:** `05c_detect_rois.py` records a new `off_tissue` column; `06a_roi_dataset.py`
drops those nuclei the way it already drops artifact ones; new `06g_flag_off_tissue.py`
backfills the column onto a `roi_nuclei.csv` written before the column existed.

**Why:** 05c decided membership on the ROI **disc alone** - a nucleus was kept if its
centroid mapped inside the disc on the 256 grid. Nothing checked that it was on the
tissue, or even inside the scanned scene. A disc overhanging the silhouette therefore
contributed objects segmented on glass or mounting medium, and they were quantified like
any other nucleus.

**How much.** Of the 895,548 nuclei present today, **2,576 (0.29%)** sit outside the DAPI
silhouette: 1,969 of 621,906 in ROI discs (0.32%) and 607 of 273,642 in background discs
(0.22%), spread over **87 of 130** sections. **430 are not merely off the tissue but
outside the 256 frame entirely** - 429 of them a single background disc in
`LS37_s05a_sc06` sitting about **2.6 mm above the top edge of its own scene**, i.e.
measured on an area the scanner never visited. That disc is 429 of that section's 4,813
background nuclei, so **8.9% of the population setting its positivity cut** was found
outside the scan.

**Background discs are where this costs something**, and the direction is the bad one.
06a sets each section's cut from its own background discs as
`median + 3 * 1.4826 * MAD`. Objects found on glass are dim, so they pull the median and
the cut **down**, and a lower cut makes that section look **more positive**.

**What it moved.** 06a now drops 947 nuclei on an artifact and 2,576 off the tissue,
quantifying 892,025. Against the previous run: `n_nuclei` changes on **311 of 2,069 ROIs**
(median -2, worst -429); `frac_positive` on **273 of 2,054** (median +0.0004, range -0.082
to +0.022); the per-section `positivity_cut` on **28 of 130** (median -0.04%, max +2.30%);
`bg_nuclei` on 31 (max -8.91%); `false_positive_rate` on 19 (max +7.61%). Small in
aggregate, and not small on the sections that had the problem.

**The tissue definition is deliberately the one everything else uses** - 04a's
`tissue_mask()` silhouette carried through the same rotation and crop into the 256 frame
as `<uid>_mask.npy`. A different definition here would let 05c reject a nucleus the
operator had placed a disc over in the curator, which displays that very mask. Its
resolution is a real limit and is not hidden: the 256 frame is ~31 um per cell against a
7 um nucleus, so a nucleus within about one cell of the silhouette edge is judged by which
cell its centroid lands in. That is coarse at the boundary and exact in the interior,
which is where the problem cases are - `LS37_s05a_sc06` is off by **69 cells**, not one.

**Recorded, not dropped at source**, following `artifact`: 05c writes the flag and 06a
decides. The QC overlay can still show what was found, and the decision is one line to
reverse. A section with no silhouette is **skipped with a loud message** rather than
measured, because silently calling every nucleus on-tissue is the failure this check
exists to stop.

**A bug this introduced and the fix for it.** The first backfill corrupted
`roi_nuclei.csv`: 05c writes it with `csv.writer` on Windows, so lines end **CRLF**, and
`line.rstrip("\n")` leaves a bare CR on the last field. Appending a column after that put
the CR mid-line, Python's universal-newline reader treated it as a line break, and 06a saw
1,791,097 rows and a `None`. Restored from `_pre_06g_backup/` (verified byte-identical to
the original) before anything downstream ran; 06a had crashed before writing, so no result
file was touched. Both `06f` and `06g` now detect the terminator and write it back
unchanged. **06f had the same latent bug** and was only accidentally safe, because it
rewrites a middle column and passes unchanged lines through verbatim.

---

## 2026-09-02 - Clipping was measured after the tile field, and the censor mask inherited it

**Changed:** `01_overviews.py` measures clipping **before** `apply_tile_field()` and adds
`saturated_fraction_raw` / `saturated_fraction_dapi_raw`; new `01k_saturation_raw.py`
backfills those columns and writes a raw clipping mask per section;
`04j_censor_clipped.py` and `01g_saturation_map.py` read that mask instead of thresholding
the 8-bit overview; 04j gains `--marker`; new `06f_recensor_nuclei.py` recomputes the
per-nucleus flag without re-running StarDist.

**Why:** `01_overviews.py` divided by the tile field and *then* counted pixels at 65535.
`tilefield_c1` runs **0.812-1.097 and exceeds 1.0 over 54% of its area**, so a pixel
recorded at the sensor ceiling was lifted off it and stopped counting as clipped - while
its value was exactly as lost, because no correction restores what the sensor never
recorded. The column was `clipping x ~0.46`.

Measured in one run, both numbers by the same code on the same data - which is the control
the old comparison never had:

    LS45_1a.czi sc14   raw 0.283137   corrected 0.136108   (focus.csv held 0.136108)
    AF568 sections clipping >1% of frame, n=441:
        raw / corrected   median 1.989   p05 1.798   p95 2.182

**It also runs the other way, which nobody had looked for.** Where the gain is below 1,
division pushes a sub-ceiling pixel past 65535 and `np.clip(...).astype(np.uint16)` pins
it there. **165 of 1,191 AF568 sections recorded more clipping after correction than they
had, and 10 recorded some when the raw plane had none.** So the old column was not a
consistent undercount; it was a count of "pixels that were clipped **and** happened to
land where the gain was at most 1".

**The old validation was circular, and it was mine to notice because it reads as rigorous.**
04j's docstring reported a median absolute difference of 0.00000 against `saturated_fraction`
in `focus.csv`. True, and worth nothing: both sides were measured after the same correction.

**Resolution is a second understatement and it is scale-dependent** - measured with
`--native-sample`, not assumed. Downsampling only loses a clipped pixel whose neighbours
were not clipped, so sparse clipping dilutes hard and dense clipping barely at all: over
30 sections the native/overview ratio is a median 1.73 overall but **1.09** where clipping
exceeds 0.1% of frame. On the sections that matter the combined understatement is
therefore about **2.2x**, not the 3.4x that multiplying the two medians suggests.

### What the corrected census says, and what it does not

Regenerated `qc/saturation/saturation_AF568.csv`. The **fraction of sections** above 2%
clipped barely moves - 36.3% to 36.6% - because the distribution is bimodal and doubling
does not carry many across the line. **The severity roughly doubles**: the worst section
goes from 24.0% to **50.6%** of frame, and per-animal maxima follow (LS69 24.0 to 50.6,
LS53 20.8 to 42.7, LS105 13.6 to 29.5). The old "35% of sections, up to 47%" line was
right in its first half largely by luck.

**Attributed with a same-code control, because the naive comparison lies.** Comparing
against the stored pre-fix CSV showed 248 sections changing verdict - but that file dates
from 2026-08-12 and the comparison mixes the mask change with three weeks of drift in this
module. `01g --proxy` was added to measure clipping the old way with *today's* code, so the
two runs differ in exactly one thing. Against that control: the >2% fraction moves 36.3% to
36.6%, p95 0.140 to 0.259, max 0.256 to 0.506, raw/proxy median **1.884** on sections above
1% - and **only 3 sections change verdict**, all of them out of `negligible`. The mask was
badly wrong and the *classification* barely cared, because the verdicts here are dominated
by contrast inversion, which this did not touch.

The proxy ratio (1.884) is slightly below the direct one (1.989) for a reason worth
recording: the old proxy thresholded at `>= 254`, not 255, so it caught a sliver of
sub-ceiling pixels and **accidentally compensated for part of its own undercount**. That is
how a wrong measurement passed inspection for three weeks.

**And the clipping is still almost all outside the brain.** A median of **1%** of clipped
pixels fall inside the DAPI mask, covering a median 1.5% of tissue area. That is consistent
with the PAP pen stroke measured on 2026-09-01 - present in 54 of 60 sampled pERK sections
at a median 7.5% of frame - and it is why doubling a frame-level number does not double
anything biological.

### What it changed downstream

**Section level: 4 sections, exactly as predicted.** The pERK analysis set goes 454 to
**450** of 718. The four are `LS105_s05a_sc03` (0.0095 -> 0.0238), `LS105_s05a_sc11`
(0.0052 -> 0.0111), `LS105_s05a_sc09` (0.0063 -> 0.0111) and `LS61_s03a_sc11` (0.0051 ->
0.0106). The split is bimodal - the analysis set sits at p99 0.33% against a censored-out
median of 10.6% - so it was never going to be more.

**Pixel level: nothing today, and that is the honest answer.** `06f` recensored all
895,548 nuclei and the count went 0 to 0; the rewritten file is **byte-identical** to its
backup. Not a plumbing failure - `roi_nuclei.csv` covers **130 of 454** analysis-set
sections because 05c is still partway through, and the sections that clip heavily have not
been detected yet. The fix is preventive: it will bite on the remaining 324.

### AF488 was never actually checked

`LOGS.md` said "AF488 cannot clip, so there is nothing to censor". That was an inference
from the same broken test, not a measurement: AF488's display high is 37,263, so 255 in its
8-bit overview means "at or above the display high", and the question was unanswerable
rather than answered. On the raw plane **AF488 clips on 58.9% of sections**, median
0.000005 of frame, **max 0.0252**. Censoring it costs **one section** - `LS37_s01b_sc03` at
1.31%, of 788 reformatted PCNA sections - because most of the worst offenders are not in
the reformat index. Unlike AF568 the tile field does not halve it consistently; AF488's
clipping is sparse, so the old proxy scattered it both ways.

### Still outstanding: the corrected masks have not reached the frame 05c reads

**This applies to both markers and it is the one thing left undone.** 04j writes
`censor/<uid>_censor.png` in the overview frame; `05c_detect_rois.py` does not read that.
It reads `reformatted/sections_<marker>/<uid>_censor.npy` in the 256 frame, which only
`04a_reformat.py --censor` produces. Today's corrected PNGs are timestamped 2026-09-02
14:06; the `.npy` files beside them are **2026-09-01 13:40**. So:

  * the 895,548 nuclei already in `roi_nuclei.csv` are correct - `06f` sampled the raw
    overview-frame mask directly and bypassed the 256 frame entirely;
  * **every future 05c run would censor from the stale, undercounting masks**, and 05c is
    only 130 of 454 analysis-set sections in.

For AF488 it is worse than stale: `reformatted/sections/` holds **zero** `*_censor.npy`,
so PCNA has never been censored in that frame at all.

Fixing it means `04a_reformat.py --censor` for AF568 and `--censor --marker AF488`. That is
a full reformat pass which rewrites every section PNG, so it is left for a deliberate
go-ahead rather than folded into this change. **Until it runs, do not start a new 05c
pass** - or the nuclei it adds will carry the old flags while the ones already in the table
carry the new.

### Two things about the run itself

**D: went away again.** At 15:43-15:52 on 2026-09-01 both `01g` and `01k` died with
`FileNotFoundError` on paths that exist, which is what a vanished volume looks like from
inside `open()`. Same failure as 2026-08-12. Nothing was lost - 01k checkpoints per file
and resumed at 1,392 of 2,572 - but it *died* rather than waiting, so `atomic_write` now
retries five times over ~31 s and only then propagates.

**The `tilefield_c1` marker bug is still live and deliberately untouched.**
`01_overviews.py:165` loads one field per channel *index*, so AF568 and AF488 files get the
same correction despite measurably different fields (found 2026-08-12, never fixed). It
sets the exact size of the undercount above. It must not be fixed by promoting the existing
per-marker fields: at `--tiles 60` the raw AF568 field spans **0.386-3.641**, an unconverged
median rather than an illumination profile, and swapping a mild +-10% error for an
unconverged +-264% one would make the data worse. The route is more tiles, then the
`01c_measure_tile_artifact.py` gate (median pitch prominence < 2.0x), then a re-export -
and only with someone looking at the gate result.

---

## 2026-09-01 - The pen stroke nothing masks, and the 473 that had no picture

**Changed:** `--render-excluded` in `04a_reformat.py`; the pen stroke measured and
written into the stage 5-6 guide. Prompted by two operator questions: *is the pen
stroke masked*, and *why are the two channels not treated the same*.

### The pen stroke is not masked, and the thing that saves you is not a mask

The marker channel carries a PAP pen stroke around the tissue in **54 of 60 sampled
pERK sections and 0 of 60 PCNA** - median 7.5% of the frame, up to 28%. It
autofluoresces into AF568 and not AF488, and on many sections it is brighter than
the tissue.

**Two independent things guarantee 04g cannot see it.** It detects on DAPI only,
deliberately - a per-channel mask "would break the blinding" - and the stroke has no
DAPI signal. And 04g protects the rim: 6 px erosion before seeding, and growth that
escapes "along the bright tissue rim" is aborted. That is exactly where the stroke is.

**What removes it is the reformat.** 04a crops to the DAPI tissue bounding box and
zeroes outside the silhouette, and the stroke is outside the tissue in the channel
that defines both. Measured on 40 reformatted pERK sections: outside the tissue mask
the mean is **0.51 against 74.0 inside**, 144x dimmer, and **not one pixel** exceeds
half-scale. Saturated in the overview, absent from the analysis frame.

Every geometric decision is safe by the same mechanism - tissue mask, crop, 04i's
silhouette rotation, the frozen display range, and 05c's segmentation are all computed
on DAPI. **This is a safeguard nobody designed**, and it would stop holding the moment
any geometry was computed on the marker channel.

**The one place it could have leaked, and did not.** 04j censors on
`censored_fraction` - the whole FRAME - not `censored_fraction_in_tissue`, which it
records and does not use. A bright stroke could therefore have thrown away sections
whose tissue was clean. It did not: of the 264 censored out, **263 are also over the
1% tolerance inside the tissue**. One section, `LS45_s01a_sc09`, went at 15.5% frame
against 0.78% tissue. Worth knowing if that decision is ever revisited.

### 473 pERK sections had no reformatted image, for no reason

The operator's point that the two channels should be treated alike is right, and most
of the asymmetries turn out to be principled. Three are:

  * **Exclusion is decided on PCNA and propagated to pERK.** Correct: 02 pairs the two
    passes "onto the same physical sections via stage coordinates", so `a` and `b` are
    two scans of ONE piece of tissue and damage is shared.
  * **Censoring is pERK-only.** AF488's display high is 37,263, below the 16-bit
    ceiling; 04j says outright that its 8-bit test "does not generalise". AF488 cannot
    clip, so there is nothing to censor.
  * **Rotation is manual for PCNA, re-derived for pERK**, because the pERK scan box was
    redrawn and "rotations must be re-derived, not copied".

One was not. **All 593 excluded PCNA sections had a reformatted image and none of the
473 excluded pERK ones did** - purely because PCNA was reformatted and then excluded
while pERK was excluded first. Nothing depended on it until the Review mode, which
could then show an excluded PCNA section in the analysis frame and an excluded pERK
one only as the original scan. The asymmetry fell entirely on one channel.

`--render-excluded` renders them and **never writes an index row**, because being in
`reformatted/` has never been what puts a section into the analysis - the index is.
Verified: all 718 section rows byte-identical afterwards, a previously-kept image
byte-identical, 0 excluded sections in the index, and 473 excluded sections now with
one. `section_provenance.csv` goes from "2,099 in the analysis frame, 473 as the
original scan only" to **2,572 and 0**.

**Since acted on: `04g --include-excluded`, both markers.** 04g runs off the index, so
it had never seen an excluded section - which meant Review could offer a
with/without-mask comparison for a kept section and nothing for a rejected one,
exactly when you most want to know whether an artifact drove the exclusion. The
identity comes from `focus.csv`, the only table covering every scanned section, and
the summary gains an `excluded` column so a consumer joining on it cannot silently
pick up the rejects.

**Determinism was checked, not assumed, and that is what made the PCNA run safe.**
Re-running 04g regenerates the masks for the indexed sections too, and those are
already baked into the reformatted images - so a non-deterministic 04g would have
left every reformatted image stale against its own mask, silently. 25 pERK masks
were checksummed before the run and 25 PCNA ones before theirs: **50 of 50
byte-identical**. Only then was PCNA re-run.

Both markers now: a mask for every scanned section, a summary covering every scanned
section, and a column saying which rows are the analysis set. pERK 1,191 = 718 + 473,
PCNA 1,381 = 788 + 593, and all 2,572 carry an overview, a reformatted image, a mask
and artifact counts.

One thing noticed in passing and not acted on: 04a's `PLATE_DIR` is hardcoded to `atlas/plates`
while `config.atlas_plate_set.dir` is `plates_final`, so the plate rows it rewrites in
`reformat_index` describe a set nothing else uses. That is why those 101 rows moved in
the 4th decimal on this run while every section row held.

---

## 2026-09-01 - The prior steps, inside the ROI curator

**Changed:** new `scripts/04p_section_provenance.py`; a Review mode in
`04l_roi_curator.py`; `apply_review()` in `04a_reformat.py`; new
`tests/review.test.js` and `tests/test_section_review.py`.

**Four stages decide a section's fate before the ROI curator ever loads it, and it
loads only the survivors.** `reformat_index*.csv` is the list of sections that got
through, so **1,066 exclusions and 2,099 artifact masks** were decisions nobody could
inspect from the tool they spend their time in. 04d covers exclusion for the 788 PCNA
sections it was built for; nothing covered the pERK side, the sections dropped before
reformat, or masking at all.

`04p` is the join that makes them visible: one row per scanned section, all **2,572**,
from the CZI scene downstream. It is a join and not a measurement - every number already
existed - and it imports `04m`'s `classify()` rather than writing a second parser for the
same reason strings. All 1,066 parse: `tissue_damaged` 789, `no_tissue` 185,
`out_of_focus` 92.

### The comparison only works if both halves are the same picture

The obvious build showed the **reformatted** image for "masked" and the overview for
"unmasked". They are not the same frame - 256x256 rotated and cropped to the tissue
against 1632x1862 as scanned - so flicking between them changed the framing, the rotation
and the scale, and the one thing it was meant to isolate was lost in the middle of all
that.

So masking is applied **in the browser, over the overview**, which is the frame 04g's mask
actually lives in: "the same pixel grid as the DAPI overview - *not* the reformatted
frame". Three states, one picture.

**The mask is 0 clean / 1 compact / 2 elongated - values, not 0-255.** Drawn raw it is
indistinguishable from black. `brightness(255)` takes 1 to 255 and leaves 0 at 0, which
turns it into a stencil: inverted and multiplied it blacks out the artifact pixels, tinted
and screened it shows them in red. Done in CSS rather than by reading the bitmap, because
`getImageData` taints on a `file://` page - the trap this page was already written to
avoid.

### A separate file, merged - not a rewritten override

Export writes `section_review.csv`, and `04a_reformat.apply_review()` merges it over the
exclusion list. **The plan said to write `perk_overrides.csv` directly and that was
wrong.** The Review mode runs in a browser and can only download; a page that knows about
the handful of sections someone reviewed would have overwritten a file carrying
hand-entered rotations for 1,134 of them. One bad export would have destroyed work that
cannot be recovered.

Reinstating needed no new format: `load_overrides` already reads and counts
`decision="restored"` - it reports how often the 04f proposal was overruled. `mask_rejected`
is the one new column, and it is one condition in 04a; the mask file is untouched, so the
decision is reversible by deleting a row.

### Page weight, and what was not carried

2,572 rows of provenance is real content, but the first build tripled the page - 378 KB to
1.19 MB. Two thirds of that was avoidable:

  * **The three image paths are not carried.** They are a fixed function of uid, animal and
    marker, and at ~110 bytes each over 2,572 rows they were 275 KB spent restating a rule
    the page can apply. What is carried is whether each file *exists*, which cannot be
    derived. The rule now lives in two places, `04p` and `revSrc()`, and says so in both.
  * **Repeated strings are pooled.** "manually excluded: tissue too damaged to measure"
    appears 789 times and there are 222 distinct CZI files; nine columns became an index
    into a per-column list.

773 KB of table became 393 KB, and the page 718 KB. A separate JSON fetched at load would
have been smaller still and is not available: `fetch()` is refused under `file://`.

### Verified

`04p` reconciles against every upstream file: 1,066 excluded = 593 PCNA + 473 pERK,
1,506 reformatted = 788 + 718, 2,099 with a mask, 130 measured, 264 censored out.

The round trip was run end to end in a browser: place a reinstatement and a mask rejection,
reload, confirm both survive and that neither leaks into `roi_plates.csv` (still 268 rows),
export, then feed that exact CSV to `apply_review` - the AF568 run picks up the mask
rejection and leaves its 473 exclusions alone, the AF488 run picks up the reinstatement and
goes 593 to 592. Each marker takes only its own rows.

One asymmetry worth knowing, and it is not a bug: **an excluded PCNA section still has its
reformatted image, an excluded pERK section does not.** PCNA was reformatted and excluded
afterwards, so all 1,381 have a PNG; pERK exclusions were applied before reformatting. That
is why 2,099 sections can be shown in the analysis frame and 473 only as the original scan.

---

## 2026-09-01 - The curator works from disk; only the Shotgun deck needs http

**Changed:** new `scripts/serve_curators.py` and `serve_curators.bat`; corrected
`app/curator_view.py`'s rationale and the in-page message.

**The reason recorded in `curator_view.py` was stale, and it was overstating the
problem.** It said a `file://` page "throws SecurityError from `getImageData`",
which was true of an early version and has not been true for some time - the page
was changed to toggle DAPI by compositing rather than by reading pixels back, and
`getImageData` now appears in it only inside the comment explaining its absence.
Read literally, the note implied the curators do not work in a browser at all.
They do: landmarking, ROI placement, rotation, the filters and all three CSV
exports are fine from disk.

**What genuinely still needs http is the Shotgun deck**, because building a .pptx
means reading the plate and section bitmaps back - `toBlob()` on a canvas tainted
by a local image, and `fetch()`, both refused under `file://`. The page already
handles that well: it checks `location.protocol` and disables the button with a
reason instead of failing at the click.

**Fixed by serving, not by embedding.** Inlining the images as data URIs would
remove the taint, and is not viable at this size: 240 MB of atlas plates and
242 MB of pERK composites before base64's 33%, against a 378 KB page that loads
instantly - and the deck draws on the favourites, which are chosen after the page
is built, so there is no subset to embed. `serve_curators.py` is instead the
app's own `LocalServer` without the app: `out_root` as document root, an
ephemeral port, **127.0.0.1 and never 0.0.0.0** - it serves every overview and
the whole atlas, and has no business being reachable off this machine.

That also makes it the way in when the app will not start, since it imports no
PySide6. Verified end to end on a fixed port: the page, an `../atlas/` plate and
a section composite all 200.

The in-page message now names the script rather than only the app, and says that
everything else on the page works either way - the previous wording read as though
opening from disk were broadly unsupported.

---

## 2026-09-01 - Stage 06a had never been run, so every figure was DAPI density

**Changed:** `06a_roi_dataset.py` rewritten to a single pass and run for the first time;
`06c_excel_dataset.py` and `06d_excel_by_slide.py` now consume its output instead of
re-deriving it; `plot_roi_figures.R` gains a positivity series; `05a_roi_geometry.py` archives
the export it consumed; `05c_detect_rois.py` `--qc` implemented; new `tests/test_roi_dataset.py`.

**The pipeline stopped one stage short of the thing the study is about.** `05c` had finished -
883,077 nuclei over 128 sections, which later turned out to be 128 of 130; see the stale box set
below - and `results/roi_measurements.csv` and
`detector_specificity.csv` did not exist. 06a is the only stage that applies the positivity
cut, measures the detector against the background discs and computes Abercrombie. It had never
been run.

06c and 06d did not read it. They re-aggregated `roi_nuclei.csv` themselves, with their own
copy of the area and Abercrombie arithmetic, and emitted `n_nuclei` = **every DAPI nucleus**.
So `roi_dataset.xlsx`, `roi_dataset_by_slide.xlsx` and all twenty PNGs were reporting **total
nuclear density by treatment**. The pERK measurement sat unused in `roi_nuclei.csv`, one column
away. Nothing was wrong with any individual number; the file simply did not answer the question.

**06a re-scanned the whole table three times per section.** The cut filtered all 883k rows once
per uid, h did the same per (marker, region), and `by_idx` once more per uid - a few hundred
million comparisons. `06c` had already hit this and recorded what it cost: a rebuild that ran
long enough to be killed part-written, leaving a 7 KB xlsx openpyxl could not reopen. Same fix,
one pass building every index at once. **16 s** on the finished file, and the shape matters more
than that figure, because PCNA is roughly six times this.

### Two corrections to the docstring, one of them to a claim about a bug

**The stated reason for the per-section cut was one the logs had already overturned.** The
docstring justified it by a background level that "splits the animals into two groups 8,732
units apart", citing a batch effect. Restricting to clip-free sections showed the two groups are
the same - background 10,844 vs 12,300, tissue 5,542 vs 5,494 - and the 1.86x gap is *produced
by* clipped pixels pinned at 65,535 dragging the mean up. Information loss, not a gain
difference. The per-section cut stays; the reason is now section-to-section variation in a
high-baseline marker.

**The censored-nuclei rule looked like a bug and is correct.** 06a counts a censored nucleus as
positive while excluding it from the intensity median, and that reads as an inconsistency.
`04j_censor_clipped.py` states both halves outright: a censored pixel is right-censored *at the
ceiling*, so it is unambiguously above any cut, and including a ceiling value in a median biases
the statistic down. 04j also says why it matters - dropping them "would bias positive counts
down in exactly the animals with the brightest staining". Left alone, with a comment naming 04j
so the next reader does not fix it. Inert here in any case: **0 rows are censored** - 0 of
883,077 when this was written, 0 of 895,548 after the two late sections were added.

### The two aggregations had drifted on h, and nothing compared them

06a computes Abercrombie's h per **(marker, region)**, which is what
`config.detection.abercrombie._h_source` declares. 06c computed it per **(animal, region)** and
06d per **(slide, region)**. Adopting 06a moved `cells_per_mm2` by a median 1.7% and up to 10.7%.

**That is not a rounding difference, because measured nuclear diameter is not the same in both
arms.** Vl differs by 1.50 um between control and exercise, Vc by 0.99, Vs by 0.96. A per-animal
h therefore made the correction factor vary with group, injecting up to **-6.6%** into the
exercise-vs-control contrast in Vl and -1.6% on average across regions - which is exactly what
`config._effect_on_the_comparison` warns about when it says the correction is only harmless "if
h is similar between groups". Per (marker, region) keeps it a constant multiplier within a
region, so it cannot manufacture a group difference.

Worth stating plainly: **the physically more specific h is arguably the per-group one**, if that
1.50 um is real biology rather than segmentation noise. That is a scientific call, not a coding
one. The declared convention is what shipped; changing it is one line in 06a.

`n_nuclei` and `total_tissue_area_mm2` were byte-identical across the refactor on all 67 by_roi
and 96 by_slide rows - checked against the pre-refactor workbooks, which is why they were copied
aside first.

**That was true when it was measured and is not true of the files on disk, so state it
properly.** Measuring the refactor came before the two late sections were found and detected;
afterwards **5 of 67 by_roi rows and 5 of 96 by_slide rows differ**, and every one is LS120 or
LS22 - exactly the two animals those sections belong to. So the refactor changed nothing and the
extra data changed five cells; the two are separate events that a single "unchanged" claim runs
together.

### What the background discs actually measured

**False-positive rate: median 2.1%, range 0.0-8.0%, over 273,332 background nuclei.** Every one
of the 130 sections had at least 5 background nuclei, so every one got a cut.

The number that decides whether any of this is usable: **it is not group-correlated.** Control
2.2%, exercise 2.0%, and no animal's median leaves the 1.7-3.0% band - LS105 lowest, LS45
highest.

Against that, pooled ROI positivity is **13.3%** against a pooled background of **2.2%**, a
**5.9x** separation. (The median *per disc* is 7.4%; the pooled figure is the one to compare
with the false-positive rate, since that is itself a pooled ratio.) Both are a much wider
separation than the 1.23x ROI-vs-background *intensity* ratio suggested, because the cut is on a
spread rather than a level.

It remains a false-positive rate and not a negative control - the primary antibody is on the
background tissue too - so absolute positivity rates are still not defensible. Relative
comparisons between arms at matched levels are.

### Positivity alongside density, never instead of it

`n_positive`, `frac_positive` and `positive_cells_per_mm2` join the spreadsheets after the
existing columns, and two new figure series - `positive_treatment/` and
`positive_production_phase/` - join the two existing ones, which are unchanged and keep their
folder names so nothing already cited moves. 40 PNGs where there were 20.

Blank, not 0, wherever any disc behind a cell sat on a section with no cut: 0 reads as "looked
and found none".

**Both attempts to print the false-positive rate on the figures were silently clipped.** ggplot
does not wrap a subtitle and `element_markdown` does not wrap a caption; each just runs off the
panel edge. The note went to the subtitle first and vanished at the right margin, then to the
caption as one 96-character line and vanished again. It is now two caption lines under 90
characters each, broken on `<br>`. Both failures looked like a figure that had simply not been
given the note.

### Archiving the export found a stale box set

`05a` took its ROIs from the newest `~/Downloads/roi_regions*.csv` and kept no record of which
file that was. It now copies the export it used to `reformatted/roi_regions_used.csv` with a
`.txt` beside it naming the path, its mtime, and what it produced.

Doing that re-ran 05a, and the current export gives **130 sections and 2,069 discs** against the
**128 and 2,036** the measurements were built from. The operator had curated two more sections
after the last 05a run. Checked before trusting it, because a shifted `roi_index` would have
silently re-pointed every measured disc: the new set is a strict superset - all 2,036 discs keep
their index, kind, region and position, **0 misaligned**, and all 33 new discs are on the two new
sections. `05c` then measured them, 12,471 nuclei.

**895,548 rows over 130 of 130 sections - 894,601 of them analysable, the other 947 flagged
`artifact` and dropped by 06a.** Both numbers appear downstream and they are not the same
number, so which is which is worth fixing here: the file has 895,548, the analysis has 894,601.
The pERK pass really is complete now; it was 128 of 130 against the curation that exists.

### `--qc` did what its help text said

It created `qc/roi_detections/` and wrote nothing into it - an empty directory that reads like a
run which found nothing. It now writes one PNG per ROI: the DAPI crop with nucleus boundaries
drawn on it, **green counted, red found inside the bounding box but outside the disc**.

Boundaries rather than filled labels, because a fill hides the thing being judged. Drawing the
rejects is the point - a box that is mostly red means the disc is small or misplaced relative to
what was segmented, and no table shows that. Boundaries are computed with array shifts rather
than `skimage.find_boundaries`, so the frozen build carries no new import.

### Five things an independent spec review caught afterwards

Worth recording because three of them were latent rather than visible, and one was a claim
rather than a defect.

  * **06c and 06d keyed their aggregation on (animal, region), with no marker.** Invisible while
    only pERK existed, and guaranteed wrong the moment PCNA is measured: one row would have
    carried AF568 + AF488 summed under a single `n_nuclei`, with whichever marker's Abercrombie
    factor was written last. Making 06a read both markers' boxes is what turned this from
    unreachable into certain. The marker is now part of the key and a column in every sheet, and
    a two-marker fixture in the tests fails if they are ever pooled again. Today it changes
    nothing: still 67 and 96 rows, one marker.

    **And the same defect was sitting one layer downstream, which the first fix did not
    reach.** Nothing in `analysis/` mentioned a marker at all. The R figures read those sheets
    and would have drawn AF568 and AF488 points into one panel as replicates of a single
    measure - sharing a mean bar, an SEM bar and a significance test, under a y-axis reading
    "pERK-positive" - and `roi_stats.R`'s `needs_mixed()` switches on whether an animal has more
    than one row, so the five ROIs that currently have one row per animal would have flipped
    silently from `lm` to `lmer` with a second antibody standing in for a second slide. Nothing
    would have errored. `load_sheet` now filters to one marker, centrally, because it is the one
    point all three entry points pass through; `LS_MARKER` selects it; output folders, filenames
    and the pptx are suffixed for anything other than the pERK default; and the axis label names
    the marker. A marker with no rows stops with a message naming what the sheet does hold.
  * **06c's staleness check would have killed the refresh loop.** It required
    `measured == nuc_secs` exactly. But 06a runs at the head of each 06e cycle and 05c keeps
    appending throughout, so any section finishing in between leaves 06a legitimately behind -
    and 06e escalates a failed refresh into ENDING the loop. The check would have killed the
    scenario it was written for. A subset is now a warning; the reverse - 06a naming sections the
    nuclei file lacks - is still a failure, because that means the two files are not from the
    same run. Both directions are tested.
  * **The byte-identity claim above** - corrected in place.
  * **The guide contradicted itself on `--qc`**, listing it as writing nothing in the flag table
    while §8.1 described the PNGs, and §5.4 still carried the 128-section / 883,077-row counts.
  * **§5.4 described 06a's censoring rule as "keep them in the count, drop them from the
    intensity statistics"** - which is two thirds of it. The missing third is that a censored
    nucleus is counted POSITIVE without consulting the cut, and that is the part that looks like
    a bug in the code. Now stated outright, with 04j quoted.

### The marker assumption displaced twice more before it was cornered

Three review rounds, and each one found the same defect one layer further down. Worth recording
as a shape rather than three separate fixes: a pipeline built for one marker does not announce
where it assumed that, and every place it did produced plausible numbers rather than an error.

Round 1 found it in 06c/06d's aggregation keys. Round 2 found it in `analysis/`, which had no
mention of a marker at all. Round 3 found the last two:

  * **`detector_specificity.csv` is read directly, not through `load_sheet`**, so it never
    inherited the sheet filter - and it is the one number on a positivity figure that must not be
    pooled, since it is what stops the positivity being read as absolute. Measured on a synthetic
    two-marker file: unfiltered gives median 2.6%, range 0.0-45.0% over 180 sections against the
    true 2.1%, 0.0-8.0% over 130. Now filtered by a shared `filter_marker()`.
  * **`06e_refresh_loop.py` ran `Rscript` with no `LS_MARKER`**, so it would have spent the whole
    PCNA run - the long one it exists to babysit - redrawing unchanged pERK figures and reporting
    success. It now reads which markers 06a has measured and runs the script once per marker.

And a fourth round found two more, one of them the worst of the set:

  * **`05c --force` opened the shared `roi_nuclei.csv` in `"w"`.** The two markers append to one
    file, so `--marker AF488 --force` would have discarded every pERK row - ~895,000 of them,
    hours of irrecoverable detection - and a forced pERK re-run would have deleted the PCNA ones.
    Nothing errors; 06a and 06c would simply report the missing marker at 0 of 130. This is the
    same hazard Phase 3.1 removed from 05a's box files, one stage later, and the previous commit
    had scoped 05c's *reads* to the marker while leaving the write mode alone. A forced run now
    rewrites the file keeping every other marker's rows, through a temp file and one atomic
    replace, because a half-written `roi_nuclei.csv` is the whole dataset.
  * **06a's own printed summary pooled the markers** - the one place round 3 did not reach after
    fixing the same thing in 06c's summary and in the R caption. An h range spanning two markers
    is not a range of anything: pERK 9.4 and PCNA 6.0 would print as "6.0-9.4" and destroy the
    check that a large deviation means the h grouping changed. And the false-positive rate is the
    number the operator is told to stop and read before building any figure on the cut - filtered
    on the figure, pooled in the console.

Two smaller ones from round three: 06c's printed summary still totalled by sample alone, so
each animal appeared twice with identical pooled figures against per-marker section counts; and
`marker_label()`'s fallback was unreachable, because `[[` on a named character vector throws for
an unknown name rather than returning NULL, so an unrecognised marker would have died with
"subscript out of bounds" instead of printing its own id.

A fifth round found three more, and the shape held to the last one:

  * **06a's Abercrombie fallback `h_all` was a single mean over both markers**, and it is not an
    edge case: background discs carry region `__background__`, which is never a key in the
    per-(marker, region) table, so **every background row takes the fallback** - 586 of 2,069.
    With PCNA at roughly six times the volume it would have set the correction factor on pERK's
    background rows, changing a published number with the other antibody's nuclei. The per-marker
    table was right; the line below it was not.
  * **`app/import_exports.py` replaced the curation store wholesale.** The guide says curating
    PCNA cannot disturb the pERK placements, and that is true of the curator page - one store,
    disjoint uids - but not of the documented recovery path: a PCNA-only export imported without
    `--merge` drops every pERK placement. It now refuses when replacing would drop sections the
    export does not mention, names them, and points at `--merge` or `--replace`.

    **This shipped once as documentation with no code behind it, and that is worth recording as
    its own failure.** The patch that wrote it applied its docstring hunk and silently failed to
    match the code block - the script printed one "changed: True" for the whole file, and what
    was checked afterwards was a syntax parse and a grep for an import, neither of which touches
    the thing that was meant to change. So the docstring promised a refusal, an operator would
    have omitted `--replace` expecting one, and got the wholesale replacement: strictly worse
    than before it was written. `tests/test_import_exports.py` only ever called `rebuild()`,
    never `main()`, which is why nothing caught it. It now calls `main()`.

    The general lesson, since the same escaping fault bit three separate patches in this branch:
    a bulk string-replace that reports one boolean for a whole file cannot tell a partial match
    from a complete one, and a syntax check will not either. Verify the specific line.
  * **`plot_by_sample.R` and `plot_by_slide.R` were referenced nowhere** - not the README, not
    the guide, not 06e, not `app/stages.py` - while writing four of the shipped figures. That is
    why they sat for a day drawn from the old h. 06e now runs all three R scripts, per marker.

Three smaller ones from the same round: the guide claimed 04l *refuses* `--analysis-set` for
AF488 when the `SystemExit` is unreachable behind its own caller's guard, so it quietly narrows
only the pERK side; 06d's docstring still said 128 sections; and 05c's resume built a dict per
row of `roi_nuclei.csv` to collect one column - about five million of them once PCNA is in the
file, on the resume of the run this stage exists to make resumable.

**`all_boxes()` now checks the invariant instead of asserting it in a comment.** Scene uids being
disjoint across markers is what makes 06a's `(scene_uid, roi_index)` join correct - the index is
a position in the per-uid box list - so a collision would pair every nucleus on that section with
the wrong disc, silently. It was stated in three comments and verified nowhere; it now raises.

`app/stages.py` had `excel_sample`, `excel_slide`, `join_sampling` and `refresh_loop` still
declaring `needs=["detect"]`. 06c and 06d hard-require `roi_measurements.csv` now, so the graph
said something the code no longer did - and the file's own docstring calls a disagreement with
`run_all.sh` "a bug here".

### Smaller things

  * `run_app.bat` used the Python on PATH, which has no PySide6, and `lsapp-crash.log` was a
    bare `ModuleNotFoundError` traceback. It now prefers `work/appenv` - the same 3.13 venv
    `build_app.bat` freezes the exe from and `refresh_loop.bat` already used - and the ImportError
    branch names the running interpreter and the fix instead of only the exception.
  * `06e_refresh_loop.py` runs 06a at the head of every cycle. Without it a cycle would rebuild
    the spreadsheets from the previous cycle's counts; 06c refuses a 06a that predates the nuclei
    file rather than doing that quietly.
  * `06c.main()` and `06d.main()` take an explicit argv. They parse their own, and 06e's flags
    reach them through `sys.argv` - `--interval 1800` would have aborted the cycle with exit 2.
  * `tests/test_roi_dataset.py`: the cut is a spread and not a percentile, a section one
    background nucleus short of five gets blanks and not zeros, h excludes artifact nuclei, area
    is the ellipse - and **06c's totals equal 06a's**, which is the regression that would have
    caught the h drift.

---

## 2026-08-29 to 2026-08-31 - quantification, the datasets and the figures

Not written up here at the time. The reasoning for this span is in the commit messages, which
carry it in full - `git log 1eb2fdb..bd30e6a` - and this is an index rather than a second
telling.

  * **05a and 05c** (`0538f98`, `5a12a0c`): the curator's ROIs placed on the slide, then nuclei
    segmented on DAPI with the marker measured inside each mask.
  * **06a, 06b** (`5a12a0c`): the positivity cut and the Abercrombie correction, then the
    unblinding join. Written, and - see above - not run until 2026-09-01.
  * **Abercrombie** (`af82e53`, `10d9494`): sections are 14 um and consecutive, so what is
    counted is profiles and neighbours double-count a boundary nucleus.
  * **06c, 06d, 06e** (`5073714`, `6fa4063`, `64e73aa`): the spreadsheets, the per-slide level,
    and the hourly rebuild with a stall detector.
  * **The figures** (`6b6d73f`, `f7fe3b6`, `ed5374f`, `bd30e6a`): one measure and one level;
    points became sections rather than slides after keying by slide reduced Dm's sea-control
    group to a single point; a singular fit says what it means because four of ten ROIs are in
    that state; Tukey letters are drawn only when they separate something, and the caption says
    so when they do not.
  * **Shotgun by region** (`0524cfc` and the working tree): the favourites as a PowerPoint,
    split by treatment, cut by plate or by atlas region.

---

## 2026-08-13 - The atlas was 101 fragments, not 101 plates. Rebuilt to 68 real plates.

**Changed:** three new scripts - `04a2_atlas_remerge.py`, `04a3_plate_reframe.py`,
`04a4_plate_rebuild.py`. Nothing overwritten: output goes to `atlas/plates_merged/` and
`atlas/plates_final/`, alongside the originals.

**The operator reported that some atlas plates are cut through. The cause is worse than that.**
`04a_atlas_extract.py` treated every image XObject in the PDF as a plate, and PDFs routinely store
one large bitmap as several horizontal **strips**, each its own XObject. Measured on the source:
**101 XObjects, 47 actual figures.** More than half the reference set was a fragment.

Detected exactly, not by heuristic - strips of one image share their x-range to within 2 pt and
abut in y with a gap of **0.00 pt**:

    page 8:  x 106.0-507.4  y 424.1-587.2  px 1226x498
             x 106.0-507.4  y 587.2-750.1  px 1226x498     <- same image

Tissue running off an edge: **83 of 101 before, 3 of 47 after merging.**

**This is very likely a large part of why atlas matching never worked.** `04c` scored every section
against a reference set in which over half the entries were partial sections - a top-of-brain strip
and a bottom-of-brain strip presented as two independent plates. Together with the polarity bug
found yesterday, the reference set was wrong in two independent ways at once.

**One thing the merge cannot decide.** A figure often holds more than one section: of the 47, 30
hold one, 14 hold two, 2 hold three, 1 holds four - about **68 real plates**. Where one section ends
and the next begins is an anatomical judgement, not a geometric fact about the PDF, so `04a3` puts
it in front of the operator. Boxes are **proposed** from the tissue bands, so the 30 single-section
figures need no interaction and only the 17 multi-section ones do.

**Seeds are carried exactly at every step**, never re-detected: a fraction of the old strip becomes
a point in PDF page coordinates, then a fraction of the merged figure, then a fraction of the final
crop. **316 seeds, 0 unmapped, 0 orphaned** through the whole chain. Crops are **rendered from the
PDF**, not resampled from the extracted JPEGs, so the final plates are sharper than the originals
and in colour.

**Also checked for the bug that broke the ROI curator.** The reframe tool's call graph was extracted
from the generated HTML and searched for cycles before shipping: none.

Provisional `atlas/plate_boxes.csv` was written from the auto-proposals so the chain could be tested
end to end; exporting from `04a3` overwrites it.

**Not yet switched over.** `04l_roi_curator.py` still points at the original `atlas/plates/`.
Pointing it at `plates_final/` is a one-line change, to be made after the reframing is reviewed -
and `04c`/`04e` are worth revisiting against a reference set that is finally whole.

---

## 2026-08-13 - ROI curator was unusable: render/select/onSlide was an infinite cycle

**Changed:** `04l_roi_curator.py`. The render cycle is broken, interactions update one strip cell
instead of rebuilding the whole strip, and all 101 plate images are preloaded.

**The bug, and it was mine.** `render()` called `select()`, `select()` called `onSlide()`, and
`onSlide()` ended with `render(true)`. On load that recursed until the stack blew, leaving the page
half-built with dead handlers - which is exactly what the operator described: it looks like it
rendered, but no button does anything. It was there from the first version of the file; nobody had
tried to use it until now.

**Why I did not catch it.** Every check I ran on this file was static - Python-side syntax, embedded
JSON, asset paths, and ported copies of the affine and TPS maths tested in isolation. All of those
passed, because none of them ran the page's own control flow. The transform maths was verified
against ground truth and is fine; the thing that was never exercised was the part only a browser
runs.

Fixed and verified by extracting the call graph from the generated HTML, stripping comments, and
searching it for cycles: **NONE**.

**Two performance faults found alongside it, both real.**

*Every interaction rebuilt the entire strip* - up to 87 cells with their images - via
`el("strip").innerHTML = ...`. Placing one landmark did a full DOM rebuild. Now `paintCell(uid)`
updates the single affected cell and `counts()` updates the header; the full rebuild happens only
on load and on animal change. Landmark click now triggers **0** strip rebuilds.

*Every slider step reloaded a plate JPEG from disk.* Scrubbing across the 101 plates meant 101 file
reads and decodes. All plates total **7.4 MB**, median 71 KB, so they are now preloaded as decoded
`Image` objects at startup and changing plate is just a canvas draw.

---

## 2026-08-13 - ROI curator records plate assignments independently of landmarks

**Changed:** `04l_roi_curator.py` gains an explicit `assigned` state, a **No ROI here** marker, and
a third output. Export now writes `roi_plates.csv`, `roi_landmarks.csv` and `roi_regions.csv`.

**The gap it closes.** The export wrote nothing for a section carrying fewer than three landmarks -
which discarded precisely the case where the operator had looked at a section, decided which plate
it was, and decided it was not worth landmarking. A plate assignment is a judgement in its own
right and now survives on its own.

`roi_plates.csv` carries a `status` per section:

  `registered`  3+ landmark pairs, regions warped
  `plate_only`  a plate was chosen deliberately, no landmarks placed
  `no_roi`      explicitly marked as having nothing to measure

**The trap avoided.** Selecting a section creates its state object, so a naive "has state" test
would have recorded a plate_001 assignment for every section merely clicked through in the strip.
`assigned` is set only by a real slider move - `oninput` fires on user interaction and not when
`.value` is set from script - or by the explicit **Assign plate** button. Verified across six
states: never touched, selected-but-not-moved, slider moved with no landmarks, marked no-ROI, two
landmarks, four landmarks. Only the last four produce rows, and only the last produces landmark and
region rows.

The strip now shows three states rather than two: purple registered, blue plate-only, faded no-ROI.

---

## 2026-08-13 - The two stages linked: 04l's landmarks now seed 04e's registration

**Changed:** `04e_register_elastix.py --from-landmarks`. Reads `roi_landmarks.csv` from the ROI
curator, uses the operator's clicked pairs to initialise **and** constrain an elastix registration,
and carries the atlas region seeds onto the section through the composed transform. Output:
`registered/roi_regions_refined.csv`.

**What it adds over the curator alone.** `04l` interpolates through the clicked points - an affine,
or a thin-plate spline from six up. That is exact *at* the landmarks and guesswork *between* them.
This seeds elastix with the same pairs and then lets mutual information use the **image content
between** the landmarks, which is the part no interpolation through a handful of points can know.
Each stage optimises MI and the Euclidean distance between the pairs, weighted by
`--landmark-weight` (default 1.0, equal - the honest starting point, not a tuned one).

**Three things had to be got right, and two of them failed first.**

*The direction.* Plate **fixed**, section **moving**, so elastix's transform maps plate coordinates
into section coordinates and transformix carries the seeds the right way. Verified on a synthetic
case with a known affine: seeds landed within **0.01 px** of ground truth.

*Multi-metric needs per-metric components.* The first run died with an opaque
`Internal elastix error`. The log showed the landmarks loading correctly, so the failure looked
unrelated to them; the real cause was `the fixed pyramid schedule is not fully specified` -
`MultiMetricMultiResolutionRegistration` needs one pyramid, interpolator and sampler entry **per
metric**, not one in total.

*Scale.* With that fixed it failed again: `Too many samples map outside moving image buffer:
289 / 4234`. A 1095 px plate against a 256 px section is a 4x scale difference no rigid stage
absorbs. The landmarks already contain that scale, so they are now used as the coarse
initialisation - the plate is resampled into the section frame by the landmark affine first, and
elastix is left with only the residual. Composition is then simply affine-then-elastix, and the
seeds go through both.

**Also fixed: `load_seeds` was dead code with a false docstring.** It claimed to carry seeds through
the reformat geometry and only rescaled by the original plate size, and nothing called it. Now it
is called, and correct, because `--from-landmarks` registers against the **original** plate - so
original-plate pixels are the right frame and no geometry has to be re-run. Same reasoning `04l`
uses for displaying the original plate.

**Tested end to end on real images with synthetic landmarks** (tissue-extreme correspondences -
enough to exercise the path, not the anatomy): 3 sections, 66 seed positions, 0 failures, **100% of
seeds landing inside the section frame**, moved a median of 18.7 px from the landmark-affine
position. Those test artifacts were **deleted** afterwards so they cannot be mistaken for real
curation; `--from-landmarks` correctly refuses to run and points at `04l` when the file is absent.

---

## 2026-08-13 - Registration handout: three things acted on, one already right, one still to do

**Changed:** `04e_register_elastix.py` gains a rigid pre-stage and sets its metric explicitly;
`04l_roi_curator.py` gains a thin-plate spline above six landmarks.

The handout independently reaches the same conclusions this project reached by measurement - no
salmon volume so ABBA/QuickNII/DeepSlice/brainreg are out, level assignment is manual, the task is
2D-to-2D cross-modality registration per plate, QuPath downstream. Agreement from an independent
source is worth recording; the useful part is the four specifics.

**1. Mutual information - already right, verified rather than assumed.** The handout says a
cross-modality metric is essential and to set it explicitly. Checked: elastix's default parameter
maps already use `AdvancedMattesMutualInformation` for rigid, affine and B-spline. Now set
explicitly anyway, so the intent survives a change in elastix defaults.

**2. Rigid before affine - was missing, added, and the gain is small.** Measured on 8 sections:
median post-registration IoU **0.639 -> 0.647**, better on 4, marginally worse on 3. Kept because
it is the right ladder and costs one cheap stage, not because it transformed anything.

**3. Thin-plate spline above six landmarks - added, reversing my own earlier argument.** I had
rejected a TPS on the grounds that it invents deformation between landmarks. That is true at 3-4
points and false at 8-12, and the handout is right that an affine cannot follow the local
distortion sectioning puts into a slice. `04l` now uses an affine from 3 pairs and switches to a
TPS at 6, showing which is live.

Verified against a synthetic affine-plus-local-bump ground truth: **exact at the control points**
(max error 1e-13 px) with held-out error of **4.63 px at 6 landmarks, 1.33 at 8, 0.87 at 12**. That
puts a number on the handout's "6 to 10 points" advice.

The residual display changes meaning with the transform and now says so: a TPS interpolates its
landmarks exactly, so its residual is **zero by construction and carries no information**. Read the
residual while it is an affine; read the overlay once it is a spline.

**4. Direction - checked, and 04e is correct for its purpose.** The handout says to warp the atlas
onto the section so the real data stays undistorted. `04e` registers with the plate as *fixed* and
the section as *moving*, which is what makes elastix's transform map plate coordinates into section
coordinates - the direction needed to carry region seeds onto the section. Its resampled image is
the section in plate space, which would be the wrong thing to measure on; confirmed by grep that
**nothing outside 04e reads `registered/`** - it is QC only.

**Still to do, and it is the best remaining idea in the handout:** elastix accepts manual
corresponding points to seed a registration. The landmarks the operator is already clicking in `04l`
could seed `04e` directly, so hard sections get human help instead of hand-tuned parameters. That
links the two stages and is the natural next build.

**Not pursued: BigWarp (Path 1).** `04l` is functionally that - landmarks, live warp, TPS - in the
browser, without a Fiji install or a per-section round trip.

---

## 2026-08-13 - Atlas plates were being matched in the WRONG POLARITY. Operator's catch.

**Changed:** `04a_reformat.py` inverts atlas plates before anything else, so a plate ends up in the
same polarity as a DAPI section - cell-dense bright, tracts and ventricles dark, background black.
All 101 plates regenerated.

**The operator asked whether the atlas images could be turned negative and then matched. They were
right, and my earlier test of that idea was invalid.** Nissl stains cell bodies **dark** on white
paper; DAPI is **bright** where cells are. For the two to correlate, cell-dense must be bright in
both. `04a` never inverted: it used the light-background branch to find the *mask* but stretched the
*raw* image, so every plate carried inverted contrast relative to every section. In-tissue mean of
the reformatted plates was 58 out of 255 - the cell-dense tissue was the dark part.

**Why "I already tested inversion" was wrong.** The giRAff test earlier today scored an `inverted`
polarity and found nothing, but it inverted the *already-reformatted* plate. The stretch is
asymmetric - median − MAD to median + 4 MAD - so applied in the wrong polarity it clips away the
cell-dense end before there is anything left to invert. Inverting first is not the same operation,
and the measurements differ.

**Re-measured, rank correlation between serial order and best-matching plate:**

| | LS45 | LS120 | LS22 | LS37 |
|---|---|---|---|---|
| silhouette IoU (04c) | -0.05 | 0.00 | 0.17 | -0.04 |
| intensity, wrong polarity | -0.18 | 0.00 | -0.02 | - |
| intensity, correct polarity | -0.04 | 0.02 | 0.18 | 0.15 |
| **shape + intensity, correct polarity** | **0.09** | **0.25** | **0.33** | **0.06** |
| SIFT features, correct polarity | 0.15 | 0.03 | -0.07 | - |

The combined score is **positive in all four animals** where the signs were previously random. That
is a real improvement and it is the operator's, not mine.

**It is still not enough to assign levels automatically.** A correlation of 0.33 explains about a
tenth of the variance in serial order. SIFT adds nothing - about 9 good matches per pair out of 400
keypoints each, which is noise. So `04l`'s manual plate selection stands.

**But the fix matters independently of matching, which is the more important point.**
`04e_register_elastix.py` registers each section *to* a plate, and correlation- and
mutual-information-based registration both degrade when the two images have opposite contrast. Every
registration run so far has been fighting the polarity. Anything downstream of `04e` should be
re-run.

`04l_roi_curator.py` is unaffected - it deliberately shows the **original** plate, not the
reformatted one, because the region seeds are fractions of the original.

---

## 2026-08-13 - ROI curator: SHARCQ's workflow rebuilt for the salmon atlas

**Changed:** new `04l_roi_curator.py`, writing `reformatted/roi_curator.html`. 788 sections, 101
plates, 316 region seeds across the 24 labelled plates.

**Why manual, and why that is not a retreat.** Automatic level assignment has now been measured to
fail twice - `04c` on silhouette IoU (order-vs-plate correlation -0.05 to 0.17) and giRAff's method
on registered-intensity cross-correlation (-0.18 to +0.09). SHARCQ, the peer-reviewed tool for this
exact task, **also picks the plate by hand**: its user scrolls to the AP coordinate by eye, then
clicks numbered corresponding points. What it automates is the landmark registration, the warping,
and the per-region counting. That is what this rebuilds.

**Interaction.** Scrub the plate slider, then click matching points - section first, then plate.
From three pairs the atlas region seeds are **warped live onto the section in their atlas colours**.
That overlay is the real check: it shows immediately whether Dl, Dm, Vv and POA are landing where
they belong, which a residual number cannot.

**Three decisions worth recording.**

*Affine, not a spline.* Three or more pairs determine an affine by least squares. A thin-plate
spline through 3-6 landmarks would fit them exactly and invent deformation between them that
nothing measured. SHARCQ uses the same class of transform from the same input, and
`04e_register_elastix.py` remains available for a B-spline refinement once an assignment is trusted.

*The plate is shown in its ORIGINAL form, not reformatted.* Seeds are recorded as fractions of the
original plate, so using the original avoids carrying them through the reformat's
rotate-crop-pad-resize chain - which `04e` notes is not invertible from the index alone.

*Per-landmark residuals are displayed and flagged above 25 px*, so a mis-clicked pair shows up as a
large error rather than quietly dragging the whole fit.

Affine solver verified against a known transform: exact with three clean pairs, and with clicking
noise the least-squares fit beats the noise (2.0 px click noise gives 1.97 px recovery error over
6 points; 5.0 px gives 3.13 px over 10).

**The subset selects itself.** Only 24 of 101 plates carry seeds - plate_009 to plate_032,
telencephalon and POA, 8 regions (Dl 142, Dm 114, Vv 16, POA 16, Vd 10, Vl 10, Vs 4, Vc 4). A
section assigned anywhere else has no regions to receive, so there is no reason to place landmarks
on it. That bounds the manual work without anyone having to decide a cutoff.

Output: `roi_landmarks.csv` (every pair with its residual) and `roi_regions.csv` (warped seed
positions in the reformatted section frame).

**Still outstanding:** the caudal plates carry no region labels at all, so the SBN nodes named in the
plan - vTn, TPp, PAG - cannot be reached until those are annotated.

---

## 2026-08-13 - SHARCQ, giRAff and DeepSlice assessed; giRAff's method tested and it fails here

**Changed:** REFERENCES.md gains all three. No code change - this records an assessment and a
measurement.

**None can be run against the salmon atlas.** SHARCQ is MATLAB bound to the Allen or
Franklin-Paxinos 3D atlas; DeepSlice is a CNN trained on ~920k virtual sections rendered from a
volumetric mouse template, and there is no salmon volume to render from - the atlas here is 101
discrete plates from a book; giRAff needs the Allen template volume.

**giRAff was the one genuinely untested idea, and it was tested.** It differs from `04c` in scoring
*registered image intensity* by cross-correlation rather than silhouette overlap. Built a regional
cell-density map per section - rim eroded, interior re-stretched, smoothed - and per plate, then
measured the same rank correlation between serial order and best-matching plate:

| animal | n | direct | inverted |
|---|---|---|---|
| LS45 | 87 | -0.18 | -0.06 |
| LS120 | 68 | 0.00 | -0.11 |
| LS22 | 60 | -0.02 | 0.09 |

Against `04c`'s silhouette figures of -0.05, 0.00, 0.17, -0.04. **No improvement in either
polarity.** Interior intensity carries no more level information here than shape does, so the
failure is not specific to silhouettes - it is the pairing of this DAPI with these Nissl plates.

**Two identified causes, and both are fixable in principle.** The interior *does* carry real
architecture - the periventricular cell layer is obvious in `qc/atlasmatch/interior_structure.png` -
but it is contaminated by the **uncorrected tile mosaic grid**, a strong periodic pattern identical
in every section, which adds a constant similarity floor. And DAPI at 5.20 um/px does not resolve
the lamination the Nissl plates show. Making the giRAff route viable would need the tile flat-field
fixed - open since Stage 1, where the raw-tile estimate never converged - and re-extraction at
0.65-1.3 um/px. That is a substantial piece of work with no guarantee.

**The most useful thing in the three papers is what SHARCQ does not automate.** Its user "must
scroll to the correct AP coordinate and DV/ML tilt" by eye, then clicks numbered corresponding
points between the slice and the atlas. What it automates is the landmark registration, warping the
cell-location matrix through the same transform, and counting per region. **The published tool for
this exact task selects the matching slice manually.** Automatic level assignment is not the
standard, and this project not achieving it is not unusual.

---

## 2026-08-12 - Atlas level curator: anchor a few sections, interpolate the rest

**Changed:** new `04k_level_curator.py`, writing `reformatted/level_curator.html`. 788 sections,
12 animals, 101 plates.

**Why this shape rather than better matching.** `04c` tried to read level off the silhouette and
does not work - correlation between serial order and best-matching plate is -0.05 to 0.17, and
adjacent sections score IoU 0.595 against 0.551 for sections thirty apart. Rather than keep
attacking that, this uses the constraint that is actually strong: **the sections were cut serially
at uniform thickness, so level is close to linear in section number.** Two anchors fix the line.

**Interaction.** Click a section, drag the plate slider or use the arrow keys until the red plate
behind it matches, press `a`. Everything between two anchors interpolates **live**, so the
consequence of an anchor is visible across the whole series immediately - which is the point of
doing it this way rather than section by section.

**Three design choices worth recording.**

*Interpolation is on section **order**, not list index.* Tested on a series with a gap - sections
1-5 then 40-44 - the plate assignment jumps with the gap instead of spreading evenly. Index-based
interpolation would have quietly mis-assigned every section after any missing run, and 43% of
sections have been excluded, so gaps are the normal case here, not an edge case.

*One anchor is treated as insufficient and labelled as such.* One anchor fixes an offset but not a
rate, so the curator holds the level flat and marks every other section `extrapolated` rather than
pretending to a slope it cannot know.

*Extrapolation beyond the outermost anchors is marked separately and shown faded.* It continues at
the fitted rate, which is a weaker claim than interpolating between two known points, and the export
records `source` as anchor / interp / extrap so that distinction survives into the analysis.

**Anchors are forced monotonic** - an anchor that would put a later section at an earlier plate is
rejected with the reason, because serial sections cannot run backwards.

Algorithm verified against a port of the curator's own function: zero anchors give nothing, one
gives a flat extrapolation, two give clean piecewise-linear interpolation with extrapolation
outside, three give piecewise linear throughout, and every case is monotonic.

**A limitation the curator states rather than hides:** only **24 of 101 plates carry region labels**
(plate_009-plate_032, telencephalon and POA). A section assigned outside that range gets a level but
no regions can be propagated to it. Marked in the interface per plate.

Levels are curated on the **PCNA** sections - the fuller set, 788 against 454 - and will carry to
pERK through the pairing already in `perk_overrides.csv`.

---

## 2026-08-12 - Clipped pERK pixels censored; analysis set fixed at 1% tolerance

**Changed:** new `04j_censor_clipped.py`. `04a_reformat.py` gains `--censor`, which carries the
censor mask through the same geometry as the image and **never blanks it**. Written:
`censor/<uid>_censor.png` for all 718 pERK sections, `<uid>_censor.npy` in the reformatted frame,
and `reformatted/perk_analysis_set.csv`.

**Censored is not masked, and the distinction is the point.** An artifact pixel is not tissue and
leaves the analysis. A clipped pixel is real signal whose value is lost, so it is **right-censored**:
true value unknown but at least the ceiling. Therefore

* **exclude it from every intensity statistic** - mean, median, and the negative peak UniFORM
  aligns on - because a floor value biases all of them downward;
* **keep it for detection and positivity**, because a pixel at the ceiling is unambiguously
  positive.

Getting that backwards would bias positive rates *down* in exactly the animals with the brightest
staining - turning a data-quality problem into a group difference. The script says so where someone
would otherwise reach for the artifact mask by analogy.

**The mask comes free, and only because of a coincidence worth recording.** `display_ranges.json`
gives AF568 as `lo 1070, hi 65535` - the display high **is** the 16-bit ceiling - so in the exported
8-bit marker overview, 255 means 16-bit >= 65535, exactly the clipped set. Verified against
`saturated_fraction`, computed independently on 16-bit data at export: **median absolute difference
0.00000** over 12 random sections. This does **not** generalise: DAPI (hi 27993) and AF488
(hi 37263) have display highs below the ceiling, so 255 there means "at or above the display high",
not "clipped".

**Section level, 1% tolerance as instructed:** 454 of 718 pERK sections (63%) are in the analysis
set; 264 set aside, recorded rather than deleted. Within the set the censored fraction is tiny -
median 0.00003, p95 0.00078, max 0.00952 - and 183 sections have no censored pixels at all.

**The cost, per animal:**

| | LS22 | LS37 | LS45 | LS53 | LS61 | LS69 | LS85 | LS87 | LS105 | LS120 | LS136 | LS138 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| PCNA | 60 | 81 | 87 | 73 | 72 | 66 | 60 | 51 | 75 | 68 | 45 | 50 |
| pERK | 62 | 67 | 55 | **0** | 53 | 24 | **3** | 49 | 28 | 70 | 27 | 16 |

**788 sections for PCNA against 454 for pERK.** LS53 contributes nothing to pERK at this tolerance
and LS85 contributes three, so the pERK comparison is effectively **ten animals, two of them
thin** (LS138 16, LS69 24). That is a statement about achievable n, not about thresholds - no
tolerance recovers LS53, whose sections are all clipped.

Verified that adding the censor layer leaves the reformatted image and tissue mask **bit-identical**,
and that censored pixels are not blanked.

---

## 2026-08-12 - UniFORM assessed, and it led to a correction of our own AF568 diagnosis

**Changed:** REFERENCES.md gains UniFORM (Wang et al. 2025, *Cell Rep Methods* 5:101172). No code
change. What changed is the **diagnosis of the AF568 problem**, and it needed correcting.

**The method.** Normalise by aligning the **negative population** - the leftmost mode of the
log-intensity histogram - across samples by maximum cross-correlation. Non-parametric, feature and
pixel level, Python, open source. It answers the hardest open problem here: with no tERK and no
negative control, *the non-expressing population within each image is the control*. Its critique of
mean division - unstable on right-skewed heterogeneous data - applies to this dataset directly.

**Testing its premise produced a finding that contradicts what this log said earlier.** Measuring
background level per animal on AF568 showed what looked like a clean two-group batch effect:

| group | animals | background | clipping |
|---|---|---|---|
| LOW | LS45, LS61, LS37, LS22, LS120, LS136, LS87 | 10,661-12,305 | median 0.00004 |
| HIGH | LS85, LS105, LS69, LS53, LS138 | 21,037-22,215 | median 0.10136 |

The gap between groups is **8,732** against within-group spreads of 1,643 and 1,178 - binary, not a
gradient. It looked like five animals stained or imaged at roughly double the gain.

**That reading is wrong, and the check that showed it was restricting to clip-free sections:**

| | LOW | HIGH |
|---|---|---|
| background | 10,844 | 12,300 |
| tissue | 5,542 | 5,494 |
| tissue / background | 0.52 | 0.50 |

**On sections that do not clip, the two groups are the same.** The 1.86x background gap across all
sections is produced *by the clipping* - pixels pinned at 65,535 drag the measured mean up. There is
no gain difference to correct, and therefore nothing for UniFORM's multiplicative factor to remove.

**So the AF568 problem is information loss, not miscalibration, and that is worse.** A gain
difference is correctable; clipped pixels have lost their value permanently. Restated honestly: the
contrast inversion is real and universal, but the five-animal split previously described as a
staining-batch difference is a *consequence of clipping*, not a separate effect.

**The number that now matters - clip-free pERK sections among the curated 718:**

| | LS22 | LS37 | LS45 | LS53 | LS61 | LS69 | LS85 | LS87 | LS105 | LS120 | LS136 | LS138 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| curated | 62 | 85 | 80 | 13 | 53 | 65 | 68 | 51 | 68 | 70 | 50 | 53 |
| clip-free | 22 | 32 | 23 | **0** | 16 | 14 | **1** | 16 | 8 | 27 | 15 | 9 |
| under 1% clipped | 62 | 67 | 55 | **0** | 53 | 24 | **3** | 49 | 28 | 70 | 27 | 16 |

**183 of 718 (25%) are clip-free; 454 (63%) are under 1% clipped.** LS53 has none and LS85 has one,
so a strictly clip-free pERK analysis loses two animals outright. A 1% tolerance keeps ten animals
but still excludes LS53 and LS85.

**Recommendation:** treat clipped pixels as censored rather than dropping whole sections, and adopt
UniFORM's *method* - align the negative population, do not divide by a mean - at Stage 5/6 on raw
16-bit per-object intensities. It cannot run on the overviews, which are 8-bit and display-ranged
per section, destroying the very comparability it operates on.

---

## 2026-08-12 - AF568 path added to 04a and 04g; both channels now cleaned

**Changed:** `--marker AF568` through `04a_reformat.py` and `04g_artifact_mask.py`, and both run.
The two markers now have separate section directories, indexes and summaries, because scene uids
differ (`_s03b_` vs `_s03a_`) but a shared index would let one run silently overwrite the other's.

**Both channels, final:**

| | PCNA (AF488) | pERK (AF568) |
|---|---|---|
| sections | **788** | **718** |
| with >= 1 artifact | 725 (92%) | 652 (91%) |
| tissue masked, median | 0.751% | 0.871% |
| tissue -> measurable | 20,810 -> 20,639 mm² | 16,952 -> 16,793 mm² |

Artifact burden is near-identical between the two channels (92% vs 91%, 0.75% vs 0.87% of tissue),
which is what should happen: bubbles and fibres are in the mounting medium and affect both.

**Two mistakes of mine, both caught by guards rather than by luck.**

*The accounting block I added last entry had never been executed.* It did `excluded & universe`
where `excluded` is a dict, not a set - a `TypeError` on the first real run. I added a verification
check and did not exercise it, which is the same class of error the check exists to catch. Fixed;
it now reports `1191 sections = 718 kept + 473 excluded + 0 unaccounted`.

*The `--marker` patch to `04g` silently did not apply.* I matched on an `--montage` argument that
exists in `04f`, not `04g`, so the string replacement did nothing and reported success. The failure
surfaced two steps later as `unrecognized arguments: --marker AF568`, and then as
`WARNING: 718 section(s) had no 04g artifact mask and were left unmasked` from the guard added
earlier in the day. Without that warning the pERK sections would have gone through unmasked and
looked fine.

**57 pERK sections have no curation at all** - AF568 scans with no AF488 partner in `pairs.csv`, so
there was nothing to propagate. Kept under the standing rule that only explicit exclusions remove a
section, but their orientation is `04a`'s automatic angle rather than the operator's. Spread:
LS136 11, LS85 10, LS120 7, LS69 7, LS37 5, LS105 4, and 1-3 elsewhere.

**Housekeeping, not done:** `reformatted/sections/` holds 1,381 PNGs against 788 in the index - 593
orphans from before the exclusions. The index is authoritative and nothing reads the directory
listing, so they are inert, but they are misleading to a human browsing the folder.

---

## 2026-08-12 - Curation propagated from the PCNA scans to the paired pERK scans

**Changed:** new `04i_propagate_to_perk.py`. Writes `reformatted/perk_overrides.csv`: 473
exclusions transferred and **661 rotations re-derived**, with an alignment IoU per section.

**The three kinds of decision transfer differently and were handled separately.** Exclusions are a
property of the physical section, so they go straight through `pairs.csv`. Rotations cannot be
copied - `extra_rotation` is a correction on top of `04a`'s automatic angle, and that angle differs
between the two scans because the scan boxes differ - so they are re-derived by alignment.
Artifacts are properties of the imaged field and the two scans image different fields, so they are
not propagated at all; `04g` should be run on the pERK overviews directly.

**A first attempt failed, and the reason is worth keeping.** Aligning the two *reformatted* masks
gave a median IoU of **0.548** with flips winning a third of the time. The reformat crops each scan
to its own tissue bounding box and resizes to 256x256, so when the two scan boxes contain different
amounts of debris the tissue ends up at **different scales** - and no rotation can fix a scale
mismatch. Rebuilt to align on a shared **physical** grid instead: both overviews are at a verified
5.20 um/px, so downsampling both by 4 leaves only rotation and translation free. Translation is
handled for every offset at once by the same FFT identity used in `04h`. Median IoU **0.548 ->
0.785**, p90 0.930, p99 0.970.

**Flipping is measured and deliberately never applied.** Scored during development it won on 18.5%
of sections, which tripped the script's own warning. Investigated rather than accepted: the flip
advantage is a median of **0.0056 IoU**, with 96% of wins under 0.05 - coin tosses on
near-symmetric shapes. Two scans of one section on one slide cannot be mirror images, and a
spurious flip would **swap left and right hemispheres in the pERK data relative to PCNA**, which is
precisely what a lateralisation result would be read off. The margin is kept as a reported column;
the correction is not applied.

**Result:** median alignment IoU 0.785, **87% at or above 0.55**. Per-animal medians run 0.653
(LS136) to 0.876 (LS22). Checked by eye at each animal's median - the orientations match. The worst
cases (IoU 0.16-0.23) are sections where the pERK scan caught only wisps against substantial tissue
in the PCNA scan; those are either bad pairings or genuinely different captures and need a human.

**Coverage, unchanged:** 127 of the 788 curated sections have no pERK partner at all, so the pERK
analysis starts from **661 sections** against 788 for PCNA - and LS53 contributes 13.

**Still to do for a pERK measurement:** reformat the pERK scans with these overrides, then run
`04g` on them for their own artifact masks. Both need a `--marker AF568` path through `04a` and
`04g`, which currently default to AF488.

---

## 2026-08-12 - Marker identity resolved: AF568 = pERK, AF488 = PCNA. The damaged channel is pERK.

**Changed:** `config.json` `marker_identity` filled in on the operator's confirmation - **AF568 =
pERK, AF488 = PCNA**, DAPI 358 nm excitation / 461 nm emission. This was the longest-open question
in the project and every downstream stage was blocked on it.

**It resolves the wrong way round.** Every optical problem measured over the past weeks is on
AF568, which is now known to be **pERK - the activity marker, and presumably the primary readout**:

| | AF488 = **PCNA** | AF568 = **pERK** |
|---|---|---|
| sections | 1,381 | 1,191 |
| median contrast (tissue / background) | **2.97** | **0.48** |
| sections with contrast inverted (< 1) | **0%** | **93%** |
| sections with any clipped pixels | 59% | **73%** |
| median clipped fraction | 0.0000 | 0.0002, but ~10% in five animals |

Clipping is severe and animal-specific: LS53 100% of sections with a median **11.8% of pixels
clipped**, LS85 95% / 10.0%, LS105 90% / 10.5%, LS138 89% / 10.1%, LS69 81% / 9.9%. The other seven
animals clip on 55-68% of sections but at a median fraction of ~0.

**So the proliferation readout is in good shape and the activity readout is not.** PCNA has clean,
correctly-signed contrast on every section. pERK has background outshining tissue 2x on 93% of
sections, and in five of twelve animals a tenth of the pixels are at the ceiling - inside the
tissue, not just on background.

**This compounds with two limitations already recorded, and the stack matters more than any one:**

1. **No tERK channel.** Randlett et al. 2015 uses the same pERK primary (CST #4370) and normalises
   every measurement to total ERK, explicitly because *"high baseline pERK staining makes finding
   stimulus- or behavior-dependent changes in staining challenging."* That control does not exist
   here.
2. **No negative control**, so an unknown additive background cannot be subtracted.

A marker with a documented high baseline, no normaliser, no negative control, inverted contrast on
93% of sections and ceiling clipping in five animals. **Relative comparisons at matched anatomical
levels remain defensible; absolute pERK positivity does not, and the write-up has to say so.**

**Coverage: 127 of the 788 curated sections have no pERK scan at all.**

| | curated (PCNA n) | with pERK | % |
|---|---|---|---|
| LS22 | 60 | 60 | 100% |
| LS37 | 81 | 80 | 99% |
| LS45 | 87 | 77 | 89% |
| **LS53** | **73** | **13** | **18%** |
| LS61 | 72 | 50 | 69% |
| LS69 | 66 | 58 | 88% |
| LS85 | 60 | 58 | 97% |
| LS87 | 51 | 49 | 96% |
| LS105 | 75 | 64 | 85% |
| LS120 | 68 | 63 | 93% |
| LS136 | 45 | 39 | 87% |
| LS138 | 50 | 50 | 100% |
| **total** | **788** | **661** | **84%** |

**LS53 effectively has no pERK data** - 13 usable sections against 73 for PCNA - and its AF568 scans
are also the worst clipped in the dataset. It should probably be dropped from the pERK analysis
entirely, which is a decision for the operator, not for this pipeline.

**A consequence that needs acting on before any pERK measurement.** All curation so far - rotations,
exclusions, artifact masks - was done on the **DAPI channel of the AF488 (PCNA) scan**. The AF568
scan of the same physical section is a *separate* acquisition with its own hand-drawn scan box, so
it has different framing and therefore a different reformat geometry. Stage 2's pairing links the
two, but **the rotations and artifact masks do not transfer automatically**. Either the curation has
to be propagated through the pairing, or the pERK scans need their own pass.

---

## 2026-08-12 - Second curation pass MERGED, not replaced: 788 sections

**Changed:** the operator's second pass applied. **The two passes were combined rather than the
second replacing the first**, and `04a_reformat.py` now performs a full accounting on every run.

**Applying the new file as-is would have silently destroyed the first pass.** The curator was
rebuilt on images that already had pass-1 rotations baked in, and the curator's slider starts every
untouched section at zero. So the exported angles are **residuals relative to already-rotated
images**, not absolute corrections. `04a` adds `extra_angle` to the *automatic* angle, so writing
the new file straight over the old would have given `auto + pass2` instead of
`auto + pass1 + pass2`.

**500 sections had a rotation in both passes and would have lost the first.** Examples:

| section | pass 1 | pass 2 | correct total |
|---|---|---|---|
| LS105_s01b_sc00 | 266 | 163 | **69** |
| LS105_s01b_sc10 | 215 | 58 | **273** |
| LS105_s02b_sc03 | 208 | 47 | **255** |

Merged as `(pass1 + pass2) mod 360`, exclusions unioned, flips XORed. Both source files are kept:
`rotation_overrides_pass1.csv` and `rotation_overrides_pass2_raw.csv`.

**Result:** 43 new exclusions (none previously excluded), 593 total, **788 sections kept**, 770
carrying a rotation.

**"Everything not explicitly excluded is kept" - verified exhaustively, against the full universe
rather than the CSV rows:**

| check | result |
|---|---|
| universe (AF488 sections in focus.csv) | 1,381 |
| kept + excluded | 788 + 593 = **1,381** |
| in neither | **0** |
| not explicitly excluded but not kept | **0** |
| explicitly excluded but still kept | **0** |
| sections with no row in the overrides at all | 18, **all 18 kept** |

That check is now built into `04a` and prints on every run, because `lost_sections.csv` only catches
sections that reached the loop and failed - it would not have caught a section dropped before that.

**Re-run on the 788:** `04f` proposes **0** exclusions and no section lacks a piece above 0.5 mm².
`04g` finds artifacts in 725 of 788 (92%), 1,948 compact and 790 elongated objects, median 0.751% of
tissue masked; of 20,810 mm² of tissue, **20,639 mm² measurable (0.82% removed)**.

**Exclusion is now 43% overall and the per-animal spread has widened:** LS37 30% to LS136 61%.
Kept counts: LS22 60, LS37 81, LS45 87, LS53 73, LS61 72, LS69 66, LS85 60, LS87 51, LS105 75,
LS120 68, LS136 45, LS138 50. LS136 and LS87 are now down to 45 and 51 sections. This must be
checked against experimental group at unblinding - a 31-point spread in exclusion rate is large
enough to matter if it correlates with treatment.

---

## 2026-08-12 - Artifacts carried into the reformatted images, so curation happens on masked sections

**Changed:** `04a_reformat.py` gains `--mask-artifacts`. `04g`'s mask rides the same geometry as
the image - rotation, flip, crop, square pad, resize - so it stays registered, and artifact pixels
are blanked in the reformatted output. A per-section `<uid>_artifact.npy` is saved alongside the
tissue mask. `04g` gains a second growth pass.

**Why:** the operator asked to re-curate on sections that already have the artefacts masked, which
is the right order - a bright blob is exactly the thing that draws the eye when judging whether a
section is usable.

**Geometry is deliberately untouched.** The tissue mask is still computed on the *unmasked* image,
so the principal angle, the 180 decision and the bounding box are bit-identical with and without
masking - verified on 8 sections. Masking the image before computing geometry would have been
defensible, but it would have shifted every frame and invalidated the rotations already curated.
What is masked is the measurement and the picture, not the outline.

For the same reason the tissue mask is **not** reduced by the artifact mask. It is the section's
silhouette, used for orientation and matching, and punching holes in it would change the shape
those depend on.

**Two defects found by looking at the output rather than the summary.**

*Artifact pixels reappeared after the resize.* Blanking before the bilinear downsample to 256x256
is not enough - interpolation smears bright neighbours straight back into the hole, at up to full
intensity on a 190 px artifact. The output is now blanked again *after* the resize, using the
resized mask.

*The masks were donuts.* `04g`'s single growth pass stops at the 95th percentile, and on large
artifacts the outer glow falls below it, so the mask came out as a black hole ringed by the
brightest part of the thing it was meant to remove. Measured: the pixels immediately outside the
base mask have a median brightness of **37-49 against a tissue median of 5**. Unambiguously still
artifact. Added a second, gentler pass - 90th percentile, 10 dilations, constrained to inside the
tissue - with new pixels inheriting the nearest existing label so nothing changes class by growing.
p85/15 and p80/20 were swept too and kept adding area without a reason to.

Effect across the 831: median masked fraction **0.641% -> 0.756%**, p95 1.598 -> 1.936, max
3.91 -> 5.74. Of 21,904 mm² of tissue, 21,723 mm² measurable - **0.82% removed**.

**Two stale inputs moved aside rather than left to mislead:**

* `symmetry_proposals.csv` - computed on pre-rotation masks. The curator would have applied it on
  top of rotations that are now baked into the images, double-rotating every section.
* `atlas_proposals_v2.csv` - the previous entry establishes that assignment carries no level
  information, so the reference underlay would have shown a meaningless plate behind each section.
  Renamed `atlas_proposals_v2_NOT_VALID_see_LOGS.csv`.

The curator therefore opens with **831 sections, no auto-rotation, no exclusion proposals and no
underlay** - the operator's own rotations, with artefacts blanked.

---

## 2026-08-12 - The last 10 flagged sections dropped: 831 sections, screen now fully clean

**Changed:** the 10 sections that passed manual curation but still tripped `04f` are now excluded
on the operator's instruction. `reformat_index.csv` holds **831**. `04a`, `04f` and `04g` re-run.

**All 10 were exactly the ones the operator had restored.** They had `decision = restored` in the
curated export - proposals the operator overruled on the first pass - and `04f`, re-run on the
curated set, flagged the same ten again. Shown as a montage, they were dropped. The overrule rate
on automatic proposals goes **24% (10 of 41) to 0%**: every automatic proposal now stands.

**The screen is now clean, and that is a real check rather than a tautology.** `04f` measures the
source overviews and has no knowledge of which sections were kept:

| | 1,381 (all) | 841 (curated) | 831 (final) |
|---|---|---|---|
| proposed for exclusion | 154 (11.2%) | 10 (1.2%) | **0 (0.0%)** |
| p0.5 of largest tissue piece | 0.16 mm² | 1.54 mm² | **3.21 mm²** |
| sections with no piece >= 0.5 mm² | 31 | 2 | **0** |

**Final artifact state:** 764 of 831 sections (92%) carry at least one, 2,029 compact and 822
elongated objects, median **0.641%** of tissue masked, p95 1.598%, max 3.91%. Of **21,904 mm² of
tissue, 21,752 mm² survives masking**. The maximum fell from 4.44% because the worst-affected
section, `LS53_s01b_sc01`, was one of the ten.

**Kept per animal:** LS22 61, LS37 83, LS45 94, LS53 73, LS61 75, LS69 68, LS85 66, LS87 58,
LS105 80, LS120 73, LS136 48, LS138 52. The 28-59% exclusion spread noted previously is essentially
unchanged - ten sections do not move it - and still needs checking against group at unblinding.

`excluded_sections.csv`: 550 rows, 509 manual and 41 auto. Nothing was dropped silently -
`lost_sections.csv` was not written. The operator's pre-drop file is preserved as
`rotation_overrides_before_10drop.csv`.

**Unchanged and still outstanding:** the 15 physical sections appearing under two scan variants,
and the atlas assignment, which the previous entry establishes does not work.

---

## 2026-08-12 - 04c re-run, and it does not work: silhouette matching carries no level information

**Changed:** `04c_atlas_match.py` re-run on the curated 841. `best_path` gained a step cost, and
both docstrings were rewritten to state what was measured rather than what was hoped.

**The re-run looked like an improvement and was not.** Median score rose 0.635 -> 0.688, every
animal matched, plate spans looked plausible. Three measurements say the assignments are **not
informative about rostro-caudal level**:

| measurement | result |
|---|---|
| corr(section serial order, best-matching plate) | **-0.05, 0.00, 0.17, -0.04** across four animals |
| plates tying within 0.02 of the best | only 2-3 of 101 |
| best plate's margin over a typical plate | 0.185 |
| spread of unconstrained best plates | 71-87 of 101 |

So each section picks a plate *confidently and distinctly*, those picks spread across nearly the
whole atlas, and they bear **no relationship to where the section actually came from**. A
confident-looking match on a signal that is not there.

**The direct evidence.** In LS45 the median silhouette IoU between *adjacent* sections is 0.595;
between sections *thirty apart* it is 0.551. A 0.044 gap over thirty sections is nothing a matcher
can exploit. Rendered to `qc/atlasmatch/no_shape_signal.png`.

**The DP collapse was a symptom, not the bug.** LS120 put 74 sections on 8 plates with 43 on one;
LS37 put 53 of 83 on a single plate. That looks like a dynamic-programming defect, and I wrote a
step-cost prior expecting it to be the fix - **it was not**. Swept over 0 to 0.08: LS120 went from
8 plates to 12, and LS37 got slightly *worse*, 18 plates to 16. With no ordering signal, forcing
monotonicity onto noise has no good solution. The step cost is kept because it is the right prior
and free, and its docstring now says plainly that it does not fix anything.

**What the normalisation costs, measured.** `04a` square-pads and resizes every section to 256x256,
deleting absolute size - and size *does* track position: correlation between section order and
tissue area is **0.45 median** across animals (LS138 0.84, LS37 0.72, LS136 0.57). A real cue,
discarded. At 0.45 it is too weak alone to place a section to +/-1 plate, but it should not have
been thrown away.

**This is consistent with prior art already cited here**, not a surprise in hindsight: AnNoBrainer
states that *DAPI is unlikely to register well against an H&E/Nissl atlas due to data sparsity and
poor morphological correspondence*. The earlier IoU ceiling near 0.51 was this same problem being
read as a tuning failure.

**Recommended route, not yet built.** Stop trying to identify level from images. The sections are
already in known serial order at uniform thickness, which is a far stronger constraint than their
outlines. Anchor a few levels per animal by eye and interpolate the rest by section number - the
QUINT/VisuAlign shape of workflow, already listed in REFERENCES.md. A few minutes of curation per
brain instead of an unsolved vision problem. **`atlas_proposals_v2.csv` should not be used for
anything until that is done.**

**Also found: 15 physical sections still appear under two scan variants** (LS45_s08b/_s08c,
LS45_s09b/_s09c and others), so the same tissue is matched and would be counted twice. Stage 2
chose a variant per section; 04c does not filter to it. Small, but it needs fixing before counting.

---

## 2026-08-12 - 04f and 04g re-run on the curated 841: the manual pass validates cleanly

**Changed:** nothing in the code. `04f_exclusion_candidates.py` and `04g_artifact_mask.py` re-run
now that `reformat_index.csv` holds the curated 841, so both outputs describe the sections actually
in play rather than a superset.

**The manual curation holds up against the automatic screen.** Of 841 kept sections, **10 (1.2%)**
still trip `04f`'s rules - down from 154 of 1,381 (11.2%). The whole size distribution moved up:

| percentile | before (1,381) | after (841) |
|---|---|---|
| p0.5 | 0.16 mm² | 1.54 mm² |
| p5 | 1.49 mm² | 4.98 mm² |
| p50 | 19.12 mm² | 24.14 mm² |

Sections with no piece at all above 0.5 mm²: **31 → 2**.

This is not the screen agreeing with itself - `04f` measures the source overviews and knows nothing
about which sections were kept. It is independent evidence that the manual pass removed the
fragments and the unmeasurable frames.

**The 10 residuals are worth a second look, listed rather than acted on.** Five fail on tissue
amount alone (1.0-2.4 mm², plus `LS69_s06b_sc10` at 0.13 mm² which is specks), three fail on both,
and two fail on focus alone - including **`LS22_s05b_sc06`, 54.15 mm² of tissue at focus 0.066**,
which is a large intact-looking section with no resolvable nuclear detail. Rendered to
`qc/exclusion/kept_but_flagged.png`. These stay in unless the operator says otherwise.

**Artifacts on the curated set:** 768 of 841 (91%) carry at least one, 2,034 compact and 826
elongated objects, median **0.640%** of tissue masked, p95 1.611%, max 4.44%. The affected fraction
rose from 83% to 91% because the sections that had no detectable artifacts were largely the empty
and fragmentary ones now excluded.

**Housekeeping, not done:** `artifacts/` still holds 1,381 mask PNGs, 540 of them orphans from
excluded sections. Left in place - they are regenerable and nothing reads them, since
`artifact_summary.csv` has 841 rows.

---

## 2026-08-12 - Curated rotations and exclusions applied: 841 sections kept, 540 excluded

**Changed:** the operator's curated `rotation_overrides.csv` applied via
`04a_reformat.py --apply-overrides`. 806 rotations, 540 exclusions. `reformat_index.csv` now holds
**841 sections**. Separately, `04a` now records sections that were *not* excluded but failed to
survive anyway.

**Why that last change.** Two paths in the reformat loop were silent `continue`s - a missing
overview PNG, and a mask that could not be formed. Either removed a section from the analysis with
no record, indistinguishable from a deliberate exclusion. The operator's instruction was that
everything not excluded must be kept, which is exactly the guarantee those two lines could break.
They now append to `lost_sections.csv` and print a block that is hard to miss. **This run: zero
lost**, and the file was not written.

**Verified rather than assumed:**

| check | result |
|---|---|
| sections in index | 841 = 1381 − 540 |
| excluded sections still present | 0 |
| kept-in-CSV sections missing | 0 |
| silently dropped | 0 |

**The operator excluded far more than the machine proposed: 509 manual against 154 proposed.** That
is the conservative design working as intended - `04f` only ever flagged sections with no
measurable tissue or no resolvable detail, and left "how much damage is too much" to the eye, which
is where it belongs. Of the automatic proposals that were reviewed, **10 of 41 were overruled
(24%)**, which is the honest false-positive rate for that rule on reviewed cases.

**Exclusion is not uniform across animals and this needs watching.** Rates run from 28% (LS37) to
59% (LS136), a 31-point spread:

| | LS22 | LS37 | LS45 | LS53 | LS61 | LS69 | LS85 | LS87 | LS105 | LS120 | LS136 | LS138 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| kept | 64 | 83 | 95 | 74 | 75 | 69 | 66 | 58 | 82 | 74 | 48 | 53 |
| % excluded | 37 | 28 | 33 | 36 | 47 | 38 | 36 | 47 | 32 | 33 | 59 | 44 |

Every animal retains 48-95 sections, so nothing is lost outright. But if exclusion rate turns out
to correlate with experimental group at unblinding, that is a bias in the comparison, not a
curiosity - it goes on the list with the AF568 saturation split to check the moment the key is
joined.

**Now stale and needing a re-run:** `04c_atlas_match.py` and anything downstream of it, because the
reformatted masks and the section set both changed. `04h`'s symmetry proposals are moot - the
rotations are now decided. `04f` and `04g` outputs are still *correct* per section, since they
measure the original overviews, but they now describe a superset of the sections in play.

---

## 2026-08-12 - Colab GPU notebook for the cleaning stages, with delete-after-verify

**Changed:** new `colab/` — `ls_gpu_preprocess.py` (the module), `build_notebook.py` (generates the
notebook from it, so the two cannot drift) and `LS_preprocess_gpu.ipynb`. Runs 04f, 04g and 04h in
**one pass per section** instead of three, on GPU via CuPy with a transparent scipy fallback.

**Why one pass matters more than the GPU.** The three local scripts each re-derive the same tissue
mask from the same PNG. Merging them removes that duplication regardless of hardware.

**Drive space, as asked.** Each section produces `<uid>_clean.png` (the overview with artifact
pixels zeroed - the processed copy, same size as the input), `<uid>_artifact.png` (the label mask,
mostly zeros so nearly free) and one CSV row. The input is then deleted, so usage stays flat.
`DELETE_INPUTS` defaults to **False**, and deletion happens only after every output exists and
exceeds 512 bytes. Tested: a truncated write fails verification and the input is kept.

**Parity checking caught a real bug before it shipped.** The first version measured the symmetry
residual on an unrotated mask, while `04h` measures it on top of `04a`'s principal-axis rotation.
A residual is only meaningful relative to what it is a residual *from*: the two disagreed by a
median of **12.5 degrees and a maximum of 35**. After reproducing `04a`'s full geometry (principal
angle, 180 degree resolution, crop, square pad, resize), parity on 14 sections is:

| quantity | agreement |
|---|---|
| `largest_mm2` | exact, 0.0000 mm2 |
| symmetry residual | exact, 0 degrees, 100% within 1 |
| artifact % of tissue | median 0.012 pp, max 0.216 pp |

**The artifact residual is a pre-existing inconsistency, now documented.** `04g` builds its tissue
mask by resizing the *float* array; `04a` resizes the *8-bit image*. PIL's F-mode and L-mode
resampling differ slightly. The module follows `04a`, the canonical path. `04g` is worth aligning.

**An algorithmic win that is not about hardware.** Intersection under a circular shift is a
cross-correlation, and |A| and |B| do not change with the shift, so
`IoU(s) = I(s) / (|A| + |B| - I(s))` gives **every** offset from one FFT. That replaces `04h`'s loop
*and* its `SHIFT_STEP = 2` approximation - every integer offset is now evaluated rather than every
second one. `selftest()` checks it against the loop it replaces and against scipy's tissue mask;
both pass exactly.

**One quantity genuinely cannot be reproduced, and it is flagged rather than fudged.**
`focus_score` in `qc/focus.csv` was computed on the **16-bit** DAPI at export; the notebook sees
the display-ranged 8-bit PNG. The ratio (edge energy / mean) survives a scale but not a
scale-plus-offset, and the PNG is also clipped. So `focus_png` is a different quantity with the
same shape, and `calibrate_focus()` transfers the 0.070 cut by matching **what fraction of sections
it removes**, not its value. The notebook says so where a user would otherwise compare them.

**No speedup is claimed here.** There is no CUDA on this machine, so the notebook ships a benchmark
cell that measures GPU against CPU on the user's own data instead. Local reference for the same
work, done separately: 04f ~10 min, 04g 14.7 min, 04h ~25 min.

---

## 2026-08-12 - Symmetry-axis auto-rotation; the published SIFT method measured at 24 deg error

**Changed:** new `04h_symmetry_axis.py` proposes the residual rotation that puts each section's
bilateral symmetry axis vertical. The curator pre-applies it (purple border, `N deg auto` tag) and
the export gains a `rotation_source` column (`auto_symmetry` / `manual` / `manual_overrode_auto`).
1,227 proposals over 1,381 sections, 903 (74%) high confidence.

**Why:** the user's observation, and it is correct. `04a` orients each section by the **principal
axis** of its tissue mask, which is a property of *elongation*, not of symmetry - it drifts on
nearly round sections and is dragged off by a damaged lobe. Measuring the symmetry directly is the
right cue. Only **23% of sections were already within 2 deg**; 42% needed 3-10 deg and 29% needed
11-29 deg. That is a real manual workload being removed.

**Wu et al. 2013 was implemented in full and does not work on this data.** SIFT keypoints matched
within one image by a symmetric similarity metric (relative scale, mirrored orientation, flipped
descriptor - including the 128-bin reindexing that mirrors a SIFT descriptor), each pair voting for
the perpendicular bisector in a Hough space. Measured against synthetic ground truth on 24 sections:
**median error 24.1 deg, 12% within 5 deg**, against 0.34 deg and 83% for shape reflection on the
same sections and the same rotations.

**The reason is a property of the data, not of the implementation, and it rules out a whole family.**
Their method assumes local features have genuine mirror counterparts, which holds in MRI. In DAPI
fluorescence at 5.20 um/px the internal texture is nuclear speckle: an individual nucleus on the
left has no mirror twin on the right, because cellular detail is not bilaterally symmetric even
though the anatomy is. Confirmed independently by scoring the *same* candidate axes two ways -
intensity cross-correlation put 59% of sections within 2 deg, shape overlap put 91%. **Symmetry here
lives in shape and gross anatomy, not in local image features.** That also rules out Wu et al. 2021,
whose CNN learns a better patch-similarity metric for a signal that is not present. Willemse et al.
2020 solves a different problem - local symmetry *centres* of small objects, not one global axis.

`opencv-python-headless` was installed (cv2 5.0.0) to do this properly rather than dismissing the
SIFT approach untested. It stays installed; SIFT may be useful for the Stage 4 template alignment.

**The search is restricted to +/-30 deg deliberately.** Searching the full 180 deg produced ~90 deg
failures on a third of sections, because a roughly elliptical section is also near-symmetric about
its *long* axis. This refines rather than searches. 71 proposals (5.8%) sit at the +/-30 boundary
and are therefore probably incomplete - those need the human.

**A confidence signal that was nearly shipped wrong.** The natural choice was the peak's *margin*
over the rest of the sweep. Measured, it was **anti-correlated** with correctness: failures had a
higher median margin (0.0140) than correct proposals (0.0099). Shipping it would have labelled bad
proposals good. Peak sharpness and IoU-versus-distance-transform agreement each caught only ~50% of
failures. The peak IoU is the best available - but it is **not** a clean gate, and the code says so:
on three held-out samples of 28 sections it caught 100% of failures in two and **0% in the third**,
where a failure scored higher than that sample's median correct proposal. Some sections are
genuinely near-symmetric about more than one axis inside the window and no score separates those.

**Honest performance, held out:** median error 0.20-0.45 deg, 86-96% within 5 deg. Roughly one
proposal in ten is wrong. The curator showing each section already rotated is what actually verifies
them - which is why the proposal is applied but stays visibly a proposal.

---

## 2026-08-12 - Artifacts masked: new 04g, built at overview resolution on the DIAGNijmegen finding

**Changed:** new `04g_artifact_mask.py`. Detects bright artifacts inside the tissue and writes a
per-section label mask (`artifacts/<uid>_artifact.png`: 0 clean, 1 compact bubble/aggregate,
2 elongated fibre/debris) plus `artifact_summary.csv` carrying `measurable_mm2` - tissue minus
artifacts, the denominator any later density should use. `load_artifact_mask()` and `measurable()`
are the public entry points for Stages 3 and 5.

**Why it runs on the overviews, which is the whole reason this was cheap.** DIAGNijmegen's
`pathology-artifact-detection` runs at **4.0 µm/px**. The overviews here are at **5.20 µm/px** -
the same scale. Artifact detection does not need full resolution. That turned a ~730,000-tile
Colab job into a local run over PNGs that already existed.

Neither repository could be run. DIAGNijmegen's DeepLabV3+/EfficientNet-B2 is trained on
brightfield H&E and chromogenic IHC and wants an 11 GB GPU; this is fluorescence on a machine with
11.8 GB of system RAM and no CUDA. The IAWG repository is a **hackathon challenge with no method** -
it ships `roc.py` and `pr.py` for scoring submissions and reports no results. What transferred was
the working resolution, the class vocabulary, and QUALIFAI's channel-agnostic/channel-specific
split.

**Two bugs found by looking at crops, not at summary statistics.**

*The mask covered only the centre of each artifact.* The smoothness test finds the flat interior of
a bubble but fails at its edge, where the intensity gradient is steep and the texture measure is
therefore high. The result masked each artifact's core and left its bright halo - which defeats the
purpose entirely, since the halo is still among the brightest pixels in the section and still skews
normalisation. Fixed with hysteresis: seed on bright AND smooth AND away from the rim, then grow
into the merely-bright region. Masked areas roughly doubled (43,291 -> 109,512 µm² on one object).
Growth is capped at 25 dilations because the tissue rim is bright and connected all the way round a
section, and unbounded propagation from a seed touching it would flood the whole outline; an object
that still exceeds 1.2 mm² falls back to its seed rather than being dropped.

*The shape classifier called curved fibres "compact".* Bounding-box aspect ratio is near 1 for a
C-shaped worm. Fixed by also testing fill (area / bbox area): a disc packs its box, a worm does not.

**The tissue rim is eroded by 6 px (31 µm) before anything is decided.** The edge of a section is
genuinely DAPI-bright - pial surface, ventricular lining - and a brightness rule without this step
masks real anatomy.

**State the size of the effect honestly.** Full run, all 1,381 sections: **1,147 (83%) carry at
least one artifact**, 2,894 compact and 1,268 elongated objects, and the masked area is **median
0.615% of tissue, p95 1.79%, max 4.44%**.

Those figures are ~4x the ones measured before the hysteresis fix (median 0.134%, p95 0.478%) and
the difference is the fix, not a change of threshold: the earlier numbers counted only the flat
cores that the smoothness test could reach. The halo was always there and always unmasked.

Even at 0.6%, for a density per mm² this is nearly nothing. The reason to do it is
intensity: these are by construction the brightest pixels in the section, and Andhari et al. 2024
showed artifact-inflated intensities skewing normalisation so badly that cell labels changed
*outside* the artifact regions. Apply the mask **before** normalising.

**Not masked, and said plainly rather than implied:** tissue folds (named by all three sources; a
fold in fluorescence is doubled tissue - brighter but with normal granularity, so the smoothness
test that finds bubbles cannot find it) and channel-specific antibody aggregates (would require the
marker channel, which would break the blinding). Very large artifacts are masked only partially,
where the 25-dilation cap truncates them.

---

## 2026-08-12 - QUALIFAI assessed: 91% of sections carry bright artifacts our rules cannot see

**Changed:** REFERENCES.md gains QUALIFAI (Andhari et al. 2024, *Cell Rep Phys Sci* 5:102220). No
code change yet - this entry records an assessment and a measurement that should shape Stage 3/5.

**Why it outranks everything else read so far:** their MILAN training set was acquired on a **Zeiss
Axioscan Z1 at 0.65 µm/px**. That is this study's acquisition. Every other tool assessed targets
brightfield histopathology or the mouse Allen CCF.

**The measurement that decides whether it is worth running.** Random sample of 250 sections,
looking for bright, compact, texture-free objects inside the tissue - the signature of a bubble or
an antibody aggregate rather than bright tissue:

| | |
|---|---|
| sections with >= 1 such object | **227 / 250 (91%)** |
| objects per affected section | median 3, max 15 |
| total area per affected section | median 0.028 mm², max 0.16 mm² |
| per-animal rate | 68-100%, all twelve animals |

Uniform across animals, so not obviously a group confound - **but that has to be re-checked the
moment the key is joined**, alongside the saturation split.

**These are invisible to everything built so far.** `04f` asks whether there is enough tissue and
whether it is in focus. Both pass on a section carrying fifteen bright blobs, because the blobs sit
*inside* good tissue. This is a detection-stage quality mask, not a section-level exclusion, and it
belongs in Stage 3 rather than the curator.

**The finding that touches the analysis plan, not just QC.** On a DLBCL TMA, removing artifacts
changed one core's cytotoxic-T-cell fraction by **46.28%** against a 10.12% maximum in unaffected
cores - and **cells outside the artifact areas changed label too**, because artifact-inflated
intensities skew normalisation, which shifts clustering. The plan here makes DAPI-normalised and
reference-region metrics the primary readouts. Those are exactly what a bright artifact corrupts
globally. **Artifacts must be masked before normalising, not after.**

**Not run, and why not.** Keras/TensorFlow is not in this stack, and 1,381 sections at 0.65 µm/px
in 512 px tiles is ~730,000 tiles through a VGG19 classifier plus a U-Net. Infeasible on this CPU.
It is a Colab GPU job, which is what Stage 5b already reserves Colab for. Proposed order: run the
aggregate and bubble models on a stratified sample of ~100 sections first, and compare against the
cheap bright-smooth-blob detector used for the measurement above. If they agree, keep the cheap
rule and cite QUALIFAI as its validation; if the models find substantially more, the Colab job is
justified.

**Nothing is retracted from the previous entry.** The `out_of_focus` class was set from this
dataset's own montages, not on Jurgas's authority, and QUALIFAI independently lists OOF as one of
its five classes - so it is corroborated, not undermined. What changes is the ranking: QUALIFAI is
the reference to follow for artifact QC, and Jurgas's contribution reduces to having named a class
that was missing.

**Still not detected by anything here:** tissue folds.

---

## 2026-08-12 - An artifact taxonomy from the literature found 51 unmeasurable sections we were keeping

**Changed:** `04f_exclusion_candidates.py` gains a second, independent proposal class,
`out_of_focus` (focus_score < 0.070), alongside `no_tissue` (largest piece < 2.5 mm²). Proposals go
from 103 to 154 of 1,381. `artifact_class` and `focus_score` are now columns in
`exclusion_candidates.csv`.

**Why:** reading Jurgas et al. 2024 (*Sci Rep* 14:17847), whose six-class WSI artifact taxonomy is
air / dust / tissue-fold / ink / marker / **focus**. The exclusion rule here had only a
tissue-amount test. Focus was not on the list because nobody had thought to put it there.

**What the check found.** `focus_score` has been computed in `qc/focus.csv` since Stage 1 and was
never used for anything. Two tests:

*Test 1, per-animal robust z:* **zero** sections more than 3.5 MADs below their animal's median
that were not already proposed. That result reads as "no blur problem" and is misleading - the
distribution is smooth and continuous, so a MAD-outlier test finds nothing even when the bottom of
the range is unusable.

*Test 2, render the extremes:* decisive. The lowest-focus sections are smooth and textureless with
the tile mosaic showing through where nuclei should be. **Looking at the images contradicted the
statistic.**

Threshold placed by rendering 0.01-wide bands and asking where nuclear granularity appears:
0.050-0.060 and 0.060-0.070 are smooth with no visible nuclei; 0.070-0.080 and above plainly have
it. Cut at **0.070**, flagging 51 sections *that the area rule keeps* - large, complete-looking
sections, up to **54 mm² of tissue**, with no measurable cellular detail. All 51 were headed for
cell counting.

The two classes overlap on only 8 sections, so they are genuinely independent failure modes and
are reported separately rather than merged into one exclusion count.

**Not adopted from the paper: its actual method.** The augmentation pipeline blends annotated
artifacts into H&E and chromogenic IHC using Reinhard colour normalisation and a ResNet50 over RGB
patches - all of which assume colour, where this is 16-bit fluorescence on black. Their Table 3
reports the model *"does not generalize well to a new dataset"* with Wilcoxon tests confirming the
lack of significance, and salmonid fluorescence is a far larger domain shift than the one that
already failed. Gains are 0.01-0.10 AUROC and they trained on A100s; this machine has no CUDA.

**Cost:** none in runtime - `focus_score` was already computed and sitting unused.

**Worth noting for the write-up:** ink and marker, two of the paper's six classes, cannot occur in
this dataset. Of the remaining four, air bubbles and debris are visible in the montages and are
currently caught only indirectly, when they leave too little real tissue behind. Folds are not
detected at all and remain a manual judgement.

---

## 2026-08-12 - Pre-select empty sections; two plausible measures thrown away first

**Changed:** new `04f_exclusion_candidates.py` proposes sections with no measurable tissue;
the curator pre-marks them (dashed amber, "PROPOSED") and right-click reverts. 103 of 1381
sections (7.5%) are proposed.

**Why:** the user asked for it - "can't you pre-select the one that look empty and i have the
option to right-click to revert". Right shape for the task: adjudicating 103 proposals is minutes,
searching 1,381 sections by eye is an hour and gets less consistent as it goes.

**Three measures were tried. Two were wrong, and only the montage showed it.**

*Solidity* (mask area / convex hull area) looked principled and was actively harmful. A transverse
brain section at telencephalic level is **two bilaterally separated lobes**, so its hull spans the
midline gap and solidity collapses. It proposed excluding **334 sections, 24% of the dataset**, and
the montage showed them to be good telencephalon - the region of interest. It punished precisely
the anatomy the study is about.

*In-mask median intensity* is a **constant by construction**. The reformat stretches every section
on its own median +/- MAD, so the in-mask median always lands near 51/255: p1 47, median 51, p95 55
across all 1,381. Zero information, and it would have been easy to report as a working filter.

*Largest connected tissue component in mm2* survived - but the first implementation of it was also
wrong. Thresholding the source directly returns a thin bright rim, because sections are bright at
the edge and dim inside; it reported **0.83 mm2 for a frame holding two intact, obviously textured
lobes**. Fixed by using `04a_reformat.tissue_mask`, which closes and fills, and by importing that
function rather than copying it so the two stages cannot drift. Remeasured on the same
hand-labelled sections: good tissue 4.0-11.6 mm2, debris-only frames 0.8-1.9 mm2. The cut sits at
**2.5 mm2**, inside that gap.

**`tissue_area_mm2` in `qc/focus.csv` is not comparable between sections** and nothing should treat
it as if it were. It is computed per image with its own auto-threshold, and those thresholds span
**27 to 2274 within a single slide**. It reported 59.4 mm2 of "tissue" for a frame containing only
specks (threshold collapsed to 37, calling 82% of the frame tissue) and 2.6 mm2 for a frame with
two intact lobes. This weakens the plan's verification step 2, which used its range as a check.

**The proposals are not uniform along the brain, and that is reported rather than tuned away:**

| position | proposed | rate |
|---|---|---|
| rostral | 51/281 | 18.1% |
| | 27/275 | 9.8% |
| mid | 9/277 | 3.2% |
| | 7/275 | 2.5% |
| caudal | 9/273 | 3.3% |

A **6x gradient**. Probably real - rostral tips are genuinely small and often fragmentary - but it
means accepting all 103 trims *rostral coverage specifically*, not a random sample. The curator
prints this before you start clicking. Making the threshold position-aware was considered and
rejected: it would start keeping rostral debris on the grounds that rostral is expected to be
small, and "under 2.5 mm2 of contiguous tissue" is an honest statement about measurability at any
position.

**A proposal is not a decision, and the state model keeps them apart.** The curator stores a
tri-state - no decision, explicitly excluded, explicitly kept - so an unreviewed proposal never
looks like a confirmed one. The export records `decision` as auto / manual / restored, and
`04a_reformat.py` prints what fraction of proposals were overruled. Without that split, "how often
was the automatic rule wrong" would be unanswerable.

**Cost:** localStorage key bumped to v3, with a migration. v2 wrote `x:false` on every touched
section, which under the tri-state rule would read as "explicitly kept" and silently suppress the
proposal on every section that had ever been rotated. The migration drops those and keeps the
rotations.

---

## 2026-08-12 - Manual exclusion of damaged sections; free-angle overrides were being discarded

**Changed:** `04d_rotation_curator.py` gains right-click (or `x`) exclusion, an excluded counter
and a hide toggle; the export grows an `excluded` column. `04a_reformat.py` skips excluded
sections entirely and writes `reformatted/excluded_sections.csv`. Separately, the override
*application* path was rewritten.

**Why exclusion:** the user asked for it directly - "there are still some section that are too
ruined and might only skew the data if included". Correct call: a torn or folded section is not a
rotation problem, and averaging it into a group comparison adds noise dressed as evidence.

**Where the exclusion is enforced matters.** It would have been easier to filter excluded sections
at the point of quantification. Instead they are dropped in `04a`, so they never enter
`reformat_index.csv` and therefore cannot reach matching, registration or counting - the later
stages need no exclusion logic at all and cannot forget to apply it. `excluded_sections.csv` is
written as the canonical list for stages that do not read the reformat index.

**The bug this uncovered.** `apply_override()` did `k = (rotation // 90) % 4` and `np.rot90`. That
was correct for the *previous* curator, which offered 90 degree steps. The curator has since gone
free-angle at 1 degree resolution, and nothing updated this: a manual 37 degree correction would
have been floored to 0 and **silently discarded**. Not an error, not a warning - the section would
simply come back unrotated, and the user would have re-done the same work and watched it vanish
again.

Fixed by folding the manual angle into the automatic one and applying both in a single rotation,
*after* the 180 degree resolution (so a manual 180 is not cancelled by the automatic one) and
*before* the crop (so rotating by 37 degrees cannot push tissue corners outside the frame - the
bounding box is recomputed afterwards). One interpolation instead of two, and no clipping.

Verified on a real section: +37 gives mean |diff| 30.2 against the base render with tissue fill
0.3335 -> 0.3542 and no new frame contact; +90 is bit-stable in fill, as an exact quadrant
rotation should be.

**Cost:** one extra mask rotation per section, at `order=0` on a binary array - negligible next to
the image rotation it replaces.

**Reverses:** the 90-degree-quantised `apply_override()` from the 2026-08-12 rotation curator
entry, which was already stale when it was written.

---

## 2026-08-12 - Robust intensity stretch; a removal sweep avoided

**Changed:** `04a_reformat.py` stretches on median +/- MAD of in-tissue pixels instead of
percentiles. `04d_rotation_curator.py` gains free-angle drag and an atlas reference underlay.

**Why:** the user reported that some reformatted sections looked blank - "completely dark ...
meaning that even if they were marked they dont contain tissue" - and asked for a sweep to remove
them from the dataset.

**They were not blank.** Rendering the darkest sections at three scalings showed clear brain
tissue with visible structure in every one. The sections were fine; the *display stretch* was
broken. Bright specks - debris, saturated flecks - were setting the top of the range and crushing
the tissue underneath. **The proposed sweep would have deleted good data.**

**Third time for this same trap.** min/max let one saturated pixel set the ceiling. The 1st/99th
percentile was not enough either, because debris routinely exceeds 1% of the mask, so p99 still
landed on it. Measured on the same sections, in-mask mean out of 255:

| stretch | in-mask mean |
|---|---|
| min/max | crushed |
| p1-p99 | 8-9 |
| p1-p95 | 64-79 |
| median +/- MAD | 74-85 |

MAD is outlier-resistant by construction, so unlike a percentile it does not care what fraction
of the mask the specks occupy. After the fix: p1 55, p5 63, median 73, and **0 of 1381 sections
below 20**, where before 5% were under 12.

**The masks were never affected** - they come from log-space Otsu, not the display stretch - so
atlas matching results were correct throughout. Only visibility changed.

**Also:** rotation is now free-angle by drag at 1 degree resolution rather than 90 degree steps,
because matching to an atlas plate needs the section at the plate's actual angle. The proposed
plate can be shown behind the section in red, with only the section rotating, so alignment is a
direct comparison rather than a judgement from memory.

**Atlas matching extended to all 12 animals:** 1,381 sections, median score 0.635. The flip call
remains too close to call on 58% - not a code problem, and the reference underlay is the practical
answer to it.

---

## 2026-08-12 - Section-division curation retired; rotation curation added

**Changed:** `01i_multisection_review.py` and `01j_build_curator.py` removed. New
`04d_rotation_curator.py`, and `04a_reformat.py --apply-overrides`.

**Why:** the user confirmed the hand-drawn scan regions are already one-section-accurate, so
section *division* needs no adjudication. The tooling built to ask about it was solving a problem
that does not exist.

**The measurement was right; the interpretation was wrong.** 23% of scenes do contain two or more
large tissue blobs - that finding stands. But those are the bilateral lobes of a single
telencephalic section, not two sections. This is exactly the ambiguity flagged when the tool was
built ("a rostral telencephalic section is naturally two separate lobes"), and the resolution came
from asking rather than from more geometry. Worth keeping as a reminder that a correct measurement
can still support a wrong conclusion.

**What does need adjudication is orientation.** `04a_reformat.py` rotates each section by the
principal axis of its mask, which gets the long axis horizontal but cannot know which quadrant is
correct - for a roughly symmetric outline the axis is right and the direction is a guess.

**Design:** a clickable wall, not a queue. Most sections are already correct and the task is to
*spot* the wrong ones, so showing many at once beats stepping through 2,572. Click rotates 90
degrees, shift-click flips, alt-click resets. Corrections are stored as a delta *on top of* the
automatic angle, so improving the auto-rotation later does not invalidate the manual work.

**One loose end:** `LS136_s05b_sc10` still looks like two complete stacked sections rather than
two lobes - 180.7 mm2 of tissue in a 235.8 mm2 frame. Left flagged for a human eye rather than
silently dropped with the rest of the multi-section work.

---

## 2026-08-12 - Implemented the four adopted methods; matching 0.24 -> 0.61

**Changed:** `04a_reformat.py` (new), `04c_atlas_match.py` (new, replaces the matcher in 04b),
`04e_register_elastix.py` (new). itk-elastix installed - an abi3 wheel, so it works on 3.14 with
no venv and no separate elastix binary.

**1. Reformat before matching (BrainJ).** Sections and plates are centred, rotated horizontal by
the mask's principal axis, stripped of debris and rescaled to a common grid. The matcher had been
comparing raw hand-drawn scan regions against arbitrarily cropped plates, leaving position, scale
and rotation as free parameters to search over. Tissue fill is now comparable between the two
populations - sections 0.40, plates 0.46 - which it was not before.

The 180-degree ambiguity in a principal axis is resolved by putting the heavier half consistently
on one side. Left-right mirroring is deliberately NOT resolved here; see below.

**2. Per-section flip (BrainJ).** Free-floating sections land face up or face down, so flipping is
a per-section property rather than the single global transform previously assumed. Both
hypotheses are scored per section.

**Honest result: the evidence is usually too thin to decide.** 77 of 141 sections score better
flipped, but the margin is under 0.02 on **55%** of them - a coin toss. That is not a defect in
the implementation; a bilaterally near-symmetric section simply carries little shape evidence of
which face is up, which is why BrainJ makes flipping a manual step. The margin is now reported so
the curator can see which calls are arbitrary.

**3. Synthetic augmentation (DeepSlice).** Each plate is expanded into a bank of variants -
small rotations, scale jitter, smooth elastic warps - and a section scores against its best
variant. A real section is a deformed, obliquely-cut version of the plate, so matching only
against the pristine plate systematically under-scores the correct one. 101 plates become 1,010
variants.

**4. Elastix (BrainJ, and AirLab in AnNoBrainer).** Affine then B-spline, via itk-elastix.
Direction is the classic trap: elastix computes T mapping *fixed* coordinates into *moving*
coordinates, so to carry atlas seeds from plate space into section space the **plate must be
fixed and the section moving**. Registering the intuitive way round produces a transform that
maps the points backwards. Written down in the module docstring because it is invisible in the
output when wrong.

**Measured, on LS45, 141 sections:**

| stage | mean IoU |
|---|---|
| original silhouettes (broken) | 0.242 |
| silhouettes fixed | 0.510 |
| + reformatting + augmentation | **0.614** (median 0.665) |
| + elastix registration | **0.628** from 0.528 on the same subset |

**Known gap:** the matcher does not yet filter to the variant Stage 2 chose, so superseded
re-scans (LS45_s08c) still appear. Cosmetic for proposals, wrong for final counts.

---

## 2026-08-12 - Reviewed prior art; four method changes and two documented limitations

**Changed:** added `REFERENCES.md`. Stage 4 gains section reformatting, per-section flip
detection, synthetic training data, and Elastix over bUnwarpJ.

**Why:** four prior tools were reviewed - AnNoBrainer (Peter et al. 2024, Neuroinformatics,
MIT-licensed), DeepSlice (Carey et al. 2023, Nat Commun), BrainJ (Hammond, Fiji), and a review of
automated FISH/IHC analysis (Theodosiou et al. 2007, Cytometry A). All three tools target the
mouse Allen CCF, so none is usable directly on a salmonid - but their methods transfer.

**Taken:**
- *Reformat before matching* (BrainJ): centre, rotate horizontal, strip debris. The current
  matcher compares raw hand-drawn scan regions, which is why it needed an orientation search.
- *Per-section flips* (BrainJ): free-floating sections land face up or face down, so flipping is
  per-section, not the single global transform currently assumed.
- *Synthetic training data* (DeepSlice): they rendered ~920k virtual sections from the template
  with stochastic angles and noise. The same trick turns 101 salmon plates into a training set,
  removing the need to hand-label thousands of reals.
- *Elastix* over bUnwarpJ: scriptable, standard, used by BrainJ and paralleled by AirLab in
  AnNoBrainer.

**Two findings here are corroborated by the literature rather than being local defects:**
- AnNoBrainer states DAPI registers poorly against an H&E/Nissl atlas due to data sparsity and
  poor morphological correspondence. That is exactly the DAPI-to-Nissl-plate pairing here, and it
  explains the silhouette IoU ceiling near 0.51.
- DeepSlice reports underperformance where anatomical landmarks are obscured by low background
  staining or extreme contrast - which describes the AF568 channel measured here.

**Expectations recalibrated:** AnNoBrainer's layer classifier reaches 59% exact, 86% within one
layer, 94% within two. Exact match is not the standard. And two expert neuroscientists scoring the
same annotations agreed at Kappa 0.17 - there is no single human ground truth to converge on,
which is the strongest argument for the propose-then-adjudicate curators.

**Convergent, worth noting:** AnNoBrainer uses Hungarian assignment to link detected brains to a
metadata grid. `02_pair_passes.py` independently used the same algorithm for cross-marker section
pairing.

---

## 2026-08-12 — Curation GUIs: the pipeline proposes, the user adjudicates

**Changed:** two local HTML curators, on the working pattern agreed with the user.
`01j_build_curator.py` asks how many brain sections are in each ambiguous scene;
`04b_atlas_match.py` proposes a rostro-caudal atlas plate per section and offers the top
candidates side by side.

**Why:** several judgements here are anatomical, not computational. Whether two blobs are one
telencephalic section's lobes or two stacked sections cannot be settled by geometry without
encoding a guess about salmonid neuroanatomy. Better to propose, let the user decide, and
calibrate the rule on their answers.

**Design points that matter:** both order the queue **most-ambiguous-first**, so attention goes
where it changes the outcome. Both autosave to localStorage, so a closed tab costs nothing. Data
is embedded in the HTML rather than fetched, because a browser on a `file://` page will not fetch
a sibling JSON. Atlas assignment is constrained **monotonic** via dynamic programming — serial
sections cannot run backwards along the brain, so a correction improves its neighbours too.

**Two silhouette bugs, both found only by rendering what the code actually saw:**

*Atlas plates came out as thin rims.* They are dark tissue on a light background; inverting and
taking a high percentile selects the darkest pixels, which are the section's *edges*, discarding
the body. Fixed by treating anything meaningfully darker than the background as tissue, then
filling.

*Sections came out as scattered speckle.* Those DAPI overviews are faint against black, and a
percentile threshold on a mostly-black frame picks bright specks. Fixed with log-space Otsu, as
everywhere else in this pipeline, then filling and dropping small components.

**How it was caught:** the orientation search reported all eight dihedral transforms scoring
within 0.014 of each other. That is not a weak signal — if rotation changes nothing, there is no
shape to rotate. Mean best IoU went 0.284 → **0.563** once fixed, and weak matches fell from
141/141 to 57/141.

**Worth noting:** the aspect statistics had suggested a real 90° mounting mismatch (plates 2.07,
sections 0.86). After the fix, `identity` wins the orientation search — the mismatch was an
artifact of the broken silhouettes. Solving for the transform rather than hardcoding the
plausible-looking `rot90` is what kept that from becoming a permanent silent error.

---

## 2026-08-12 — Normalised metrics promoted to primary; raw pERK demoted

**Changed:** the Stage 6 hierarchy is now explicit. **DAPI-normalised and reference-region
metrics are the primary readouts; raw density is a sensitivity check.** Previously all three were
to be reported side by side with the choice left open.

**Why:** Randlett et al. 2015 (*Nat Methods*, the MAP-mapping paper) uses the same pERK primary
this study does — Cell Signaling #4370 — and normalises every measurement to **total ERK**
(CST #4696) acquired in a parallel channel. Their stated reason: *"High baseline pERK staining
makes finding stimulus- or behavior-dependent changes in staining challenging."*

This dataset has **no tERK channel**. So the field's standard control for pERK's high, variable
baseline is unavailable, and something has to stand in for it. DAPI density normalises for cell
number and section thickness; a reference region normalises for staining batch. Neither is as
good as tERK, and saying so is part of the result.

**Cost:** none computationally. It constrains how findings may be phrased, which is the point.

**Compounding factor:** if AF568 turns out to be pERK, the universal contrast inversion measured
across 2,572 sections (AF568 median contrast 0.48, 93% inverted; AF488 2.97, 0% inverted) sits
directly on top of a marker already known for a high baseline. Those two problems multiply rather
than add.

---

## 2026-08-12 — Illumination field measured from raw tiles

**Changed:** new `01h_tilefield_raw.py`. Samples raw per-tile pixels via czifile, takes a
per-pixel median across thousands of them, then maps that tile-domain field into the stitched
domain by reading the real tile rectangles and M indices and applying the documented overlap rule
(highest M wins).

**Why:** `01f_tilefield.py` could only fold *stitched* sections, so anatomy had to be divided out
first and the stitcher's overlap behaviour was baked in. It got the artifact from 18% to 14.7% —
real, but short of the 6% target. A median across raw tiles *is* the illumination profile, with
no baseline model and no folding assumption, because tissue sits at a random position relative to
the tile frame.

**Cost:** czifile, and a geometry derivation to relate a 2040 px tile field to an 1836 px pitch.
The derivation checks out: it reports 11% of a pitch cell coming from a tile's trailing region,
and 204/1836 = 11.1%.

**Not yet promoted.** Written as `tilefield_raw_<CHANNEL>.npy`, deliberately not under the
`tilefield_c{0,1}` names the apply path reads. At 60 tiles the AF568 field spans 0.44–2.53, which
is not an illumination profile — it is an unconverged median. AF568's background outshines its
tissue, so individual tiles are dominated by whatever sits behind the section. Needs far more
tiles before it is trustworthy, and must pass `01c` at prominence < 2.0× before replacing
anything.

**Bug found while doing this:** the apply path loads `tilefield_c1` as "the marker channel of
this file", which silently gives AF568 and AF488 files the *same* correction despite measurably
different fields. The new script names fields by channel so that cannot happen.

---

## 2026-08-12 — Made every path portable

**Changed:** `run_all.sh` derives `SCRIPTS`, `ROOT` and `LOGS` from its own location, with
environment overrides; it exports `LS_CONFIG`, which the Groovy scripts now read because Groovy
cannot resolve its own script path.

**Why:** five files carried hardcoded `D:/LS-analysis` and `C:/Users` paths, which made the
published repository unusable by anyone else.

**How it was nearly missed:** the first verification grep used broken shell escaping and reported
clean. The check was only trustworthy once re-run with a pattern that demonstrably matched.

---

## 2026-08-12 — Split CZI readers by provenance, not speed

**Changed:** `pylibCZIrw` is the reader for every pixel whose value reaches a result. `czifile`
is used only for instrument characterisation — illumination profile, tile geometry — and for
bulk QC scans whose numbers inform decisions but are never reported. Each script records its
reader in a `reader` column.

**Why:** czifile benchmarks 6.5× faster than pylibCZIrw and is the only library exposing raw
per-tile pixels. But it reimplements a format specification its own README describes as
confidential, whereas pylibCZIrw is Zeiss's own. For data that ends up in a paper, vendor
provenance outranks 0.2 s per section. czifile is kept because pylibCZIrw deliberately abstracts
subblocks away, and the only other route to raw tiles is the Bio-Formats path that corrupted 238
sections.

**Cost:** a Python 3.13 virtualenv at `work/czienv`, because pylibCZIrw ships no cp314 wheel and
the system Python is 3.14.5rc1. Two environments to keep in step.

**Reverses:** the proposal, made the same day, to consolidate on czifile alone.

---

## 2026-08-12 — Ported Stage 1 from Bio-Formats to pylibCZIrw

**Changed:** `01_overviews.groovy` → `01_overviews.py`. Bio-Formats retired from the data path;
it survives only for bUnwarpJ/BigWarp registration in Stage 4, which operate on overview PNGs.

**Why:** three separate reasons, in increasing order of importance.
*Speed* — 0.25 s to open a file and 0.26 s per section, against ~56 s and ~9 s. The full export
drops from ~306 min to ~36 min.
*Correctness* — no Memoizer, so the tile-mode bug below cannot recur.
*Exactness* — `zoom` is continuous, so every section lands at exactly 5.20 µm/px rather than
snapping to the nearest stored pyramid level.

**Cost:** a second Python environment. Groovy version retained for reference, not for use.

**Immediately proved its worth:** with tissue-only display ranging, AF568's 99.5th percentile
came back as 65535 — showing the clipping is *inside the brain*, not confined to background, and
contradicting the "largely cosmetic" verdict that had been reported two hours earlier.

---

## 2026-08-12 — Display range computed from tissue pixels only

**Changed:** the Stage 1 sampling pass histograms pixels inside the DAPI mask instead of the
whole frame. Percentiles pulled in from 0.1/99.9 to 1.0/99.5.

**Why:** AF568's background is brighter than the brain on most sections, so it set the 99.9th
percentile of the whole frame to 65535. The display range then spanned the full 16 bits and real
tissue rendered around 20/255 — which is why the first contact sheets looked washed out. The
percentile change stops a handful of clipped pixels *inside* the mask dragging the top back up.

**Cost:** every AF568 overview had to be re-exported.

---

## 2026-08-12 — Separate Bio-Formats memo caches per reader configuration

**Changed:** `work/bfmemo` split into `bfmemo_stitched` and `bfmemo_tiles`. Poisoned cache
deleted; 238 sections and 714 PNGs removed and re-exported.

**Why:** the Memoizer keys its cache on **file path alone**, not on reader options. The
flat-field script opened files with `autostitch=false` into the shared cache; the overview
exporter then asked for stitched mode and got a tile-mode reader back, reading "series N" as a
single 2040×2040 tile instead of a whole section. 238 sections (9%) exported as raw tiles.

**How it was caught:** `tissue_area_mm2` ranged 0.18–28.83 mm² within one brain, which is
biologically impossible. The `resolution` column was empty on exactly those rows.

**Cost:** ~40 min of re-export. The bug was silent — the images looked plausible in isolation.

---

## 2026-08-12 — `pipefail` in run_all.sh, and per-file checkpointing

**Changed:** the `fiji()` helper sets `pipefail`; `01_overviews` writes `focus.csv` after every
file, atomically via a temp file and rename.

**Why:** the runner piped Fiji through `grep` to drop JVM noise, so bash saw grep's exit status.
A crash 306 minutes into step 9 was reported as success. Separately, `focus.csv` was written only
at the very end, so that crash discarded five hours of completed work rather than one file's.

**Cost:** none. Both were straightforward.

**Context:** the crash was not a code fault — the external drive dropped writes (see below).

---

## 2026-08-12 — D: drive dropped writes mid-run

**Changed:** nothing in the code. Git repository placed on C: rather than D:.

**Why:** Windows logged `{Delayed Write Failed} ... the data has been lost` against
`D:\LS-analysis\overviews\...` at 16:26, and against the volume two minutes later. D: is a
Seagate Expansion 4.6 TB USB drive formatted exFAT. This also explains the "working directory was
deleted" shell errors and the 0-byte step logs.

**Verified:** all 222 CZIs CRC-checked byte-for-byte against the zip central directories — zero
mismatches. Size matching had already passed, but size cannot detect a dropped write *inside* a
file. The source data is intact; the dropout cost one PNG.

**Standing risk:** a corrupted `.git` on that drive would be worse than a corrupted output file.

---

## 2026-08-12 — Saturation module: contrast checked before clipping location

**Changed:** `01g_saturation_map.py` measures tissue-versus-background contrast on **every**
section, clipped or not, and `classify()` checks it before anything about where clipping sits.

**Why:** the module's first version asked only "is the clipping inside the tissue mask?" and
answered correctly — then concluded "largely cosmetic". But the real problem was that the AF568
background outshines the tissue 2–5×, which a clipping-location test cannot see. The summary and
its own per-section rows then contradicted each other.

**Cost:** two retracted verdicts, both caught by looking at the diagnostic figure rather than the
summary line.

**Lesson worth keeping:** a verdict from a test that never measured the thing that matters is
worse than no verdict. The measurement now lives in Stage 1 as a `contrast` column, so every
section gets it, rather than in a module that only examined sections which happened to clip.

---

## 2026-08-11 — Tile-artifact test targets the known pitch

**Changed:** `01c_measure_tile_artifact.py` measures power at the **known 1836 px pitch** instead
of reporting the strongest period in a search band.

**Why:** the scan-for-strongest version always returns something. On a *corrected* section it
dutifully reported "20.9% artifact" at an unrelated period — an unfalsifiable test. Scanning was
right while the pitch was unknown; once measured, the test must target it.

**Cost:** none.

---

## 2026-08-11 — Tile geometry read from the CZI, not estimated from the image

**Changed:** `01e_tile_geometry.py` parses the CZI subblock directory for exact tile origins.

**Why:** the power-spectrum estimate gave ~1206–1227 µm. The true pitch is **1836 px = 1193.40 µm**
with 10% overlap, identical across all 131 scenes checked. A 1–3% error accumulates to a fifth of
a tile across a 7-tile-wide section, which would smear any correction built on it.

**Later corroborated:** pylibCZIrw's `enumerate_subblocks_subset(..., only_layer0=True)` returns
2040 px tiles on an 1836 px pitch, 7×10 grid — an exact independent confirmation of the
hand-rolled binary parser. The parser can now be replaced with the supported call.

---

## 2026-08-11 — Log-space Otsu for every tissue mask

**Changed:** all tissue thresholding uses Otsu on `log1p(intensity)`.

**Why:** DAPI runs a median near 500 against a 99.9th percentile near 30,000. Plain Otsu
maximises between-class variance by chasing that tail and returns a threshold above nearly every
pixel — tissue fraction came back under 2% on images that are ~20% tissue. Logs make the two
populations comparably wide so the split lands between them.

**Cost:** none. Affects every downstream mask.

---

## 2026-08-11 — Marker pairing tolerances made scale-free

**Changed:** `02_pair_passes.py` expresses all tolerances as fractions of the nearest-neighbour
section spacing, never as absolute distances. Offset search constrained to ±3 mm.

**Why:** two failures in sequence. First, an unconstrained vote recovered "slide reload offsets"
of ±12 mm — it was locking onto a one-section shift, which scores nearly as well on a regular
grid. Then an 800 µm absolute tolerance rejected LS45, which visibly matches. The cause of the
second: **scan boxes are hand-drawn**, so a box centre sits 1–2.5 mm from the section centre even
on identical slides. What distinguishes same-slide from different-slide is the residual
*relative to how far apart sections are*.

**Result:** 82.5% matched overall, LS45 at 93.4%.

**Also corrected:** LS136 slide 1 was called "different physical slides" on a superficial reading
of x-ranges and row counts. It is the same slide — its AF568 column at x≈−47 has sections at
y = 6.1, 12.9, 18.8 mm, three rows, same as AF488.

---

## 2026-08-11 — Section order taken from scan order, not a fitted grid

**Changed:** `section_order` derives from scene index as acquired, confirmed against slide-map
figures.

**Why:** three grid-fitting attempts failed on real layouts. Scene *size* is a bad clustering
scale; LS105_8a's two rows are staggered ~3 mm in X, which a column model cannot represent; and a
single-row slide got split one-scene-per-row by an ambiguous gap distribution. The operator draws
scan regions systematically, so scan order tracks the physical layout on slides where no grid
model fits at all.

**Cost:** the grid detection is retained for diagnostics and for the alternative conventions
shown on the slide maps.

---

## 2026-08-11 — `a`/`b`/`c` suffixes are markers, not re-scans

**Changed:** the manifest treats variant letters as marker channels: `a` → AF568, `b`/`c` → AF488.

**Why:** they were initially read as duplicate scans to be deduplicated. They are two different
markers on the same physical sections. Only 5 genuine duplicate pairs exist (`LS45_8b/8c`,
`LS45_9b/9c`, `LS61_2b/2c`, `LS61_4b/4c`, `LS85_7a/7b-`). The 13 loose CZIs on D: are
byte-identical copies of zip entries.

**Consequence:** scene indices do **not** correspond between passes — scan regions were redrawn
each time, so `LS45_8a` has 10 scenes and `LS45_8b` has 12. Pairing must go through stage
coordinates, which is why Stage 2 exists at all.

## 2026-08-28 — Desktop app: the pipeline in one window

**Changed:** `app/` — a PySide6 shell listing the stages with status read from
disk, running them on a worker thread with output streaming to a log pane, and
hosting the three HTML curators embedded. Plus an **Add slides** screen, curation
state in files, and a PyInstaller spec.

**Why:** running this pipeline meant knowing which of ~40 scripts to invoke, in
what order, from which of two Python environments, then opening three curators by
hand. That knowledge lived in `run_all.sh` and in one person's head.

**Stages run in-process, not as subprocesses.** They have numeric-prefixed names
that cannot be imported normally, so they are loaded by file path — the same
importlib trick `04o` already uses for `04a_reformat`. That is what allows a
single bundled interpreter to be the whole application: a frozen build has no
external python to shell out to. Verified by regenerating `roi_curator.html`
through the runner and diffing against the CLI output — byte-identical.

**`SystemExit` is an outcome, not a crash.** Several stages exit with a message
rather than raising, which is a deliberate informative refusal. Caught and
reported as a failed stage; both branches checked, since argparse exits 0 for
`--help` and 2 for a bad flag.

**The hardlink plan was wrong, and probing caught it before anything was built on
it.** The plan had scattered slide files hardlinked into `out_root` at no cost.
`D:` is exFAT: `os.link` and `os.symlink` both fail there with a bare "Incorrect
function". Link support is now measured by making a link and seeing, never
inferred from a drive letter or filesystem name.

Better, the case that motivated it did not need links at all. Choosing files
rather than a folder means "process these, not the whole folder" — an allowlist.
Config gained an optional `source_files`, honoured in
`00_manifest.discover_sources()`; absent or empty behaves exactly as before (444
entries either way). Nothing is copied or moved. Copying survives only for
genuinely scattered files, quoted in GB, and is the only path that asks twice.
The dataset is 229 files and 785.5 GB.

**Curation state moved to files without touching the curators.** An earlier
design had each of the three generators write through a bridge, which meant
editing three tools that work. Wrapping `Storage.prototype.setItem` in an
injected document-creation script does the same job from outside: every existing
`localStorage.setItem` is mirrored to `<out_root>/curation/<key>.json`, and a
page opened in a plain browser is untouched by construction. Reads need no bridge
either — the store is seeded into `localStorage` before the page's own script
runs, so the pages stay synchronous. Round trip verified both directions.

Writes are queued until the QWebChannel handshake completes. The page saves on
the user's first decision, which easily beats an asynchronous connect; without
the queue those early saves would reach `localStorage` and never reach disk.

**Curators are served over http, never `file://`.** Plate images resolve through
`../atlas/`, and a `file://` page throws `SecurityError` from `getImageData` —
the bug that once left two panels blank. Downloads are intercepted so Export
lands in `reformatted/` rather than being silently discarded, which is what an
unhandled `downloadRequested` does.

**Two bugs the tests found:** a `QMenu` held only in a local variable was
collected, leaving the menu bar pointing at a deleted C++ object; and a "parity
failed" result that turned out to be an earlier test overwriting its own
baseline, not a real difference.

**Not wrapped:** the Fiji tile-field chain, steps 3–8. Already complete for this
dataset, and `01_overviews` works without the field. Listed greyed out with the
reason rather than hidden, so a fresh dataset does not silently miss them.

---

## 2026-08-19 - atlas plate set switched to `plates_final`, section counts enforced

**The two plate sets collide.** `plates/` (101), `plates_merged/` (47) and
`plates_final/` all name their plates `plate_NNN`, and 68 ids existed in two sets
pointing at different images. A landmark file could therefore be matched against
the wrong plates with nothing to show it had happened. Fixed by making the choice
a single declared value, `atlas_plate_set.dir` in `config.json`, read by both
`04l_roi_curator.py` and `04e_register_elastix.py`, and by stamping `plate_set`
into all three curator exports.

**Operator knowledge: merged figures 31-47 carry two sections each.** Recorded in
`config.json` as `atlas_figure_sections`. Geometry disagreed on five figures, in
two different ways, and geometry was wrong both times:

  * **34, 35 under-split.** The two sections *touch* - the upper section's
    pituitary sits in the notch between the lower section's dorsal humps, so they
    are one connected component - and the legend text runs across the contact
    zone, so no row is empty either. Confirmed by measurement: a single component
    of area 0.40 spanning y 0.001-0.999, and no empty row anywhere in the middle
    40% for x in 0.40-0.70.
  * **45, 46, 47 over-split.** A section crossed by an internal white band -
    stained brainstem above, pale cerebellum below - counted as two. Figure 46
    had it on both sections, giving four boxes for two.

`04a3b_enforce_sections.py` takes the declared count as the authority and decides
only *where* to cut. Merging unions the closest pair repeatedly. Splitting
produces **overlapping** boxes, matching the 0.005-0.015 overlap figures 31-44
already had, because a single cut through touching sections would take the
pituitary off one plate or the humps off the other. 34 and 35 are flagged
`review=1`; the cut there is an estimate.

**Separately, figures 20 and 21 were not two sections.** The second box was a
detached "Optic Chiasm" callout - figure 22 shows the same structure attached and
labelled OC inside the section. An inset is not a plate. Both dropped; neither
held a seed.

68 boxes -> 64 (30 single-section figures + 17 x 2), 40 figures untouched.
`plate_boxes.prev.csv` keeps the previous export. Rebuild carried **all 316 seeds
onto 17 plates with 0 orphans** - no seed lies on figures 31-47, so none of this
could put an ROI at risk.

### ROI curator - one screen, and z/x to step sections

Layout is now a flex column pinned to the viewport: header and footer fixed,
the panes take what is left, and only the side card and the thumbnail strip
scroll - inside themselves. Verified at 1280x720: `scrollHeight` 720 against a
720 viewport, no vertical page scroll.

**The canvases now use `object-fit: contain`, and that silently breaks clicks
unless the mapping is fixed.** `contain` fits the bitmap inside the element and
centres it, so the element box is not the drawn area - a 1098x643 plate in a
493x501 box gets a 106 px letterbox top and bottom. The old `canvasXY` scaled by
width alone, which would have put every landmark off by that band. It now undoes
the fit explicitly. Measured end to end by dispatching clicks at known canvas
coordinates and reading back the recorded pair: worst error 1.95 canvas px on the
1098 px plate, under one CSS pixel.

Section stepping moved from `n`/`p` to **`z` previous / `x` next**. Keydown now
ignores events from a focused `SELECT`/`INPUT`/`TEXTAREA`, because the plate
slider is a range input that already steps itself on the arrows - without the
guard it moved two plates per press - and the animal select does type-ahead on
letters and would have swallowed `x`. Both controls blur themselves once used.

### ROI curator - the plate slider no longer follows the section

`select()` reloaded the target section's stored plate on every step, so `z`/`x`
snapped the slider back and the level had to be hunted again each time. The two
axes are now independent: stepping sections leaves the plate where it is, which
is right for serial sections - consecutive slices sit at neighbouring levels, so
the plate rarely needs to move more than a notch.

**One deliberate exception.** A section that carries a real decision - `assigned`,
or already landmarked - still shows its own plate on return, because that is a
recorded judgement rather than a slider position. Making it absolute would have
hidden the assignment and made review impossible.

Verified: scrub to plate_019, `x` `x` -> section 3, still plate_019; arrows move
the plate and not the section; assign section 1 to plate_012, wander to section 4
and scrub to plate_040, `z` back -> plate_012 restored.

### ROI curator - drag to rotate the section, and a favourite subset

**Rotation is a viewing aid and nothing else.** Left-drag on the section turns it
(0.4 deg/px, shift for 0.05, `r` resets). Every stored coordinate - landmarks,
the pending point, the warped seeds - stays in the **unrotated** reformatted
frame; only the drawing and the click mapping know the angle. So the transform,
the residuals and all three exports are identical whether the section was turned
or not, and turning it to see it better can never move a landmark. The angle is
carried in `roi_plates.csv` as `view_rotation_deg`, for provenance only.

The canvas is sized to the **diagonal** of the section (363 px for a 256 px
image), so a rotated section never has its corners clipped.

**Left-drag and left-click share a button**, so a press only becomes a rotation
once it has moved past 3 px, and the click that ends such a drag is swallowed.
`dragged` is cleared on the next mousedown rather than on mouseup, so a drag
released outside the canvas - which fires no click at all - cannot swallow the
next real click either.

Verified in a browser: a 60 px drag gives 24.0 deg and places **0** landmarks;
the image->canvas->image round trip is exact to **0.0 px** at 24 deg over six
test points, with the only error being mouse quantisation (1 CSS px = 2.44 canvas
px at that pane size).

**Favourite (`f`, or the button) marks the subset for actual quantification.** It
is orthogonal to the plate assignment, because a section can be worth quantifying
before anyone has landmarked it, so it sets no other flag. "favourites only"
narrows the strip, and `z`/`x` then step within that subset. Gold edge in the
strip; the counter is over the animal rather than the filtered view, so it does
not collapse to the list length the moment the filter goes on.

`roi_plates.csv` gains `favorite` and `view_rotation_deg`, and now reports a
favourited section that has no plate yet - with **blank** plate columns and
status `favourite_only`, rather than letting the plate_001 default read as a
deliberate call. Measured:

    LS22_s01b_sc00,LS22,1,plates_final,,,,0,,favourite_only,1,16.0
    LS22_s01b_sc02,LS22,3,plates_final,plate_012,11,1,0,,plate_only,0,0.0

### ROI curator - rotation becomes a tool: enable, adjust, save, restore

Three buttons: **Rotate** opens the tool, **Save tilt** commits, **Restore
original tilt** puts it back. The tilt is a **draft** until saved - closing the
tool discards it - so a section is never left with an angle nobody chose.
"Original" means the orientation `04a_reformat` produced, which is exactly
rot = 0, since that is the frame every stored coordinate already lives in.

Rotation is now a **mode** rather than a gesture. While it is open, clicks on the
section are inert, so dragging can never be mistaken for placing a landmark.

**A bug that this introduced and that the test caught.** The previous version
guessed rotate-vs-click from how far the mouse had moved and suppressed the click
that followed a drag. Once `secDown` also had to return early when the tool was
closed, it returned *before* clearing that flag - so a flag left set by the last
rotation silently swallowed the next genuine click, with the tool closed and
nothing on screen to explain it. Measured as a landmark that simply did not
appear. The mode makes the flag unnecessary, so it is gone rather than patched;
the drag-local `live` flag that replaces it is never consulted by the click
handler.

Verified through all eight states - tool off, drag ignored; tool on; dragged to a
draft with Save enabled and "unsaved" shown; click inert; tool off discarding the
draft; saved; restored - and then the property that matters: with a 60 deg tilt
**saved** and the tool closed, a click aimed at image point (70, 190) lands at
(67.4, 192.1), 3.3 canvas px away where one mouse pixel is 3.5. The tilt does not
leak to the next section and is still there on return.

### ROI curator - `--marker` / `--analysis-set`, and a manual-tilt CSV

The curator was hard-wired to PCNA and to the full 788. Two flags:

  `--marker {AF488,AF568}`  which channel's reformatted sections and index to
                             load - mirrors 04a_reformat's own marker_paths.
  `--analysis-set`          filter to `perk_analysis_set.csv`'s in_analysis_set=1
                             rows, the 454 that survived clipped-pixel censoring.

**The 454 are pERK uids. Filtering the PCNA view of them is not the same
number.** 30 of the 454 have no PCNA partner in `perk_overrides.csv`, so
`--marker AF488 --analysis-set` gives 424, not 454 - measured, not assumed. The
shortfall prints rather than being silently rounded away. Quantification runs on
pERK, so the default that matches "the 454" is `--marker AF568 --analysis-set`;
`--marker AF488` stays available for eyeballing the PCNA channel.

`MARKER` and `SUBSET` are now in every export (`roi_plates.csv`,
`roi_landmarks.csv`, `roi_regions.csv`) alongside the existing `plate_set` - a
landmark placed on a pERK section is not the same datum as one on its PCNA
partner and should not be silently mergeable with it. The header shows which
channel and subset are loaded.

Regenerated as the default going forward:
`python 04l_roi_curator.py --marker AF568 --analysis-set` -> 454 sections
embedded, confirmed by reading the page's own DATA array back out.

**`reformatted/analysis_set_manual_tilt.csv`** - the 454 pERK analysis-set
sections and their manual tilt, for reference outside the curator:

    scene_uid, animal, section_order, pcna_scene_uid, manual_rotation_deg,
    manual_flip, final_angle_deg

`manual_rotation_deg` is `manual_rotation` from `reformat_index_AF568.csv` -
the operator-entered correction from `04d_rotation_curator.py`, folded in before
the crop. `final_angle_deg` is the total angle actually applied (`angle`), for
context; it is not itself an operator decision. `pcna_scene_uid` is blank for the
30 with no recorded partner. 424 of 454 (93.4%) carry a nonzero manual tilt.

### `analysis_set_dataset.csv` - both channels in one table, with a reading guide

`04m_analysis_set_table.py` joins the four upstream files into one row per pERK
analysis-set section: 454 rows, 424 paired with PCNA, 11 animals. Supersedes
`analysis_set_manual_tilt.csv`, which held only the pERK side and is removed.

**The single most important thing in it, and it corrects what I said earlier.**
The pipeline calls a column `manual_rotation` on both channels and they are not
the same kind of value. Only the **PCNA** angles were entered by hand, in
`04d_rotation_curator.py`. `04i` states outright that "rotations must be
re-derived, not copied" - the pERK scan is a separate acquisition with its own
scan box, so its figure is the difference between the rotation its silhouette
alignment measured and `04a`'s automatic angle. It is a machine estimate.

Measured: the two disagree on **420 of the 424** paired sections. So the earlier
statement that "424 of 454 carry a nonzero manual tilt" was wrong in kind - those
were derived values. The operator tilt count is **413 of 424 paired sections**.
The columns are now named `pcna_manual_rotation_deg` and
`perk_derived_rotation_deg` so the distinction cannot be lost again.

**A second finding, from checking the 30 unpaired sections.** Their
`perk_derived_rotation_deg` is exactly 0 - and the zero set and the unpaired set
are *identical*, no other row is zero. So those 30 carry no rotation correction
at all: their final angle is purely `04a`'s automatic one, never checked against
anything. They are kept in the file with `paired=0` rather than filtered, so
dropping them stays the reader's decision.

Pairing quality travels with the data: `pair_align_iou` spans 0.158-0.979,
median 0.805, and the confidence classes separate cleanly - median 0.833 for the
369 `high` against 0.470 for the 55 `low`.

`analysis_set_dataset.md` is the companion reading guide: the rotation-column
warning first, load and join snippets, a column reference, the unpaired-section
caveat, provenance, and what the file deliberately does not contain (no group -
still blinded; no ROIs; no signal). All 21 numeric claims in it were checked back
against the CSV programmatically.

### `perk_sections_dataset.csv` - the whole universe, not just the survivors

`04m_sections_dataset.py` (was `04m_analysis_set_table.py`) now emits every pERK
section, 1191 rows over 12 animals, with a `status` saying which of three fates
it met: `analysis_set` 454, `censored_out` 264, `excluded` 473. Supersedes
`analysis_set_dataset.csv`, which held only the 454.

Rejected sections belong in the table. The exclusion rate spans 27.4% to 51.9%
by animal, that variation is a result in itself, and it has to be checked against
experimental group at unblinding - which is easy to forget if the rejects sit in
a different file.

**The pERK exclusion reason records nothing.** It is always "PCNA partner
excluded by the operator"; the real reason is on the PCNA side, so it is followed
through the pairing and parsed into `exclusion_class`: `tissue_damaged` 350,
`no_tissue` 82, `out_of_focus` 41. All 593 recorded PCNA reasons parse, checked.

**A column that was measuring the wrong thing.** `paired` was defined as "has a
PCNA partner in `reformat_index.csv`", which is only true if that partner
*survived curation* - so every excluded section read as a pairing failure when in
fact it was paired and its partner was the reason for the exclusion. Split into
`paired` (a partner was recorded: 1134) and `pcna_kept` (that partner survived:
661).

**Quality numbers have two provenances and the file says which.**
`exclusion_candidates.csv` was regenerated against the curated set, so it covers
only survivors. For a rejected section the number embedded in its reason string -
"focus 0.061", "larger than 0.30 mm2" - is the only surviving record, so it is
parsed back out. `qc_source` marks each row `exclusion_candidates` (661),
`reason_string` (123) or blank (407, mostly the visual `tissue_damaged` calls
where no number was ever taken). Comparing a below-threshold `reason_string`
focus against a passing `exclusion_candidates` one would be an error, so the
handout says so explicitly.

Identity for rejected sections comes from `manifest_scenes.csv` - the only source
covering them - whose `section_order` agrees with `reformat_index_AF568.csv` on
all 718 kept rows.

**Censoring is wildly uneven and is now visible per animal.** LS120, LS22 and
LS61 lose nothing to clipping; LS85 loses 65 of 110 and LS69 41 of 108. That
splits the animals on an axis unrelated to biology, and an apparent two-group
pERK effect is the expected artefact of it. LS53 yields 0 measurable sections and
LS85 yields 3 - neither can support a per-animal estimate. The handout leads with
this.

`perk_sections_dataset.md` is the companion guide. All 35 numeric and structural
claims in it were verified back against the CSV programmatically, including the
full per-animal table.
