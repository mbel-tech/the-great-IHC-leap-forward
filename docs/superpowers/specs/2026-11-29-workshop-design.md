# Workshop design: "From slide to spreadsheet" (90 minutes, hands-on)

Date: 29 November 2026. Status: proposed, awaiting approval.

Lines marked **(my call)** were decided by the author of this document, not by the workshop
owner, and are open to correction.

## Intent

A 90-minute workshop that teaches supervisors and collaborators to use The Great IHC Leap
Forward, simply. They are senior, know immunofluorescence and microscopy, have not seen the
app, and need two things from the session: enough trust in the method to rely on its numbers,
and enough practice to start a study on their own slides without help.

## What the owner decided

| Question | Answer |
| --- | --- |
| Audience | Supervisors and collaborators |
| Length | About 90 minutes, walkthrough included |
| Walkthrough | Everyone clicks along on their own laptop |
| Outcome | They can run their own study alone |
| Laptops | Their own (Windows and Apple Silicon Mac), app installed before the day |
| Species | Salmon, Vindas atlas (what the built-in tutorial uses) |
| Presentation | PowerPoint file (.pptx) |
| Language | English |
| Focus | The app's window only; nothing about the command line (said after approval) |
| Primer | A short opening on fluorescence, dyes and primary and secondary antibodies, which the presenter can skip (said after approval) |

## Goals

- Every participant finishes the built-in tutorial's path through all six screens on the demo
  study, including outlining regions on the two practice sections.
- Every participant can say what the app does in one sentence, where the human decisions sit,
  and why the result is blinded.
- Every participant leaves knowing exactly what to bring to start their own study and where
  to look when stuck (the (i) buttons, Help > User guide, Help > Wiki).

## Non-goals

- The command line, running from source, the technical guide.
- Advanced settings, instrument characterisation, reagent controls, Shotgun, own-atlas import.
  Each gets at most one line on a "there is more" slide.
- Teaching microscopy or neuroanatomy, or IHC beyond the optional three-slide primer.
- The R figures (switched off in the app for now).

## Anti-goals

- A lecture with a demo bolted on. If the slides run past 20 minutes, the workshop has failed
  its main purpose even if everything said was correct.
- Anyone spending the session fighting an installer. Install trouble is solved before the day
  or by pairing up, never in front of the room.
- Participants waiting on a progress bar. Slow stages use **Use ready-made results**.
- Overselling. The audience must hear plainly what the app does not do (atlas matching is
  always by hand; detection on a real study takes hours; R figures are off).

## Constraints

- 90 minutes, one presenter. **(my call)** Planned for up to about 12 participants; above
  that a second person who knows the app should walk the room.
- The demo pack holds unpublished sections and is not in the public download. It is shared
  privately, so the owner must supply the link and decide who may have it.
- Mixed Windows and Mac. On Mac the first launch needs **Open Anyway** in Privacy & Security.
- The app's wording is the workshop's wording: screen names, button names and stage names are
  used exactly as they appear on screen, so slides and handouts match what people see.
- Existing material is reused rather than rewritten: the 16 screenshots in
  `docs/guides/img/user-guide/`, the workflow figure, the quick-start table and the three
  rules from `docs/guides/user-guide.md`.

## Approaches considered

**A. Tutorial-led (chosen).** About 15 minutes of slides to build the picture and the trust,
then the built-in tutorial is the spine of the session: everyone clicks through it together
while the presenter leads on the projector, pausing at each screen for one "what just
happened and why" slide. A short closing part turns the demo into "your own study".
Trade-off: depends on installs working, which the pre-workshop email and a pairing fallback
cover. Chosen because the outcome is "run a study alone", the app already teaches itself step
by step, and senior people learn a tool by using it.

**B. Lecture, then lab.** About 40 minutes of slides explaining all six screens with
screenshots, then about 40 minutes of tutorial. Familiar and safe, but every screen is
explained twice, the curation practice (the one skill that needs practice) gets squeezed,
and it is the anti-goal above.

**C. Live demo on a real study, tutorial as homework.** The presenter runs their own data and
shows real results; participants do the tutorial later. The most convincing results, and no
install risk, but nobody has practised by the end, so it misses the stated outcome.

The owner handed over the how ("handle most of it"), so A is **(my call)**.

## The session, minute by minute

Working title **(my call)**: *From slide to spreadsheet: a hands-on introduction to The Great
IHC Leap Forward*.

