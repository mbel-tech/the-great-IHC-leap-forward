# Workshop materials

A 90-minute hands-on workshop that teaches newcomers to use the app, built around the app's
own tutorial. The design is in
[`docs/superpowers/specs/2026-11-29-workshop-design.md`](../superpowers/specs/2026-11-29-workshop-design.md).
Everything here is about the app's window; the command line is not covered.

| File | What it is | For |
| --- | --- | --- |
| `workshop-slides.pptx` | The deck: 28 slides with speaker notes. Slides 4-7 are an optional primer on fluorescence, stain and counterstain. | Projector |
| `pre-workshop-email.md` | Install steps, the demo pack link and a two-minute check, plus a reminder | Send a week before |
| `cheat-sheet.pdf` | One page: the six screens, three habits, where help is | One per participant |
| `first-study-checklist.pdf` | One page: does your study fit, what to gather, the first hour | Take-home |
| `run-sheet.md` | Timetable, what to say, what to do when something goes wrong | Presenter only |
| `feedback-form.md` | Five questions | End of the session |

## Before the day: fill in the placeholders

Everything written `[in square brackets]` is yours to fill in.

| Where | Placeholder |
| --- | --- |
| Deck, slide 1 | Presenter name, date, room |
| Deck, slide 24 | Disk space |
| Deck, slide 26 | Hours for Prepare and Measure, minutes per section for Curate, disk space, and which study and computer the figures come from |
| Deck, slide 27 | Contact name and email |
| Deck, slide 28 | Where the feedback form is |
| Email | Date, time, room, the private link to the demo pack, your email and name |
| Cheat sheet | Contact name and email |
| Checklist | Contact name and email, disk space, the three time figures |
| Feedback form | Date |

The deck can be edited directly in PowerPoint. To change the handouts, edit the `.html` file
and print it again.

## Rebuilding

```bash
pip install python-pptx Pillow
python docs/workshop/build_deck.py
```

The slide text is in `build_deck.py` (`SLIDES`), and the screenshots are read from
`docs/guides/img/user-guide/`, so retaking the user guide's screenshots and rebuilding
updates the deck too. Rebuilding overwrites `workshop-slides.pptx`, so either fill the
placeholders in `build_deck.py`, or rebuild first and edit in PowerPoint afterwards.

```bash
node docs/workshop/build_handouts.js
```

This needs Playwright with Chromium. Without it, open `cheat-sheet.html` or
`first-study-checklist.html` in a browser and print to PDF; the pages are set up for A4.

`tests/test_workshop_materials.py` fails when a tutorial step named in the deck or the run
sheet no longer exists in `app/tutorial_steps.py`, so the workshop is never taught from
slides that do not match the screen.

## What is not here

The demo pack holds unpublished sections and is shared privately, not in this repository.

The orange highlight boxes on the screenshots are placed by pixel position (`marks` in
`build_deck.py`). After retaking a screenshot, rebuild and check each box still sits on its
button.
