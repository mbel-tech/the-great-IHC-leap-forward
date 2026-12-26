# Setting up a study

Set up is where you describe the study once: where the slides are, how their files are named, how they were imaged, which atlas to use and how nuclei are counted. On a new study, do the tabs left to right. You can come back any time; stages read the new value the next time they run.

Only what the slide files cannot tell the app is shown at first: the folders, the file names, the section thickness and markers, and the atlas. The pixel size, the file-name rule and the channels are read from the slides and already filled in. Tick **Show advanced settings** at the top of Set up to see and change them; it also brings in the *Pictures*, *Annotation* and *Nucleus detection* tabs. A required setting that is still empty is always shown.

Every field has a short hint, an **(i)** with the full reasoning and which stages read it, and a **↺** button that puts it back to its default. Changes are kept when you press **Apply** on that card, and saved automatically before any stage runs.

> **New or existing study?** Use **File > New project** for a new one. It reads the slides straight away, asks what each marker is, and asks **Negative reagent controls in this folder?** and **How does your lab mark negative reagent controls in file names?** (see [Negative reagent controls](Reagent-Controls)); the sampling workbook and a name can be left for later. To continue one, use **File > Open project** or **Tools > Switch study**.

## Slides

1. Press **Choose folder…** and pick the folder with your `.czi` files, or **Choose files…** to pick some of them.
2. Read the table. It shows what the app read from each file name: animal, slide and replicate.
3. **Fix every red row before you go on.** A red row is a file whose name does not fit the naming pattern. No stage can use it, and *Read slide headers* (00) stops on it, naming the file, until it is renamed or left out. Fix the pattern on the *Slide file names* card, or rename the file.
4. Press **Use these slides**.

![The Slides tab: one file whose name does not fit the pattern is shown in red; no stage can use it](images/02-setup-slides.png)

**Sampling sheet** names the workbook Results will read to unblind: an `.xlsx`, `.csv` or `.tsv` file. Leave it empty to use the one in the slide folder. **Paste from clipboard** takes the sheet copied from Excel (header row included), saves it in the study folder as `sampling sheet (pasted).tsv` and chooses it. **Check workbook** tries the join now, without unblinding anything: it matches the workbook against the study's animals and slides, writes nothing, and reports how many it matched to a group, any animal with no row and any blank group. Use it early, so a mismatch is fixed before the measuring is done.

**Negative reagent controls…** is where you say which slides or sections are negative reagent controls (stained without the primary antibody, with an isotype IgG or a pre-adsorbed antibody, or unstained): confirm the names the app found, add any it missed, choose **Change pairing…** if needed, and press **Save**. Save then lists the stages to run again. See [Negative reagent controls](Reagent-Controls).

**Slide manifest…** lists every animal in the slides folder: how many slides it has (`10a` and `10b` are one slide in two files) and how many files, which files, and its treatment from the workbook. It checks the folder against the workbook both ways: an animal in the workbook with no slides, and an animal with slides but no workbook row; it also flags an animal on two or more workbook rows, and two animals sharing one row. It also flags an animal with fewer slides, or fewer files, than most animals in the study, which is usually a slide that was not scanned or not copied. File names the naming rule cannot read are listed underneath. **Save as CSV** writes the table to `manifest/slide_manifest.csv` in the output folder; nothing is written otherwise. This window, and the CSV, show each animal's treatment, so someone who must stay blind while annotating should not open it; the CSV is not carried in a study bundle.

**Match the sheet…** opens the workbook's first rows with a menu above each column: **Animal ID** (the one column that names the animal), **Treatment** (the column, or several, holding what you want to compare; several make one group, such as `exercise · 1`), **Keep** (carried into the results at Unblind) or **Ignore**. As you choose, it compares the ID column with the animals in the slide file names: how many have a row, which slides have none (Unblind stops on these), IDs written on two rows, and one row that two animals match (by number, `1` is both `AN1` and `AN01`); Save waits until the sheet is fixed. IDs match by name, or by number when no name matches, so `14` in the sheet is `AN14`; only a cell holding one number is read as a number. An animal whose treatment cell is blank gets no group unless you add a rule, such as "when 'Tank' is 21, 22, 'treatment' is exercise", and Unblind stops on it while any other animal has a group. **Save** keeps the choice in the study, and the Shotgun groups window (below) opens next; Check workbook, Shotgun groups and Unblind all use the choice, Unblind only when it runs. A study that has not made a choice is asked to make one before the sheet is read.