| Time | Part | What happens | Slides |
| --- | --- | --- | --- |
| 0:00-0:05 | Arrive | Welcome, what we will do, check that the app opens and the tutorial starts on every laptop; pair up anyone it does not work for | 1-3 |
| 0:05-0:20 | The picture | The problem, what the app does, three rules, where you decide, the six screens | 4-10 |
| 0:20-0:28 | Hands-on 1: Project and Set up | Tutorial steps *Welcome* to *Markers and atlas* | 11-12 |
| 0:28-0:35 | Hands-on 2: Prepare | Steps *Prepare runs by itself* to *Look at the pictures*, with ready-made results | 13 |
| 0:35-0:57 | Hands-on 3: Curate | Steps *The ROI curator*, *Around the curator*, *Practise on two sections*; compare with the expert's outlines | 14-16 |
| 0:57-1:04 | Hands-on 4: Measure | Steps *Place the regions on the slide* to *Find and count nuclei*, with ready-made results | 17 |
| 1:04-1:12 | Hands-on 5: Results | Steps *Join the treatment groups*, *Build the tables*, *Done*; open the workbook | 18-19 |
| 1:12-1:22 | Your own study | What to bring, File > New project, how long a real study takes, where to get help | 20-23 |
| 1:22-1:30 | Questions | Questions, feedback form | 24 |

Hands-on totals 52 minutes, slides and talk 30, questions 8. Curate gets the largest block on
purpose: it is the only screen where the participant, not the program, does the work.

If time runs short, the cut order is: Measure's explanation slide (17), then the second
practice section in Curate, then slide 22. The Results block and "Your own study" are never
cut.

## Presentation outline (27 slides, .pptx, with speaker notes)

