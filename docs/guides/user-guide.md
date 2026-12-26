# The Great IHC Leap Forward: user guide

28 November 2026. The editable version of this guide is the [Claude Doc](https://claude.ai/code/artifact/3935b5bd-45c5-4a2c-8b13-005fa0d0e0df); this file is a copy kept with the code.

This guide takes you from a folder of slide scans to a spreadsheet of per-region cell counts using The Great IHC Leap Forward, the lab's desktop app for the IHC pipeline. It is written for someone who has never used the app. Read sections 1 to 3 once, then use the rest as a reference while you work.

> **Up to date with the app as of 28 November 2026**: the tutorial, Match the sheet, renderings of cell detection, one-marker studies, negative reagent controls (finding them, keeping them out of the counts, the multiplier check, the corrected rate and the autofluorescence flag), the slide manifest, runs that wait out a dropped drive, and running a screen or a single stage from the command line are all covered. The pictures were taken on a made-up study, so the animal names and numbers in them are only examples.

## 1. Quick start

The step list on the left shows six screens in the order you work, each with a one-line description and how far it has got. Do them top to bottom. Every screen opens with a blue **Your part** line that says what you do there; usually it is one thing.

| # | Screen | What you do there | You are done when |
| --- | --- | --- | --- |
| (house icon) | **Project** | Open or create your study's project. Read the **Next up** card (if settings are missing, it names each Set up card and what it lacks) and press **Go**. | You know which screen to go to next. |
| 1 | **Set up** | Check the few cards it shows: the folders, the file names, the section thickness and markers, and the atlas. Everything the slide files can tell the app is already filled in; the rest is under **Show advanced settings**. Press **Apply** on any card you change. | No red rows on the Slides tab, and the step list says every card is applied. |
| 2 | **Prepare** | Press **Run all remaining**. It runs straight through to ROI annotation. | The step list shows Prepare done and Next up sends you to Annotate. |
| 3 | **Annotate** | In ROI annotation, bring back any section that was set aside by mistake, match each section to its atlas plate and draw the brain regions. Then press **Done: export and go to Measure**. | Every section is annotated or excluded, for each marker (the step list counts them, for example *23 of 48 sections annotated*). |
| 4 | **Measure** | Press **Run all remaining**. It first checks signal quality and tunes detection (05b); nucleus detection then takes hours and can be stopped and resumed. If the signal check calls a marker's signal *poor*, the run stops before detection: read the report (**Open report**), then press **Run** on *Detect and measure nuclei* to carry on anyway. | Every section is measured. |
| 5 | **Results** | Press **Run** on *Join the experiment*, check the sampling workbook in the box that opens and press **Unblind and run**. Then press **Run all remaining** for the spreadsheets (the R figures are switched off for now). | `roi_dataset.xlsx` is in your results folder. |

Three habits will save you trouble:

- **Press (i) whenever you are unsure.** Every screen, stage and setting has one, with a plain explanation.
- **Always press Export in an annotation page.** Your work in an annotation page is saved as you go, but the next stages only see it after Export.
- **Re-running is safe.** Stages skip work that is already done, so running one again only fills the gaps.

## 2. What the pipeline does

The pipeline turns whole-slide fluorescence scans of brain sections into counts of marker-positive cells per brain region, per animal. Each marker is counterstained with DAPI, which marks every nucleus.

There are far too many sections to measure by hand, so the program does the repetitive work and asks a person only where judgement is needed. The journey has five parts:

1. **Read and check the slides.** Every slide file is listed, checked, and every section on it saved as a small picture.
2. **Standardise every section.** Each section is cleaned, turned upright, centred and resized to the same square, so a position means the same thing on every section.
3. **Annotate.** You bring back any section the program set aside by mistake, match each section to an atlas plate, and draw the brain regions to measure.
4. **Measure.** Your regions are mapped back onto the original full-resolution scan. Every nucleus inside them is found (on DAPI, or for PCNA on its own channel) and the marker is measured in each.
5. **Unblind and report.** Only now are the animals joined to their treatment groups, and the spreadsheets are written (the R figures are switched off for now).

```mermaid
flowchart LR
    A[Set up<br/>slides and settings] --> B[Prepare<br/>read, check, clean]
    B --> E{{ROI curator<br/>plate and regions}}
    E --> F[Measure<br/>find and count nuclei]
    F -. blinding ends here .-> G[Unblind<br/>join treatment groups]
    G --> H[Results<br/>spreadsheets, figures off for now]
```

The hexagon is the one place the run stops for you: ROI annotation. The atlas plate boxes (salmon atlas only) are a second, short stop during Prepare.

### Three rules the pipeline never breaks

- **The program proposes, you decide.** Exclusions and rotations are made automatically, and you can reverse any exclusion in the ROI annotation page's Review. Atlas matching is always done by a person. Automatic atlas matching was tried twice on this data and failed.
- **Nothing is deleted.** A section that is set aside keeps a flag saying so and why. You can reinstate it later without re-reading any scans.
- **Blind until the end.** No stage before *Unblind* on the Results screen reads which treatment group an animal is in. Two exceptions are deliberate and do not touch a measurement: the order detection measures sections in, and the ROI annotation page's Shotgun slide deck. Both use the groups only if you choose them for Shotgun in Set up (section 3, *Shotgun groups…*); answer *I am not using Shotgun* there and the study stays blind to the end.

### Where you make decisions

There are three places where the pipeline waits for you. All three are on the **Annotate** screen, and for most studies only ROI annotation matters.

| Annotation page | What you decide | Needed for |
| --- | --- | --- |
| Atlas plate boxes | One box per brain section on each atlas figure (salmon atlas only) | Building the atlas plates |
| ROI annotation | Which sections to bring back, which atlas plate each section matches, and the outline of each region | Measure |
| Import browser exports | Only if you annotated in a web browser instead of the app | Measure |

> **No separate rotation curator any more.** Each section is levelled automatically, and sections with no usable tissue are set aside automatically. You undo a wrong exclusion in the ROI annotation page's Review. Studies that already have rotation decisions keep them unchanged. Mirroring a section is no longer possible, so in a new study a section mounted face down shows mirrored.

## 3. Opening the app and finding your way around

### Starting the app

- **Installing it (Windows):** download the newest `The-Great-IHC-Leap-Forward-Setup-<version>.exe` from the repository's Releases page and run it. It needs no administrator rights and brings everything with it, including Python, StarDist for Measure and R for the figures. Start **The Great IHC Leap Forward** from the Start menu. Installing a newer version over it upgrades in place; your studies and settings live in `%USERPROFILE%\.ls-pipeline` and survive upgrades.
- **Installing it (Mac):** Apple Silicon (M1 or later) with macOS 14 or newer. From the same Releases page get `The-Great-IHC-Leap-Forward-<version>-mac.dmg`, open it and drag the app onto Applications. The app is not signed with a paid Apple developer certificate, so the first time macOS refuses to open it: click **Done**, then **System Settings > Privacy & Security > Open Anyway**. After that it opens normally. It works as on Windows, except that R is not included (the R figures are switched off anyway) and a new version comes as a new disk image.
- **Updates.** The app checks for a newer release each time it starts (offline it just carries on), and **Help > Check for updates** checks on demand. A release that changes only code installs in place: the app closes, swaps in the new code, checks it and starts again, and **Help > Undo last update** goes back one version. If the computer stops in the middle of an update, the next start puts the version you had back and says so. A release that needs new libraries, or any update on a Mac, links the new installer or disk image instead. Studies, settings and results are never touched.
- **From the code:** double-click `run_app.bat`. The first time, run `build_app.bat` once; it sets up a Python 3.13 environment in `work/appenv`. Python 3.13 is needed because the library that reads Zeiss CZI files has no 3.14 version yet.
- **Checking a copy on another computer:** start the app with `--self-test`. It reports PASS or FAIL for each check in `lsapp-selftest.log`.

Nucleus detection needs StarDist. The installer and `work/appenv` both have it. A copy without it greys that stage out and says why.

### The main window

- **Step list (left).** The six screens, each with a numbered circle, a one-line description and a progress mark such as *5 of 6 cards* or *10 of 19 stages*. A finished step turns green with a tick; the current one is blue. Progress is read from the output folder, so it is right even for work done outside the app. Each step also has its icon beside its name (Project's house sits in its circle). Under **Advanced** at the foot are *All stages* and *Instrument*.
- **Screen header.** The screen's title and (i), and a blue **Your part** box saying what you do there. The short paragraph on what the screen is for opens the (i), to leave room for the work on a small screen; tick **View > Screen introductions** to show it under every title again.
- **Notices.** An amber box above the stages warns you about something to fix first.
- **Stage rows.** Each stage shows a status dot (green done, grey to do, purple waiting for you, blue running, red failed, amber waiting or out of date), its name in plain words and one plain sentence on what it does. The six step screens leave out the stage's number and the pipeline's own name; hold the pointer over the name to see them (for example `00d  CZI self-test`), or open *All stages*, which shows both. The tables in this guide give the number and the pipeline's name. Under the status, a stage whose last complete run took a minute or more says how long, for example *Last run took 3 h 12 min*. A finished stage folds to its name and one line, for example *Done · last run took 2 min*, so the stages still to run fit on the screen; hold the pointer over it to read its sentence, or click the row to open it (click again to fold it). Its buttons are:
  - **Run** runs that stage on its own; once a stage is done the button says Redo. It is a plain button: the one blue button on a screen is **Run all remaining** (or **Open page** when an annotation page waits for you). A stage that is *Out of date* (see *Out of date*, section 10) says Run again. On an annotation page stage the button says **Build page**.
  - **Open** shows an annotation page. Stages that make pictures or results have their own Open button instead: *Open pictures*, *Open sheets* or *Open results* opens that folder.
  - **Options** lists the stage's switches. It says *Options (2 changed)* when you have changed any.
  - **(i)** explains what the stage needs first, what it leaves behind, when it last ran, and the technical detail underneath.
- **Run all remaining.** On Prepare, Measure and Results, runs every stage on that screen that has not finished or is out of date, in order. It stops at the first failure and never runs past an annotation page you have not exported. On Measure it also stops before nucleus detection when the signal check finds a marker's signal *poor* (section 7). It never unblinds: that always waits for you to press it and confirm. It also leaves out the stages you run on their own when you want them: the scene pictures and the renderings of cell detection (pictures for looking at), the repairs for older results, and the two negative reagent control stages on Measure, *Per-nucleus shape and texture* and *Autofluorescence flag* (section 7).
- **Status bar (bottom).** Shows what is running and its last log line, with a progress bar that also appears on the running stage's row. It slides until the stage reports a count, then fills, for example 12 of 454 sections (3%). Once the stage has been counting for a little while it adds the time left, for example *12 of 454 sections (3%), about 2 h 10 min left*. When a run finishes, it says if a stage could not make everything (for example *3 scenes not drawn, see log*). **Show log** opens the full log; **Stop after this stage** finishes the current stage cleanly and stops. **Stop now** stops the running stage itself at the next safe point: the steps that read slides stop after the slide they are on, and those that work section by section after the sections in hand. Nothing is cut off half-written, what is finished is kept, and running the stage again carries on from there. A stage with no such point (a short one) finishes first. The stage is then shown as stopped, not failed, and still to do.

![The step list: six steps with their descriptions and progress, and the Advanced group at the foot](img/user-guide/10-step-list.png)

### Menus

| Menu | Item | What it does |
| --- | --- | --- |
| File | New, Open, Open Recent, Save, Save As, Revert | Work with the project file. Ctrl+N, Ctrl+O, Ctrl+S as usual. While a stage is running, New, Open, Save As, and a Save that changes the output folder wait until it finishes; an ordinary Save does not. If the file was saved by another copy of the app since you opened it, Save asks first: **Save over it** writes your version over the other copy's settings (annotation decisions already in the file are kept), **Discard my changes and reload** throws away your unsaved changes and reads the file again, **Cancel** leaves both. |
| File | Project history | Every stage that ran in this project, and when. |
| File | Export a copy | A copy of the project to share or archive. |
| View | One item per screen, All stages, Refresh status | Jump to a screen; see every stage in one list; re-read progress from disk. |
| Tools | Instrument | The once-per-microscope stages (section 9). |
| Tools | All settings | Every setting in one dialog. |
| Tools | Switch study | Move to another study's project. |
| Tools | Migrate browser annotations | Bring in annotation done earlier in a web browser (section 6). |
| Help | User guide | This guide. Running from the code it opens here in the app; an installed copy opens it on GitHub. |
| Help | Tutorial… | Start or continue the tutorial on the demo study (*The tutorial*, below). |
| Help | Wiki | The project wiki on GitHub: short pages, one question each. |
| Help | Show the activity log | Opens the full log at the foot of the window (the same as **Show log**). |
| Help | Open the log folder | The folder holding `lsapp-crash.log`, written if the app ever stops on an error (section 10). |
| Help | Run the CZI self-test | Runs stage 00d, which checks the slide files for faults that would make every measurement wrong (section 5). |
| Help | Check for updates, Undo last update, About | Install a newer version, go back to the one before, see which version this is. |

### Projects

A **project** is one study in one file: its settings, every decision you made in an annotation page, and a record of each stage run. **File > Save** writes it, and the app also saves automatically before any stage runs. Annotation page decisions are also written to `<output folder>/curation/` as you go, so closing the app loses nothing.

To hand a study to someone else, use **File > Export a copy**. The output folder holds the images and results and is not part of the project file.

![The Project screen: the study strip, the Next up card with Go, progress for each step and recent activity](img/user-guide/01-project.png)

### The tutorial

The tutorial walks you through a whole study on a small demo study: a few sections cut from a real slide, at full resolution. It is for someone new to the app and for showing the app to others.

- **Starting it.** Press **Start the tutorial** on the Project screen, or **Help > Tutorial…**. The first time the app opens it also offers the tutorial once. Your own study is closed while the tutorial runs and reopened when you leave; the tutorial study lives in its own folder (`Documents/The Great IHC Leap Forward/Tutorial study`) and never touches your studies.
- **The panel.** A panel on the right lists the 18 steps, says what to do in each, and an orange box points at the button to press. **Next** stays greyed out until the step is done; **Skip** moves on without doing it; **Back** goes to the step before.
- **Slow stages.** Drawing scene pictures, composites and nucleus detection take a while even on the demo. On those steps **Use ready-made results** copies in results made earlier from the same slide, so you can carry on at once, or you can run the stage and wait.
- **Practice in ROI annotation.** You outline the regions on two practice sections yourself and press **Done**. The tutorial compares your outlines with an expert's, says for each region how much overlaps, and draws the expert's outlines dashed on the section. **Try again** clears your outlines on those two sections; **Carry on** moves to the next step.
- **Leaving and coming back.** **Leave tutorial** reopens the study you had open; while a stage is running it says so and stays put. The Project screen button then says **Continue the tutorial** and picks up at the same step. **Start over** makes a fresh tutorial study; the old one is kept beside it as `Tutorial study.old`.
- **The demo study.** The app looks for it in a `demo` folder beside the app. If there is none, it asks you to choose the demo pack (a folder or a `.zip`) and remembers your choice. The demo pack holds real, unpublished sections, so it is not part of the app's download: it is shared privately within the lab. Ask whoever set up the app for the link, download the `.zip`, and choose it as it is; there is no need to unzip it.

![The tutorial: the panel on the right lists the steps and says what to do, and an orange box points at the button to press](img/user-guide/12-tutorial.png)

## 4. Set up: telling the app about your study

Set up is where you describe the study once: where the slides are, how their files are named, how they were imaged, which atlas to use and how nuclei are counted. Only what the slide files cannot tell the app is asked: the two folders, the section thickness, the markers and the atlas. The pixel size, the file-name rule, the channels and how the markers were scanned are read from the slide files themselves, and every other folder sits inside the output folder. All of those are still there, filled in: tick **Show advanced settings** at the top of Set up to see and change them (the Pictures and Nucleus detection cards, among others). A required setting that is still empty is always shown. Come back any time to change a setting; stages read the new value the next time they run.

Every field has a short hint, an **(i)** with the full reasoning and which stages read it, and a reset button (the circular arrow) that puts it back to its default. Changes are kept when you press **Apply** on that card, and saved automatically before any stage runs.

> **Starting a new study.** Use **File > New project** (or **New study…** in the study picker). It asks for two folders, the folder with the `.czi` files and an output folder, plus the section thickness and the atlas. The slides are read straight away and their pixel size, file names and channels are filled in; once they are read, a box per marker asks what it is (pERK, PCNA), starting from the dye name. It also asks **Negative reagent controls in this folder?** (**No**, **Yes** or **Not sure, check for me**) and **How does your lab mark negative reagent controls in file names?** (both under *Slides tab* below), and, optionally, the **Sampling sheet** and a **Name**. Both can be left for later. If the read finds something to look at (files that could not be read, no pixel size in any file, file names that do not fit the rule), **Create study** lists it and asks *Create the study anyway?*: **Yes** makes the study, and you fix those in Set up; **No** goes back to change the folders. If you answered **Yes** or **Not sure**, or a slide name clearly marks a negative reagent control that is not yet answered, the negative reagent controls list opens as the study is made. The study's file (`study.json`), the annotation, the pictures and the results all go in the output folder, so a study is one folder you can move or back up whole. Choosing an output folder that already holds a study opens it. **Copying a study to run it again:** if you copy the whole output folder and open the copy's `study.json` while the original is still there, the app asks *This study was copied*: **Use this copy** makes every step write into the copy (it carries on from the annotation and results it was copied with); **Keep the original** keeps writing into the original folder, as before. Either answer is saved, so it is asked once. **The same study in two places at once:** while a step runs, the app keeps a small note (`.running.json`) in the output folder. If you start a step while another window, or another computer sharing the drive, is running this study, it says what is running there and asks before going on (**Wait** or **Run anyway**). A note left by a crash or a closed laptop is ignored after 10 minutes. To continue an existing study, use **File > Open project** or **Tools > Switch study**; studies made before this keep working where they are. The app reopens the study you had open last.

### Slides tab

The tab's buttons are in three groups: **From the slide files** (Read settings from the slides, What the slides say…, Negative reagent controls…), **Sampling sheet** and **Treatment groups**. On a small screen the buttons wrap onto a second line and the tab scrolls down to the slide table.

1. Press **Choose folder…** and pick the folder with your `.czi` files, or **Choose files…** to pick some of them.
2. Read the table. It shows what the app read from each file name: animal, slide and replicate.
3. **Fix every red row before you go on.** A red row is a file whose name does not fit the naming pattern. No stage can use it, and *Read slide headers* (00) stops on it, naming the file, until it is renamed or left out. Fix the pattern on the *Slide file names* card, or rename the file.
4. Press **Use these slides**.
5. Press **Read settings from the slides** to fill in what the slide headers say (pixel size, file-name rule, channels) for any setting not yet set. It never overwrites a setting you chose; where the files say something else, it tells you.

Everything the headers say is kept, not only what was used. A summary goes into the study file and the complete list of header fields into `slide_metadata.json` in the output folder. Press **What the slides say…** next to the button to see it: the instrument, the channels, the scenes, the optical resolution, which values set what, and where files differ. What it sets is the pixel size, the picture resolutions, the colours, the file naming and the channels. What it only checks is the exposure, the bit depth, the objective and whether the pixels are small enough to show the detail the lens can resolve; anything odd is listed under *Things to look at*. If two markers would be drawn in the same colour, or the counterstain is not a blue stain, it leaves those colours for you to pick in Set up and says why.

![The Slides tab: one file whose name does not fit the pattern is shown in red; no stage can use it](img/user-guide/02-setup-slides.png)

Once a folder is set, the top of the Slides tab says which folder the study reads and how many files the slide headers list. The tab gets a ✓, and counts as done on Home, only when the slides have been read, every file name fits the rule and every marker has a real name (not *Marker1* or *Channel2*). Until then it says what is left under *Still to do on this tab*, for example *2 file names don't fit the rule (Slide file names)* or *name the markers (Microscope and channels > Channels and markers...)*; the Next up card on Home says the same. Use the buttons only to change it.

**Sampling sheet** names the workbook Results will read to unblind (section 8): an `.xlsx`, `.csv` or `.tsv` file. Leave it empty to use the one in the slide folder. **Paste from clipboard** takes the sheet copied from Excel (header row included), saves it in the study folder as `sampling sheet (pasted).tsv` and chooses it. **Check workbook** tries the join now, without unblinding anything: it reads the workbook, matches it against the study's animals and slides, writes nothing and reports how many animals and slides it matched to a group, any animal with no row, and any blank group. Use it early, so a mismatch is fixed before the measuring is done.

**Negative reagent controls…** is where you say which slides or sections are negative reagent controls: sections stained without the primary antibody (secondary only), without the secondary antibody (primary only), with an isotype IgG instead, with a pre-adsorbed antibody, or not stained at all. New study asks **Negative reagent controls in this folder?**: **No** (the default), **Yes**, or **Not sure, check for me**; the answer is kept as *Negative reagent controls in this study* on the Study and folders card. Whatever the answer, the slide file names (and, for a .zip, its member names) are scanned for words such as "no primary", "secondary only", "isotype", "pre-adsorbed", "unstained" and "negative control"; at Create, with **No**, the list opens only when a clear match (not a looser token) is still unanswered.

The list shows one row per candidate: a file whose name matched (the matching part is highlighted), one already confirmed, one you added with **Add a file…** (a control whose name does not say so), or a section the signal screen (01m) proposed. On each row you choose its **Kind**, which markers it is a negative reagent control for, an optional note, and the answer: **Accept**, **Not a control**, or **Decide later**. A clear name match starts ticked as Accept; looser tokens (`NC`, `ctrl`, `neg`) are marked *ambiguous: could be a sample or treatment code* and wait for your answer, as does everything the signal screen proposes. On a row already confirmed, **Decide later** leaves it exactly as saved; **Un-confirm** removes it (without marking it not a control, so it may be proposed again). A control file whose name has no animal ID asks for an **Animal ID** and **Slide** (the donor animal's ID, or any made-up ID without an underscore) so it can be listed. Nothing is decided until you press **Save**.

**The signal screen (01m).** With **Not sure**, or **Yes** with nothing confirmed, Prepare's *Screen for negative reagent controls* looks at the pictures and ranks sections that look like controls; they appear in the list as *proposed by the signal screen*, with its strip of pictures (`qc/reagent_screen.png`) at the top. It proposes; you decide. With **Negative reagent controls are whole slides** ticked in Set up (the default), it reads 3 sections of each slide first and reads every section only of a slide whose samples look like a control, which makes it many times faster on a large study; untick it, or turn on **Read every section, not 3 per slide** in its Options, if a control can be a single section mounted among stained ones. It cannot see isotype or pre-adsorbed controls, it cannot tell a section stained without the primary from a failed stain or from an animal that does not express the marker, and its thresholds are provisional until it has been run on a study with known controls. While the study says **Not sure** and some of its candidates are unanswered, *Check signal quality and tune detection* (05b) and *Detect and measure nuclei* (05c) print a warning naming them and carry on; answer them here, then run those stages again.

**What happens to a confirmed control.** It is kept out of every group comparison and out of the samples that set brightness and tune detection, but it is annotated, detected and measured like any other section, and reported on its own (section 8). It is shown as a negative reagent control, goes first in the ROI queue (04n) whatever its animal's section count, and is measured first by detection, so a stopped run still reports it.

**Pairing.** Each confirmed row says which stained sections the control is compared with: by default the stained sections on the same slide file, else the same animal's, else every stained section of the marker (study-wide, which crosses batches, so the level comparison is left out). Only stained sections with regions placed count. **Change pairing…** lets you pick the sections yourself; choosing none goes back to the default. After a change in pairing only, Save asks you to run *06a Per-ROI dataset* again (or *06e Build results*).

**After Save.** When Save changes which sections are negative reagent controls, it lists the stages to run again, in order, and the same list appears in the activity log: 00 Read slide headers, 02 Pair the two marker passes (paired studies), 01 Export section overviews (it samples the display ranges again by itself when one was drawn from a section now confirmed; if it says the ranges are older than that record, run it with **Redo … already done**), 04n Order the ROI queue, 05b if you have tuned detection already, then 05c and the results. 05c and 06a also show as out of date by themselves; the earlier stages do not, which is why the list is given.

**How does your lab mark negative reagent controls in file names?** New study asks this under the negative reagent controls question, and the confirm list has the same choice at its top. **Nothing special** (the default) leaves the name scan as above. **A '-' at the end of the name** treats a name such as `AN33_3a-.czi` or `AN41_2b-_A568.czi` (the `-` just before `.czi`, or before a marker suffix like `_A568`) as a clear no-primary match, ticked for you. **Other text…** lets you type your lab's own mark (for example `NEG2`); it matches as a whole part of the name, not inside a longer one, upper or lower case. The `-` is not read this way unless you choose it, because in some labs a trailing `-` marks a re-scan or a second imaging pass (`AN72_7b-` re-scans `AN72_7a`), not a control. In the confirm list, changing the choice re-lists the names at once; Save keeps it with the study. Changing it alone confirms nothing, so it asks for no stage to be run again.

**Slide manifest…** lists every animal in the slides folder: how many slides it has (`10a` and `10b` are one slide in two files) and how many files, which files, and its treatment from the workbook. It checks the folder against the workbook both ways: an animal in the workbook with no slides, and an animal with slides but no workbook row; it also flags an animal on two or more workbook rows, and two animals sharing one row. It also flags an animal with fewer slides, or fewer files, than most animals in the study, which is usually a slide that was not scanned or not copied. File names the naming rule cannot read are listed underneath. **Save as CSV** writes the table to `manifest/slide_manifest.csv` in the output folder; nothing is written otherwise. This window, and the CSV, show each animal's treatment, so someone who must stay blind while annotating should not open it; the CSV is not carried in a study bundle.

**Match the sheet…** opens the workbook's first rows with a menu above each column: **Animal ID** (the one column that names the animal), **Treatment** (the column, or several, holding what you want to compare; several make one group, such as `exercise · 1`), **Keep** (carried into the results at Unblind) or **Ignore**. As you choose, it compares the ID column with the animals in the slide file names: how many have a row, which slides have none (Unblind stops on these), IDs written on two rows, and one row that two animals match (by number, `1` is both `AN1` and `AN01`); Save waits until the sheet is fixed. IDs match by name, or by number when no name matches, so `14` in the sheet is `AN14`; only a cell holding one number is read as a number. An animal whose treatment cell is blank gets no group unless you add a rule, such as "when 'Tank' is 21, 22, 'treatment' is exercise", and Unblind stops on it while any other animal has a group. **Save** keeps the choice in the study, and the Shotgun groups window (below) opens next; Check workbook, Shotgun groups and Unblind all use the choice, Unblind only when it runs. A study that has not made a choice is asked to make one before the sheet is read.

![Match the sheet: a menu above each column of the workbook, and a check of how many animals have a row](img/user-guide/13-sheet-match.png)

**Shotgun groups…** asks which treatment groups the ROI annotation page's Shotgun deck puts side by side, or whether the study uses Shotgun at all. The same window opens by itself as soon as the sheet is matched, and once when a study made before it existed is opened, and it cannot be closed without an answer. Choose the treatment column to compare by (a sheet with two treatment columns has one group per combination; the deck compares by one column at a time) and tick the groups to show, left to right. Two groups split each slide in half; three or more get one panel each with fewer sections across, and the window warns that the layout may look cramped. An amber box at the top of the window says that choosing groups makes the study count as unblinded, and the button says so too: **Use these groups (study counts as unblinded)**. **I am not using Shotgun** loads nothing and keeps the study blind. Choosing groups reads the same workbook the same way as Unblind and keeps them in the study: the deck's own choice in `shotgun` and each animal's treatment group in `groups.order` and `groups.by_animal`. Press **Build page** on the ROI annotation page afterwards to turn Shotgun on. The deck shows the groups by design, and once they are loaded the spreadsheets' treatment column shows them too, before Unblind. **Slide manifest…** (above) reads the workbook itself and shows each animal's treatment whether or not the groups are loaded. Nothing else does: the annotation page's sections, plates and ROIs, every count and threshold, and Set up itself stay keyed by animal. **The groups are never named, here or on the deck:** they are *Group A*, *Group B*… with the letters dealt at random when you choose them (so *A* is not the first name alphabetically) and kept with the study, so a group keeps its letter on every deck. The window and Set up say how many animals the groups hold between them, not per group, and the sheet check says how many groups it found, not which; and 05c uses the groups only for the order it measures sections in. Results are still joined to the groups at Unblind, but the study counts as unblinded from here on, so a positivity cut changed afterwards has to be confirmed as such. **Remove the groups** makes the study blind again and turns Shotgun off. A copy shared as blinded never carries the groups; whoever opens it is asked for them.

![The Shotgun groups window: the treatment column to compare by, the groups left to right, and the two answers](img/user-guide/16-shotgun-groups.png)

Choosing a folder only records where the slides are; nothing is moved. Picking separate files from one folder records a list, which costs no space. If the files are spread over several folders, the app offers to link or copy them and always shows the size first.

### Study and folders

| Setting | What to put | Tip |
| --- | --- | --- |
| Study name | A short name, shown in the study picker |  |
| Slides folder | The folder holding the `.czi` files | Usually set for you by the Slides tab |
| Analysis output | Where every result is written | Needs plenty of space: the overviews alone take several GB. For example `D:\MyStudy\output`. |
| Curator exports | Where ROI annotation saves its exports | Leave empty to use `<output>/exports` |
| Negative reagent controls in this study | **no**, **yes** or **unsure**: your answer to New study's question (under **Show advanced settings**) | It only records the answer; which sections are controls is set with **Negative reagent controls…** on the Slides tab. **unsure**, or **yes** with none confirmed, makes the signal screen (01m) run. |
| Negative reagent controls are whole slides | Ticked (the default) | The signal screen reads 3 sections of each slide and every section only of slides that look like controls. Untick it if a control can be one section among stained ones on the same slide. |

### Slide file names

The app reads which animal and slide each file is from its name, and builds the section ID (`scene_uid`, for example `AN207_s10a_sc03`) that every later table joins on.

- **Filename pattern.** Usually filled in for you from the slides. To set it yourself press **Set up from an example…**. Type one of your file names (or pick one). The app splits it into pieces and shows its reading, for example *animal AN41 · slide 2 · replicate b*; to change it, press **Animal ID**, **Slide number** or **Replicate letter** and click the piece in the name (**Not in the name** if there is none). The app writes the pattern and checks it against every file. When some files do not fit, it tries the usual causes one at a time (upper/lower case, a different ending such as `-_A568`, a missing replicate letter, other separators) and lists each change it made and how many files it brought in. Files that still do not fit are listed with the likely reason. The pattern itself stays hidden unless you tick **Show the pattern**. On the card, the rule is shown as the reading of the example, for example *AN41_2.czi reads as animal AN41 · slide 2*; tick **Show advanced settings** to see the pattern there.
- **Example filename.** One real name, used for that preview.
- **Case-insensitive names.** On by default; leave it on.
- **Section order convention.** How the order of serial sections is worked out. There is one choice, scan order.

Animal is required; slide and replicate are optional. An animal ID cannot contain an underscore `_`.

A pattern can also accept a suffix after a dash, so a name such as `AN41_2b-_A568.czi` is read like `AN41_2b.czi`.

### Microscope and channels

| Setting | What it means | Example value |
| --- | --- | --- |
| Pixel size (µm) | Camera pixel size at the objective used | 0.65 |
| Section thickness (µm) | How thick the sections were cut. Used for the Abercrombie correction. | 14 |
| Overview resolution (µm per px) | Size of the small per-section pictures | 5.2 (default) |
| Acquisition layout | **multiplex**: one scan holds every marker. **paired**: one scan per marker, each with its own counterstain. | paired: pERK (AF568) and PCNA (AF488) were scanned separately, listed in that order under Markers |
| Counterstain colour | How DAPI is drawn in pictures | blue |
| DAPI index, Marker index | Which channel in the CZI file is which | 0 and 1 |

Without **Show advanced settings** this card shows only the section thickness, **Channels and markers…** and, in a paired study, **Find nuclei**; the rest are read from the slides.

**Channels and markers…** opens a table of channels. **Detect from a CZI file…** reads each channel's dye and colour from a real slide and fills the table in. The file knows the dye, not the antibody, so you type or pick the marker name yourself. A marker's name becomes part of folder and file names, so the app asks before you rename one.

In a paired study the table has one row per marker with two names. **Scan channel** is the name the scans give the marker's channel (AF568, AF488). Pairing matches each scan to its marker by this name, so it must be the scan's name, not the antibody; the app lists the names the slides carry and refuses any other. **What it stains** is the antibody (pERK, PCNA), which the screens show. DAPI is in every scan and is never a marker.

**Find nuclei** (paired studies only) has one row per marker. Leave it on *On the counterstain (DAPI)* unless a marker's scan has no usable DAPI. For such a marker, choose *On this marker's own channel*. A typical case is a PCNA (AF488) scan whose DAPI plane is noise at full resolution. Use it only for a marker whose signal is in the nucleus, as PCNA's is. Its fraction positive and total cell density are then not reported; positive density is. Section 7 explains why.

![Microscope and channels, with Find nuclei set to the marker's own channel for AF488 (PCNA)](img/user-guide/03-setup-microscope.png)

In a **multiplex** study every marker is a channel of the same scan, so the table has one row per channel instead: its **Name** (the antibody, which becomes folder and file names and the marker column in every output), its **Role** (*nuclear* for the counterstain, *marker*, *registration*, or *ignore* for a channel nothing reads), the **CZI channel name** and **Plane** it sits on in the file, and where its nuclei are found. The line under the table says whether the pipeline accepts it. Each marker keeps its own name all the way through: the slide list and the ROI queue use the name you gave it, not the scan's channel name.

![Channels and markers in a multiplex study: DAPI as the counterstain, pERK and PCNA as markers, one channel ignored](img/user-guide/15-multiplex-channels.png)

**Optional steps.** Set up has an **Optional steps** tab with one switch per step a study can do without. Three change what is measured and are **off** unless you switch them on: *Mask artifacts* (bright objects inside the tissue are blanked and the nuclei on them left out of the counts), *Censor clipped pixels* (sections with too many pixels at the camera's ceiling are set aside, and nuclei holding one are flagged) and *Propose unmeasurable sections* (sections with no usable tissue are excluded automatically). The others (contact sheets, marker identity check, clipping map, negative reagent control screen) are checks that no count depends on, and are on unless you switch them off. A step that is off shows as *Off* in the stage lists with a **Turn on…** button, and Run all remaining leaves it out. Switching one of the first three marks the stages made from it *Out of date*, so nothing is mixed. The same tab lists the stages the study leaves out by itself (for example pairing in a multiplex study), with the reason. A study made before these switches existed keeps the steps it already ran: the first time it is opened you are asked whether to keep each on, and the answer is written into the study file.

**A study with one marker.** List only that marker. Stages that exist only for a second marker are then shown as *Not used in this study: it is for marker 2, and this study has one marker*, and where the original pipeline does the same work twice, once per marker, the second pass is left out with *Not used in this study: with one marker, "…" does the same work*. Run all remaining skips them, and every screen counts as done without them. The tutorial's demo study is a one-marker study (pERK only).

### Pictures

This card has two parts: the pictures ROI annotation shows, and the optional pictures of whole scenes.

![The Pictures card, with its Annotation pictures and Scene pictures parts](img/user-guide/04-setup-pictures.png)

**Annotation pictures.** How sharp the colour pictures in ROI annotation are, and where their pixels come from. Measuring always reads the scan's own pixels, whatever you set here.

| Setting | What it means | Default |
| --- | --- | --- |
| Annotation images from | **czi**: drawn from the original 16-bit scan in one step. **overview**: the old, softer 768 px pictures made from the 5.2 µm overview. | czi |
| Annotation image resolution (µm per px) | How sharp the czi pictures are. 1.3 is the finest allowed; the full 0.65 µm scan is too large to show a whole section. | 2.6 |

A change here only affects pictures made afterwards. Existing pictures stay until stage 04o is run again with Redo switched on (section 5, Part 5).

**Scene pictures.** Settings for the optional pictures of every scene (stage 01l, section 5 Part 1). They are for looking at only, so nothing here changes any measurement.

| Setting | What it means | Default |
| --- | --- | --- |
| Scene pictures folder | Where the pictures go. Pick any folder with the folder picker, even one outside the study. | Empty, which means `scene_renders` in your Analysis output folder (for example `D:\MyStudy\output\scene_renders`) |
| Scene picture resolution (µm per px) | How sharp the pictures are; larger numbers give smaller, softer pictures. The finest is 0.65, the scan's own pixels. A whole scene at 0.65 can need several GB of memory, so each scene is checked first against free memory (RAM plus the Windows page file), and one that does not fit is skipped with a message. 1.3 needs a quarter of that memory, 2.6 a sixteenth. | 2.6 |
| Scale bar on scene pictures | A white scale bar on a black strip added **below** each picture, so no pixel of the picture is covered. Its length is worked out from the pixel size the CZI states in its own header, times how many scan pixels each picture pixel averages, so it is right at any resolution; a CZI that states no pixel size gets no bar. Switching it on or off changes pictures already drawn the next time 01l runs, without reading the scans again. | On |
| Scene picture brightness | **Same for all**: every picture uses the dataset's brightness range, so a brighter picture means more signal. **Per scene**: each scene is stretched to its own tissue, so every picture is well exposed but brightness no longer compares. In either mode, a scene whose bright pixels are clipped is stretched on its own, so it does not come out nearly black. | Same for all |

Changing the resolution or brightness makes the next run redraw the pictures.

### Atlas

| Setting | What it means |
| --- | --- |
| Atlas | **salmon** (default), **wullimann1996** (zebrafish), or one you added |
| Rebuild atlas plates | Advanced, off. The salmon and Wullimann plates ship ready-made with the app, so the plate-building stages are left out. Turn on only to make a plate set again from the PDF. |
| Atlas PDF | The salmon atlas file the plates and regions are taken from (only used when rebuilding) |
| Mirror outlines to both sides | For an atlas whose outlines cover only one side of the brain (Wullimann) |
| Atlas plate set | Which set of plates ROI annotation shows. Leave at `plates`. |
| Two-section figures | Salmon only: the figure numbers that show two sections each, for example `31-47` |

**Your own atlas.** Two ways to add one:

- **Add atlas from Fiji…** (on the Atlas card): put one image per plate in a folder, outline and name each region in Fiji's ROI Manager, and save the ROI Manager as a `.zip` beside each image. The dialog takes the folder, checks it and selects the new atlas. The step-by-step guide is `docs/adding-your-own-atlas.md`.
- **Import atlas…**: a folder of plate images plus a table of region outlines. The app checks the folder first, names every problem with its file and line, and copies nothing unless it passes.

**Correcting the atlas.** Each study keeps its own copy of its atlas, and you can fix it:

- **Correct atlas…** (on the Atlas card) opens the Atlas editor: the study's plates one at a time, big, with the plate list on the right. Click a region or its name to rename it (suggestions come from the plate's legend). **New outline** (w) draws a missing region: click its corners, then name it. **Reshape** (e) moves corners; **Delete** removes an outline. Hold **h** to see the plate without outlines. **Next problem** (n) walks through names that look wrong: empty, a known misreading such as `VI` for `Vl`, the same name twice, or a name not in the plate's legend. **Mark checked** records that you looked at a plate. It works on every atlas; on the salmon atlas the regions are coloured dots, which you rename, place, move or delete the same way. **Save changes** writes the study's copy after a backup in `atlas/_backups`.
- ROIs you already drew keep working. On a renamed region they count under the new name from the next **Measure**; nothing already measured is rewritten. ROIs on an outline you deleted or reshaped get a note in ROI annotation so you can check them. Press **Rebuild page** on the ROI annotation page to see the corrected atlas there.
- **More ▸ Export corrections** saves your fixes as one zip. Send it to whoever looks after the software, so the atlas shipped with the app gets them too.
- **Update atlas…** compares the study's copy with the atlas this version of the app ships, lists what would change plate by plate, and refreshes it after a backup. If you corrected plates yourself, tick **Keep my own corrections** to leave those plates as you made them. Plate pictures are never changed.

### Nucleus detection

| Setting | Default | Change it when |
| --- | --- | --- |
| Nucleus diameter (µm) | 7 | Your species or cell type has clearly larger or smaller nuclei |
| Abercrombie correction | On | Leave on. It corrects for nuclei cut across two sections. |
| Use auto-tuned detection settings | On | Leave on. Off uses the model's own thresholds, as every count made before 05b did. |
| StarDist: probability threshold | Empty (the 05b value, or 0.479) | Only to override 05b. Lower finds more, dimmer objects and more noise; higher finds fewer. |
| StarDist: overlap threshold | Empty (0.3) | Not tuned. Raise it only if touching nuclei are merged in the check pictures. |
| Threshold: MAD multiplier | 3 | Only for markers counted on their own channel (not nuclei); see (i) |
| Threshold: minimum object area (µm²) | 5 | As above |
| Negative reagent control false-positive target | 0.01 | Only with no-primary negative reagent controls. The share of control nuclei the cut may call positive (0.01 is 1 in 100, between 0.001 and 0.2). The reagent k check (stage 06a) suggests the smallest multiplier that meets it, and for a marker counted on its own channel 05b holds its detection threshold to it (see *PCNA: counted on its own channel*). It never changes a cut by itself. |
| Negative reagent control minimum nuclei | 50 | Only with negative reagent controls. With fewer control nuclei than this, a false-positive rate is left blank with a note, never 0, and the k check suggests no multiplier. |

Below the settings the card shows **the positivity cut multiplier for each marker**, read-only: k in *background median + k × spread* of each section's own background discs (see *How "positive" is decided*), 3 by default, with a row for every marker and one for "every marker (*)". It cannot be typed into here, so a stray keystroke can never move every cut in the study. It is changed only on purpose, with **Use the suggested multiplier…** on the Results screen (section 8).

Markers whose nuclei are found on their own channel (e.g. PCNA with a noisy DAPI plane) are set on the **Microscope and channels** card, under **Find nuclei**. You no longer edit `config.json` by hand for this.

**Other settings** collects anything not yet sorted into a card. You rarely need it.

## 5. Prepare: the automatic part

Prepare reads the slides, checks them, builds the atlas, and turns every section into a clean, upright, masked picture ready for annotation. Press **Run all remaining** and let it go. It runs straight through to ROI annotation, with one short stop for the atlas plate boxes if you use the salmon atlas.

**Goes in:** the slide files and your Set up settings. **Comes out:** one standard picture per section, the list of sections that can be measured, and the pages you annotate on. Everything is written under your Analysis output folder; the paths below are relative to it.

![The Prepare screen: Your part, Run all remaining, and the first stages with their Options, Open and Redo buttons](img/user-guide/05-prepare.png)

> In this guide's examples the first marker is pERK and the second is PCNA. Stage names in the app use your own marker names. In a paired study all annotation is done on one marker's scans first and then copied onto the matching scans of the other.

### Common options

Many stages share these switches under **Options**:

- **Only the first N sections** (`--limit`): for a quick trial run. 0 means all. Use it on a new study to check the settings before the full run. A trial never replaces a complete result: a stage that writes one table writes the trial beside it (for example `roi_boxes_<marker>.trial5.csv`), and the stage does not show as done from a trial alone. Stages that keep one row per section add the trial's sections and keep every other row.
- **Redo … already done** (`--force`): normally finished work is skipped. You rarely need it: a stage made from something that has changed since shows *Out of date*, and its next run redoes everything by itself (section 10). Turn it on to redo a stage the app does not check, then turn it off again.
- **Include excluded sections**: also makes pictures or masks of excluded sections, so the annotation page's Review can show them.

What you change is remembered in the project and used every time that stage runs. **Reset to defaults** in the Options panel undoes it.

### Part 1: Read and check the slides

| Stage | What it does | Makes | Options |
| --- | --- | --- | --- |
| 00 Read slide headers | Lists every section on every slide from the file headers, without loading images. Everything later starts from this list. | `manifest/manifest_scenes.csv` |  |
| 00b Verify extraction | Checks every slide file was copied or unzipped completely | `qc/extraction_status.csv` |  |
| 00d CZI self-test | Checks for faults that would make every measurement wrong, such as images shifted between zoom levels | `qc/czi_selftest.csv` | Also read N files' pixels; only the first N files |
| 01 Export section overviews | Saves a picture of every section at one fixed size and brightness, scores focus, and saves a mask of pixels where the camera hit its maximum | `overviews/`, `qc/focus.csv` | Redo; first N |
| 01m Screen for negative reagent controls | Looks for sections that may be negative reagent controls by the pattern of the stain, not its brightness, and lists them for you to confirm or reject in Set up > Slides > **Negative reagent controls…**. It never decides for you. It runs only when the study says *Not sure*, or *Yes* with none confirmed yet; otherwise it says why and skips. It can be stopped and picks up where it was, and answering in Set up only re-scores, without reading the slides again. | `qc/reagent_screen.csv`, `qc/reagent_screen.png` | Screen anyway; read every section again; read every section, not 3 per slide; read at most N sections |
| 01d Contact sheets | Each animal's sections side by side in brain order, to browse quickly | `contactsheets/` | Which picture (RGB, marker only, DAPI only); sections per row; thumbnail size |
| 01l Pictures of every scene | Draws every scene of every slide straight from the scan, at 2.6 µm per pixel by default (down to the scan's own 0.65 µm; see Set up's Scene pictures card), so you can look at the raw tissue before anything is cropped or rotated. Only the section is drawn, with the glass and the pen ring around it blacked out as in the annotation page. For viewing only: no later stage reads these pictures and nothing is measured from them. Rendering every scene takes a long time, so Run all remaining skips this stage and it does not count towards Prepare's progress: press its own Run button when you want the pictures. Its Open pictures button opens the folder set in Set up. If some scenes could not be drawn (for example, not enough free memory at 0.65 µm), the finished-run message says how many, and the log says why. | \<scene pictures folder>/\<marker>/stain+DAPI/ (stain over the counterstain) and stain\_only/ (stain alone, in grey) | Redo; first N scenes. Folder, resolution and brightness are on Set up's Scene pictures card. |
| 02 Pair the two marker passes | Works out which pERK scan and which PCNA scan show the same physical section (paired studies only) | `pairs.csv` |  |
| 00c Infer marker identity | Suggests which dye carries which marker from how the signal looks. Reports only; changes nothing. | `qc/channel_identity/` |  |
| 01k Clipping on the raw plane | A repair for older studies: new studies get their clipping masks from 01. This fills them in for sections exported before 01 made them, and checks them at full resolution. Skips sections that already have one. | `qc/saturation_raw.csv`, `qc/censor_raw/` | Redo; full-resolution check on N sections (default 30); first N |
| 01g Where the clipping falls | Tells harmless saturation (edges, debris) apart from saturation inside tissue | `qc/saturation/` | Number of example figures |

**What good looks like.** The self-test reports no failures. The contact sheets show whole, in-focus sections in a sensible brain order for each animal. Every scan has a pair.

**Common problems.** If *Read slide headers* fails naming files, their names do not fit the pattern or the files are damaged (go back to the Slides tab). Fewer sections than expected usually means an incomplete copy (see 00b) or files left out of the study. A self-test failure means a slide file itself is faulty; do not go on until you understand it. Unpaired scans in a paired study usually mean a missing or misnamed file.

### Part 2: Build the atlas

The salmon and Wullimann plates ship ready-made with the app and are copied into the study when it first needs them, so with either atlas this whole part is greyed out ("Not needed") and Prepare goes straight past it. It runs only for a plate set that does not ship (for example `plates_merged`) or when **Rebuild atlas plates** is on in Set up > Atlas, and then only the stages for the atlas you chose. The Wullimann outlines have all been checked by hand, so ROI annotation shows every named region.

| Stage | What it does | Makes | Options |
| --- | --- | --- | --- |
| 04a Extract atlas plates (salmon) | Pulls the plate pictures and region markers out of the atlas PDF | `atlas/plates/` |  |
| 04a2 Merge strips (salmon) | Joins figures the PDF stores as several strips into one picture | `atlas/plates_merged/` | Render resolution (300 dpi) |
| 04a3 Reframe figures (salmon) | An annotation page: one box per brain section on each figure (section 6) | `atlas/plate_reframe.html` |  |
| 04a3b Enforce section counts (salmon) | Fixes the box count where the automatic count was wrong, using *Two-section figures* in Set up | `atlas/plate_boxes.prev.csv` |  |
| 04a4 Render final plates (salmon) | The final plates at full resolution; this is what ROI annotation shows | `atlas/plates_final/` | Render resolution |
| 04w Wullimann plates | Builds the plates from the Wullimann 1996 zebrafish atlas | `atlas/plates_wullimann/` |  |
| 04x Wullimann polygons | Turns region outlines into numbered shapes and guesses their names for a person to review | `atlas/plates_wullimann/polygons.csv` | Save check pictures; keep reviewed names; do not guess names |

### Part 3: Make the section images

| Stage | What it does | Makes | Options |
| --- | --- | --- | --- |
| 04g Mask artifacts (PCNA, pERK) | Finds bubbles, clumps and fibres inside every scanned section and masks them out. Runs on excluded sections too, so Review can show them. | `artifacts/artifact_summary.csv` | First N (excluded sections are always masked too) |
| 04a Reformat (PCNA) | A first standard picture of each section: cleaned, turned so its long axis is level, centred, cropped and resized to a 256-pixel square | `reformatted/reformat_index.csv` |  |
| 04f Propose unmeasurable sections | Finds sections with no usable tissue (largest piece under 2.5 mm²) or no resolvable nuclear detail. Only clear-cut cases, each with its numbers. They are set aside automatically by the final reformat; you bring back any wrong one in the ROI annotation page's Review. | `reformatted/exclusion_candidates.csv` | Sections in the proposal sheet |

There is no stop here any more. Prepare carries straight on to Part 4.

### Part 4: Final images

| Stage | What it does | Makes | Options |
| --- | --- | --- | --- |
| 04j Censor clipped pixels (PCNA) | Takes the exclusions, sets aside sections with too much saturated tissue, and flags saturated pixels in the rest | The PCNA analysis set | Set-aside threshold (default 0.01 = 1%) |
| 04a Reformat final (PCNA) | Final pictures: rotations and exclusions applied, artifacts masked, saturation flagged | `reformatted/sections/` |  |
| 04i Carry annotation to pERK | Copies the PCNA exclusions onto the matching pERK scans and lines each pERK section up with its PCNA twin. Corrections you typed into the overrides file are kept, and any kept row flipped differently from its twin is listed | pERK overrides | First N; re-derive old unmarked rows |
| 04j Censor clipped pixels (pERK) | The same set-aside and flagging for pERK; writes the list of measurable sections | The pERK analysis set | Set-aside threshold |
| 04a Reformat final (pERK) | Final pERK pictures, ready for measuring, plus pictures of excluded sections for Review | pERK pictures and index |  |
| 04m Every section and its fate | A table of every pERK section and what happened to it | sections dataset |  |

**About the 1% tolerance.** A section with at least 1% of its tissue saturated is set aside. Saturated pixels in sections that stay are flagged, not removed, and nuclei under them count as positive. Changing the tolerance changes which sections are analysed, so agree it before measuring.

### Part 5: Get ready for ROI annotation

| Stage | What it does | Makes | Options |
| --- | --- | --- | --- |
| 04n Order the ROI queue | Orders sections so stopping part way still covers every animal and brain level equally | `reformatted/roi_worklist.csv` | Hold out animals with fewer than N sections (10) |
| 04o Colour pictures and thumbnails (pERK, PCNA) | Colour pictures for the annotation page: nuclei blue, marker in colour. One run per marker also makes the 256 px thumbnails for the annotation page's Review grid. Drawn from the original scan, with no 8-bit loss and with the mid-tones lifted so tissue looks about as bright as in the old previews (nothing is clipped to do it), at 2.6 µm per pixel by default (setting `curation_render.um_per_px` in `config.json`). 1.3 µm is the finest allowed, because a whole section at full resolution is too large for the annotation page to hold; the scan is read in strips, so memory stays bounded. Measurement always reads the full 0.65 µm scan. If some sections could not be built, the finished-run message says how many, and the log says why. | colour section pictures | Picture size (×256 px, default 3 = 768 px; only used when annotation pictures come from the overviews); include excluded; thumbnail size (256 px); redo |
| 04p Trace every section | Follows every scanned section through every decision, for Review | `reformatted/section_provenance.csv` | Build tissue outlines (slow, once); redo |

**What good looks like.** In the annotation page, every section is upright, centred and the same size, with debris gone and no pen marks around the tissue. The colour pictures look sharp when zoomed.

> **Going back to the old previews.** If the new pictures cause trouble, set *Annotation images from* to **overview** on Set up's *Pictures* card (`curation_render.source` in `config.json`). The annotation page then shows the old 768 px pictures made from the 5.2 µm overview, which are softer (about 8 µm per screen pixel). Both kinds use the same frame, so landmarks and regions you already placed stay where they are, and measurement is unchanged. Pictures that already exist are kept until you rebuild them: run this stage with **Redo … already done** switched on, or from a command prompt run `python scripts/04o_section_rgb.py --marker AF568 --all --thumbs --force` and then the same with `--marker AF488`.

**Common problems.** A good section missing from the annotation page was set aside automatically; open **Review** in ROI annotation, select it and press **Reinstate**, then export. Many sections set aside for saturation in one animal is a property of that animal's scans, not a bug; note it for the analysis.

## 6. Annotate: where you decide

> **Formerly Curate.** Earlier versions called this step *Curate*, the ROI annotation page the *ROI curator* and the Atlas editor the *Atlas curator*. Only the words changed. Files in the study folder keep their old names (the `curation` folder, `roi_curator.html`, `curated_sections.csv`), and studies started before keep working unchanged. A study's page shows the new words after you press **Build page** once.

The Annotate screen shows one annotation page at a time, with a row of buttons above it. For most studies the only page you need is the **ROI annotation**. Your work is saved into the project as you go, so closing the app loses nothing, but **only Export hands your decisions to the stages that come after.**

The buttons above the page are:

- **Reload** reloads the page, for example after Prepare has rebuilt its pictures.
- **Own window** moves the page into a window of its own, which you can make full screen. The button then says **Back to the app** and puts it back. On a small screen the Annotate screen scrolls rather than squeezing the page, so the page always keeps room to work in; Own window gives it the whole screen. The note that your work saves as you go is in the annotation page's (i).
- **Done: export and go to Measure** (ROI annotation only) exports for you and opens the Measure screen. Measure does not start by itself; you press **Run all remaining** there.

The Annotate screen also offers **Continue Prepare** after the atlas plate boxes, and **Bring in browser exports** if you annotated in a web browser.

Under the ROI annotation page's row, once there is an export, the screen says how far each marker's annotation has got, for example *pERK annotation ● 17 of 24 sections annotated*. An excluded section counts as decided. In a paired study the second marker (PCNA) is annotated on its own, in the same page: choose it in the annotation page's *Marker* menu. Its sections are separate physical sections, so nothing decided for one marker reaches the other. Annotate is done when every section of both is annotated or excluded.

Beside that, the **Coverage** button says how many animal/level cells are under the target over both markers, for example *Coverage: 8 animal/level cells under target*. Press it to open a table for each marker showing how many annotated sections each animal (rows) has at each atlas plate (columns); press it again to fold the tables away. A cell under the target is amber, and the line above each table counts them, for example *6 animal/level cells under the target of 1*. The target is one section per animal and plate unless you change *Target sections per animal and level* (Set up > Show advanced settings > Annotation). It is a goal to annotate towards; nothing is held back below it.

![The Annotate screen with ROI annotation inside the app. Done: export and go to Measure is in the bar above the page](img/user-guide/06-curate.png)

In every annotation page, **a dashed amber border is a proposal the program made; a solid red border is a decision a person made.**

### Atlas plate boxes (only when rebuilding the salmon plates)

This tab appears only when the salmon plates are being made again (Set up > Atlas > Rebuild atlas plates); the plates that ship with the app are already boxed.

Some atlas figures show several brain sections side by side, but ROI annotation needs one section per plate. Here you draw one box around each section on each figure. Boxes are proposed from the bands of tissue, so usually only figures with several sections need a look.

**Export** writes `atlas/plate_boxes.csv`. Then press **Continue Prepare** to render the final plates.

### ROI annotation

This is the main annotation job, and the only stop in a normal run. For each section you check it is the right way up and should be used, choose the matching atlas plate, and draw the brain regions to measure, plus background spots for comparison. The queue is ordered so that stopping part way still leaves every animal and brain level covered.

**The page, top to bottom.**

- **Top bar.** One row. *Animal* and *Marker* menus; **Filter**, which opens three tick boxes (*favourites only*, *difficult only*, *hide excluded*) to choose which sections are shown; counts (shown, registered, plate only, interpolated, no ROI, favourites, difficult, excluded); **Review**; **Export**, a menu holding **Folder…**, the *Keep left and right separate* tick box, **Export CSVs**, **Shotgun** and **By region** (when Shotgun is off, a few orange words beside it say why); and the keyboard button with a **?** key cap, which lists every keyboard shortcut and has a search box.
- **Tools panel (left).** Every tool is a tile with an icon, its name and its key on a small key cap, in cards in the order the work is done. *Slide*: **Rotate** | **Reset tilt** (**r**), **Scissors** (**c**) | **Join back**, **Earlier** | **Later** (**,** **.**) and **Reset order**. *Plate*: **Assign plate** (**a**) and **Interpolate** (**i**), with a round info button. *Annotate*: **Skip ROI** (**s**); a *Show* row with the nuclear stain (named by its stain, for example DAPI), **Marker** and **Atlas fill** (**h**), each lit while its layer is shown; **Guided** (**g**), **Move** (**m**), **Reshape** (**e**); and **Background** (**d**) with the disc-size slider (keys **\[** and **\]**). *Undo action*: **Last** (**u**), **Point** (**z**), **Region**, and **Clear** in red. **Extra commands** at the foot opens a card just below it with **ROIs…** (**o**), **Add ROI** (**n**), **Outline** (**t**) | **Reset outline**, and **Landmarks**, and below them the **Feedback** switches (see *Feedback while you annotate*); it closes when you pick one. At the top of the page it says when your work was last saved. If a save fails (the browser's storage is full), a red **NOT SAVED** line above the section says why and stays until a save succeeds; each new decision tries again. The same page open in two browser tabs is safe: each tab saves only the sections it changed and picks up the other's as they are saved. If both change the same section, the later save keeps it and the other tab says so above the section. **Hide panel** at its top (or **p**) puts it away so the two pictures get its width; a tab at the left edge, or **p** again, brings it back. The browser remembers the choice. A switch that is on shows its icon filled in. Every tile names itself, and its key, when you hover over it.

If the app cannot write your annotation to the output folder (often because it is on an external or USB drive that dropped out), a red **Annotation is NOT being saved to disk** strip appears above the annotation page. Press **Save exports on this computer…** beside it: it offers a folder in Documents (*The Great IHC Leap Forward > Curator exports > your study*), exports your decisions there, and records the folder in the study (`curator_backup_dir`, and in the app's own settings in case the study file cannot be saved either). Until saves reach the output folder again, every export goes there. **Bring in browser exports** and Measure then find the export in that folder by themselves, and the log says when an import came from it.
- **Coach line.** One coloured line above the pictures that names the tool you are in and says what a click will do.
- **Two panes.** The section on the left, the atlas plate on the right. On a narrow screen they stack, and the page scrolls.
- **This section panel (right).** The marks for the open section as four tiles: **Favourite** (**f**), **Hard** (**q**, hard to attribute), **No ROI** and **Exclude** (**x**). Below them, cards for progress, landmarks, the regions placed and the background discs, each with a short count or advice. **Hide** at its top (or **l**) puts the panel away; the *This section* tab brings it back. Under *ROIs placed*, an **Area check** line warns when an outline you drew is much larger or smaller than the same region on the same plate in the other animals, or when its left and right outline differ a lot (the same rule as 05d, below); the outline's number on the section gets an amber **!** (red when strong). It only warns and changes nothing. It needs the page built once with this version, and it compares with the sections this page holds.
- **Section strip (bottom).** Every section, grouped by animal, as small pictures you click to jump to. They are in the order the scan regions were drawn on the scanner, so a region drawn out of turn puts a section in the wrong place. To fix it, drag the section along the strip with the mouse and drop it where it belongs (a blue bar shows where it will land), or select it and press **Earlier** or **Later** in the *Slide* card (keys **,** and **.**); the number of a moved section turns orange with a star. The new order is saved with your annotation, followed by ↑ ↓, Review and Shotgun, and written to the exports as `section_order` (the scanner's number stays in `scan_section_order`). **Reset order** puts the animal back in scanner order. **Hide** on the strip's header folds it to a thin *Sections* bar; click the bar to bring it back. The plate slider over the plate can be folded away the same way (it leaves a small *Plate* button).

![ROI annotation: top bar, tool rail, coach line, section and plate panes, info cards and the section strip](img/user-guide/11-roi-curator.png)

**The first time you open it**, a pop-up asks which regions you will draw. The choice applies to the whole study; press **o** or **ROIs…** to change it. Chosen regions are numbered 1, 2, 3 on the plate in the order you picked them; the rest are greyed out.

**For each section:**

1. **Find the plate.** Use ← and → (or the plate slider) until the plate matches the section, then press **a** (*Assign plate*). The plate stays put when you move to the next section with ↓, so neighbouring sections are quick. If the plate on screen is already the right one, press **a**, or place a landmark or press **No ROI here**: each records that plate for the section. Only opening a section records nothing: a section with no plate yet shows the plate the slider is on, but what is stored for it does not change until you do one of those. To take a plate back, press **a** again on the section, or double-click the section in the strip at the bottom; with *Interpolate plates* on, it is then offered a suggestion like its neighbours. A section with landmarks or regions keeps its plate (they were placed against it; **Clear section** removes them first), as does one marked *No ROI here*. On a plate that needs re-confirming, **a** confirms it rather than taking it back.

   **Filling in plates between anchors.** You do not have to find the plate for every section. Give a plate to a few sections along the series (the *anchors*), for example one every five to ten sections, and one either side of any gap in the ribbon), then press **Interpolate plates** (key **i**) under *Atlas plate*, and every section between two anchors is offered a plate by itself: its share of the way between the two anchors' plates, so neighbours share a plate where there are more sections than plates and plates are skipped where there are fewer. Excluded sections still count as a place in the ribbon but get no plate. Where the atlas records how far apart its plates are (the Wullimann plates do), the share is measured in atlas depth, so a gap in the atlas is respected. The salmon atlas records no spacing, so it is learned from your anchors: every two neighbouring anchors in a fish say how many sections the plates between them span, and over all fish (each with its own section interval) that says how far apart each pair of plates is. A fish's first pair only sets that fish's own interval, so learning starts once the fish together have three more pairs than that; until then the plates are taken as evenly spaced, and a pair that disagrees with the rest (a mis-placed anchor) is weighted down. A line under the button says which spacing is in use, and the export records it in an `interp_spacing` column beside `plate_interpolated`. An interpolated plate counts as **assigned**: it is drawn in the plate-only blue with a dashed border in the strip and labelled **≈** with its plate, it is counted with the plate-only sections, the button reads **Plate assigned (interpolated)**, and **Guided** walks its ROIs straight away. It follows its anchors: change an anchor and every interpolated plate around it moves. Pressing **a** or moving the plate makes it yours, and an anchor itself. Placing a landmark or drawing a region on it also fixes it on that plate (it stops following its anchors and becomes an anchor), but it stays marked as interpolated: **≈** in the strip, and `plate_interpolated` `1` with `interp_spacing` ending in `+kept` in the export, until you press **a** or move the plate. On Export, an interpolated plate you left as it is counts as a normal plate assignment in `roi_plates.csv` (status `plate_only`), flagged `1` in a `plate_interpolated` column; **Bring in browser exports** brings it back as a suggestion, not as one of your anchors. A favourite with a suggestion goes into the Shotgun deck on that plate. The button shows ✓ while suggestions are on; press it again to clear them (the browser remembers the choice). The round **i** beside it opens this explanation in the page.

   **Past the first and last anchor.** Once a fish has three anchors in a run (no gap the annotation page cannot see across), its trend is carried on before the first anchor and after the last, out to the atlas's first and last plate, so every section gets a plate. These suggestions are less certain: a dotted grey border and a **?** after the plate (for example *≈Plate 12?*). They work like any other suggestion, and the export marks them `plate_interpolated` `1` with `interp_spacing` ending in `+extrapolated` (for example `learned+extrapolated`).

   **How sure the suggestions are.** A second line under the button is a check on your own anchors: each anchor with an anchor either side is hidden, predicted from those two, and compared with the plate you gave it (for the salmon atlas the spacing is learned again without that fish, so the check is fair). It reads, for example, *Checked on 34 of your anchors: 88% within 1 plate, 62% exact*. From how far off those predictions land, the plate panel gives the open section's suggestion a **likely range**, such as *likely Plate 19 to Plate 22*: narrow next to an anchor, wider midway between far-apart anchors and past the ends. The check and the ranges start once five anchors have an anchor either side. An anchor far off the line its fish's other anchors make (a run needs four anchors) gets **⚠** in the strip, and the plate panel says which plate the trend points at. It is worth a second look, because one wrong anchor moves every suggestion around it; if the tissue says the plate is right, leave it.
2. **Draw each region.** With **Guided** on (**g**), the cursor walks through your chosen regions in order. Click the region's corners on the section, or press and drag to trace its border freehand (clicks and traces mix in one outline); close the outline with **Enter**, a double-click, a click on the first corner, or by ending a trace back where it started. A traced outline keeps many corners, so curved borders follow the tissue. The region being drawn is shown in bright green on both the section and the plate, and the others fade. The cursor then moves to the next region. Press **s** to skip a region that is not on this section. The page remembers a skip, so it does not ask for that region again after a reload; drawing the region later takes the skip back. For a region the plate has no outline for, press n (ADD ROI): give it a name, and it gets the plate's next free number and becomes the next region you draw. It is exported like any other region. Clicking a region on the plate re-aims the cursor at it. On a section with no plate yet, Guided waits and says *no plate assigned yet* instead of asking for regions: assign the plate first (**a**), or click a region on the plate to draw it anyway.
3. **Place background discs (d).** Put at least one disc on tissue with no real signal. Detection measures it the same way as a region and uses it to set the positivity cut for this section. **A section without a background disc cannot be used for positivity.**
4. **Optional: landmarks.** With Guided off, click a point on the section, then the matching point on the plate. Landmarks record how well the plate fits; the sidebar lists each with its error, so a mis-click shows up as a large number.
5. Mark the section if needed: **f** *Favourite* (a section you want in the quantified subset), **q** *Hard to attribute* (you were unsure which plate or region it is; a flag only, exported in the `difficult` column of `roi_plates.csv`), **No ROI here** (the section is fine but has nothing to measure), or **x** *Exclude* (the section should not be used).

**Editing a finished region.** In Guided, drag a corner to move it (outlines with up to 24 corners show their corners; a traced outline is edited in **Reshape**, below). A click on another region's edge starts the new region rather than editing the old one. An outline may not cross itself: one made of clicked corners that would is not closed, while a traced one that crosses itself in a small loop (a wobble of the hand) is closed with the loop dropped and a line saying so; a corner dragged across another edge springs back, and a red line above the section says why. (A crossed outline has no single area, so its density could not be measured.) An outline that encloses no area is not closed either, with its own message. A region from earlier work that crosses itself is named in red when you open its section: redraw it, because Measure's ROI placement (05a) refuses it and the step then shows as failed. **z** undoes the last corner or region; **u** is the general undo; **Clear section** removes everything placed on the section.

**Moving and reshaping placed regions (Move, m; Reshape, e).** Press **m** or the hand tile **Move** in the Annotate card. In this mode nothing new is drawn: drag inside a region to move all of it, drag a corner to move just that point, click anywhere on an edge to add a corner there (drag straight away to place it), and press Delete over a corner to remove it. Background discs can be dragged too; landmarks cannot (they feed the plate fit, so take one back with **z** and place it again). Where regions overlap the smallest is picked first; click again on the same spot for the one beneath. **Shift** + arrow keys nudge the picked region. A region cannot be dragged off the picture, and it keeps the left or right side it was drawn as even if you drag it across the midline. **Esc** lets go of the region, a second **Esc** (or **m**) leaves Move, and **g** goes straight back to drawing. **Reshape** (**e**) is the same without the whole-region drag, so a region cannot be moved by accident, and it can **redraw part of a border**: press on the border, drag the new line, and let go back on the same border. The part between the two ends is replaced (the side that encloses less with the new line); **Tab** straight after replaces the other side instead. A stroke that does not end on the border changes nothing. One drag is one step for **u**. Nothing about how annotation is saved or exported changes. A study started on an older version gets the Move button once you press **Build page** on the ROI annotation page.

**Atlas proposals (Proposals, j).** The annotation page can suggest where each region you chose sits on a section, drawn as a dashed outline in the region's colour. It places the plate's regions by fitting the plate's brain outline to the section's tissue outline (from *Tissue outlines* in Prepare), or by your landmarks once the section has three. Proposals are off unless you switch on *Propose ROIs from the atlas* in Set up > Annotation (then press **Build page**), which also brings the **Proposals** tile to the Annotate card; **j** or the tile hides or shows them in that study. **y** accepts the proposal under the pointer (or, with Guided on, the region Guided asks for), **Y** accepts every proposal on the section except faint ones. A proposal that crosses itself or encloses no area is refused, as a drawn region would be. An accepted proposal is an ordinary region from then on: move it, reshape it or undo it (**u**) like one you drew, and accepting fixes an interpolated plate the same way drawing does. **Nothing is saved until you accept**: a proposal you ignore is never stored or exported. A faint dashed outline means the fit was poor, or (from the second well-fitted section of an animal on) that it is much larger or smaller than that animal's other sections, which is what a section with a lobe torn off looks like; check it before accepting with **y**. Proposals appear a moment after a section or plate is shown. Where a section has no tissue outline, the hint under the section says so and nothing is proposed. In `roi_regions.csv` an accepted proposal says where it came from: `roi_source` (`atlas_fit` or `landmarks`), `roi_source_score` (how well the plate outline fitted the tissue, 0 to 1, blank for landmarks) and `roi_source_iou` (how much of the accepted shape is still there after your edits, 1 = unchanged). The three columns are added only when some region was accepted from a proposal.

**Zoom and pan.** Scroll to zoom about the cursor, drag with the middle or right button to pan, **+** and **−** zoom about the centre, **0** fits the whole section. Zooming shows the scan's real pixels, not a smoothed version. The atlas plate zooms and pans the same way (with the mouse over it, and once zoomed a left drag also pans); **+**, **−** and **0** act on whichever picture the mouse is over.

**Rotate** turns a section that is not upright: press it, then drag the section left or right (hold Shift for fine steps). It is the only rotation step in the pipeline. It changes the view and the way your clicks are read, not the saved coordinates, so everything you place stays correct; the angle is recorded in `roi_plates.csv` for reference. **Reset tilt** (**r**) restores the original tilt. Mirroring a section is not possible.

**Two sections in one scan region (Scissors, c).** Sometimes one scan region caught two tissue sections lying close together, so one picture in the annotation page holds both. Press **Scissors** (**c**), then click two points on the gap between the two sections. They don't need to be at the edges: the line carries on in the same direction to both edges of the picture. Click more points to bend the line around anything that hangs into the gap (a pituitary, say). **Backspace** takes the last point back and **Esc** leaves. As soon as the line makes a cut, the two sides are tinted and a question appears on the picture: **Yes, cut in two** (or **Enter**) cuts, and **Cancel** leaves. The section's regions, plate and flags are kept in a backup and both halves start blank. Right away the uncut original is excluded and the strip shows its two halves, marked *being made*. In the app the cut is then made by itself: the scenes are cut, their pictures made again, and the page reloads with two sections in the original's place, `<scene>-1` (the upper one, or the left one when the cut runs top to bottom) and `<scene>-2`. If a stage was already running, press **Apply cuts** in the bar above the annotation page once it ends. Until then the section says *cut pending*, and **Undo cut** forgets the cut and brings the annotation back. Outside the app, run `python scripts/04y_split_scenes.py --apply`, then the preparation stages.

Each half is annotated, measured and reported on its own, and its regions are placed on the same scan as before, at full resolution; the other half is black in its pictures. A half carries a purple *cut from sc03* badge, and its cut line is shown dashed. A region drawn across that line is named in red (*Region … crosses the cut line - it will not be measured*): Measure refuses a region that reaches into the other half, because it would count the other section's cells. **Join back** puts the two halves back together as one section and brings the annotation from before the cut back; the halves' own work is dropped. In a PCNA/pERK study each scan is cut by hand: the halves are paired once both scans of that section are cut, and until then both say *partner scan not cut yet*. A study with no cuts is not changed in any way. In a study with a cut, the exports gain two columns, `split_of` (the scene a half came from) and `split_part` (1 or 2).

**Tissue outline (t).** Each section can carry an outline of the tissue, drawn in teal. The program draws one automatically for every section in the annotation page (stage 04r, *Tissue outlines*, run by Prepare), on the sharp annotation picture. Press **t** or **Tissue outline** to check it. If it follows the tissue edge, press **Enter** (**Outline OK**): the section's strip picture gets a teal dot. If not, correct it first:

- **Drag a corner** to move it. A drag that would make the outline cross itself springs back.
- **Redraw a stretch.** Shift-click on the outline where the wrong part starts, click the new corners, then click on the outline where it ends. The smaller side between the two points is replaced; press **Tab** to replace the other side instead. **Esc** cancels.
- **Delete** over a corner removes it (an outline keeps at least three). **w** starts a new piece for a torn section (**p** still works inside Outline for now) (click its corners, **Enter** to close); **Shift+Delete** over a piece removes it.
- **z** takes back the last change, and **Reset outline** goes back to the automatic outline.

Accepting an edited outline records it as *corrected*, an untouched one as *checked*. The outline measures nothing: it is exported (as `tissue_outlines.csv`, and by **Done: export and go to Measure** as a GeoJSON file in slide micrometres and a Fiji ROI zip per section, in `outlines/`) so it can be used elsewhere, and, if you switch on **Set up > Training data > Save training examples**, saved as an example for teaching a model to find brain sections. With training examples on, **Share with the dataset** above the annotation page sends the new ones to the shared dataset after asking; only slide file names leave the computer.

**The Show row** switches each layer on its own: the nuclear stain, the marker (the tile carries your marker's colour in its icon) and the atlas fill on the plate. Switch one off to see the others on their own.

**Review** shows every scanned section and what happened to it, including those the pipeline excluded. Its keys: ↑ ↓ move between sections; **d** DAPI, **k** marker, **v** artifact mask, **c** censored pixels, **m** apply mask; **f** full screen; **u** undoes the last change to the section shown and says what it undid. **Reinstate** puts an excluded section back into the pipeline, including one the program set aside automatically; **Reject mask** discards an artifact mask that covered real tissue. **Clear** takes back the Review decision only (regions drawn on the section stay), and **u** takes it back.

**Reading the strip.** Purple border: registered (three or more landmarks). Blue: plate assigned only. Gold inner edge: favourite. Dashed orange outline: hard to attribute. Red and greyed: excluded. Faded: no ROI.

**Feedback while you annotate.** The annotation page tells you quietly how far you have got. It reacts only to *finishing* a decision, never to what the decision is: a skipped region, a **No ROI** section and an excluded section count exactly like a drawn region, and nothing here reads region sizes, nucleus counts, staining or treatment groups, so it cannot nudge an outline or hint at a group. A section is **decided** when its plate is assigned and every region you chose is drawn or skipped, or when it is marked No ROI or excluded. Background discs are shown beside it, not folded in.

- **Progress lines.** The *Plate* card's header says how many sections of this animal have a plate (for example *14 of 22 with a plate*), the *Annotate* card's header how far this section is (*4 of 6 regions decided · 2 discs*), and the strip's label how many of the animal's sections are decided (*AN1 · 12 sections · 9 decided*).
- **Finished sections.** When the last region of a section is drawn or skipped, the line above the pictures says so (*✓ Section complete: 6 of 6 regions decided, 2 background discs*), and the section's cell in the strip gets a green ✓. When the whole animal is done it says *AN1 complete*.
- **Break suggestions.** After you finish an animal, or after 40 minutes of steady work (you can change the minutes), the same line suggests a pause. Five minutes with no decision counts as a pause. Nothing is timed or stored.
- **Where you stopped.** On opening, the line says where you last made a change, with a **Go there** button.
- **Changed since export.** Beside the saved time at the top: how many sections you changed since you last exported (*7 changed since export*). Export clears it, so you can see at a glance whether Measure would see your latest work.
- **Summary at Export.** One line about the session when you export: how many sections you decided, and how many of them have no background disc.
- **Work log** (off at first). A calendar of the days you annotated, the last six months. It shows no counts and no chains of days.
- **Repeat check** (off at first). **Start repeat check** brings back five sections you have finished, chosen at random, with your outlines hidden. Draw the regions again; when the batch is over, **Repeat results** says how closely the second outlines match the first: the overlap (a Dice score from 0 to 1) and the distance between the two edges (in µm once the regions have been placed on the slides and the page rebuilt, in picture pixels before that). This is a measure of how consistent you are, useful for a methods section. The second outlines are kept only with these results: they never change your annotation and never go into an export (Export and Shotgun stop a running check first), and anything else you change on those sections during the check is put back.
  - **Choosing the sections yourself.** Open a finished section and press **Add section to repeat list** (press again to take it off). When the list has any sections, **Start repeat check** brings back exactly those, in a shuffled order, in place of a random five; the button shows how many are listed. Use this for a planned sample, for example one that includes torn sections on purpose. Leave some weeks between the first drawing and the repeat so you do not remember it.
  - **No atlas proposals during the check.** A section you are redrawing shows no proposal, even with proposals switched on, so the second drawing is yours alone.
  - **Save results as a table**, in the Repeat results window, writes `repeat_check.csv` to the export folder: one row per region drawn twice, with the section, the overlap, the edge distance and the area of the second outline over the first. It holds nothing about groups or counts.

Each piece has its own switch under **Extra commands > Feedback**; the page remembers the choice. A page built before this needs **Build page** to show it.

**Export** writes four files to your exports folder; Measure reads the first three:

| File | One row per |
| --- | --- |
| `roi_plates.csv` | Section you made any decision about, with its plate and status |
| `roi_landmarks.csv` | Landmark pair, with its error |
| `roi_regions.csv` | Region or background disc you drew, with its outline |
| `tissue_outlines.csv` | Piece of a tissue outline you checked or corrected |

Export includes every section you have annotated, also those not in the current build of the page (for example after the page was rebuilt for a different worklist); the line under the tools says how many came from outside the build. An annotated section the pipeline no longer uses (the reformat has set it aside, for example after you dropped it in Review) is marked *not carried*, so Measure leaves it out rather than failing on it; this is not recorded as your exclusion, so if the pipeline takes the section back, its work counts again. An annotated section the export cannot write correctly (no record of the picture size its points were placed on, or not in the study's section list) is named in red above the section, and left out until the page is rebuilt with it.

**Keep left and right separate**, the tick box beside Export, measures each side of a region the atlas draws on both sides of the plate (Dl, for example) as a region of its own: the results then have `Dl_left` and `Dl_right` where they had `Dl`. Left and right are as the plate is shown in the annotation page, which is not necessarily the animal's own left. A region drawn in the middle, or with both outlines on one side, stays as one. The export always records the side (`side` column) and whether the box was ticked (`split_sides`); the region keeps its own name in `roi_regions.csv`, and 05a adds the `_left`/`_right` when it places the regions, so ticking or unticking it takes only another Export and a run of Measure, not new annotation. The box is remembered by the browser. Unticked (the default), the two sides are pooled as before.

Without a chosen folder (and outside the app), Export downloads the three files one after another, a moment apart. The Export menu says how many to expect and lists each file as a link: if the browser asked to allow several downloads and one is missing, click its name to download it again.

**Review decisions** are exported with Review's own Export, as `section_review_<date>.csv` in the exports folder. The next reformat run with overrides (04a) applies the newest such file it finds in the exports folder, in `reformatted/` (for example `reformatted/section_review.csv`) or, for this study's sections, in your downloads folder.

**Shotgun** and **By region** build a PowerPoint deck of your favourites, split by treatment group, one slide per plate or per region. They are the only annotation page buttons that read the treatment groups, and are switched off unless the study's settings list the groups. When they are off, a short reason sits beside them: *off: no treatment groups loaded* (choose them with **Shotgun groups…** in Set up, then press **Build page**), *off: not used in this study* (that was the answer given in Set up; **Shotgun groups…** changes it), or *off: page opened from disk* (open the annotation page from the app, or run `serve_curators.bat`). *building...* means a deck is being made. The full reason is in the Export menu.

| Beside the buttons | What it means | What to do |
| --- | --- | --- |
| *off: no treatment groups loaded* | The page has no groups: they were never chosen, or the page was built before they were | Set up > Slides > **Shotgun groups…**, choose the groups, then **Build page** on the ROI annotation page |
| *off: not used in this study* | The answer given in Set up was *I am not using Shotgun* | **Shotgun groups…**, choose the groups, then **Build page** |
| *off: page opened from disk* | The page was opened as a file, and a file cannot read its own pictures back | Open the annotation page from the app, or run `serve_curators.bat` |
| *building...* | A deck is being made | Wait; progress shows in the Export menu |

A deck with two groups splits each slide in half, five sections across each half. With three or more groups each gets its own panel: three sections across for three groups, two for four, one for five or six, and a group with many favourites runs on to more slides. Which groups, and their order from left to right, is what you chose in **Shotgun groups…**. Each panel is headed *GROUP A*, *GROUP B*… and the deck's manifest (`shotgun_manifest.csv`) names the groups the same way: nothing in the deck says which treatment a letter is.

**"N section(s) need their plate re-confirming."** This line above the panes means the plate recorded for those sections cannot be checked against the atlas now loaded: the atlas pictures changed, a plate is no longer in the set, or the section was matched by an older version that did not record which plate was used. Their landmarks are left out of the fit until you confirm them; drawn regions are not affected. For each one, select the section, check the plate shown is the right one, and press **a** (*Assign plate*). The count goes down each time and the line disappears at zero.

| Option | What it does |
| --- | --- |
| Use the ordered queue | On: the balanced order. Off: plain order. |
| Colour pictures | On: nuclei blue, marker in colour. Off: the grey DAPI picture. |
| Measurable sections only | Hides sections set aside for saturation |
| Show unreviewed atlas outlines | Wullimann only: also shows outlines whose names nobody has checked |

**Things worth knowing.** Vd, Vv and POA cannot be told apart without knowing a section's exact level, so the annotation page shows them as a group in gold and the export marks them `region_ambiguous`. In the salmon atlas, 31 of 64 plates carry regions; a section matched to any other plate has nothing to draw.

### Annotation done in a web browser

The annotation pages also work in an ordinary browser (run `serve_curators.bat`). Work done there lives in that browser only. To bring it into the app, either press **Bring in browser exports** to import its newest exported CSV files (it looks in the output folder, the exports folder and the backup folder on this computer; sections the export does not include keep what the app already had, and the previous state is kept as a dated backup in the `curation` folder), or use **Tools > Migrate browser annotations > Import ROI annotations** to move the whole annotation state.

## 7. Measure: counting nuclei in your regions

Measure puts your regions back onto the original slides, finds every nucleus inside them, and measures the marker in each. It is still blind: nothing here knows which animal is in which group. Press **Run all remaining**.

**Goes in:** the regions you drew in ROI annotation. **Comes out:** `results/roi_nuclei.csv`, one row per nucleus, and the per-region numbers built from it.

> **Results from before the ROI fixes of 14 October 2026.** If your regions were placed, or your nuclei measured, before the fixes to region placement (half a pixel) and to the saturated-nucleus flag (now read from the scan's own pixels), *Place the ROIs on the slide* and *Detect and measure nuclei* show **Out of date** and say why. Press **Run all remaining**: it places the regions again, measures every section again and rebuilds the per-region table. Then rebuild Results.

> **Detection part way.** Detection keeps every section it has finished, so a run you stopped part way is not done. Its row then says how far it has got, for example *Detection 9 of 15 sections, resume*, and so does the Next up card. **Run all remaining** carries on from there; finished sections are not measured again.

![The Measure screen: the regions placed and the signal checked, detection 9 of 15 sections and ready to resume, each with how long its last run took](img/user-guide/07-measure.png)

| Stage | What it does | Makes | Options |
| --- | --- | --- | --- |
| 05a Verify the inverse transform | Checks that regions map back onto the slides accurately before anything is measured | A pass or fail in the log |  |
| 05a Place the regions on the slides | Maps every region from the 256-pixel annotation picture back onto the slide's own 0.65 µm pixels | Region geometry and boxes for each marker | Every section with a region (also those without a background disc); first N |
| 05d Check ROI areas per atlas plate | Warn only, takes seconds: flags a region outline much larger or smaller than the same region on the same atlas plate in the other animals, and a region whose left and right outline on one section differ a lot. Nothing measured changes | `results/qc/roi_area_qc.csv` and a plot (**Open plot**) |  |
| 05b Check signal quality and tune detection | Measures how bright, clean and even the signal is on a sample of regions, gives a verdict (good, marginal or poor) with its reasons, and picks the nucleus-detection setting that suits it. One setting per marker for the whole study. | `qc/detection_tuning.md` and `.csv`; the tuned setting in the study file | Sections to sample (12 per marker); report only |
| 05c Detect and measure nuclei | Reads each region at full resolution, finds nuclei with StarDist (on DAPI; PCNA on its own channel, see below), measures the marker in each, and flags nuclei that sit on clipped pixels | `results/roi_nuclei.csv` | Order sections are measured in; save check pictures; do not draw renderings of cell detection; redo; first N |
| 06a Per-ROI dataset | Turns nuclei into per-region numbers: how many cells, how many positive, per mm² | `results/roi_measurements.csv`, `results/detector_specificity.csv` |  |
| 06l Per-nucleus shape and texture | On request, for the autofluorescence flag only: the shape of every nucleus already found and how grainy its marker stain is. Reads the slides again but never looks for nuclei again, and does not change the nucleus table. Can be stopped and resumed. | `results/nucleus_features.csv` | Redo; read at most N sections |
| 06k Autofluorescence flag | On request, with negative reagent controls: flags positive nuclei that look like the controls' false positives. A flag only, provisional; no count changes. | `results/af_scores.csv`, `qc/af_review.png` |  |

**Pictures as it goes.** As each section is measured, 05c also draws that section's renderings of cell detection: one per region and one per background disc, every nucleus it found drawn over the marker channel, coloured by whether it was counted positive. They go to `cell_detection_renderings/<marker>/<animal>/` and are listed in `cell_detection_renderings/index_05c.csv`, so you can check the counts by eye long before detection finishes. They are drawn while StarDist works on the next section, and a picture that cannot be written is noted but never stops detection or changes a count. **Do not draw renderings of cell detection** in its Options skips them. Results' *Check detection* adds the whole-scene pictures (section 8). The older **Save check pictures** (`--qc`) is separate: it writes one DAPI picture per region to `qc/roi_detections/`, green counted, red found but outside the region.

**When 05c skips a section, it shows as failed.** A section with no tissue outline from the reformat (04a), or whose marker has no brightness range to share between its regions, is skipped rather than measured. Everything else is measured and kept, but the stage then shows as failed with *N section(s) NOT MEASURED … this stage is not complete*, and the log above names the sections and why. Fix the cause (usually: run the reformat for them) and press **Run** again; it measures only the sections that are left. Regions too small to segment do not fail the stage: they are listed in `results/roi_box_status.csv` and left out of the dataset.

![A rendering of cell detection for one region: positives filled magenta, negatives outlined cyan, nuclei outside the region yellow, with the counts and colour key in the strip above](img/user-guide/14-overlay-crop.png)

**About 05d, the ROI area check.** Run it after placing the regions and before detection, while an outline is still cheap to fix. Each outline is compared with the same region on the same atlas plate in the *other* animals; each animal counts once, so one with several sections on a plate does not outvote the rest. With fewer than two other animals nothing is judged; with two to four an outline is flagged above 2.5 times or below 0.4 times their median; from five it must be both a robust outlier and more than twice or less than half the median. *strong* means beyond three times or a third. Left and right count as two outlines of the region unless you tick **Keep left and right separate in the ROI area check** (Set up > Quality checks), and a region whose left and right outline on one section differ by more than 1.5 times is flagged either way. Only drawn outlines are checked, not discs. It never reads the treatment groups and never removes anything: open a flagged section in ROI annotation, look, and redraw if it is wrong. Once it has run, *Per-ROI dataset* adds `qc_area_flag`, `qc_area_ratio` and `qc_lr_flag` to `roi_measurements.csv`, so you can compare results with and without the flagged outlines.

**About 05b.** It reads three regions from each of twelve sections per marker, spread over every animal, at full resolution, on the plane detection uses (DAPI, or the marker itself for PCNA). It then counts nuclei at a range of StarDist probability cuts and keeps the cut where the count changes least, so the count reflects the nuclei rather than the cut. It never reads the treatment groups, and it never tunes per section, because a per-section setting would follow brightness and so could follow treatment. Its row shows the verdict for each marker once it has run, and its **Open report** button opens `qc/detection_tuning.md`. Read it before you start 05c: a *poor* verdict means fix the scans or the settings first. So **Run all remaining** stops after the signal check when any marker's verdict is *poor*, and a message names the marker and the reasons; the check's report and settings are kept. If you have looked and want to measure anyway, press **Run** on *Detect and measure nuclei*, which carries on with the tuned settings. 05c uses the tuned cut unless you set one yourself or switch off *Use auto-tuned detection settings* (Set up > Show advanced settings > Nucleus detection). **05c records the settings each marker was measured with and refuses to add sections measured with different ones**, so if you change them mid-study, re-measure that marker with **Redo … already done**.

### How your regions get from the annotation page to the slide

You draw regions on a small, standardised picture of the section, but nuclei can only be counted on the original scan. The picture in the annotation page is about 25 µm per pixel on the 256 grid; a nucleus is about 7 µm. So every region has to be carried back, point by point, onto the slide's own 0.65 µm pixels. This is the mapping step, and it happens in five moves.

```mermaid
flowchart LR
    M1{{1. Your click<br/>stored on the 256 grid<br/>about 25 µm/px}} --> M2[2. Overview<br/>re-run reformat, then undo it<br/>5.2 µm/px]
    M2 --> M3[3. Slide<br/>scale x 8, plus section position]
    M3 --> M4[4. Reading box<br/>rectangle around the outline<br/>0.65 µm/px]
    M4 --> M5{{5. Keep nuclei<br/>inside your outline only}}
```

1. **Your click is stored on the 256 grid.** The annotation page picture may be shown at any size, and you may be zoomed in. Neither matters: when you export, every point is converted to the same 256 × 256 grid, so `roi_regions.csv` always holds grid coordinates. Zoom is only a view and never changes what is saved.
2. **The grid is turned back into the overview.** Stage 05a rebuilds how this section was standardised by re-running the exact same steps as the reformat stage: find the tissue, rotate it, flip it, crop it, pad it to a square. It checks that the rotation it gets matches the one recorded when you annotated (to within 0.06°), and skips the section if not. It then undoes those steps, landing on the 5.2 µm overview picture of the section.
3. **The overview is placed on the slide.** The overview is exactly 8 times coarser than the scan, and the section's position on the slide is known from the file header. 05a checks the overview size matches the section's rectangle in the file. All of this becomes one small transformation per section, saved in the region geometry file.
4. **Each outline gets a reading box.** Every corner of your outline goes through that transformation. The rectangle around the outline is the only part of the slide file that detection reads, at full 0.65 µm resolution.
5. **Nuclei are kept only if they are inside your outline.** 05c finds nuclei in the box, then sends each nucleus centre back through the transformation and keeps it only if it falls inside the shape you drew. So your outline decides what counts, not the box.

Two details worth knowing. A region is mapped corner by corner, so it keeps its true shape even where a section was stretched more one way than the other; a round background disc becomes an oval on the slide, and its area is measured as such. And 05a's first stage, *Verify the inverse transform*, checks the whole chain on every pixel before anything is measured.

> **Half-pixel correction.** The annotation page counts a pixel from its edge, while the measuring stages count from its centre. Left alone, every region and background disc would land half a grid pixel (about 16 µm) down and to the right of where you drew it, moving about 3% of region nuclei across an edge. 05a now subtracts that half pixel from every point you placed before mapping it, so regions land where you drew them. A results file measured before this fix keeps the old membership until *Detect and measure nuclei* is run again.

### Nucleus detection, in plain words

- **Nuclei are found on DAPI, not on the marker (PCNA is the one exception, below).** The marker is measured afterwards inside each nucleus, and "positive" is decided later still. So you can change the positivity rule without re-reading any scans.
- **StarDist** separates touching nuclei, which matters in densely packed regions. It is used as published, without tuning.
- **It takes hours.** You can stop it with **Stop now** (or **Stop after this stage**, or close the app), and run it again later. Finished sections are not redone.
- **Measurement order.** *balanced* (default) alternates treatment and control, so a part-finished run is already a fair comparison; it reads the group key only to choose the order. *uid* keeps the run fully blind. The finished file is identical either way.
- **Check pictures** (`--qc`) save one picture per region with nuclei outlined: green counted, red found but outside the region. Turn this on for a first run on a new study.

### PCNA: counted on its own channel

In the PCNA (AF488) scans, the DAPI plane is just noise at full resolution, so there are no nuclei on it to find. PCNA itself sits in the nucleus, so for PCNA the pipeline finds the PCNA-stained nuclei directly on the green channel. pERK is not affected and still uses DAPI.

**What this changes in your results:**

- **You get positive density only.** With no counterstain there is no count of all cells, so *fraction positive* and *total cell density* are left blank for PCNA. The column `denominator_withheld_reason` says why. The PCNA readout is **positive cells per mm²**.
- **Positivity is still set per section from the background discs**, as for pERK. Instead of a false-positive rate, PCNA reports **false positives per mm² of background** (`bg_false_positives_per_mm2` in `detector_specificity.csv`). The figures are captioned with it.
- **Brightness is scaled once per section.** All of a section's regions and background discs share one intensity range before StarDist sees them, so a bright proliferative zone cannot hide dim nuclei. The range used is recorded in `results/roi_normalisation.csv`.
- **The Abercrombie correction uses the size of the positive nuclei**, the ones actually counted.

**With a no-primary negative reagent control.** When the study has a confirmed no-primary control for PCNA, on the same slide file or from the same animal as a stained section (or paired with one with **Change pairing…** in Set up > Slides > **Negative reagent controls…**), 05b also runs the model over the control's regions, seen at its stained section's brightness range, at the same probability cuts. A cut is allowed only when the control's false detections per mm² are at most the *Negative reagent control false-positive target* times the stained sections' detections per mm². If the tuned cut is not allowed, 05b moves it up to the lowest allowed cut above it; if none is, it keeps the cut and says so. The report (`qc/detection_tuning.md`) shows the table, and the record is provisional. Without such a control nothing changes.

**Before the full PCNA run, do a pilot.** This route has been tested on synthetic data only.

1. Set PCNA to *On this marker's own channel* under **Find nuclei** (Set up > Microscope and channels, section 4).
2. On Measure, open **Options** on *Detect and measure nuclei*, set **Only the first N sections** to 3 and turn on **Save check pictures**, then run it for PCNA.
3. Look at the check pictures, especially in periventricular regions and background discs: are nuclei missed, or found in noise?
4. Run **Count check** (05e) for PCNA. It draws a blind sample of crops at full resolution, including a few background crops, and opens them on the Annotate tab *Count check*. Click every nucleus you see on each crop, mark the crop done, and export your clicks. Then run **Count check report** (06m). Read recall (how many of your nuclei were found) and precision (how many found nuclei were yours), each with its 95% interval over animals, the count bias (found against clicked, as a mean log ratio), the density bias (how that changes with density, per 1000 nuclei/mm²), and the recall-by-intensity table, which shows whether dim nuclei are the ones being missed. The check is of nucleus detection, not of the positivity cut. Optionally run 06n to see how other cuts and scales would do; its advice is for new studies only.
5. Check the median nucleus size of positive objects is roughly 7 to 9 µm.

Only then run all sections.

### How "positive" is decided (stage 06a)

Each section's own background discs set its cut: the background median plus three times its spread. It is worked out per section, because background brightness varies between sections. The share of background nuclei above the cut is reported as a false-positive rate in `detector_specificity.csv`. That rate is in-sample, because the same discs set the cut; beside it, `loo_false_positive_rate` is the independent check: each disc counted against the cut set by the section's other discs (blank with fewer than two discs holding at least 5 usable nuclei).

Two densities are reported side by side: all nuclei, and positive nuclei. Both are divided by the region's area on the slide. Counts are also corrected for nuclei cut across two sections (the Abercrombie correction), using the nucleus size measured in that region. Raw and corrected numbers are both kept.

For PCNA, only the positive density is reported; see *PCNA: counted on its own channel* above.

The *three* is the multiplier k, set per marker (`positivity.cut_k`, shown read-only on Set up > Nucleus detection). With no-primary negative reagent controls measured, this stage also checks it against them; see *Choosing the multiplier from the negative reagent controls* in section 8.

**What good looks like.** The check pictures show nuclei outlined one by one, with few red ones. The false-positive rate is low and similar across animals.

**Common problems.** "Detection greyed out" means the app was started without StarDist; use the installed app, or `run_app.bat` with `work/appenv`. A section with no background disc is left out of positivity; go back to ROI annotation and add one. A section refused in 05a has geometry that cannot be rebuilt; check it in the annotation page's Review.

### The autofluorescence flag (06l, then 06k)

Only for a study with negative reagent controls, and only when you want it. Neither stage is part of **Run all remaining**: press **Run** on *Per-nucleus shape and texture* (06l) first, then on *Autofluorescence flag* (06k). Both read the slides again, so they take a while.

- **06l Per-nucleus shape and texture** measures, for every nucleus detection found, how round and solid it is and how grainy its marker stain is. It uses the outlines detection saved and never looks for nuclei again. A section measured before detection saved its outlines is listed as *not done*, and the finished-run message says how many (*N sections not done, see log*): run *Renderings of cell detection* (06i) once, on Results under Check detection, which saves the outlines, then run 06l again. It can be stopped and resumed.
- **06k Autofluorescence flag** learns what a false-positive nucleus looks like from the nuclei above the cut on the negative reagent controls: the unstained and primary-only controls (the autofluorescence baseline) when a marker has at least 200 such nuclei on them (the flag is then called `af_suspect`), otherwise the no-primary controls (`control_like`), never both; isotype and pre-adsorbed controls are not used. It then scores every positive nucleus of the stained sections and flags those scoring 0.5 or more. A marker with fewer than 200 control nuclei is not scored, and the af_flag sheet says how many it had. When no marker reaches 200, 06k shows as failed and says how many it had: that means too few control nuclei to learn from, not a fault.
- **Nothing is counted differently.** The flag only adds the af_flag sheet to `roi_dataset.xlsx` (section 8), with the positive rate without the flagged nuclei beside the raw rate.
- **When to run them again.** 06k shows *Out of date* when the per-region dataset (06a) or 06l has been run since. If detection measured a section again, run 06l and then 06k. If the negative reagent controls or the positivity multiplier changed, run 06a (or Build results) and then 06k. The af_flag sheet says which is needed (see *Common problems*, section 10).

**The review strip, `qc/af_review.png`.** For each marker it shows two rows of 24 small pictures of the marker channel. The top row is the 24 highest-scoring nuclei: it is there to show you what the flag looks for. The second row is 24 nuclei drawn at random from the rest of the flagged ones, and it is the row that judges the flag. `qc/af_review.csv` says which nucleus each picture is, with an empty `operator_label` column for your answers. The flag stays provisional until it has been checked on a study with known controls: label the random row by eye, and the flag passes only if at least 8 in 10 of those flagged nuclei really are false positives (a precision of at least 0.8). A picture that could not be read, for example because the slides drive was not there, is drawn grey and says so.

### Repair older outputs

Four tools fix results written by older versions of the pipeline. They are not part of a normal run. The first three back the results file up first, and **Report only** (`--dry-run`) says what would change without writing. The fourth changes no existing file: it adds one, and the per-region table has to be built again after it.

| Tool | Use it when |
| --- | --- |
| 06f Recompute the censored flag | A results file was written before detection flagged clipped nuclei itself |
| 06g Flag nuclei off the section | A results file was written before detection flagged nuclei found on bare glass |
| 06h Backfill segmentation provenance | A results file lacks the columns saying which channel and method found each object |
| 06j Backfill the usable area of each ROI | The per-region step says some discs have no recorded usable area. Densities are then per area of tissue under the region, not per area of its whole outline |

## 8. Results: unblinding, spreadsheets and figures

Results joins the measurements to the experiment's treatment groups and writes the spreadsheets. The R figures are switched off for now (see The figures, below). **The first stage unblinds the analysis.** When the measurements are in, Next up says *Measurements are in. Unblind and build the results.* **Run all remaining never unblinds**; it always waits for you.

Pressing **Run** on *Join the experiment (06b, marked ⚠ unblinds; its button reads Run…)* opens a box titled **Unblind the analysis?** It explains that this stage reads the treatment groups for the first time, and that everything before it was keyed by animal only. The **Sampling sheet (.xlsx, .csv or .tsv)** field shows which workbook will be read; leave it empty to use the one in the slide folder, or press **Choose…** to pick another. Do this once the regions and detection settings are final. Press **Unblind and run** to go ahead, or **Cancel**.

![The Unblind the analysis? box, with the sampling workbook field](img/user-guide/09-unblind-dialog.png)

![The Results screen: Join the experiment is marked as unblinding, then the spreadsheet stages](img/user-guide/08-results.png)

| Stage | What it does | Makes |
| --- | --- | --- |
| 06b Join the experiment (unblind) | Reads the sampling workbook and joins each animal to its treatment group. It checks the cohort against the workbook's own record of which animals were sliced, and stops loudly if they disagree. | `results/roi_dataset.csv`, `results/animal_metadata.csv` |
| 06e Build results | One pass that rebuilds the per-region numbers and both spreadsheets. It does not draw the R figures for now. | Everything below |
| 06c Spreadsheet per sample | One row per region per animal, plus per-disc, per-section and coverage sheets. **The figures and statistics read this one**, because the animal is the unit of comparison. | `results/roi_dataset.xlsx` |
| 06d Spreadsheet per slide | The same, one level finer, to show spread within an animal. Slides are not independent replicates; do not test on this sheet. | `results/roi_dataset_by_slide.xlsx` |
| 06e Refresh hourly | Rebuilds the spreadsheets every hour while detection is still running, and stops when it finishes or stalls. Run it from `refresh_loop.bat`, not the app. | `results/ROI_plots/` |
| 04u ROI pictures for articles - **favourites only** | Draws each section you marked **f** in ROI annotation (no other section) with its regions as coloured outlines, before any cell detection, at full scan resolution: pictures for an article or poster. Set up > ROI pictures for articles chooses channels, colour or grey, whole section and/or close-ups, the strip with name, colour key and scale bar, the scale bar (on by default), labels, the tissue outline and folders by treatment (blinded Group A, B... unless real names are ticked). One brightness range per channel for all favourites, recorded in `index.csv`. Made on request only: Run all remaining skips it. | `roi_pictures/<marker>/<animal>/`, opened with **Open pictures** |
| 06i Renderings of cell detection (*Check detection*) | Draws every nucleus the detector found over its marker picture, for every marker: positives filled magenta, negatives outlined cyan, outside the region yellow, artifact orange, off the tissue blue, and a white outline on a positive nucleus with clipped pixels; the region is a thin white line, the tissue edge a green line, and a strip above gives the counts, the colour key and a scale bar. One picture of each whole scene and one of each region, lossless at full resolution, good enough for publication figures (see below). Made on request only: Run all remaining skips it. | `cell_detection_renderings/<marker>/<animal>/`, opened with **Open pictures** |

### Checking detection by eye

*Check detection* is the last group on Results. 05c has already drawn the region pictures as it measured (section 7), so this stage mostly draws the whole-scene pictures, several at once, and fills any gaps; a region picture is redrawn only if its numbers changed since. The counts drawn are the per-region dataset's (06a), and a section whose pictures would disagree with them is not drawn; the run ends with *N not drawn* and `cell_detection_renderings/failures.csv` says why. A section with too few background nuclei has no cut, so nothing in it is called positive and the picture says so. It does not read the treatment groups, so you can run it before you unblind.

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

- **Size.** Each whole-scene picture is roughly 100 to 500 MB, so a study's can fill tens of GB. Turn on **Skip the whole-scene pictures** to draw only the region and background-disc pictures, or set **Only the first N scenes of each marker** for a trial. Open the scene pictures in Fiji; many photo viewers refuse images that size.
- **Older studies.** For sections measured before the outlines were saved, the first run re-runs StarDist once, which takes about as long as detection did. After that, redraws are fast.

### Choosing the multiplier from the negative reagent controls

With a no-primary negative reagent control measured, 06a tests the positivity cut's multiplier k against it (`results/reagent_cut_check.csv`, and a *Cut check* block on the **Negative reagent controls** sheet). For each marker and each k from 2.0 to 5.0 in steps of 0.5 it gives the share of control nuclei called positive by each control's own cut at that k, with a 95% interval. The **suggested** k is the smallest that meets the *Negative reagent control false-positive target*. No k is suggested when the controls have fewer nuclei than the *Negative reagent control minimum nuclei*, when no k meets the target, or for a marker counted on its own channel. All of this is provisional until it has been validated on a study with known controls.

Once 06a has written the check, the Results screen shows a **Reagent k check (provisional)** panel: each marker's suggested k against the k in force, with a menu to choose the marker when more than one has a suggestion. **Use the suggested multiplier…** applies the chosen marker's suggestion, after asking. The question names the suggested k and the k in force. Nothing changes the multiplier by itself; the button is the only way. It is greyed out, with the reason, when no marker has a suggestion that differs from the one in force. Applying it puts the dataset (06a) and the results out of date, so build the results again.

- **Set the multiplier before you unblind (06b, or filling in the groups).** A cut moved once the groups are known could follow them. Once 06b has run, or once the groups are filled in (`groups.by_animal`, which the dataset workbook's treatment column already shows; choosing the Shotgun groups in Set up fills it), the button opens an **Already unblinded** box and asks you to type `apply after unblinding` before it changes anything, and the change is recorded as made after unblinding (`positivity.cut_k_source`; the **Negative reagent controls** sheet then says "k for <marker> was changed after unblinding").
- **If the check has changed since the page was shown** (the hourly refresh rebuilds it), the button refuses in a **Multiplier not changed** box saying *the cut check changed since it was shown - reopen the page*, and nothing is changed. The panel then reads the check again and shows its new suggestion; look at it before you press the button again.
- **The Negative reagent controls sheet states the k 06a used.** If the multiplier has changed since, it says "k for <marker> changed since 06a ran ... - rebuild results".

### Before you unblind

- **The sampling workbook.** 06b reads the workbook chosen in Set up > Slides (or in the Unblind box), with the columns chosen under **Match the sheet**. With no workbook or no choice of columns, it stops and says so.
- **Check measurement is finished**, or decide consciously to look at a partial result. The spreadsheets can be rebuilt at any time, including while detection runs.
- **Settle the positivity multiplier** if the study has no-primary negative reagent controls (see *Choosing the multiplier from the negative reagent controls*, above): apply the suggestion, or decide not to, before 06b and before the groups are filled in.
- **Look at the coverage sheet** in `roi_dataset.xlsx`. Some animals may have few measurable sections because of saturation; note this before comparing groups.

### The figures

**The R figures are switched off for now.** Build results and the hourly refresh rebuild the numbers and spreadsheets but no longer look for R or draw figures, so `results/ROI_plots/` is not updated. The R scripts are still in the `analysis/` folder (`plot_roi_figures.R`, `plot_by_sample.R`, `plot_by_slide.R`, statistics in `roi_stats.R`) and can be run by hand with `Rscript`, and the installer still includes R. Turning the figures back on is a code change in `scripts/06e_refresh_loop.py`, where the R step is commented out rather than deleted.

**What not to claim.** Without no-primary controls, absolute statements like "30% of cells are positive" are not supported. Comparisons between groups at matched brain levels are. The Results screen says the same for your own study in a line headed **What a positivity rate can claim.**, worded from the negative reagent controls it has measured (if any).

**If the study has negative reagent controls.** A negative reagent control is a slide or section stained without the primary antibody (secondary only), without the secondary antibody (primary only), with an isotype IgG instead, with a pre-adsorbed antibody, or unstained. Confirmed ones are kept out of every group comparison and reported on their own, in the **Negative reagent controls** sheet of `roi_dataset.xlsx` and in `results/reagent_controls.csv`. For each marker and region the sheet gives the share of nuclei the positivity rule calls positive on the control under its own cut (the rule's false-positive rate where there is no specific signal), beside the stained sections of the same marker and region. It also gives the control's level against theirs, scored against each stained section's own cut, with the median and the lowest-to-highest range shown. The level comparison is left blank, with a note, when the control has no stained section on its file or from its animal to be compared with, because across batches it measures the batch and not the reagent. With a no-primary negative reagent control reported, read an absolute positivity rate against the control's rate, not as zero background. A study without controls is as above, and a background disc is never a negative control. Negative reagent controls are measured first in detection, so a stopped run still reports them. A confirmed control with nothing measured yet for a marker is still listed, with blank numbers and a note saying why (no ROIs placed on it yet, or not reached by detection), and it does not count as a no-primary control for the limitation text until it is measured. The stained sections a control is compared with are those with ROIs placed: the ones you chose with **Change pairing…** (section 4, *Slides tab*), else those on the same slide file, else those from the same animal, else the whole study.

**The corrected_rate sheet (provisional).** With a no-primary negative reagent control measured, `roi_dataset.xlsx` has a **corrected_rate** sheet (from `results/roi_corrected.csv`): per stained section, marker and region, the raw `frac_positive` beside `frac_positive_corrected` and its 95% interval. The correction takes out the no-primary controls' false-positive rate, (raw − f) / (1 − f). It assumes every truly positive nucleus is called positive, so it is a lower-bound adjustment, and the sheet's header says so. The controls used are the ones you paired with the section (**Change pairing…** in Set up > Slides > **Negative reagent controls…**), else those on the same slide file, else those from the same animal; never the whole study. A row is blank, with a note, when the rate cannot be given: no control to pair with, too few control nuclei, a raw rate at or below the control's, or a paired control not measured yet ("paired control not measured yet"). For PCNA, which has no fraction, the positive density less the controls' is given instead. The raw numbers are never changed.

**The af_flag sheet (provisional).** Once you have run *Per-nucleus shape and texture* (06l) and *Autofluorescence flag* (06k) on Measure (section 7, *The autofluorescence flag*), `roi_dataset.xlsx` has an **af_flag** sheet: per animal, marker and region, the raw positive rate (`frac_positive`) beside the rate without the flagged nuclei (`frac_positive_without_flagged`), which takes them out of both the count and the total, with how many were flagged and how many of the region's sections were scored. It is a flag only; no count changes. A marker 06k did not score has no rows, and the lines above the table say why (for example *pERK not scored: 40 unstained / 120 no_primary < 200 above-cut negative reagent control nuclei*). A row is blank, never 0, when the rate cannot be given, and its note says why and what to run:

- *not scored: 06l features out of date - run 06l*: detection measured a section again after 06l ran. Run 06l, then 06k.
- *not scored: N of M section(s) have no autofluorescence score*: 06l has not done those sections (no saved outlines, see section 7), or 06k has not run since. Run 06l, then 06k.
- *control set changed - run 06k*: sections were confirmed as negative reagent controls, or removed, since 06k ran.
- *flags older than the cut - run 06k*: the positivity cut has changed since 06k ran (for example a new multiplier).
- *af_scores.csv is older than roi_measurements.csv - run 06k again*: the per-region dataset was rebuilt after 06k.

It stays provisional until it has been checked on a study with known controls, by hand-labelling the second row of the review strip `qc/af_review.png` (section 7).

## 9. Extras: instrument characterisation and All stages

### Instrument characterisation (Tools > Instrument)

These stages measure the microscope, not the tissue: where the camera tiles sit and how unevenly each tile is lit. **They are done once per microscope**, so a new study on a scanner that has been characterised can skip them. Section export uses the correction when it exists and works without it.

| Stage | What it does | Options |
| --- | --- | --- |
| 01e Tile geometry | Reads where the tiles sit on each slide |  |
| 01b Pick the sample | Chooses the sections used to measure illumination | Sections in the sample (96); at most N per slide file (4) |
| 01b Export the sample (Fiji) | Exports that sample at 2.6 µm per pixel. Needs Fiji and runs outside the app: `scripts/run_all.sh` steps 3 to 8. |  |
| 01f Build and apply the tile correction | Builds a correction for uneven brightness across each tile, then applies it to the sample for checking |  |
| 01c Measure the tile pattern, before and after | How strong the tile pattern is before and after correction |  |
| 01h Illumination from raw tiles | A second illumination measurement from raw tiles, for checking only | Slide files to sample (16); tiles per file (60) |

### View > All stages

Every stage in one list, in the order of the methods figure, with the same Run, Options and (i) buttons. Use it when you know exactly which stage you want, for example to re-run one stage with **Redo** switched on. The superseded plate matching page (04k) is listed only here.

### Running stages outside the app

Every stage is a script in `scripts/` and can also be run from a terminal; the (i) panel on each stage shows its exact command line. `scripts/run_all.sh` runs the whole pipeline in order. The app and the scripts read the same settings file, so you can mix the two.

To run a whole screen without the window, for example overnight on a machine with no display, use

```
python -m app --run prepare  D:\MyStudy\output\study.json
python -m app --run measure  D:\MyStudy\output\study.json
```

To run or list a single stage:

```
python -m app --list  D:\MyStudy\output\study.json
python -m app --stage overviews D:\MyStudy\output\study.json --opt limit=3
```

The full walk-through, with every option, the exit codes, a batch-file example and troubleshooting, is the [command-line guide](command-line-guide.md) (and its PDF).

`--list` shows every stage with its id (the short name you type, such as `overviews` or `af_score`) and its state. `--stage` does what the stage's **Run** button does, with the Options saved in the study and `--opt key=value` on top, and records the run; it also runs the stages Run all remaining leaves out, such as `nucleus_features` (06l) and `af_score` (06k). An on/off option takes `true` or `false` (`yes`/`no`, `on`/`off`, `1`/`0` work too); any other word is refused, so a typo cannot quietly switch an option off. It refuses a stage the window would hold (its needs not done) with the window's reason and exit status 2; `--force` only overrides the window's waits (earlier stages not done, for example). A stage the study does not use, one the app does not run, an annotation page stage (its page path is printed, to open in a browser) and an unblinding without `--unblind` are refused whatever you add. The installed Windows app has the same as `ihc` (`ihc --list study.json`). An app updated from inside itself writes `ihc.cmd` on its next start; typing `ihc` from any folder needs *Add the ihc command to PATH* in the installer, or the install folder added to Path by hand. Without it, type the full path, `"%LOCALAPPDATA%\Programs\The Great IHC Leap Forward\ihc.cmd"`. The Mac app has no `ihc`; the command-line guide gives the line to type instead.

`--run` makes the same plan as that screen's **Run all remaining**, with the Options saved in the study and Redo where a stage is out of date, prints each stage's output as it comes, and records each run in the study as the window does. It stops at the first failure, and at the same hold the window stops at (a *poor* signal check before detection). It never unblinds. It ends with 0 when every planned stage ran, 1 when one failed or a hold stopped it, and 2 when the screen or the study file is not there.

## 10. Troubleshooting and safe re-runs

### Re-running safely

- **Stages skip finished work.** Pressing Run again only fills the gaps, so it is cheap and safe.
- **Out of date.** From *Place the ROIs on the slide* on, a finished stage shows an amber **Out of date** with the reason when what it was made from has changed since it ran: your ROI export, the output of an earlier stage (including re-placed regions for either marker, so re-placing only PCNA's regions also marks its detection and results out of date), or a setting it reads (named on the row). A new or edited sampling workbook, or a new choice in **Match the sheet**, puts *Join the experiment* (06b) and the results out of date too. A fix to the app that changed its results does the same: regions placed or nuclei measured before the region fixes of 14 October 2026 (the half-pixel correction and native-pixel clipped-nucleus flags; see section 7) show Out of date. Everything made from an out-of-date stage shows it too. **Run all remaining** runs them again in order, and their progress no longer counts as done. Saving the same export again, or changing a setting back, changes nothing.
- **An out-of-date stage is redone in full.** Nucleus detection normally keeps finished sections; when it is out of date its next run switches Redo on for that run (the row says *Run redoes all of it*, and the log says so), because a resume would keep every section as it was. That takes hours. Your saved Options are not changed.
- **A failed run is not done.** If a stage's last run failed, its row is not ticked even though its output files are there, and it says *its last run failed*. Run it again (or with Redo) once you have read the log. A trial run with *Only the first N* does not count here either way: it leaves the full result alone, so only a full run that succeeds clears the failure.
- **After updating the app.** Each study keeps its own copy of ROI annotation page, made when it was last built, so new annotation page controls (for example **Interpolate plates**) do not appear in a study begun with an older version until the page is built again. ROI annotation row says *Page made by an older version of the app* with a **Build page** button; press it and open the annotation page again. Your annotation is kept, because it is saved in the project and not in the page, and nothing after the annotation page is marked out of date.
- **Out of date never deletes anything.** It only changes the status and what Run all remaining runs; the old outputs stay until the stage runs again. It is judged from the run history the app keeps in the project, so a stage last run outside the app, or with *Only the first N*, is judged by file dates instead, which can tell that an input is newer but not that a setting changed.
- **After changing a setting** that no Out of date row picks up (stages before *Place the ROIs on the slide*), re-run the stages that read it with **Redo … already done** switched on in Options. The setting's (i) says which stages read it. Then switch Redo off again.
- **Nothing is deleted.** Excluded sections can be reinstated in the ROI annotation page's Review. Repair tools back up the results file before changing it.
- **Stop cleanly** with **Stop now** or **Stop after this stage** on the status bar, rather than closing the app mid-stage.

### If the drive drops

The slides or output drive can vanish for a while, for example a USB lead or a network share. The steps that read slides wait for it instead of failing, and so do their writes to the output folder and the record of the run. After 10 seconds an amber banner above the status bar (*Slides drive disconnected …*) and a notification say which folder is unreachable and which step is paused; a shorter blip only leaves a line in the log. When the drive is back the run carries on by itself, redoing only the section or file it was on, and the banner goes. To give up, press **Stop now** (the status bar's Stop button says so while the banner is up; Ctrl+C at a terminal); the run is recorded as stopped while the drive was disconnected, and running it again skips what is done. Each pause is kept in the run's record (**File > Project history**). If the drive returns under a different letter it cannot be found: stop, correct the folder in Set up, and run again.

If the drive that holds the study itself is gone, the app cannot write the record of a finished run yet; it keeps it and writes it when the drive is back. Closing the window while such records wait opens a **Run records not written** box: **Wait for the drive** keeps the window open, **Close anyway** closes it and those runs are missing from the history (their partial outputs could then read as done).

### Common problems

| What you see | Likely cause | What to do |
| --- | --- | --- |
| Red rows on the Slides tab | File names do not fit the naming pattern | Fix the pattern with **Set up from an example…** on *Slide file names*, or rename the files |
| Fewer sections than expected | An incomplete copy, or files not chosen on the Slides tab (a file name that does not fit makes 00 stop instead; see below) | Check the Slides tab and the 00b result |
| Run all remaining stops at a stage | That stage failed, or it waits for an annotation page | Read the screen's note and **Show log**. A waiting stage names the annotation page to export. |
| A stage fails with *N section(s) NOT MASKED / MEASURED / BUILT / PLACED …* | The stage could not do some sections it was asked to (an overview missing, no tissue outline, a region whose angle no longer matches). What it could do is kept | **Show log** names the sections and why. Fix the cause and press **Run** again |
| "Finish Set up" on the Next up card | A required setting is empty, or the Slides tab is not done | The card names each Set up card and the settings it lacks, and what is left on the Slides tab (read the slides, file names that don't fit the rule, markers to name); open Set up and do those |
| An annotation page's decisions are ignored | You did not press **Export** | Open the annotation page and press Export (in ROI annotation, Done: export and go to Measure does it for you) |
| Annotation made in a browser is missing | Browser work is stored in that browser only | **Tools > Migrate browser annotations**, or **Bring in browser exports** |
| Nucleus detection is greyed out | No StarDist in this Python | Use the installer, or start with `run_app.bat` (uses `work/appenv`) |
| The overview stage fails on Python 3.14 | The CZI reader has no 3.14 version | Use Python 3.13 via `run_app.bat` |
| An annotation page pane is blank in the .exe | The packaged files are incomplete | Start the app with `--self-test` and read `lsapp-selftest.log`; reinstall if it fails |
| The app will not start | A missing library or a broken environment | Read `lsapp-crash.log`, in `%LOCALAPPDATA%\The Great IHC Leap Forward\logs` on Windows (`~/.local/state/The Great IHC Leap Forward/logs` elsewhere; the message box names it). **Help > Open the log folder** opens that folder. To keep annotating meanwhile, run `serve_curators.bat` and use a browser. |
| No new figures in results/ROI\_plots | The R figure steps are switched off for now | Run the scripts in `analysis/` by hand with `Rscript` (section 8) |
| *no … sections to check: the exclusion step left none* (04j), or *no … sections to composite* (04o) | Every section of that marker was proposed as having no tissue, or was excluded | Look at `reformatted/exclusion_candidates.csv` and the overviews. A whole marker with no tissue usually means a setting is wrong (the channels, or which plane is the marker, in Set up); fix it and run Prepare again. ROI annotation cannot be built until some sections are left. |
| A stage says *Off* | It is an optional step switched off for this study | **Turn on…** on its row, or Set up > **Optional steps** (section 4, *Optional steps*) |
| A stage says *Not used in this study* | The study has one marker, so the second marker's stages are left out | Nothing to do (section 4, *A study with one marker*) |
| 06b says the workbook header does not match | The sampling workbook's columns differ | Fix the workbook's column names to the ones it lists |
| *Read slide headers* (00) fails with *wrote no manifest: N slide file(s) could not be read* | A file name does not fit the naming rule, or a file is damaged or incomplete | The message names the files and what to do for each: rename the file (or fix the pattern on *Slide file names*), or copy it again |
| 05b or 05c prints *!! negative reagent controls: this study says 'unsure', and the signal screen … has N candidate section(s) not yet confirmed …* | The signal screen proposed sections you have not answered | It carries on. Answer them in Set up > Slides > **Negative reagent controls…**, then run the stage again |
| *Screen for negative reagent controls* says it was skipped | The study says *No*, or *Yes* with controls already confirmed | Nothing to do. To screen anyway, turn on **Screen anyway** in its Options |
| **Use the suggested multiplier…** is greyed out | No marker has a suggested k that differs from the one in force (the reason is shown beside the button) | Nothing to do, or read the **Negative reagent controls** sheet's *Cut check* block (section 8) |
| *Multiplier not changed: the cut check changed since it was shown - reopen the page* | The check was rebuilt (for example by the hourly refresh) after the panel showed it | The panel has read the check again; look at the new suggestion, then press the button again if you still want it |
| The **Negative reagent controls** sheet says *k for … changed since 06a ran … - rebuild results* | The multiplier was changed after the per-region dataset was built | Run *Build results* (or 06a and the spreadsheets) |
| *Autofluorescence flag* (06k) fails, saying how many control nuclei it had | No marker has 200 nuclei above the cut on its unstained (or no-primary) negative reagent controls | Not a fault: the study has too few control nuclei for the flag. The rest of the results are unaffected |
| *Per-nucleus shape and texture* (06l) finishes with *N sections not done* | Usually, those sections were measured before detection saved its nucleus outlines; the log names each section and why (outlines that no longer match the nucleus table or the regions, no regions placed) | For missing outlines, run *Renderings of cell detection* (06i) once, then 06l again (section 7); otherwise fix what the log names, then run 06l again |
| An af_flag row is blank with *06l features out of date - run 06l*, *control set changed - run 06k* or *flags older than the cut - run 06k* | Detection, the negative reagent controls or the positivity cut changed after the flag was made | Run what the note says: 06l and then 06k, or 06k alone; see *The af_flag sheet* in section 8 |
| **Run records not written** when you close the window | The drive the study is on is disconnected, so finished runs could not be recorded | Choose **Wait for the drive** and reconnect it; the records are written when it is back (*If the drive drops*, above) |

### Problem reports: telling the maintainer something went wrong

When a step crashes or hits a bug, or the app itself closes unexpectedly, the
app keeps a **problem report** on your computer. A button in the status bar
says *A problem report is ready: Review*; nothing pops up, and nothing
interrupts a run. **Help > Problem reports…** lists them.

- **What a report holds.** The app's version, your operating system, how much
  memory the computer has (roughly), which step failed, the error's type and
  the lines of the app's own code where it happened, and what *kind* of drive
  the slides and outputs are on (local, OneDrive, network, USB). It never
  holds file names, slide names, animal IDs, folder paths or your user name:
  the error message is reduced to its outline (names, numbers and paths
  become `<word>`, `<n>`, `<path>`), and a last check refuses any report that
  still contains something from your study. What you see in the window is
  exactly what would be sent.
- **Nothing is sent unless you choose.** Press **Send** on a report to send
  it to the app's maintainer, optionally with a short note (please leave out
  file names and animal IDs). **Save to file…** writes it for you to attach
  to an email instead, and **Delete** removes it. **Always send reports from
  this computer** (off unless you switch it on) sends reports made after you
  switched it on without asking: a failed step's report right after the step,
  a report of the app closing unexpectedly the next time it starts. A note,
  and a report you started yourself, are still only sent when you press Send.
  Send and the switch appear only in copies of the app that have a report
  service; otherwise use **Save to file…**.
- **Where it goes.** To a private list that only the maintainer can read.
  The service that carries it keeps no record of who sent it; its hosting
  provider keeps standard access logs (which include the sending address)
  for a short time.
- **Offline?** A report that could not go (offline, or the service busy)
  waits and is tried again the next time the app starts, up to five times;
  after that it stays for you to save to a file. Reports are kept for 30
  days, at most 20 at a time.
- **Your own words.** **Help > Send a problem report…** starts a report with
  just the computer's facts, for you to describe the problem in the note. If
  you close the window without sending it, it is deleted.

### Where to look for more detail

- The **(i)** button on any stage or setting.
- **The project wiki** on GitHub (**Help > Wiki**): short, question-led pages (Quick Start, Setting Up a Study, Prepare, Annotate, Measure, Results, Atlases, Troubleshooting, Glossary). It is written from `docs/wiki/` in the repository and kept in step with this guide.
- `docs/guides/pipeline-guide.md`: every stage explained in depth, with the reasoning behind it.
- `docs/setting-up-a-study.md`: settings, channels and the segmentation choices in detail.
- `docs/adding-your-own-atlas.md`: drawing an atlas's regions in Fiji and adding it.
- `LOGS.md`: the running record of what went wrong and how it was fixed.
- `docs/guides/ui-design-guide.md`: for people changing the software, how buttons, colours, names and shortcuts are chosen.

## 11. Glossary

| Term | Meaning |
| --- | --- |
| Abercrombie correction | Scales a count down to allow for nuclei cut across two neighbouring sections, using section thickness and measured nucleus size |
| Analysis set | The sections that can be measured, after exclusions and saturation set-asides |
| Artifact mask | Marks bubbles, clumps and fibres inside a section so they are not measured |
| Atlas plate | One labelled page of the brain atlas. Matching a section to a plate says how far along the brain it is. |
| Autofluorescence flag | Provisional, on request (06l then 06k): marks positive nuclei that look like the negative reagent controls' false positives, so the af_flag sheet can show the rate without them. No count changes. |
| Background disc | A circle you place on tissue with no real signal. It sets that section's positivity cut and measures the false-positive rate. |
| Blinding | No stage reads an animal's treatment group until Results, so no decision can be biased by it |
| Censored (clipped) pixel | A pixel where the camera hit its maximum, so its true brightness is unknown. Nuclei under one count as positive. |
| Channel | One colour recorded by the scanner, such as DAPI or a marker |
| Check pictures | The older per-region DAPI pictures from 05c's **Save check pictures**, in `qc/roi_detections/` |
| Corrected rate | The positive rate of a stained section with its no-primary negative reagent controls' false-positive rate taken out, on the **corrected_rate** sheet. Provisional, and a lower bound. |
| Counterstain (DAPI) | Stains every nucleus. Nuclei are found on it (except for PCNA, whose DAPI plane is unusable); it is not itself measured. |
| Annotation page | An interactive page where you make decisions; it saves as you go and hands decisions on with Export |
| Annotation | The hand work on each section: tidy it, assign an atlas plate, draw the ROIs. Called *curation* before this version; files in the study folder (the `curation` folder, `roi_curator.html`) still use the old name. |
| Atlas editor | The window behind **Correct atlas…** that fixes names and outlines on the study's copy of the atlas plates. Called the *Atlas curator* in earlier versions. |
| CZI | Zeiss's slide file: one slide, several sections, every channel and tile |
| Rendering of cell detection | A picture with every nucleus the detector found drawn over the marker, coloured by whether it counted as positive; one per region and background disc (drawn by 05c) and one per whole scene (06i) |
| Exclusion | A decision that a section should not be used. It is a flag, not a deletion. |
| False-positive rate | The share of background-disc nuclei above the positivity cut. On a negative reagent control, the share of its nuclei the rule calls positive. |
| Favourite | A section you want in the quantified subset or the Shotgun deck |
| Headless run | `python -m app --run prepare <study.json>` (or `measure`): a screen's Run all remaining without the window. `--stage <id>` runs one stage and `--list` lists them; `ihc` on the installed Windows app |
| Landmark | A matching pair of points on the section and the plate, showing how well they fit |
| Marker | The stain being measured, such as pERK or PCNA |
| Multiplier k | How far above a section's background a nucleus must be to count as positive: the cut is the background median plus k times its spread. 3 by default, per marker; changed in the app only with **Use the suggested multiplier…**, and to be settled before unblinding. |
| Multiplex, paired | Multiplex: one scan holds every marker. Paired: one scan per marker, of different sections. |
| One-marker study | A study with a single marker; the second marker's stages are left out as *Not used in this study* |
| Overview | A small picture of one section made once, so nothing reopens the large slide file to look at it |
| Plate set | A folder of atlas plates with the region outlines on them |
| Positivity cut | The marker brightness above which a nucleus counts as positive; set per section from its background discs |
| Project | One study in one file: settings, annotation page decisions and a record of each run |
| Negative reagent control | A slide or section stained without the primary antibody (secondary only), without the secondary antibody (primary only), with an isotype IgG, with a pre-adsorbed antibody, or unstained. Confirmed in Set up > Slides > **Negative reagent controls…**, kept out of the group comparisons and reported on its own. A background disc is not one. |
| Reformat | The standard picture of a section: cleaned, upright, centred and resized to 256 × 256 pixels |
| ROI (region) | A brain region you outlined on a section, measured as one area |
| Scene, section | Scene: one area the scanner was told to image; in practice one brain section. Section: one thin slice of tissue (14 µm, for example). |
| scene\_uid | The ID every table uses for a section, built from animal, slide and scene, for example `AN207_s10a_sc03` |
| Signal screen | Stage 01m, *Screen for negative reagent controls*: proposes sections that look like negative reagent controls for you to confirm or reject |
| Slide manifest | Set up > Slides > **Slide manifest…**: each animal's slides and files, checked against the sampling workbook |
| Stage | One step of the pipeline, with a number such as `04g` and a script in `scripts/` |
| StarDist | The published model that finds nuclei on DAPI, used without tuning |
| Tile | One camera frame; the scanner stitches many into a section |
| Tutorial | A guided walk through a whole study on the lab's demo study, started from Project or Help |
| Unblinding | Joining animals to their treatment groups, the first stage on the Results screen |
| Worklist | The order ROI annotation shows sections in, balanced across animals |
