# Handoff: workshop deck for The Great IHC Leap Forward

Written 1 December 2026, at the end of the session that built the deck. For whoever (person
or Claude session) edits the PowerPoint next.

## The one rule

**The file to edit is `C:\Users\marti\Downloads\IHC_software_workshop-slides.pptx`.** Edit
that file directly, in place. Do not regenerate the deck from `build_deck.py`: that would
overwrite anything changed by hand in PowerPoint.

Before the first edit, open the file and compare it with the slide list below. It started as
the deck this session sent (28 slides, built from commit `c7a50a8`) and was renamed; the owner
may have changed it in PowerPoint since. Trust the file, not this list.

## What the deck is for

A 90-minute hands-on workshop teaching supervisors and collaborators to use the app. About
15 minutes of slides, then everyone follows the app's built-in 18-step tutorial on their own
laptop while the presenter leads on the projector, then 10 minutes on starting their own
study. Salmon, Vindas atlas. English.

## What the owner asked for (keep to these)

- **The app's window only.** Nothing about the command line.
- **Very little text on slides.** Short bullets, mostly under eight words. Prefer screenshots
  and drawings. Detail goes in the speaker notes, not on the slide.
- **No study figures** such as numbers of sections, files or animals.
- **No antibody detail** such as host species or product names. The primer contrasts the
  stain (primary antibody AB I, secondary AB II carrying the dye) with the counterstain (DAPI).
- **Stain is red, DAPI is blue**, everywhere in the primer.
- **The primer (slides 4-7) is optional.** The presenter hides those slides if not needed.
- App wording exactly as on screen: Project, Set up, Prepare, Curate, Measure, Results,
  **Run all remaining**, **Next up**, **Go**, **Build page**, **Guided**, **Unblind and run**,
  **Done: export and go to Measure**.

## The slides as last built

| # | Title | What is on it |
| --- | --- | --- |
| 1 | From slide to spreadsheet | Title, logo. Placeholders: presenter, date, room |
| 2 | What you will be able to do in 90 minutes | Three goal cards, timeline of the 90 minutes |
| 3 | Before we start | Three steps, tutorial screenshot with two highlights |
| 4 | Primer: what fluorescence is | Light in, dye, light out, camera; the three dyes |
| 5 | Primer: stain and counterstain | Protein ← AB I ← AB II + dye, against DNA ← DAPI |
| 6 | Primer: where the signal comes from | Eight drawn nuclei: DAPI channel, stain channel, counted (3 of 8) |
| 7 | Primer: from dye to channel to count | Zoomed channel table, "the marker" and "the dye" labelled |
| 8 | The problem | Wall of drawn section tiles, three reasons |
| 9 | What it does, in one sentence | In (CZI scans) → out (counts per region per animal) |
| 10 | The journey in five parts | Five cards, Curate in orange, "Blinding ends here" line |
| 11 | Three rules it never breaks | Three cards |
| 12 | Where you decide | ROI curator screenshot, panes highlighted |
| 13 | What it does not do | Four cards |
| 14 | Six screens, top to bottom | Step-list strip, Project screenshot, Next up highlighted |
| 15 | Project: where the study stands | Tutorial steps 1-2 |
| 16 | Set up: telling the app about your slides | Steps 3-5 |
| 17 | Prepare: the automatic part | Steps 6-9 |
| 18 | Curate: the ROI curator | Steps 10-11 |
| 19 | Your turn: two practice sections | Step 12, four-step flow |
| 20 | Done means exported | Two button pictures, Curate screenshot |
| 21 | Measure: counting nuclei in your regions | Steps 13-15, detection-overlay inset |
| 22 | Results: unblinding | Step 16, Join the experiment row, then the unblind box |
| 23 | Results: the workbook | Steps 17-18, Spreadsheets block, the two workbooks |
| 24 | Does your study fit, and what to bring | Fit check, five things to bring. Placeholder: disk space |
| 25 | File > New project asks for very little | Four numbered cards |
| 26 | What a real study costs you | Four big figures, all placeholders |
| 27 | When you are stuck | Three habits, four places to look. Placeholder: contact |
| 28 | Questions | Placeholder: feedback form |

Every slide has speaker notes. Slides 15-18 and 21 share one layout: tutorial step numbers on
the left (matching the app's panel), "What to notice", a "Done when" box, screenshot on the
right.

## How the file is put together

- 16:9, 13.333 × 7.5 inches. Calibri throughout.
- Colours: navy `1E2255` (titles), indigo `4F58C8` (numbered circles), orange `E8590C`
  (accent, highlights), red `D62839` (stain), DAPI blue `3B6FE0`, card tint `EEF0FB`, warm
  callout `FDEEE5`, dark panel `0B0E1A`.
- Each content slide: a small orange section label top left (with the time on hands-on
  slides), a 36 pt bold title, the slide number bottom right as text ("n / 28").
- **Slide numbers are typed text, not fields.** Adding, deleting or moving a slide means
  fixing the "n / 28" on every slide after it, and the total on all of them.
- **Orange highlight boxes are separate shapes** named "Highlight", drawn over the
  screenshots. Moving or replacing a screenshot means moving its highlights too.
- Some screenshots are cropped inside PowerPoint (slides 7, 22, 23); the full image is still
  in the file. Use Picture Format > Crop to change the visible part.
- Everything else is ordinary shapes and text boxes, editable in PowerPoint.

## Still to fill in before the day

Text in `[square brackets]`: presenter, date and room (slide 1); disk space (slide 24); hours
for Prepare and Measure, minutes per section for Curate, disk space, and which study and
computer the figures come from (slide 26); contact name and email (slide 27); where the
feedback form is (slide 28).

## Known weak spots

- Screenshot text is still small from the back of a room; the highlights help but do not fix
  it. More zoomed crops would.
- Slide 25 (New project) has no screenshot because none exists in the user guide.
- Slide 8's section tiles are a drawing, not a real section image.
- Nobody has timed the tutorial's curation practice on newcomers; the plan allows 15 minutes.
- The deck was checked in LibreOffice only, never opened in PowerPoint by the builder.

## Where the rest is

- Repository `mbel-tech/the-great-IHC-leap-forward`, branch
  `fatina-del-codice/peaceful-hawking-p6h2hy`, folder `docs/workshop/`: the generator
  (`build_deck.py`), the cheat sheet and first-study checklist (HTML and PDF), the
  pre-workshop email, the presenter run sheet, the feedback form, a README. Not merged: the
  pull request (#154) was closed at the owner's request.
- The run sheet and README quote slide numbers. If the deck's numbering changes, they go
  stale; the owner has not asked for them to be kept in step.
- Screenshots came from `docs/guides/img/user-guide/` in that repository.
- The design, with the audience and timetable, is
  `docs/superpowers/specs/2026-11-29-workshop-design.md` on the same branch.

## Editing from a Claude session

The file is on the owner's Windows laptop. A cloud session could not reach it: the
`Downloads` folder is in the laptop's Remote Control list but is not offered to cloud
sessions. Either start the session on the laptop, opened on `Downloads`, or have the owner
upload the file and send the edited copy back under the same name.

After any edit, render the changed slides to images and look at them before saying it is
done; text overflow and misplaced highlights do not show up any other way.
