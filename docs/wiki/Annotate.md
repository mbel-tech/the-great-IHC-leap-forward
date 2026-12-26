# Annotate: ROI annotation

Earlier versions called this step **Curate** and the page the **ROI curator**. Files in the study folder keep the old names (`curation`, `roi_curator.html`).

The Annotate screen shows one annotation page at a time. For most studies the only page you need is the **ROI annotation**: for each section you check it should be used, match it to an atlas plate, and draw the brain regions to measure, plus background discs for comparison.

Your work is saved into the project as you go, so closing the app loses nothing, but **only Export hands your decisions to Measure**. **Done: export and go to Measure**, in the bar above the page, exports for you and opens Measure. If a save fails, a red **NOT SAVED** line above the section says why until one succeeds. Two tabs of the same annotation page each save only the sections they changed; if both change the same section, the later save keeps it and the other tab says so.

The bar above the page also has **Reload** (after Prepare rebuilt its pictures) and **Own window** (a window of its own you can make full screen).

**How far annotation has got.** Once there is an export, the screen says so for each marker, for example *pERK annotation ● 17 of 24 sections annotated*; an excluded section counts as decided. In a paired study the second marker (PCNA) is annotated on its own, in the same page: choose it in the annotation page's *Marker* menu. Its sections are separate physical sections, so nothing decided for one marker reaches the other. **Annotate is done when every section of both markers is annotated or excluded.**

Below that, a **coverage** table for each marker shows how many annotated sections each animal (rows) has at each atlas plate (columns). A cell under the target is amber. The target is one section per animal and plate unless you change it on Set up's *Annotation* tab (see [Setting up a study](Setting-Up-a-Study#annotation)). It is a goal to annotate towards; nothing is held back below it.

![The Annotate screen: annotation progress and coverage for each marker, then ROI annotation inside the app](images/06-curate.png)

In every annotation page, **a dashed amber border is a proposal the program made; a solid red border is a decision a person made.**

## The page

- **Top bar.** *Animal* and *Marker* menus, **Filter** (*favourites only*, *difficult only*, *hide excluded*), counts, **Review**, **Export** (a menu with the exports folder, Export CSVs, Shotgun and By region) and the keyboard button with a **?** key cap, which lists every shortcut.
- **Tools panel (left).** Tiles with an icon, a name and a key cap, in cards in the order you work: *Slide* (rotate, cut, order), *Plate* (assign, interpolate), *Annotate* (Skip ROI, the *Show* row of layers, Guided, Move, Reshape, Background), *Undo action*, and **Extra commands** at the foot (ROIs…, Add ROI, Outline, Landmarks).
- **Coach line.** Names the tool you are in and says what a click will do.
- **Two panes.** The section on the left, the atlas plate on the right.
- **This section panel (right).** Favourite, Hard, No ROI and Exclude for the open section, then cards for progress, landmarks, regions and background discs. Each panel, the strip and the plate slider can be hidden from its header and brought back.
- **Section strip (bottom).** Every section, grouped by animal. Purple border: registered. Blue: plate assigned only. Gold edge: favourite. Dashed orange outline: hard to attribute. Red and greyed: excluded. Faded: no ROI.

![ROI annotation: top bar, tool rail, coach line, section and plate panes, info cards and the section strip](images/11-roi-curator.png)

**The first time you open it**, a pop-up asks which regions you will draw. The choice applies to the whole study; press **o** to change it. Chosen regions are numbered on the plate in the order you picked them.

## For each section

1. **Find the plate.** Use ← and → until the plate matches the section, then press **a** (*Assign plate*). The plate stays put when you move to the next section with ↓. If it is already the right one, just carry on: drawing a region, placing a landmark or pressing **No ROI here** records that plate for the section.
2. **Draw each region.** With **Guided** on (**g**), the cursor walks through your regions in order. Click the region's corners on the section, or press and drag to trace it freehand, and close the outline with **Enter**, a double-click, a click on the first corner, or by ending the trace at the start. The region being drawn is bright green on both panes. Press **s** to skip a region that is not on this section.
3. **Place background discs (d).** Put at least one disc on tissue with no real signal. It sets the positivity cut for this section. **A section without a background disc cannot be used for positivity.**
4. **Optional: landmarks.** With Guided off, click a point on the section, then the matching point on the plate. They record how well the plate fits.
5. **Mark the section if needed:** **f** favourite, **q** *Hard to attribute* (you were unsure which plate or region it is; a flag only, exported in the `difficult` column of `roi_plates.csv`), **No ROI here** (fine, but nothing to measure), or **x** exclude.