![Match the sheet: a menu above each column of the workbook, and a check of how many animals have a row](images/13-sheet-match.png)

**Shotgun groups…** asks which treatment groups the ROI annotation page's Shotgun deck puts side by side, or whether the study uses Shotgun at all. The same window opens by itself as soon as the sheet is matched, and once when a study made before it existed is opened, and it cannot be closed without an answer. Choose the treatment column to compare by (a sheet with two treatment columns has one group per combination; the deck compares by one column at a time) and tick the groups to show, left to right. Two groups split each slide in half; three or more get one panel each with fewer sections across, and the window warns that the layout may look cramped. **I am not using Shotgun** loads nothing and keeps the study blind. Choosing groups reads the same workbook the same way as Unblind and keeps them in the study: the deck's own choice in `shotgun` and each animal's treatment group in `groups.order` and `groups.by_animal`. Press **Build page** on the ROI annotation page afterwards to turn Shotgun on. The deck shows the groups by design, and once they are loaded the spreadsheets' treatment column shows them too, before Unblind. **Slide manifest…** reads the workbook itself and shows each animal's treatment whether or not the groups are loaded. Nothing else does: the annotation page's sections, plates and ROIs, every count and threshold, and Set up itself (which shows only how many animals each group has) stay keyed by animal, and 05c uses the groups only for the order it measures sections in. Results are still joined to the groups at Unblind, but the study counts as unblinded from here on, so a positivity cut changed afterwards has to be confirmed as such. **Remove the groups** makes the study blind again and turns Shotgun off. A copy shared as blinded never carries the groups; whoever opens it is asked for them.

![The Shotgun groups window: the treatment column to compare by, the groups left to right, and the two answers](images/16-shotgun-groups.png)

Choosing a folder only records where the slides are; nothing is moved or copied. Picking files from one folder records a list, which costs no space. If the files are spread over several folders, the app offers to link or copy them and shows the size first.

## Study and folders

| Setting | What to put |
| --- | --- |
| Study name | A short name, shown in the study picker |
| Slides folder | The folder with the `.czi` files. Usually set for you by the Slides tab. |
| Analysis output | Where every result is written. Needs plenty of space. |
| Curator exports | Where ROI annotation saves its exports. Leave empty to use `<output>/exports`. |
| Negative reagent controls in this study | Your answer to New study's question (**no**, **yes** or **unsure**), under **Show advanced settings**. It only records the answer; **unsure**, or **yes** with none confirmed, makes the signal screen (01m) run. |

## Slide file names

The app reads which animal and slide each file is from its name, and builds the section ID (`scene_uid`, for example `AN207_s10a_sc03`) that every later table joins on.

- **Filename pattern.** Usually filled in for you from the slides. To set it yourself press **Set up from an example…** and type or pick one of your file names. The app shows its reading, for example *animal AN41 · slide 2 · replicate b*; to change it, press **Animal ID**, **Slide number** or **Replicate letter** and click that piece of the name. It then checks the pattern against every file, tries the usual causes for any that do not fit (upper/lower case, a different ending, a missing replicate letter, other separators) and lists what it changed. On the card the rule is shown as the reading of the example; tick **Show advanced settings** to see the pattern itself.
- **Case-insensitive names.** On by default; leave it on.

Animal is required; slide and replicate are optional. An animal ID cannot contain an underscore.

## Microscope and channels

| Setting | What it means | Example value |
| --- | --- | --- |
| Pixel size (µm) | Camera pixel size at the objective used | 0.65 |
| Section thickness (µm) | Used for the Abercrombie correction | 14 |
| Overview resolution (µm per px) | Size of the small per-section pictures | 5.2 (default) |
| Acquisition layout | **multiplex**: one scan holds every marker. **paired**: one scan per marker, each with its own counterstain. | paired |
| DAPI index, Marker index | Which channel in the CZI file is which | 0 and 1 |

