# Measure: counting nuclei in your regions

Measure puts your regions back onto the original slides, finds every nucleus inside them, and measures the marker in each. It is still blind: nothing here knows which animal is in which group. Press **Run all remaining**.

**Goes in:** the regions you exported from ROI annotation. **Comes out:** `results/roi_nuclei.csv` (one row per nucleus) and the per-region numbers built from it.

> **Detection part way.** Detection keeps every section it has finished, so a run you stopped part way is not done. Its row then says how far it has got, for example *Detection 9 of 15 sections, resume*, and so does the Next up card. **Run all remaining** carries on from there; finished sections are not measured again.

![The Measure screen: the regions placed and the signal checked, detection 9 of 15 sections and ready to resume, each with how long its last run took](images/07-measure.png)

| Stage | What it does | Makes |
| --- | --- | --- |
| 05a Verify the inverse transform | Checks that regions map back onto the slides accurately, before anything is measured | A pass or fail in the log |
| 05a Place the regions on the slides | Maps every region from the 256-pixel annotation picture back onto the slide's own 0.65 µm pixels | Region geometry for each marker |
| 05b Check signal quality and tune detection | Measures how bright, clean and even the signal is on a sample of regions, gives a verdict (good, marginal or poor), and picks the nucleus-detection setting that suits it. One setting per marker for the whole study. **Open report** on its row shows the reasons. | `qc/detection_tuning.md` and `.csv` |
| 05c Detect and measure nuclei | Reads each region at full resolution, finds nuclei with StarDist, measures the marker in each, and flags nuclei on clipped pixels. Draws each region's rendering of cell detection as it goes. | `results/roi_nuclei.csv`, `cell_detection_renderings/` |
| 06a Per-ROI dataset | Turns nuclei into per-region numbers: how many cells, how many positive, per mm² | `results/roi_measurements.csv`, `results/detector_specificity.csv` |
| 06l Per-nucleus shape and texture | On request, for the autofluorescence flag only (below) | `results/nucleus_features.csv` |
| 06k Autofluorescence flag | On request, with negative reagent controls: flags positive nuclei that look like the controls' false positives. No count changes. | `results/af_scores.csv`, `qc/af_review.png` |

**Run all remaining** leaves out 06l and 06k (and the repairs for older results): press their own **Run** when you want them.

## How detection works, in plain words

