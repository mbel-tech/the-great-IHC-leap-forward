# Results: unblinding and the spreadsheets

Results joins the measurements to the treatment groups and writes the spreadsheets. **The first stage unblinds the analysis**, and **Run all remaining never unblinds**: it always waits for you.

## Unblind

Do this once the regions and detection settings are final. If the study has no-primary negative reagent controls, first **settle the positivity multiplier**: apply the suggestion, or decide not to (see [Should I use the suggested multiplier?](#should-i-use-the-suggested-multiplier)).

1. Press **Run…** on *Join the experiment* (marked ⚠ unblinds).
2. A box titled **Unblind the analysis?** opens. The **Sampling sheet (.xlsx, .csv or .tsv)** field shows which workbook will be read. Leave it empty to use `large scale exp sampling data.xlsx` in the slides folder, or press **Choose…** to pick another.
3. Press **Unblind and run**.

![The Unblind the analysis? box, with the sampling workbook field](images/09-unblind-dialog.png)

The stage checks the cohort against the workbook's own record of which animals were sliced, and stops loudly if they disagree. If the workbook's header does not match, it names the mismatched columns.

## Build the spreadsheets

Then press **Run all remaining**. The R figures are switched off for now, so it builds the spreadsheets only; the R scripts are still in the `analysis/` folder and can be run by hand with `Rscript`.

| File | What it holds |
| --- | --- |
| `results/roi_dataset.xlsx` | One row per region per animal, plus per-disc, per-section and coverage sheets. **Use this one for statistics**: the animal is the unit of comparison. |
| `results/roi_dataset_by_slide.xlsx` | The same, one level finer, to show spread within an animal. Slides are not independent replicates; do not test on this sheet. |
| `results/roi_dataset.csv`, `results/animal_metadata.csv` | The joined data behind the spreadsheets |

The spreadsheets can be rebuilt any time, including while detection is still running.

![The Results screen: Join the experiment is marked as unblinding, then the spreadsheet stages](images/08-results.png)

## Check detection

*Renderings of cell detection* (06i), the last group on Results, draws every nucleus the detector found over its marker picture, for every marker: positives filled magenta, negatives outlined cyan, outside the region yellow, artifact orange, off the tissue blue, and a white outline on a positive nucleus with clipped pixels; the tissue edge is a green line. Detection has already drawn the region pictures (see [Measure](Measure)), so this mostly draws one picture of each whole scene, several at once, and fills any gaps. **Open pictures** opens `cell_detection_renderings/`. It is made on request only, and it does not read the treatment groups.

- The counts drawn are 06a's. A section whose picture would disagree is not drawn; the run ends with *N not drawn* and `cell_detection_renderings/failures.csv` says why.
- Each whole-scene picture is roughly 100 to 500 MB. **Skip the whole-scene pictures** draws only the region pictures; **Only the first N scenes of each marker** makes a trial. Open scene pictures in Fiji.
- For sections measured before the outlines were saved, the first run re-runs StarDist once, which takes about as long as detection did.

**What the pictures show.** The image is the marker channel in grey, with every nucleus the detector found drawn on it:

| On the picture | Means |
|---|---|
| Magenta fill and outline | Positive: a counted nucleus whose median marker signal is above the section's positivity cut |
| Magenta fill, white outline | Positive because it has clipped (saturated) marker pixels, whatever its signal |
| Cyan outline | Negative: a counted nucleus whose median marker signal is at or below the cut |
| Yellow outline | In the picture but outside the region: not counted in it |
| Orange outline | On an artifact: not counted |
| Blue outline | Off the tissue: not counted |
| Thin white line | The region (or background disc) you placed |
| Green line | The edge of the tissue: the outline nuclei were judged on or off the tissue against |

*Counted* means the nucleus's centre is inside the region and it is neither on an artifact nor off the tissue. The *positivity cut* is set per section from the nuclei in its background discs: their median signal plus k times their spread (1.4826 × the median absolute deviation), with k = 3 unless Set up says otherwise. The green edge follows the tissue mask, made at about 5 µm per pixel, so it moves in small steps. A black strip above each picture repeats this key and gives the animal, slide, scene and region, the counts (the same numbers as in the spreadsheets) and a scale bar.

**Choosing the colours.** Set up has a **Rendering colours** card with one row for each thing drawn: positive nuclei, positive with clipped pixels, negative nuclei, nuclei outside the region, on an artifact, off the tissue, the region line and the tissue edge. Each row has a colour button (click it to pick a colour) and a **Show** tick box (untick it to leave that thing out of the pictures and out of the colour key). The defaults are the colours above. Nothing counted changes. The next run of this step redraws every picture in the new colours, and the (i) and the key above each picture follow your choice. The colours are saved in the study's settings (`cell_detection_renderings.style`), so every computer that opens the study draws the same pictures.

**Where they are saved.** Running the step saves every picture; there is nothing else to choose. They go in the study's output folder, under `cell_detection_renderings/<marker>/<animal>/`: `<marker>_<scene>_roi<NN>_<region>.png` for each region, `<marker>_<scene>_bg<NN>.png` for each background disc and `<marker>_<scene>_scene.png` for the whole scene, with every region numbered. `cell_detection_renderings/index.csv` lists every picture with its counts and pixel size. **Open pictures** opens the folder.

**Studies drawn before December 2026.** Before then these pictures were called detection overlays and saved in `detection_overlays/`. An older study draws them again into `cell_detection_renderings/` on the next run (the saved nucleus outlines are reused, so StarDist does not run again), and the old folder can then be deleted.

**Using them in a figure.** The pictures are good enough for a paper or a poster. They are PNG, lossless, at the scan's own pixels: nothing is resampled or smoothed, so you can crop and zoom without losing detail. The region pictures are usually the right size for a figure panel; crop a whole-scene picture in Fiji. If you cut the strip off, add your own scale bar from the `um_per_px` column of `index.csv`. Magenta and cyan stay apart for most colour-blind readers. In the figure legend, say that grey is the marker channel with brightness stretched linearly for display (1st to 99.8th percentile of the section, the same for all of that section's pictures), that nuclei were found with StarDist, and that a nucleus is positive when its marker signal is above that section's cut, set from the background discs, or when it has clipped pixels. Many journals also ask for the image without drawings: the scene pictures on Prepare show the same scans unmarked.

## Before you compare groups

- **Check measurement is finished**, or decide consciously to look at a partial result.
- **Look at the coverage sheet** in `roi_dataset.xlsx`. Some animals may have few measurable sections because of saturation; note this before comparing groups.
- **What not to claim.** The LS dataset has no no-primary controls, so absolute statements such as "30% of cells are positive" are not supported. Comparisons between groups at matched brain levels are. For your own study, the Results screen says the same in a line headed **What a positivity rate can claim.**, worded from the negative reagent controls it has measured.
- **Negative reagent controls are never in the group comparisons.** A background disc is not a negative control. See below.

## Should I use the suggested multiplier?

A section's positivity cut is its background median plus k times the spread; k is 3 by default. With a no-primary negative reagent control measured, 06a tests k from 2.0 to 5.0 against the controls (`results/reagent_cut_check.csv`, and a *Cut check* block on the **Negative reagent controls** sheet) and suggests the smallest k that meets the *Negative reagent control false-positive target* on Set up > Nucleus detection. No k is suggested with too few control nuclei, when none meets the target, or for a marker counted on its own channel. It is provisional.

- **Where is it?** The **Reagent k check (provisional)** panel on Results shows each marker's suggested k against the k in force, with a menu to choose the marker. **Use the suggested multiplier…** applies it after asking. Nothing else changes k. The button is greyed out, with the reason, when no suggestion differs from the k in force.
- **Before or after unblinding?** Before. A cut moved once the groups are known could follow them. Once 06b has run, or the groups are filled in, an **Already unblinded** box asks you to type `apply after unblinding`, and the change is recorded as made after unblinding; the **Negative reagent controls** sheet says so.
- **It says *Multiplier not changed*.** The check was rebuilt (for example by the hourly refresh) after the page showed it. Look at the new suggestion, then press the button again if you still want it.
- **Then what?** Applying it puts 06a and the results out of date: build the results again.

## What do the negative reagent controls add to the results?

- **The Negative reagent controls sheet** in `roi_dataset.xlsx` (and `results/reagent_controls.csv`) gives, per marker and region, the share of a control's nuclei the positivity rule calls positive, beside the stained sections it is compared with, and the control's level against theirs. With a no-primary control measured for a marker, read that marker's absolute rate against this number, not as zero background. A control not measured yet is listed with a note but covers nothing.
- **Which stained sections?** Those you chose with **Change pairing…** come first; else those on the same slide file, else from the same animal, else the whole study (where the level comparison is left blank, because across batches it measures the batch). See [Negative reagent controls](Reagent-Controls#which-stained-sections-is-a-control-compared-with).
- **The corrected_rate sheet** (provisional, with a no-primary control measured) gives each stained section's raw `frac_positive` beside `frac_positive_corrected`, which takes out the paired controls' false-positive rate. It is a lower bound. It uses your pairing, else the same slide file, else the same animal, never the whole study. A blank row has a note saying why (for example *paired control not measured yet*). For PCNA it gives the positive density less the controls'. Raw numbers are never changed.
- **The af_flag sheet** (provisional, after 06l and 06k on [Measure](Measure#the-autofluorescence-flag-06l-then-06k)) gives the raw rate beside `frac_positive_without_flagged`. A marker 06k did not score has no rows, and the lines above the table say why. A blank row's note says what to run: *06l features out of date - run 06l* or *N of M section(s) have no autofluorescence score* (run 06l, then 06k); *control set changed - run 06k* or *flags older than the cut - run 06k* (run 06k); *af_scores.csv is older than roi_measurements.csv - run 06k again*.

Full detail: the user guide's [Results section](https://github.com/mbel-tech/the-great-IHC-leap-forward/blob/main/docs/guides/user-guide.md#8-results-unblinding-spreadsheets-and-figures).

## Citing

If you publish results, see [Citing](Citing). Results made with the salmon atlas must cite Marco A. Vindas.