Without **Show advanced settings** this card shows only the section thickness, **Channels and markers…** and, in a paired study, **Find nuclei**; the rest are read from the slides.

**Channels and markers…** opens a table of channels. **Detect from a CZI file…** reads each channel's dye and colour from a real slide. The file knows the dye, not the antibody, so you type the marker name yourself. A marker's name becomes part of folder and file names, so the app asks before you rename one.

**Find nuclei** (paired studies) has one row per marker. Leave it on *On the counterstain (DAPI)* unless a marker's scan has no usable DAPI. Then choose *On this marker's own channel*, and only for a marker whose signal is in the nucleus. A typical case is PCNA when the DAPI plane is noise at full resolution. For such a marker only the positive density is reported; see [Measure](Measure#pcna-counted-on-its-own-channel).

![Microscope and channels, with Find nuclei set to the marker's own channel for AF488 (PCNA)](images/03-setup-microscope.png)

**Multiplex studies.** When every marker is a channel of the same scan, the table has one row per channel: its **Name** (the antibody, which becomes folder and file names and the marker column in every output), its **Role** (*nuclear* for the counterstain, *marker*, *registration*, or *ignore*), the **CZI channel name** and **Plane** in the file, and where its nuclei are found. The line under the table says whether the pipeline accepts it. Each marker keeps the name you gave it in the slide list and the ROI queue.

![Channels and markers in a multiplex study: DAPI as the counterstain, pERK and PCNA as markers, one channel ignored](images/15-multiplex-channels.png)

**One marker.** List only that marker. Stages for a second marker then say *Not used in this study*, as do second passes that would repeat the first marker's work; Run all remaining skips them and every screen counts as done without them.

## Pictures

An advanced tab: tick **Show advanced settings** to see it.

**Annotation pictures** set how sharp the pictures in ROI annotation are. *Annotation images from* **czi** (default) draws them from the original 16-bit scan at 2.6 µm per pixel (1.3 is the finest allowed). **overview** gives the older, softer pictures. Measurement always reads the scan's own pixels, whatever you set here. A change only affects pictures made afterwards.

**Scene pictures** are optional pictures of every whole scene, for looking at only. Set the folder, resolution (0.65 to 2.6 µm per pixel) and brightness (*Same for all*, so brightness compares, or *Per scene*). Nothing here changes a measurement.

![The Pictures card, with its Annotation pictures and Scene pictures parts](images/04-setup-pictures.png)

## Atlas

Choose **salmon** (default), **wullimann1996** (zebrafish), or one you added. **Add atlas from Fiji…** adds your own. See [Atlases](Atlases).

## Annotation

An advanced tab. *Target sections per animal and level* sets the target the Annotate screen's coverage table counts towards: one section per animal and atlas plate unless you change it. It is a goal to annotate towards; nothing is held back below it. See [Annotate](Annotate).

## Nucleus detection

An advanced tab.

| Setting | Default | Change it when |
| --- | --- | --- |
| Nucleus diameter (µm) | 7 | Your nuclei are clearly larger or smaller |
| Abercrombie correction | On | Leave on. It corrects for nuclei cut across two sections. |
| Threshold settings | 3 and 5 µm² | Only for markers counted on their own channel; see the (i) |
| Negative reagent control false-positive target | 0.01 | Only with no-primary negative reagent controls: the share of control nuclei the cut may call positive. The k check suggests the smallest multiplier that meets it; it never changes a cut by itself. |
| Negative reagent control minimum nuclei | 50 | Only with negative reagent controls. With fewer control nuclei, a false-positive rate is left blank, never 0, and no multiplier is suggested. |

Below the settings the card shows each marker's positivity cut multiplier k, read-only (3 by default). It is changed only with **Use the suggested multiplier…** on Results; see [Results](Results#should-i-use-the-suggested-multiplier).

## You are done when

The Slides tab has no red rows and the step list says every card is applied. Then go to [Prepare](Prepare).