**Changed after approval.** The owner asked for an optional primer, so three slides were
added after slide 3 and every later slide moved down by three: 4 *Primer: what fluorescence
is*, 5 *Primer: stain and counterstain* (the marker through AB I and AB II against DAPI; study figures and antibody examples were cut at the owner's request),
6 *Primer: from dye to channel to count*. A fourth, *Primer: where the signal comes from* (a drawing of the same nuclei in the DAPI channel, the stain channel in red, and counted), was added later before it, making 28 slides. They are labelled optional and can be hidden. Used,
they take about five minutes, won back from "The picture" (12 minutes) and questions (6).
The numbers in the list below and in the timetable above are the original ones; the run
sheet in `docs/workshop/` carries the final numbering. The five-part journey is drawn in the
deck itself rather than taken from the technical workflow figure **(my call)**.

Part 1, arrive
1. **Title.** Name, logo, presenter, date.
2. **What you will be able to do in 90 minutes.** The three goals above, as three lines.
3. **Before we start.** Open the app, press *Start the tutorial*, stop at the first step. Raise
   a hand if it does not open. (Screenshot `12-tutorial.png`.)

Part 2, the picture
4. **The problem.** Hundreds of sections per study, far too many to measure by hand, and hand
   measurement is hard to keep blind and consistent.
5. **What it does, in one sentence.** From Zeiss CZI whole-slide scans to counts of
   marker-positive cells per brain region, per animal.
6. **The journey in five parts.** Read and check, standardise, curate, measure, unblind and
   report. (Workflow figure.)
7. **Three rules it never breaks.** The program proposes, you decide. Nothing is deleted.
   Blind until the end.
8. **Where you decide.** One stop that matters: the ROI curator. Everything else is a button.
9. **What it does not do.** Atlas matching is by hand. Detection takes hours on a real study.
   R figures are off for now. It fails honestly: a run that skipped work says so.
10. **Six screens, top to bottom.** The step list; *Next up* names the one thing to do now;
    press (i) when unsure. (Screenshots `10-step-list.png`, `01-project.png`.)

Part 3, hands-on (one slide per screen, shown while people click)
11. **Project.** What *Next up* and *Go* do.
12. **Set up.** What was read from the slide headers, the few cards you check, no red rows.
    (`02-setup-slides.png`.)
13. **Prepare.** *Run all remaining*; what the pictures are for; today we use ready-made
    results. (`05-prepare.png`.)
14. **Curate: the ROI curator.** Review, match the plate, draw the regions. (`06-curate.png`,
    `11-roi-curator.png`.)
15. **Your turn: two practice sections.** Outline, press *Done*, read the overlap with the
    expert's outlines, *Try again* or *Carry on*.
16. **Done means exported.** In the tutorial the button is *Done*; in your own study it is
    *Done: export and go to Measure*. The next stages only see curation after that export.
    **(my call)** The slide says both, because the tutorial text itself only says *Done*.
17. **Measure.** Regions go back onto the full-resolution scan; nuclei are found on DAPI; the
    marker is measured in each; stoppable and resumable. (`07-measure.png`, `14-overlay-crop.png`.)
18. **Results: unblinding.** The sampling workbook is checked, then *Unblind and run*. This is
    the first moment the program knows the groups. (`09-unblind-dialog.png`, `13-sheet-match.png`.)
19. **Results: the workbook.** `roi_dataset.xlsx`: what a row is, which columns to read first.
    (`08-results.png`.)

Part 4, your own study
20. **Does your study fit, and what to bring.** Fits as is: Zeiss CZI whole-slide scans,
    salmon (Vindas) or zebrafish (Wullimann). Other species need your own atlas first (one
    line, pointer to the wiki page). Then bring: a folder of CZI slides, an output folder
    with space, the section thickness, marker names, the sampling workbook. **(my call)** The
    fit check is here so nobody leaves planning a study the app cannot take yet.
21. **File > New project.** The four things it asks; the file-name guide if names need a rule.
22. **What a real study costs you.** Prepare runs by itself; curation is your time; detection
    runs for hours unattended; re-running is safe. The numbers (curation time per section,
    hours of detection, disk space) come from the owner's own study; until supplied the slide
    carries marked placeholders and no invented figures.
23. **When you are stuck.** (i) buttons, Help > User guide, Help > Wiki, Troubleshooting, who
    to ask. Three habits: press (i), always Export, re-running is safe.
24. **Questions, and the feedback form.**

Speaker notes on every slide give what to say in two or three sentences and, on hands-on
slides, which tutorial steps to lead and what commonly goes wrong.

## Materials

To be made:

| # | Item | Form | For |
| --- | --- | --- | --- |
| 1 | Slide deck, 24 slides with speaker notes | `docs/workshop/workshop-slides.pptx` | Projector |
| 2 | Pre-workshop email: what to install, where the demo pack is, a two-minute check ("open the app, press *Start the tutorial*, choose the demo pack `.zip`, see step 1"), who to write to if it fails | `docs/workshop/pre-workshop-email.md` | Sent one week before, reminder two days before |
| 3 | One-page cheat sheet: the six screens (what you do, done when), the three habits, where help is | `docs/workshop/cheat-sheet.pdf` (A4, printable) plus its source | One per participant |
| 4 | "Your first study" checklist: what to gather before File > New project, and the order of the first hour | `docs/workshop/first-study-checklist.pdf` plus its source | Take-home |
| 5 | Presenter run sheet: the timetable above, what to say at each handover, the cut order, the fallbacks below | `docs/workshop/run-sheet.md` | Presenter only |
| 6 | Feedback form: five questions (could you follow, what was unclear, what would stop you using it, pace, anything else) | `docs/workshop/feedback-form.md`, ready to paste into a form tool or print | End of session |

To be supplied by the owner (cannot be made here):

- The demo pack `.zip` and a private link to it; a decision on who may receive it.
- Date, room, number of participants, and whether a second helper is available.
- Real figures from the owner's study for slide 22 and the checklist: number of sections,
  curation time, detection time, output folder size.
- Which release participants install. The email's two-minute check only works if that
  release has the tutorial and reads the current demo pack; the repository's citation file
  says v2.3 (17 November 2026), and the owner confirms this on one clean laptop per platform
  before the email goes out.
- One timed run of the tutorial by someone new to the app, to confirm the Curate block fits
  22 minutes; if not, the session practises on one section and the second becomes homework.
- Two or three USB sticks holding both installers and the demo pack, for the day.
- A room with a projector and power at the seats; a spare laptop with the app if possible.
- Optionally an institute slide template; without one the deck uses the app's own colours
  (orange and blue, from the logo) **(my call)**.

Reused as they are: the Windows and Mac installers from the release page, the built-in
tutorial, `docs/guides/user-guide.md`, the wiki, the screenshots.

## Fallbacks (go in the run sheet)

- **App will not install or open on someone's laptop:** pair them with a neighbour; they
  drive for the Curate block so both get practice.
- **Demo pack missing on a laptop:** copy from a USB stick; the app accepts the `.zip` as is.
- **Presenter's app fails:** the hands-on slides carry the screenshots, so the session can be
  led from the deck while participants click.
- **A participant falls behind:** the tutorial's *Skip* and *Use ready-made results* bring
  them level at the next screen; nobody waits.
- **Room runs fast:** run nucleus detection for real on the demo instead of using ready-made
  results, or outline a third section.

## Left to the builder

- Slide design and layout, exact wording of slides and notes, within the outline above.
- Whether the handouts are typeset from Markdown or built another way, so long as the sources
  sit beside the PDFs and can be rebuilt.
- Presenter name, date, contact person and the pack link are marked placeholders in the
  deck and email until supplied.
- The logo and the workflow figure are converted from `app/assets` and
  `docs/guides/img/workflow.pdf` to images for the deck.
- Which crops of the existing screenshots to use; new screenshots only if an existing one
  does not show what the slide needs.

## Checks before it is called done

- Every button, screen and stage name in the deck and handouts matches the app's current
  wording (checked against `app/tutorial_steps.py` and `docs/guides/user-guide.md`).
- The tutorial step names in the timetable match `app/tutorial_steps.py`.
- The deck opens in PowerPoint without repair prompts, and every slide has speaker notes.
- The handouts each fit one A4 page.
- A dry run by the owner against the timetable; timings adjusted from it.