- **Nuclei are found on DAPI, not on the marker** (PCNA is the exception, below). The marker is measured inside each nucleus afterwards, and "positive" is decided later still, so the positivity rule can change without re-reading any scans.
- **StarDist** separates touching nuclei. It is used as published, without tuning.
- **A poor signal stops the run first.** If the signal check calls a marker's signal *poor*, **Run all remaining** stops before detection. Read the report; to measure anyway, press **Run** on *Detect and measure nuclei*.
- **Negative reagent controls** are kept out of the samples that tune detection, and are measured first. If the study says *Not sure* about controls and the signal screen has candidates you have not answered, 05b and 05c print a warning naming them and carry on; answer them ([Negative reagent controls](Reagent-Controls)) and run the stage again.
- **It takes hours.** Stop with **Stop after this stage** or close the app, and run again later. Finished sections are not redone.
- **Measurement order.** *balanced* (default) alternates treatment and control, so a part-finished run is already a fair comparison; it reads the group key only to choose the order. *uid* keeps the run fully blind. The finished file is identical either way.
- **A skipped section fails the stage.** A section with no tissue outline from the reformat (04a), or whose marker has no brightness range to share between its regions, is skipped. The rest is measured and kept, but *Detect and measure nuclei* then shows as failed with *N section(s) NOT MEASURED … this stage is not complete*. Fix the cause and press **Run** again; it measures only what is left. Regions too small to segment do not fail it: they are listed in `results/roi_box_status.csv` and left out of the dataset.
- **Renderings of cell detection as it goes.** As each section is measured, 05c draws one picture per region and per background disc, with every nucleus it found over the marker channel: positives filled magenta, negatives outlined cyan, outside the region yellow. They go to `cell_detection_renderings/<marker>/<animal>/`, so you can check the counts by eye long before detection finishes. A picture that cannot be written never stops detection or changes a count. **Do not draw renderings of cell detection** in its Options skips them; [Results](Results#check-detection) adds the whole-scene pictures.
- **Check pictures** (an older, separate option) save one DAPI picture per region with nuclei outlined: green counted, red found but outside the region. Turn them on for a first run on a new study.

![A rendering of cell detection for one region, with the counts and colour key in the strip above](images/14-overlay-crop.png)

## How your regions reach the slide

You draw on a small standardised picture (about 25 µm per pixel), but nuclei (about 7 µm) can only be counted on the original scan. So 05a carries every corner of every region back: from the 256 grid to the overview (by re-running the reformat and undoing it), from the overview onto the slide, then into a reading box at 0.65 µm per pixel. 05c finds nuclei in the box and keeps only those whose centre falls inside the outline you drew. Your outline decides what counts, not the box.

## How "positive" is decided

Each section's own background discs set its cut: the background median plus three times its spread. It is worked out per section, because background brightness varies. The share of background nuclei above the cut is reported as a false-positive rate in `detector_specificity.csv`. That rate is in-sample, because the same discs set the cut; beside it, `loo_false_positive_rate` is the independent check, each disc counted against the cut set by the section's other discs.

The *three* is the multiplier k, set per marker and shown read-only on Set up > Nucleus detection. With a no-primary negative reagent control measured, 06a also checks k against it; see [Results](Results#should-i-use-the-suggested-multiplier).

Two densities are reported: all nuclei and positive nuclei, each per mm² of region on the slide. Counts are also corrected for nuclei cut across two sections (the Abercrombie correction). Raw and corrected numbers are both kept.

## PCNA: counted on its own channel

In PCNA scans with a noisy DAPI plane the DAPI plane is noise at full resolution, so PCNA-stained nuclei are found directly on the green channel. pERK still uses DAPI. For a marker counted this way:

- **You get positive density only.** With no counterstain there is no count of all cells, so *fraction positive* and *total cell density* are left blank, and `denominator_withheld_reason` says why.
- **Positivity is still set per section from the background discs.** Instead of a false-positive rate, it reports false positives per mm² of background.
- **Brightness is scaled once per section**, so a bright proliferative zone cannot hide dim nuclei.

**Do a pilot before the full PCNA run.** This route has been tested on synthetic data only. Set PCNA to *On this marker's own channel* under **Find nuclei** (Set up > Microscope and channels), then run 3 sections with check pictures on, look at periventricular regions and background discs, then check positive nuclei are roughly 7 to 9 µm. Replace the hand count with the count check: run *Count check* (05e), click every nucleus on the crops it makes, run *Count check report* (06m), and read recall, precision and density bias, plus the own-channel recall-by-intensity table. Optionally run 06n to see how other probability cuts and scales would do.

## The autofluorescence flag (06l, then 06k)

Only for a study with negative reagent controls, and only when you want it. Press **Run** on *Per-nucleus shape and texture* (06l), then on *Autofluorescence flag* (06k). Both read the slides again, so they take a while. Nothing is counted differently: the flag only adds the **af_flag** sheet to `roi_dataset.xlsx` (see [Results](Results#what-do-the-negative-reagent-controls-add-to-the-results)).

- **What does 06l do?** Measures how round and solid each nucleus detection found is, and how grainy its marker stain is, from the outlines detection saved. A section measured before detection saved its outlines is *not done* (*N sections not done, see log*): run *Renderings of cell detection* (06i) on Results once, then 06l again.
- **What does 06k learn from?** The nuclei above the cut on the unstained and primary-only controls (the autofluorescence baseline) when a marker has at least 200 of them (flag `af_suspect`), otherwise the no-primary controls (`control_like`); never isotype or pre-adsorbed controls. It flags positive nuclei of the stained sections scoring 0.5 or more. A marker with fewer than 200 control nuclei is not scored; when none reaches 200, 06k shows as failed. That means too few control nuclei, not a fault.
- **When do I run them again?** 06k shows *Out of date* when 06a or 06l has run since. If detection measured a section again, run 06l and then 06k. If the negative reagent controls or the multiplier changed, run 06a (or Build results) and then 06k. The af_flag sheet's notes say which.
- **How do I check the flag?** `qc/af_review.png` shows, per marker, two rows of 24 nuclei: the top row is the 24 highest scores (what the flag looks for); the second is 24 flagged nuclei drawn at random, and that row judges it. Label it by eye in the `operator_label` column of `qc/af_review.csv`: the flag passes only if at least 8 in 10 are really false positives. Until it has been checked on a study with known controls it stays provisional. A grey picture could not be read (for example, the slides drive was not there).

Full detail: the user guide's [autofluorescence flag](https://github.com/mbel-tech/the-great-IHC-leap-forward/blob/main/docs/guides/user-guide.md#the-autofluorescence-flag-06l-then-06k).

## Out of date

A finished stage here shows an amber **Out of date**, with the reason, when what it was made from has changed since it ran: your ROI export, an earlier stage's output, or a setting it reads. Results from before the fixes of 14 October 2026 (a half-pixel offset in region placement, and the saturated-nucleus flag now read from the scan's own pixels) show it too. Press **Run all remaining**: it runs them again in order, and detection measures every section again rather than resuming. Nothing is deleted until a stage runs.

## What good looks like

The check pictures show nuclei outlined one by one, with few red ones. The false-positive rate is low and similar across animals.

## Common problems

| What you see | What to do |
| --- | --- |
| Detection is greyed out | This copy has no StarDist. Use the installed app, or `run_app.bat` with `work/appenv`. |
| A section is left out of positivity | It has no background disc. Add one in ROI annotation and export. |
| 05a refuses a section | Its geometry cannot be rebuilt. Check it in the annotation page's Review. |
| 06l finishes with *N sections not done* | Usually they were measured before detection saved its outlines: run 06i once, then 06l again. Otherwise fix what the log names. |
| 06k fails, saying how many control nuclei it had | Not a fault: no marker has 200 nuclei above the cut on its controls. The rest of the results are unaffected. |

Next: [Results](Results).
