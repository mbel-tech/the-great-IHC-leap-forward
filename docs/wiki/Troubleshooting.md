# Troubleshooting

## Re-running safely

- **Stages skip finished work.** Pressing Run again only fills the gaps.
- **Out of date.** From *Place the ROIs on the slide* on, a finished stage made from something that has changed since (your export, an earlier stage, a setting it reads) shows **Out of date** and why. **Run all remaining** runs it and what follows from it again; nothing is deleted first. See [Measure](Measure#out-of-date).
- **After changing a setting** read by an earlier stage, re-run the stages that read it with **Redo … already done** switched on in Options. The setting's (i) says which stages read it. Then switch Redo off again.
- **Changing a curator decision after Measure has run:** export again; Measure's stages show Out of date, then press Run all remaining there.
- **Nothing is deleted.** Excluded sections can be reinstated in the ROI curator's Review. Repair tools back up a results file before changing it.
- **Stop cleanly** with **Stop after this stage** on the status bar rather than closing the app mid-stage.

## Common problems

| What you see | Likely cause | What to do |
| --- | --- | --- |
| Red rows on the Slides tab | File names do not fit the naming pattern | Fix the pattern with **Set up from an example…** on *Slide file names*, or rename the files |
| Fewer sections than expected | Unmatched file names, or an incomplete copy | Check the Slides tab and the 00b result |
| Run all remaining stops at a stage | That stage failed, or it waits for a curator | Read the screen's note and **Show log**. A waiting stage names the curator to export. |
| An amber banner says a drive is not reachable | The slides or output drive dropped (a loose USB lead, the disk sleeping, a network share timing out) | Nothing to press: the step is paused, and carries on by itself, redoing only the section it was on, when the drive is back. Reconnect it. To give up, press **Stop now** on the banner (Ctrl+C at a terminal). If it comes back under a different drive letter it is not found: stop, correct the folder in Set up, and run again, which skips what is done |
| A stage fails with *N section(s) NOT MASKED / MEASURED / BUILT / PLACED …* | The stage could not do some sections it was asked to (an overview missing, no tissue outline, a region whose angle no longer matches). What it could do is kept | **Show log** names the sections and why. Fix the cause and press **Run** again |
| "Finish Set up" on the Next up card | A required setting is empty | The card names each Set up card and the settings it lacks |
| A curator's decisions are ignored | It was not exported | Open the curator and press Export, or **Done: export and go to Measure** |
| A good section is missing from the curator | It was set aside automatically | ROI curator > **Review**, select it, **Reinstate**, export |
| Curation made in a browser is missing | Browser work is stored in that browser only | **Tools > Migrate browser curation**, or **Bring in browser exports** |
| Nucleus detection is greyed out | No StarDist in this Python | Use the installer, or `run_app.bat` (uses `work/appenv`) |
| Shotgun shows a red no-entry cursor and *off: no treatment groups loaded* | The curator page has no treatment groups: they were never chosen, or the page was built before they were | Set up > Slides > **Shotgun groups…**, choose the groups, then **Build page** on the ROI curator |
| Shotgun says *off: not used in this study* | *I am not using Shotgun* was the answer in Set up | **Shotgun groups…**, choose the groups, then **Build page** |
| Shotgun says *off: page opened from disk* | The curator was opened as a file | Open it from the app, or run `serve_curators.bat` |
| The *Treatment groups for Shotgun* window will not close | It needs an answer | Choose the groups, or press **I am not using Shotgun** (nothing is loaded and the study stays blind). **Shotgun groups…** in Set up changes the answer later. |
| That window did not open for a study made with an older version | The sampling workbook could not be read on this computer | Set up > Slides: choose the workbook, then press **Shotgun groups…** |
| *N section(s) need their plate re-confirming* in the ROI curator | The plate recorded for those sections cannot be checked against the atlas now loaded, or they were matched by an older version that did not record the plate | Select each section, check the plate shown, press **a** (*Assign plate*). Landmarks are left out of the fit until then; regions are not affected. |
| A section is left out of positivity | It has no background disc | Add one in the ROI curator and export |
| *Place the ROIs* and *Detect and measure nuclei* say Out of date | They ran before the region fixes of 14 October 2026, or the export changed since | Press Run all remaining on Measure, then rebuild Results. See [Measure](Measure#out-of-date). |
| The overview stage fails on Python 3.14 | The CZI reader has no 3.14 version | Use Python 3.13 (`run_app.bat`) |
| Scene pictures: "N scenes not drawn" | Not enough free memory at a fine resolution | Use 1.3 or 2.6 µm per pixel on Set up's Pictures card (under Show advanced settings) |
| A curator pane is blank | The install is incomplete | Run the self-test (see [Install and first run](Install-and-First-Run)); reinstall if it fails |
| The app will not start | A missing library or a broken environment | Read `lsapp-crash.log`. To keep curating meanwhile, run `serve_curators.bat` and use a browser. |
| Unblinding says the workbook header does not match | The sampling workbook's columns differ | Fix the column names to the ones it lists |
| A stage's row is not ticked though its files are there, and says *its last run failed* | Its last run failed | Read **Show log**, fix the cause, and run it again |
| *no … sections to check: the exclusion step left none*, or *no … sections to composite* | Every section of that marker was proposed as having no tissue, or was excluded | Look at `reformatted/exclusion_candidates.csv` and the overviews. A whole marker with no tissue usually means a setting is wrong (the channels, or which plane is the marker); fix it in Set up and run Prepare again |
| A stage says *Not used in this study* | The study has one marker, so the second marker's stages are left out | Nothing to do |
| Adding a Fiji atlas is refused | An ROI is unnamed, not an area, or a plate lacks its `.zip` | The message names the file and ROI. See [Adding your own atlas](Adding-Your-Own-Atlas). |

## Repairing older results files

Four tools under *Repairs for older results* on the **Measure** screen fix results written by older versions. They are not part of a normal run. The first three back the results file up first, and **Report only** says what would change without writing. The fourth adds a file and changes none; build the per-region table again after it.

| Tool | Use it when |
| --- | --- |
| 06f Recompute the censored flag | A results file was written before detection flagged clipped nuclei itself |
| 06g Flag nuclei off the section | A results file was written before detection flagged nuclei on bare glass |
| 06h Backfill segmentation provenance | A results file lacks the columns saying which channel and method found each object |
| 06j Backfill the usable area of each ROI | The per-region step says some discs have no recorded usable area |

## Still stuck

- Press **(i)** on the stage or setting.
- **Show log** on the status bar has the full log of the last run.
- `LOGS.md` in the repository records past problems and how they were fixed.
- Open an issue on the repository with the log attached.