**Editing.** Drag a corner to move it, click an edge to add one, press Delete over a corner to remove it. **z** undoes the last corner or region, **u** is the general undo. **Move** (**m**) drags a placed region or disc; **Reshape** (**e**) changes the outline only: drag along a border, starting and ending on it, to redraw that part (**Tab** right after swaps the side replaced).

**Zoom and pan.** Scroll to zoom, drag with the middle or right button to pan, **0** fits the section. Zoom shows the scan's real pixels and never changes what is saved.

**Rotate** turns the view of a section that is not upright: press it and drag. It changes the view and how your clicks are read, not the saved coordinates. **Reset tilt** (**r**) restores it. Mirroring is not possible.

**ADD ROI** draws a region the plate has no outline for.

## Review: bringing sections back

**Review** shows every scanned section and what happened to it, including those set aside automatically. **Reinstate** puts an excluded section back; **Reject mask** discards an artifact mask that covered real tissue. **Clear** takes back the Review decision only. Keys: ↑ ↓ move, **d** DAPI, **k** marker, **v** artifact mask, **c** censored pixels, **f** full screen, **u** undo the last change to the section shown.

## Export

Export writes three files to your exports folder, which Measure reads: `roi_plates.csv` (plate and status per section), `roi_landmarks.csv` and `roi_regions.csv` (every region and background disc). It includes every section you have annotated, also those not in the current build of the page, and says how many came from outside it (one the reformat has set aside goes out marked *not carried*, so Measure leaves it out; it is not recorded as your exclusion); an annotated section it cannot write correctly is named in red and left out until the page is rebuilt with it. In a browser without a chosen folder the three files download a moment apart, and the Export menu lists each as a link to download again if the browser refused one.

Review's own export (`section_review_<date>.csv`) is applied by the next reformat run with overrides, which takes the newest one it finds in the exports folder, in `reformatted/` or, for this study's sections, in your downloads folder.

An outline may not cross itself: one that would is not closed, and a corner dragged across another edge springs back, with a red line saying why. A region from earlier work that crosses itself is named in red when its section is opened; redraw it, or ROI placement in Measure fails.

**Shotgun** and **By region** build a PowerPoint deck of your favourites, split by treatment group. They are the only annotation page buttons that read the groups, and are off unless the study lists them. When they are off, a short reason sits beside them: *off: no treatment groups loaded* (choose them with **Shotgun groups…** in Set up, then press **Build page**), *off: not used in this study* (that was the answer given in Set up; **Shotgun groups…** changes it), or *off: page opened from disk* (open the annotation page from the app, or run `serve_curators.bat`). *building...* means a deck is being made. The full reason is in the Export menu. Two groups split each slide in half; three or more get one panel each with fewer sections across. See [Troubleshooting](Troubleshooting) for each reason.

**"N section(s) need their plate re-confirming"** above the panes means the plate recorded for those sections cannot be checked against the atlas now loaded. Their landmarks are left out of the fit until you confirm them; drawn regions are not affected. Select each section, check the plate shown, and press **a** (*Assign plate*).

## Things worth knowing

- Vd, Vv and POA cannot be told apart without a section's exact level, so the annotation page shows them as one gold group and the export marks them `region_ambiguous`.
- In the salmon atlas, 31 of 64 plates carry regions. A section matched to any other plate has nothing to draw.
- **Atlas plate boxes** (salmon only, when rebuilding the plates): draw one box around each brain section on each atlas figure, Export, then press **Continue Prepare**.

## Annotating in a web browser

The annotation pages also work in an ordinary browser (run `serve_curators.bat`). Work done there lives in that browser only. Bring it in with **Bring in browser exports** on the Annotate screen, or **Tools > Migrate browser annotations**. Bringing in exports never loses annotation: sections the export does not include keep what the app already had, and the previous state is kept as a dated backup in the study's `curation` folder.

Next: [Measure](Measure).
