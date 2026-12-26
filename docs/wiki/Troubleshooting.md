# Troubleshooting

## Re-running safely

- **Stages skip finished work.** Pressing Run again only fills the gaps.
- **Out of date.** From *Place the ROIs on the slide* on, a finished stage made from something that has changed since (your export, an earlier stage, a setting it reads) shows **Out of date** and why. **Run all remaining** runs it and what follows from it again; nothing is deleted first. See [Measure](Measure#out-of-date).
- **After changing a setting** read by an earlier stage, re-run the stages that read it with **Redo … already done** switched on in Options. The setting's (i) says which stages read it. Then switch Redo off again.
- **Changing an annotation page decision after Measure has run:** export again; Measure's stages show Out of date, then press Run all remaining there.
- **Nothing is deleted.** Excluded sections can be reinstated in the ROI annotation page's Review. Repair tools back up a results file before changing it.
- **Stop cleanly** with **Stop after this stage** on the status bar rather than closing the app mid-stage.

## Common problems

| What you see | Likely cause | What to do |
| --- | --- | --- |
| Red rows on the Slides tab | File names do not fit the naming pattern. No stage can use them, and *Read slide headers* (00) stops on them | Fix the pattern with **Set up from an example…** on *Slide file names*, or rename the files |
| *Read slide headers* (00) fails with *wrote no manifest: N slide file(s) could not be read* | A file name does not fit the naming rule, or a file is damaged or incomplete | The message names the files and what to do for each: rename the file (or fix the pattern), or copy it again |
| Fewer sections than expected | An incomplete copy, or files not chosen on the Slides tab | Check the Slides tab and the 00b result |
| Run all remaining stops at a stage | That stage failed, or it waits for an annotation page | Read the screen's note and **Show log**. A waiting stage names the annotation page to export. |
| An amber banner says a drive is disconnected | The slides or output drive dropped (a loose USB lead, the disk sleeping, a network share timing out) | Nothing to press: the step is paused, and carries on by itself, redoing only the section it was on, when the drive is back. Reconnect it. To give up, press **Stop now**: the status bar's Stop button says so while the banner is up (Ctrl+C at a terminal). Each pause is kept in the run's record (**File > Project history**). If it comes back under a different drive letter it is not found: stop, correct the folder in Set up, and run again, which skips what is done |
| **Run records not written** when you close the window | The drive the study is on is disconnected, so finished runs could not be recorded yet | Choose **Wait for the drive** and reconnect it; the records are written when it is back. **Close anyway** loses those runs from the history, and their partial outputs could then read as done |
| A stage fails with *N section(s) NOT MASKED / MEASURED / BUILT / PLACED …* | The stage could not do some sections it was asked to (an overview missing, no tissue outline, a region whose angle no longer matches). What it could do is kept | **Show log** names the sections and why. Fix the cause and press **Run** again |
| "Finish Set up" on the Next up card | A required setting is empty | The card names each Set up card and the settings it lacks |
| An annotation page's decisions are ignored | It was not exported | Open the annotation page and press Export, or **Done: export and go to Measure** |
| A good section is missing from the annotation page | It was set aside automatically | ROI annotation > **Review**, select it, **Reinstate**, export |
| Annotation made in a browser is missing | Browser work is stored in that browser only | **Tools > Migrate browser annotations**, or **Bring in browser exports** |
| Nucleus detection is greyed out | No StarDist in this Python | Use the installer, or `run_app.bat` (uses `work/appenv`) |
| Shotgun shows a red no-entry cursor and *off: no treatment groups loaded* | The annotation page has no treatment groups: they were never chosen, or the page was built before they were | Set up > Slides > **Shotgun groups…**, choose the groups, then **Build page** on the ROI annotation page |
| Shotgun says *off: not used in this study* | *I am not using Shotgun* was the answer in Set up | **Shotgun groups…**, choose the groups, then **Build page** |
| Shotgun says *off: page opened from disk* | The annotation page was opened as a file | Open it from the app, or run `serve_curators.bat` |
| The *Treatment groups for Shotgun* window will not close | It needs an answer | Choose the groups, or press **I am not using Shotgun** (nothing is loaded and the study stays blind). **Shotgun groups…** in Set up changes the answer later. |
| That window did not open for a study made with an older version | The sampling workbook could not be read on this computer | Set up > Slides: choose the workbook, then press **Shotgun groups…** |
| *N section(s) need their plate re-confirming* in ROI annotation | The plate recorded for those sections cannot be checked against the atlas now loaded, or they were matched by an older version that did not record the plate | Select each section, check the plate shown, press **a** (*Assign plate*). Landmarks are left out of the fit until then; regions are not affected. |
| A section is left out of positivity | It has no background disc | Add one in ROI annotation and export |
| *Place the ROIs* and *Detect and measure nuclei* say Out of date | They ran before the region fixes of 14 October 2026, or the export changed since | Press Run all remaining on Measure, then rebuild Results. See [Measure](Measure#out-of-date). |
| The overview stage fails on Python 3.14 | The CZI reader has no 3.14 version | Use Python 3.13 (`run_app.bat`) |
| Scene pictures: "N scenes not drawn" | Not enough free memory at a fine resolution | Use 1.3 or 2.6 µm per pixel on Set up's Pictures card (under Show advanced settings) |
| An annotation page pane is blank | The install is incomplete | Run the self-test (see [Install and first run](Install-and-First-Run)); reinstall if it fails |
| The app will not start | A missing library or a broken environment | Read `lsapp-crash.log`. To keep annotating meanwhile, run `serve_curators.bat` and use a browser. |
| Unblinding says the workbook header does not match | The sampling workbook's columns differ | Fix the column names to the ones it lists |
| A stage's row is not ticked though its files are there, and says *its last run failed* | Its last run failed | Read **Show log**, fix the cause, and run it again |
| *no … sections to check: the exclusion step left none*, or *no … sections to composite* | Every section of that marker was proposed as having no tissue, or was excluded | Look at `reformatted/exclusion_candidates.csv` and the overviews. A whole marker with no tissue usually means a setting is wrong (the channels, or which plane is the marker); fix it in Set up and run Prepare again |
| 05b or 05c prints *!! negative reagent controls: this study says 'unsure' …* | The signal screen proposed sections you have not answered | It carries on. Answer them in Set up > Slides > **Negative reagent controls…**, then run the stage again. See [Negative reagent controls](Reagent-Controls) |
| *Screen for negative reagent controls* says it was skipped | The study says *No*, or *Yes* with controls already confirmed | Nothing to do. To screen anyway, turn on **Screen anyway** in its Options |
| **Use the suggested multiplier…** is greyed out | No marker has a suggested k that differs from the one in force (the reason is shown beside the button) | Nothing to do, or read the *Cut check* block on the **Negative reagent controls** sheet |
| *Multiplier not changed: the cut check changed since it was shown - reopen the page* | The check was rebuilt after the panel showed it | Look at the new suggestion, then press the button again if you still want it |
| The **Negative reagent controls** sheet says *k for … changed since 06a ran … - rebuild results* | The multiplier changed after the per-region dataset was built | Run *Build results* (or 06a and the spreadsheets) |
| *Autofluorescence flag* (06k) fails, saying how many control nuclei it had | No marker has 200 nuclei above the cut on its unstained (or no-primary) controls | Not a fault: too few control nuclei for the flag. The rest of the results are unaffected |
| *Per-nucleus shape and texture* (06l) finishes with *N sections not done* | Usually those sections were measured before detection saved its nucleus outlines | Run *Renderings of cell detection* (06i) once, then 06l again; otherwise fix what the log names. See [Measure](Measure#the-autofluorescence-flag-06l-then-06k) |
| An af_flag row is blank with a note such as *run 06l* or *run 06k* | Detection, the negative reagent controls or the positivity cut changed after the flag was made | Run what the note says. See [Results](Results#what-do-the-negative-reagent-controls-add-to-the-results) |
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
