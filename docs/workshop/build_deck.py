"""Build the workshop deck (workshop-slides.pptx) from the content below.

    pip install python-pptx Pillow
    python docs/workshop/build_deck.py

Everything a slide says is in SLIDES, in order: edit the text there and rebuild.
Screenshots are read from docs/guides/img/user-guide/, so retaking the user
guide's screenshots and rebuilding brings the deck up to date too.

Text in [square brackets] is a placeholder to fill in before the day; the
README beside this file lists them all.

tests/test_workshop_materials.py checks that the tutorial step names used here
are still the ones in app/tutorial_steps.py.
"""

import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SHOTS = os.path.join(HERE, "..", "guides", "img", "user-guide")
LOGO = os.path.join(HERE, "img", "logo.png")
OUT = os.path.join(HERE, "workshop-slides.pptx")

# Colours, from the logo's two koi and the app's own blue and orange.
NAVY = "1E2255"
INDIGO = "4F58C8"
ORANGE = "E8590C"
INK = "22253A"
MUTE = "6B7080"
TINT = "EEF0FB"
WARM = "FDEEE5"
WHITE = "FFFFFF"
LINE = "C9CCDA"

FONT = "Calibri"
W, H = 13.333, 7.5          # inches, 16:9
MX = 0.6                    # side margin
TOP = 1.75                  # where content starts under the title

# --------------------------------------------------------------------------
# Content
# --------------------------------------------------------------------------

SLIDES = [
    dict(
        kind="title",
        title="From slide to spreadsheet",
        sub="A hands-on introduction to The Great IHC Leap Forward",
        meta="[Presenter name]  ·  [Date]  ·  [Room]",
        notes="Welcome everyone as they arrive and ask them to open their laptop and "
              "start the app straight away. Say in one line what the session is: "
              "fifteen minutes of picture, then most of the time with their hands on "
              "the app, then how to start their own study.",
    ),
    dict(
        kind="goals", section="Welcome",
        title="What you will be able to do in 90 minutes",
        cards=[("Run a whole study", "Slide files to a results workbook."),
               ("Explain it", "What it does, and why it is blind."),
               ("Start your own", "What to bring and what to press.")],
        timeline=[("Arrive", 5), ("The picture", 15), ("Hands-on", 52),
                  ("Your own study", 10), ("Questions", 8)],
        notes="Three promises, and the shape of the ninety minutes. Point at the "
              "long orange block: more than half of the session is them using the "
              "app, not me talking. Questions are welcome at any time during the "
              "hands-on part.",
    ),
    dict(
        kind="shot", section="Welcome",
        title="Before we start",
        numbered=["Open the app.",
                  "Press **Start the tutorial**.",
                  "Choose the demo pack `.zip`."],
        callout="Not opening? Raise a hand.",
        shot="12-tutorial.png",
        marks=[(256, 600, 456, 641), (1400, 24, 1672, 840)],
        notes="Walk the room while people do this. Anyone whose app does not open, "
              "or who has no demo pack, pairs up with a neighbour now; do not debug "
              "an installer in front of the room. The demo pack is on the USB "
              "sticks. Everyone should see the tutorial panel on the right with "
              "'1 of 18, Welcome'."
              " The tutorial is also under Help > Tutorial. If the app asks for the demo study, they choose the zip as it is, without unzipping, and stop at step 1, Welcome.",
    ),
    dict(
        kind="fluor", section="Optional primer · skip if not needed",
        title="Primer: what fluorescence is",
        chain=[("Light in", "One colour shines on the section."),
               ("Dye", "The dye absorbs it."),
               ("Light out", "A redder colour comes back."),
               ("Camera", "A filter passes only that colour.")],
        dyes=[("DAPI", "violet in, blue out", "3B6FE0"),
              ("AF488", "blue in, green out", "2E9E4F"),
              ("AF568", "yellow-green in, red out", "D62839")],
        line="One dye, one picture: a **channel**.",
        notes="Optional: skip this and the next two slides if the room knows "
              "immunofluorescence. Fluorescence in one breath: light of one "
              "colour goes in, the dye absorbs it and gives back light of "
              "another, redder colour, and a filter in front of the camera lets "
              "only that through. Because each dye has its own pair of colours, "
              "several can sit in the same section and be photographed "
              "separately.",
    ),
    dict(
        kind="stain", section="Optional primer · skip if not needed",
        title="Primer: stain and counterstain",
        sides=[dict(tag="The stain (your marker)", fill="FDEEE5",
                    chain=[("Protein", "EEF0FB", "1E2255"),
                           ("AB I", "4F58C8", "FFFFFF"),
                           ("AB II + dye", "D62839", "FFFFFF")],
                    points=["**AB I** finds the protein.",
                            "**AB II** finds AB I and carries the dye.",
                            "Only cells with the protein light up."],
                    answers="Which cells?"),
               dict(tag="The counterstain (DAPI)", fill="EEF0FB",
                    chain=[("DNA", "FFFFFF", "1E2255"),
                           ("DAPI", "3B6FE0", "FFFFFF")],
                    points=["Binds DNA by itself. No antibody.",
                            "Every nucleus lights up."],
                    answers="Where are the cells?")],
        line="Nuclei are found on the counterstain; the stain is measured "
             "inside each.",
        notes="Optional. Two different jobs. The stain is your marker: a primary "
              "antibody finds the protein, a secondary antibody finds the primary "
              "and brings the dye, so only cells with the protein light up. The "
              "counterstain, DAPI, needs no antibody: it binds DNA, so every "
              "nucleus lights up. That is why the app can count all the cells on "
              "DAPI and then ask, for each one, whether the marker is there.",
    ),
    dict(
        kind="signal", section="Optional primer · skip if not needed",
        title="Primer: where the signal comes from",
        panels=[("Counterstain channel (DAPI)", "Every nucleus: where the "
                                                "cells are."),
                ("Stain channel", "Only cells with the protein: the signal."),
                ("What the app counts", "3 of 8 nuclei are positive.")],
        positive=(1, 4, 6),
        line="Nuclei come from the counterstain. Signal comes from the stain.",
        notes="Optional. The same patch of tissue, photographed twice. In the "
              "DAPI channel every nucleus shows, so the app can find and outline "
              "each cell. In the stain channel only the cells that have the "
              "protein are bright. The app lays the outlines from the first "
              "picture over the second and asks, nucleus by nucleus, whether "
              "the stain inside is clearly above background. Here three of "
              "eight are positive, and that fraction per region is what ends up "
              "in the spreadsheet.",
    ),
    dict(
        kind="wide", section="Optional primer · skip if not needed",
        title="Primer: from dye to channel to count",
        shot="15-multiplex-channels.png",
        crop=(0, 28 / 520, 460 / 1280, 344 / 520),
        marks=[(112, 30, 262, 174, "the marker"),
               (362, 30, 502, 174, "the dye")],
        points=[("DAPI", "Finds every nucleus.", "3B6FE0"),
                ("Marker", "Measured inside each nucleus.", "D62839"),
                ("Positive", "Clearly above background.", "E8590C")],
        notes="Optional. This ties the biology to what they will see on screen: "
              "the channel table in Set up, where each dye the scanner recorded "
              "is given the name of the marker it carries. DAPI is the map of "
              "nuclei; the markers are measured inside those nuclei; positive "
              "means clearly above that section's own background. Autofluorescence "
              "and saturation are the two things that spoil a measurement, and "
              "the app flags both."
              " On the slide: in the app a dye is a channel, and you give it the marker's name; here pERK is on AF568 and PCNA on AF488.",
    ),
    dict(
        kind="problem", section="The picture",
        title="The problem",
        caption="One study. Every tile is a brain section.",
        cards=[("Too many sections", "More than anyone can measure by hand."),
               ("Hand measurement drifts", "Between people, and between days."),
               ("Hard to stay blind", "You see which animal it is.")],
        notes="Three reasons the app exists. A whole-brain study is too many "
              "sections to measure by hand, hand measurement is not consistent "
              "between people or days, and it is hard to stay blind to treatment "
              "while doing it. Everything the app does answers one of these "
              "three.",
    ),
    dict(
        kind="sentence", section="The picture",
        title="What it does, in one sentence",
        left=("In", "Zeiss CZI whole-slide scans of brain sections"),
        right=("Out", "Counts of marker-positive cells per brain region, "
                      "per animal"),
        line="The program does the repetitive work. You decide where judgement "
             "is needed.",
        notes="One sentence to remember: from whole-slide scans to counts of "
              "positive cells per region per animal. Everything in between is "
              "either automatic or a decision the app asks you to make and "
              "remembers.",
    ),
    dict(
        kind="journey", section="The picture",
        title="The journey in five parts",
        parts=[("Read and check", "Every slide, every section."),
               ("Standardise", "Clean, upright, same size."),
               ("Curate", "Match the plate, draw the regions."),
               ("Measure", "Find nuclei, measure the marker."),
               ("Unblind and report", "Join the groups, write the "
                                      "spreadsheets.")],
        you=2, blind_after=3,
        notes="Five parts. Parts one, two and four run by themselves. Part three, "
              "in orange, is the one place the run stops for you. Point at the "
              "dashed line: the program does not know which animal had which "
              "treatment until part five.",
    ),
    dict(
        kind="cards3", section="The picture",
        title="Three rules it never breaks",
        cards=[("The program proposes, you decide",
                "You can reverse any exclusion."),
               ("Nothing is deleted", "A section set aside can come back."),
               ("Blind until the end",
                "Groups are read only at Unblind.")],
        notes="These three rules are why the numbers can be trusted. If someone "
              "asks about Shotgun: it is an optional slide deck that can use the "
              "groups earlier, only if you choose them for it in Set up; answer 'I "
              "am not using Shotgun' there and the study stays blind to the end."
              " A section set aside keeps a flag saying so and why, and comes back without re-reading any scans. Atlas matching is always done by a person.",
    ),
    dict(
        kind="shot", section="The picture",
        title="Where you decide",
        lead="One stop that matters: the **ROI curator**.",
        bullets=["Bring back sections.",
                 "Match the atlas plate.",
                 "Draw the regions."],
        shot="11-roi-curator.png",
        marks=[(236, 152, 1072, 636)],
        notes="This is the screen where your judgement shapes the results, and it "
              "is where we will spend the longest block today. The other screens "
              "are a matter of pressing Run all remaining and reading what comes "
              "back."
              " In the curator you bring back any section set aside by mistake, match each section to its atlas plate and draw the outline of each region. Everything else in the app is a button.",
    ),
    dict(
        kind="cards4", section="The picture",
        title="What it does not do",
        cards=[("Match the atlas for you", "A person does it, in the curator."),
               ("Finish in minutes", "Detection takes hours on a real study."),
               ("Draw the figures, yet", "The spreadsheets are written in "
                                         "full."),
               ("Hide a failure", "A run that skipped work says so.")],
        notes="Say these plainly; this audience will ask. The honest-failure point "
              "matters most for trust: if a stage could not do part of its work, "
              "it tells you rather than showing a green tick."
              " Detail for each card: automatic atlas matching was tried twice on this data and failed; detection runs on the CPU and can be stopped and resumed; the R figure steps are switched off for now; partial runs never replace a complete output.",
    ),
    dict(
        kind="screens", section="The picture",
        title="Six screens, top to bottom",
        points=[("Do them in order", "Top to bottom."),
                ("Next up", "The one thing to do now."),
                ("Your part", "A blue line on every screen."),
                ("Press (i)", "A plain explanation, everywhere.")],
        shot="01-project.png", strip="10-step-list.png",
        marks=[(260, 218, 1367, 286)],
        notes="This is the whole map of the app. If you remember one thing from "
              "this slide: when unsure, go back to Project and read Next up. Now "
              "we stop talking and start clicking.",
    ),
    dict(
        kind="handson", section="Hands-on 1 · Project", time="0:20-0:22",
        title="Project: where the study stands",
        steps=("Welcome", "The Project screen"),
        notice=["**Next up**, then **Go**.",
                "The step list shows progress."],
        done="You know where to go next.",
        shot="01-project.png",
        marks=[(260, 218, 1367, 286)],
        notes="Lead tutorial steps 1 and 2 from the projector: read the panel on "
              "the right aloud, press Next. Check everyone has the orange box "
              "pointing at the step list. Two minutes; do not linger.",
    ),
    dict(
        kind="handson", section="Hands-on 1 · Set up", time="0:22-0:28",
        title="Set up: telling the app about your slides",
        steps=("Your slides", "Settings from the slides", "Markers and atlas"),
        notice=["Read from the slide files.",
                "A red row: fix it first.",
                "**Apply** what you change."],
        done="No red rows.",
        shot="02-setup-slides.png",
        marks=[(268, 314, 502, 351), (279, 663, 1333, 695)],
        notes="Steps 3 to 5. Everyone presses Read settings from the slides and "
              "watches it fill in. Say that the demo study is already filled in; "
              "in their own study this is where they would name the markers and "
              "choose the atlas. Commonly missed: the tabs across the top of Set "
              "up."
              " Pixel size, the file-name rule and the channels are all read from the slide files.",
    ),
    dict(
        kind="handson", section="Hands-on 2 · Prepare", time="0:28-0:35",
        title="Prepare: the automatic part",
        steps=("Prepare runs by itself", "Pictures of every scene",
               "Colour composites", "Look at the pictures"),
        notice=["**Run all remaining**.",
                "Slow step: **Use ready-made results**.",
                "Pure white cannot be measured."],
        done="You have looked at the pictures.",
        shot="05-prepare.png",
        marks=[(258, 178, 429, 216), (1092, 539, 1209, 575)],
        notes="Steps 6 to 9. Tell everyone to press Use ready-made results on the "
              "two slow steps so nobody waits on a progress bar. Then they open "
              "the pictures: ask what they notice about lighting and clipped "
              "areas. If someone ran a slow stage for real, they can catch up with "
              "Skip.",
    ),
    dict(
        kind="handson", section="Hands-on 3 · Curate", time="0:35-0:42",
        title="Curate: the ROI curator",
        steps=("The ROI curator", "Around the curator"),
        notice=["**Build page** opens it.",
                "Arrows pick the plate.",
                "**Guided mode**: region by region."],
        done="You found the arrows and guided mode.",
        shot="11-roi-curator.png",
        marks=[(605, 364, 643, 424), (18, 645, 218, 687)],
        notes="Steps 10 and 11. Do one section on the projector, slowly: choose "
              "the plate, switch on guided mode, outline two regions. Say that "
              "Rotate only turns the view. This demonstration is what they copy in "
              "the next step, so do not rush it."
              " Review is where whole sections are kept or excluded.",
    ),
    dict(
        kind="flow", section="Hands-on 3 · Curate", time="0:42-0:57",
        title="Your turn: two practice sections",
        steps=("Practise on two sections",),
        flow=[("Match the plate", "With the arrows."),
              ("Outline the regions", "Each one guided mode asks for."),
              ("Press Done", "In the curator's bar."),
              ("Compare", "Your outlines against an expert's.")],
        callout="**Try again** clears your outlines. **Carry on** moves on.",
        tip="About 15 minutes",
        notes="Step 12, the longest block. Walk the room; this is where people "
              "need help. Around minute 50 say 'five more minutes'. If the room "
              "is slow, tell people one section is enough: press Done anyway and "
              "do the second at home. Use the comparison to start a conversation "
              "about how much two careful people differ.",
    ),
    dict(
        kind="buttons", section="Hands-on 3 · Curate", time="0:57",
        title="Done means exported",
        steps=(),
        buttons=[("In the tutorial", "Done"),
                 ("In your own study", "Done: export and go to Measure")],
        line="Measure only sees exported curation.",
        shot="06-curate.png",
        marks=[(882, 546, 1168, 585)],
        notes="One habit to take home. In the tutorial the button just says Done; "
              "in a real study it says Done: export and go to Measure. Forgetting "
              "to export is the most common reason a new user thinks their "
              "curation was lost."
              " Work in the curator is saved as you go, but Measure reads the exported file.",
    ),
    dict(
        kind="handson", section="Hands-on 4 · Measure", time="0:57-1:04",
        title="Measure: counting nuclei in your regions",
        steps=("Place the regions on the slide",
               "Signal quality and detection settings", "Find and count nuclei"),
        notice=["**Run all remaining**.",
                "Open the report.",
                "Detection: **Use ready-made results**."],
        done="Every section is measured.",
        shot="07-measure.png", inset="14-overlay-crop.png",
        marks=[(258, 178, 429, 216), (1103, 533, 1209, 570)],
        notes="Steps 13 to 15. Explain in one breath: regions go back onto the "
              "original scan, nuclei are found with StarDist, and the marker is "
              "measured inside each nucleus. The small picture shows detected "
              "nuclei drawn over the marker. In a real study this stage runs for "
              "hours and can be stopped and resumed. If short of time, skip the "
              "explanation and just lead the clicks.",
    ),
    dict(
        kind="unblind", section="Hands-on 5 · Results", time="1:04-1:08",
        title="Results: unblinding",
        steps=("Join the treatment groups",),
        line="The first moment the program reads the treatment groups.",
        bullets=["**Run** on *Join the experiment*.",
                 "Check the sampling workbook.",
                 "**Unblind and run**."],
        row="08-results.png",
        row_crop=(236 / 1391, 262 / 1010, 0, 618 / 1010),
        row_marks=[(1239, 320, 1340, 360)],
        dialog="09-unblind-dialog.png",
        dialog_marks=[(303, 274, 461, 314)],
        notes="Step 16. Pause before anyone presses the button and make the "
              "point: up to now nobody, including the program, knew which fish "
              "had which treatment. The demo workbook has made-up groups. In a "
              "real study you unblind once regions and detection settings are "
              "final."
              " Run all remaining never unblinds; it always waits for you.",
    ),
    dict(
        kind="files", section="Hands-on 5 · Results", time="1:08-1:12",
        title="Results: the workbook",
        steps=("Build the tables", "Done"),
        files=[("roi_dataset.xlsx",
                "Per animal. **Use this for statistics.**"),
               ("roi_dataset_by_slide.xlsx",
                "Per slide, to show spread. **Do not test on it.**")],
        callout="Check the **coverage sheet** first.",
        shot="08-results.png",
        crop=(236 / 1391, 400 / 1010, 0, 310 / 1010),
        marks=[(1239, 462, 1340, 502)],
        notes="Steps 17 and 18. Everyone presses Run to build the tables, then "
              "Open results, and opens roi_dataset.xlsx. Show a row on the "
              "projector: region, animal, counts. Then they press Next to reach "
              "Done. Congratulate them: that was a whole study."
              " roi_dataset.xlsx has one row per region per animal, and the animal is the unit of comparison. The by-slide workbook is one level finer; slides are not independent replicates. The coverage sheet shows animals with few measurable sections.",
    ),
    dict(
        kind="fit", section="Your own study",
        title="Does your study fit, and what to bring",
        fits=["Zeiss CZI whole-slide scans",
              "Salmon or zebrafish"],
        more="Another species? Add your own atlas first.",
        bring=["A folder of CZI slides",
               "An output folder with [N] GB free",
               "The section thickness",
               "A name for each marker channel",
               "The sampling workbook"],
        notes="Check the fit before planning anything. CZI scans of salmon or "
              "zebrafish work today. Another species means adding an atlas first; "
              "that is documented but is not part of today. Then the five things "
              "to gather. Fill in the disk space figure from your own study "
              "before the day."
              " Atlases: Vindas for salmon, Wullimann 1996 for zebrafish; another species is added from Fiji ROIs, see Adding your own atlas in the wiki. The slides folder is read only and nothing is moved. The section thickness is the one number a slide file cannot know.",
    ),
    dict(
        kind="cards4", section="Your own study",
        title="File > New project asks for very little",
        numbered_cards=True,
        cards=[("Two folders", "Slides in, results out."),
               ("Section thickness", "In micrometres."),
               ("Which atlas", "Salmon, zebrafish or your own."),
               ("Marker names", "One for each marker channel.")],
        footline="Everything else is read from the slide files.",
        notes="Four things, then the app reads the rest from the slide files. If "
              "there is time, open File > New project on the projector and show "
              "the dialog without finishing it. Mention that File > Import "
              "settings starts a second study from the first one's settings."
              " Everything the study makes goes in the output folder, so a study is one folder you can move or copy. The sampling workbook can be given here too and is then checked straight away. If file names need a rule, the file-name guide asks for one example and writes the pattern.",
    ),
    dict(
        kind="costs", section="Your own study",
        title="What a real study costs you",
        costs=[("Prepare", "[N] h", "Runs by itself."),
               ("Curate", "[N] min", "Per section. Your time."),
               ("Measure", "[N] h", "Unattended."),
               ("Disk", "[N] GB", "Output folder.")],
        caption="Figures from [your study: N sections, N animals, which "
                "computer].",
        line="Re-running is safe: it only fills the gaps.",
        notes="Replace the placeholders with figures from your own study before "
              "the day, and say which computer they come from. Supervisors plan "
              "people's time from this slide, so give honest numbers, not hopeful "
              "ones. This slide can be cut if the session is running late.",
    ),
    dict(
        kind="help", section="Your own study",
        title="When you are stuck",
        habits=[("Press (i)", "On every screen and stage."),
                ("Always export", "Measure only sees exported curation."),
                ("Run it again", "It only fills the gaps.")],
        ladder=[("In the app", "(i) and Next up"),
                ("Help > User guide", "Step by step"),
                ("Help > Wiki", "Short answers, Troubleshooting"),
                ("Ask a person", "[Contact name and email]")],
        notes="Three habits and four places to look, in the order to try them. "
              "The cheat sheet on your table has the same thing on one page, and "
              "the first-study checklist is for the day you start your own.",
    ),
    dict(
        kind="end",
        title="Questions",
        sub="Feedback form: [link or paper form]",
        meta="Download and guides: "
             "github.com/mbel-tech/the-great-IHC-leap-forward",
        notes="Take questions. Before people leave, ask them to fill in the "
              "feedback form: five questions, two minutes. Remind them the "
              "tutorial stays on their laptop: Continue the tutorial or Start "
              "over on the Project screen.",
    ),
]

# --------------------------------------------------------------------------
# Drawing
# --------------------------------------------------------------------------


def _imports():
    global Presentation, Inches, Pt, RGBColor, MSO_SHAPE, PP_ALIGN, MSO_ANCHOR
    global qn, etree, Image
    from pptx import Presentation
    from pptx.util import Inches, Pt
    from pptx.dml.color import RGBColor
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
    from pptx.oxml.ns import qn
    from lxml import etree
    from PIL import Image


def rgb(h):
    return RGBColor.from_string(h)


def _runs(par, text, size, color, bold=False, italic=False):
    """Add text to a paragraph; **x** is bold, *x* italic, `x` kept plain."""
    for piece in re.split(r"(\*\*[^*]+\*\*|\*[^*]+\*)", text.replace("`", "")):
        if not piece:
            continue
        b, i = bold, italic
        if piece.startswith("**"):
            piece, b = piece[2:-2], True
        elif piece.startswith("*"):
            piece, i = piece[1:-1], True
        r = par.add_run()
        r.text = piece
        f = r.font
        f.name, f.size, f.bold, f.italic = FONT, Pt(size), b, i
        f.color.rgb = rgb(color)


def _bullet(par, size, color=ORANGE, char="•", number=None):
    pPr = par._p.get_or_add_pPr()
    indent = int(Pt(size * 1.25))
    pPr.set("marL", str(indent))
    pPr.set("indent", str(-indent))
    clr = etree.SubElement(pPr, qn("a:buClr"))
    etree.SubElement(clr, qn("a:srgbClr")).set("val", color)
    if number is None:
        etree.SubElement(pPr, qn("a:buFont")).set("typeface", "Arial")
        etree.SubElement(pPr, qn("a:buChar")).set("char", char)
    else:
        bu = etree.SubElement(pPr, qn("a:buAutoNum"))
        bu.set("type", "arabicPeriod")


def text(slide, x, y, w, h, paras, size=16, color=INK, bold=False, align="l",
         anchor="t", bullets=None, gap=6, name=None):
    """A text box. `paras` is a string or a list of strings.

    bullets: None, "dot" or "num".
    """
    if isinstance(paras, str):
        paras = [paras]
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    if name:
        tb.name = name
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = {"t": MSO_ANCHOR.TOP, "m": MSO_ANCHOR.MIDDLE,
                          "b": MSO_ANCHOR.BOTTOM}[anchor]
    for i, p in enumerate(paras):
        par = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        par.alignment = {"l": PP_ALIGN.LEFT, "c": PP_ALIGN.CENTER,
                         "r": PP_ALIGN.RIGHT}[align]
        par.space_after = Pt(gap)
        if bullets == "dot":
            _bullet(par, size)
        elif bullets == "num":
            _bullet(par, size, number=True)
        _runs(par, p, size, color, bold=bold)
    return tb


def box(slide, x, y, w, h, fill=TINT, line=None, shape=None, radius=0.08,
        dash=False):
    shp = slide.shapes.add_shape(shape or MSO_SHAPE.ROUNDED_RECTANGLE,
                                 Inches(x), Inches(y), Inches(w), Inches(h))
    if shape is None and shp.adjustments:
        shp.adjustments[0] = min(0.5, radius / max(0.01, min(w, h)))
    if fill is None:
        shp.fill.background()
    else:
        shp.fill.solid()
        shp.fill.fore_color.rgb = rgb(fill)
    if line is None:
        shp.line.fill.background()
    else:
        shp.line.color.rgb = rgb(line)
        shp.line.width = Pt(1.25)
        if dash:
            from pptx.enum.dml import MSO_LINE
            shp.line.dash_style = MSO_LINE.DASH
    shp.shadow.inherit = False
    return shp


def badge(slide, x, y, d, label, fill=INDIGO, size=16):
    """A number in a filled circle: the deck's repeated motif."""
    shp = box(slide, x, y, d, d, fill=fill, shape=MSO_SHAPE.OVAL)
    tf = shp.text_frame
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    par = tf.paragraphs[0]
    par.alignment = PP_ALIGN.CENTER
    _runs(par, str(label), size, WHITE, bold=True)
    return shp


def picture(slide, name, x, y, w, h, align="c", border=True, crop=None,
            marks=None):
    """Fit a screenshot inside the frame (x, y, w, h) without stretching it.

    crop is (left, top, right, bottom), each the share of the picture cut off.
    marks are orange boxes drawn over the picture: (left, top, right, bottom)
    in pixels of the screenshot file, with an optional label as a fifth item.
    After retaking a screenshot, check its marks still sit on their buttons.
    """
    path = os.path.join(SHOTS, name)
    with Image.open(path) as im:
        iw, ih = im.size
    full_w, full_h = iw, ih
    cl, ct, cr, cb = crop or (0, 0, 0, 0)
    iw, ih = iw * (1 - cl - cr), ih * (1 - ct - cb)
    scale = min(w / iw, h / ih)
    pw, ph = iw * scale, ih * scale
    px = x + (w - pw) / 2 if align == "c" else x + (w - pw if align == "r" else 0)
    pic = slide.shapes.add_picture(path, Inches(px), Inches(y),
                                   Inches(pw), Inches(ph))
    pic.crop_left, pic.crop_top, pic.crop_right, pic.crop_bottom = cl, ct, cr, cb
    if border:
        pic.line.color.rgb = rgb(LINE)
        pic.line.width = Pt(1)
    for mark in marks or ():
        x0, y0, x1, y1 = mark[:4]
        mx = px + (x0 / full_w - cl) / (1 - cl - cr) * pw
        my = y + (y0 / full_h - ct) / (1 - ct - cb) * ph
        mw = (x1 - x0) / full_w / (1 - cl - cr) * pw
        mh = (y1 - y0) / full_h / (1 - ct - cb) * ph
        m = box(slide, mx - 0.04, my - 0.04, mw + 0.08, mh + 0.08, fill=None,
                line=ORANGE, radius=0.05)
        m.line.width = Pt(3)
        m.name = "Highlight"
        if len(mark) > 4:
            lw_ = 0.11 * len(mark[4]) + 0.3
            tag = box(slide, mx - 0.04, my - 0.42, lw_, 0.32, fill=ORANGE,
                      radius=0.05)
            tf = tag.text_frame
            tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
            tf.vertical_anchor = MSO_ANCHOR.MIDDLE
            tf.paragraphs[0].alignment = PP_ALIGN.CENTER
            _runs(tf.paragraphs[0], mark[4], 12, WHITE, bold=True)
    return pic, (px, y, pw, ph)


def callout(slide, x, y, w, h, s, size=15):
    box(slide, x, y, w, h, fill=WARM)
    text(slide, x + 0.25, y, w - 0.5, h, s, size=size, color=INK, anchor="m")


def frame(prs, s, n, total):
    """A content slide: section label, title, page number, notes."""
    slide = prs.slides.add_slide(prs.slide_layouts[5])        # Title Only
    title = slide.shapes.title
    title.left, title.top = Inches(MX), Inches(0.78)
    title.width, title.height = Inches(W - 2 * MX), Inches(0.75)
    tf = title.text_frame
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = MSO_ANCHOR.TOP
    tf.word_wrap = True
    par = tf.paragraphs[0]
    par.alignment = PP_ALIGN.LEFT
    _runs(par, s["title"], 36, NAVY, bold=True)
    label = s.get("section", "").upper()
    if s.get("time"):
        label += "   ·   " + s["time"]
    text(slide, MX, 0.42, 9, 0.3, label, size=12, color=ORANGE, bold=True,
         name="Section label")
    text(slide, W - MX - 2, H - 0.45, 2, 0.25, "%d / %d" % (n, total), size=10,
         color=MUTE, align="r", name="Slide number")
    slide.notes_slide.notes_text_frame.text = s["notes"]
    return slide


def steps_panel(slide, steps, x, y, w):
    """The tutorial steps a hands-on slide covers, numbered as in the app."""
    titles = step_titles()
    text(slide, x, y, w, 0.3, "TUTORIAL STEPS", size=12, color=MUTE, bold=True)
    yy = y + 0.38
    for st in steps:
        badge(slide, x, yy, 0.36, titles.index(st) + 1, size=12)
        text(slide, x + 0.5, yy, w - 0.5, 0.36, st, size=15, color=NAVY,
             bold=True, anchor="m")
        yy += 0.46
    return yy


def step_titles():
    sys.path.insert(0, os.path.join(HERE, "..", ".."))
    from app.tutorial_steps import STEPS
    return [s.title for s in STEPS]


# One function per kind of slide ------------------------------------------------

def k_title(prs, s, n, total):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = rgb(NAVY)
    end = s["kind"] == "end"
    box(slide, 8.55, 1.55, 4.0, 4.0, fill=WHITE, shape=MSO_SHAPE.OVAL)
    slide.shapes.add_picture(LOGO, Inches(8.95), Inches(1.95), Inches(3.2),
                             Inches(3.2))
    text(slide, MX + 0.2, 2.2, 7.4, 1.5, s["title"], size=54 if not end else 60,
         color=WHITE, bold=True, anchor="b", name="Title")
    text(slide, MX + 0.2, 3.9, 7.4, 1.0, s["sub"], size=22, color="D6D9F5")
    text(slide, MX + 0.2, 5.6, 7.4, 0.4, s["meta"], size=14, color="AEB3E6")
    slide.notes_slide.notes_text_frame.text = s["notes"]


def k_goals(prs, s, n, total):
    slide = frame(prs, s, n, total)
    cw, gap = 3.84, 0.3
    for i, (head, body) in enumerate(s["cards"]):
        x = MX + i * (cw + gap)
        box(slide, x, TOP, cw, 2.1)
        badge(slide, x + 0.3, TOP + 0.3, 0.5, i + 1)
        text(slide, x + 0.95, TOP + 0.3, cw - 1.2, 0.5, head, size=22, color=NAVY,
             bold=True, anchor="m")
        text(slide, x + 0.3, TOP + 1.1, cw - 0.6, 0.9, body, size=17)
    y = 4.75
    text(slide, MX, y, 6, 0.3, "THE 90 MINUTES", size=12, color=MUTE, bold=True)
    total_min = sum(m for _, m in s["timeline"])
    x, full = MX, W - 2 * MX
    for label, minutes in s["timeline"]:
        w = full * minutes / total_min
        hot = label == "Hands-on"
        box(slide, x + 0.03, y + 0.4, w - 0.06, 0.6,
            fill=ORANGE if hot else TINT, radius=0.06)
        text(slide, x, y + 0.4, w, 0.6, "%d min" % minutes, size=14,
             color=WHITE if hot else NAVY, bold=True, align="c", anchor="m")
        text(slide, x, y + 1.1, w, 0.6, label, size=14, color=INK, align="c")
        x += w


def k_shot(prs, s, n, total):
    slide = frame(prs, s, n, total)
    lw = 3.6
    y = TOP
    if s.get("lead"):
        text(slide, MX, y, lw, 1.1, s["lead"], size=22, color=NAVY)
        y += 1.3
    if s.get("numbered"):
        for i, item in enumerate(s["numbered"]):
            badge(slide, MX, y, 0.5, i + 1, size=16)
            text(slide, MX + 0.7, y, lw - 0.7, 0.9, item, size=18)
            y += 1.05
    if s.get("bullets"):
        text(slide, MX, y, lw, 2.6, s["bullets"], size=18, bullets="dot", gap=12)
    if s.get("callout"):
        callout(slide, MX, 5.75, lw, 0.8, s["callout"], size=16)
    picture(slide, s["shot"], MX + lw + 0.4, TOP, W - 2 * MX - lw - 0.4, 5.0,
            crop=s.get("crop"), marks=s.get("marks"))


def k_sentence(prs, s, n, total):
    slide = frame(prs, s, n, total)
    bw, bh, y = 5.1, 2.3, TOP + 0.2
    for (tag, body), x, fill, fg in ((s["left"], MX, TINT, NAVY),
                                     (s["right"], W - MX - bw, INDIGO, WHITE)):
        box(slide, x, y, bw, bh, fill=fill)
        text(slide, x + 0.4, y + 0.3, bw - 0.8, 0.3, tag.upper(), size=12,
             color=ORANGE if fill == TINT else "D6D9F5", bold=True)
        text(slide, x + 0.4, y + 0.7, bw - 0.8, bh - 0.9, body, size=24, color=fg,
             bold=True)
    arrow = slide.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW,
                                   Inches(MX + bw + 0.35), Inches(y + 0.8),
                                   Inches(W - 2 * MX - 2 * bw - 0.7), Inches(0.7))
    arrow.fill.solid()
    arrow.fill.fore_color.rgb = rgb(ORANGE)
    arrow.line.fill.background()
    arrow.shadow.inherit = False
    text(slide, MX, 5.0, W - 2 * MX, 1.0, s["line"], size=22, color=INK,
         align="c", anchor="m")


def k_journey(prs, s, n, total):
    slide = frame(prs, s, n, total)
    k = len(s["parts"])
    gap = 0.22
    extra = 0.5                              # room for the blinding line
    cw = (W - 2 * MX - gap * (k - 1) - extra) / k
    x, y, ch = MX, TOP + 0.55, 3.0
    for i, (head, body) in enumerate(s["parts"]):
        you = i == s["you"]
        box(slide, x, y, cw, ch, fill=WARM if you else TINT,
            line=ORANGE if you else None)
        badge(slide, x + 0.25, y + 0.25, 0.5, i + 1,
              fill=ORANGE if you else INDIGO)
        text(slide, x + 0.25, y + 0.95, cw - 0.5, 0.8, head, size=18, color=NAVY,
             bold=True)
        text(slide, x + 0.25, y + 1.75, cw - 0.5, ch - 1.9, body, size=16)
        if you:
            text(slide, x, y - 0.42, cw, 0.3, "YOU DECIDE HERE", size=12,
                 color=ORANGE, bold=True, align="c")
        x += cw + gap
        if i == s["blind_after"]:
            lx = x - gap / 2 + extra / 2
            ln = slide.shapes.add_connector(1, Inches(lx), Inches(y - 0.1),
                                            Inches(lx), Inches(y + ch + 0.1))
            ln.line.color.rgb = rgb(ORANGE)
            ln.line.width = Pt(2)
            from pptx.enum.dml import MSO_LINE
            ln.line.dash_style = MSO_LINE.DASH
            text(slide, lx - 2.2, y + ch + 0.25, 4.4, 0.35,
                 "Blinding ends here", size=14, color=ORANGE, bold=True,
                 align="c")
            x += extra


def k_fluor(prs, s, n, total):
    slide = frame(prs, s, n, total)
    k = len(s["chain"])
    gap = 0.5
    cw = (W - 2 * MX - gap * (k - 1)) / k
    y, ch = TOP, 2.0
    for i, (head, body) in enumerate(s["chain"]):
        x = MX + i * (cw + gap)
        dye = head == "Dye"
        box(slide, x, y, cw, ch, fill=WARM if dye else TINT)
        text(slide, x + 0.25, y + 0.2, cw - 0.5, 0.4, head, size=18, color=NAVY,
             bold=True)
        text(slide, x + 0.25, y + 0.75, cw - 0.5, ch - 0.8, body, size=16)
        if i < k - 1:
            ar = slide.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW,
                                        Inches(x + cw + 0.08),
                                        Inches(y + ch / 2 - 0.15),
                                        Inches(gap - 0.16), Inches(0.3))
            ar.fill.solid()
            ar.fill.fore_color.rgb = rgb(INDIGO if i == 0 else ORANGE)
            ar.line.fill.background()
            ar.shadow.inherit = False
    text(slide, MX, y + ch + 0.35, 6, 0.3, "THE THREE DYES IN THE DEMO STUDY",
         size=12, color=MUTE, bold=True)
    dw = (W - 2 * MX - 0.6) / 3
    for i, (name, what, colour) in enumerate(s["dyes"]):
        x = MX + i * (dw + 0.3)
        yy = y + ch + 0.8
        box(slide, x, yy + 0.05, 0.5, 0.5, fill=colour, shape=MSO_SHAPE.OVAL)
        text(slide, x + 0.7, yy - 0.05, dw - 0.7, 0.35, name, size=18, color=NAVY,
             bold=True)
        text(slide, x + 0.7, yy + 0.3, dw - 0.7, 0.6, what, size=15)
    callout(slide, MX, 5.75, W - 2 * MX, 0.8, s["line"], size=20)


def k_stain(prs, s, n, total):
    slide = frame(prs, s, n, total)
    gap = 0.4
    cw = (W - 2 * MX - gap) / 2
    ch = 3.75
    for i, side in enumerate(s["sides"]):
        x = MX + i * (cw + gap)
        box(slide, x, TOP, cw, ch, fill=side["fill"])
        text(slide, x + 0.35, TOP + 0.25, cw - 0.7, 0.4, side["tag"], size=20,
             color=NAVY, bold=True)
        bw, bg = 1.4, 0.4
        bx = x + 0.35
        for k, (label, fill, fg) in enumerate(side["chain"]):
            b = box(slide, bx, TOP + 0.85, bw, 0.6, fill=fill, radius=0.06)
            tf = b.text_frame
            tf.margin_left = tf.margin_right = 0
            tf.vertical_anchor = MSO_ANCHOR.MIDDLE
            tf.paragraphs[0].alignment = PP_ALIGN.CENTER
            _runs(tf.paragraphs[0], label, 14, fg, bold=True)
            if k:
                ar = slide.shapes.add_shape(MSO_SHAPE.LEFT_ARROW,
                                            Inches(bx - bg + 0.07),
                                            Inches(TOP + 1.0),
                                            Inches(bg - 0.14), Inches(0.3))
                ar.fill.solid()
                ar.fill.fore_color.rgb = rgb(MUTE)
                ar.line.fill.background()
                ar.shadow.inherit = False
            bx += bw + bg
        text(slide, x + 0.35, TOP + 1.75, cw - 0.7, 1.4, side["points"], size=17,
             bullets="dot", gap=7)
        text(slide, x + 0.35, TOP + ch - 0.6, cw - 0.7, 0.4,
             "Answers: **" + side["answers"] + "**", size=16, color=NAVY)
    callout(slide, MX, 5.75, W - 2 * MX, 0.8, "**" + s["line"] + "**", size=17)


# Eight nuclei on a patch of tissue: (centre x, centre y, width, height, turn),
# as shares of the panel, the same in every panel of the signal slide.
NUCLEI = [(0.18, 0.24, 0.20, 0.15, -20), (0.47, 0.19, 0.17, 0.20, 10),
          (0.78, 0.27, 0.21, 0.15, 25), (0.26, 0.55, 0.18, 0.19, 35),
          (0.57, 0.52, 0.21, 0.16, -15), (0.84, 0.60, 0.16, 0.20, 5),
          (0.38, 0.83, 0.20, 0.15, 15), (0.70, 0.84, 0.19, 0.16, -30)]
DARK = "0B0E1A"
DAPI_BLUE = "3B6FE0"
STAIN_RED = "D62839"


def k_signal(prs, s, n, total):
    slide = frame(prs, s, n, total)
    k = len(s["panels"])
    gap = 0.75
    pw = (W - 2 * MX - gap * (k - 1)) / k
    ph, y = 2.75, TOP + 0.45
    for i, (head, body) in enumerate(s["panels"]):
        x = MX + i * (pw + gap)
        text(slide, x, TOP, pw, 0.35, head, size=17, color=NAVY, bold=True)
        box(slide, x, y, pw, ph, fill=DARK, radius=0.1)
        for j, (cx, cy, nw, nh, turn) in enumerate(NUCLEI):
            hot = j in s["positive"]
            w_, h_ = nw * pw * 0.78, nh * ph * 1.05
            nuc = slide.shapes.add_shape(
                MSO_SHAPE.OVAL, Inches(x + cx * pw - w_ / 2),
                Inches(y + cy * ph - h_ / 2), Inches(w_), Inches(h_))
            nuc.rotation = turn
            nuc.shadow.inherit = False
            nuc.fill.solid()
            if i == 0:
                nuc.fill.fore_color.rgb = rgb(DAPI_BLUE)
                nuc.line.fill.background()
            elif i == 1:
                nuc.fill.fore_color.rgb = rgb(STAIN_RED if hot else "22141A")
                nuc.line.fill.background()
            else:
                nuc.fill.fore_color.rgb = rgb(STAIN_RED if hot else DAPI_BLUE)
                nuc.line.color.rgb = rgb(WHITE)
                nuc.line.width = Pt(2)
        text(slide, x, y + ph + 0.15, pw, 0.4, body, size=16)
        if i < k - 1:
            text(slide, x + pw, y, gap, ph, "+" if i == 0 else "=", size=40,
                 color=ORANGE, bold=True, align="c", anchor="m")
    callout(slide, MX, 5.75, W - 2 * MX, 0.8, "**" + s["line"] + "**", size=20)


def k_cards3(prs, s, n, total):
    slide = frame(prs, s, n, total)
    cw, gap, ch = 3.84, 0.3, 3.6
    top = TOP + 0.55
    for i, (head, body) in enumerate(s["cards"]):
        x = MX + i * (cw + gap)
        box(slide, x, top, cw, ch)
        badge(slide, x + 0.35, top + 0.35, 0.6, i + 1, size=20)
        text(slide, x + 0.35, top + 1.2, cw - 0.7, 1.0, head, size=24, color=NAVY,
             bold=True)
        text(slide, x + 0.35, top + 2.3, cw - 0.7, ch - 2.4, body, size=18)


def k_cards4(prs, s, n, total):
    slide = frame(prs, s, n, total)
    foot = s.get("footline")
    gap = 0.3
    cw = (W - 2 * MX - gap) / 2
    ch = 1.7 if foot else 1.9
    for i, (head, body) in enumerate(s["cards"]):
        x = MX + (i % 2) * (cw + gap)
        y = TOP + (0 if foot else 0.4) + (i // 2) * (ch + gap)
        box(slide, x, y, cw, ch)
        if s.get("numbered_cards"):
            badge(slide, x + 0.3, y + 0.3, 0.5, i + 1)
        else:
            badge(slide, x + 0.3, y + 0.3, 0.5, "×", fill=ORANGE, size=20)
        text(slide, x + 1.0, y + 0.3, cw - 1.3, 0.5, head, size=22, color=NAVY,
             bold=True, anchor="m")
        text(slide, x + 1.0, y + 0.95, cw - 1.3, ch - 1.0, body, size=17)
    if foot:
        text(slide, MX, TOP + 2 * ch + gap + 0.3, W - 2 * MX, 0.8, foot, size=20,
             color=NAVY, bold=True)


def k_screens(prs, s, n, total):
    slide = frame(prs, s, n, total)
    _, (sx, sy, sw, sh) = picture(slide, s["strip"], MX, TOP, 1.7, 4.9, align="l")
    tx = MX + sw + 0.45
    tw = 3.0
    y = TOP
    for head, body in s["points"]:
        text(slide, tx, y, tw, 0.4, head, size=20, color=NAVY, bold=True)
        text(slide, tx, y + 0.42, tw, 0.6, body, size=16)
        y += 1.22
    px = tx + tw + 0.4
    picture(slide, s["shot"], px, TOP, W - MX - px, 4.9, align="r",
            marks=s.get("marks"))


def k_handson(prs, s, n, total):
    slide = frame(prs, s, n, total)
    lw = 3.7
    y = steps_panel(slide, s["steps"], MX, TOP, lw)
    y += 0.2
    text(slide, MX, y, lw, 0.3, "WHAT TO NOTICE", size=12, color=MUTE, bold=True)
    text(slide, MX, y + 0.38, lw, 5.6 - y - 0.4, s["notice"], size=16,
         bullets="dot", gap=8)
    box(slide, MX, 5.8, lw, 0.85, fill=WARM)
    text(slide, MX + 0.25, 5.8, lw - 0.5, 0.85,
         "**Done when:** " + s["done"], size=14, anchor="m")
    px = MX + lw + 0.4
    _, (ix, iy, iw, ih) = picture(slide, s["shot"], px, TOP, W - MX - px, 5.0,
                                  marks=s.get("marks"))
    if s.get("inset"):
        d = 1.9
        fx, fy = ix + iw - d - 0.25, iy + ih - d - 0.2
        box(slide, fx - 0.06, fy - 0.06, d + 0.12, d + 0.12, fill=WHITE,
            line=LINE, radius=0.04)
        picture(slide, s["inset"], fx, fy, d, d, border=False)


def k_flow(prs, s, n, total):
    slide = frame(prs, s, n, total)
    steps_panel(slide, s["steps"], MX, TOP, 6)
    text(slide, W - MX - 6, TOP + 0.38, 6, 0.36, s["tip"], size=20, color=ORANGE,
         bold=True, align="r", anchor="m")
    k = len(s["flow"])
    gap = 0.45
    cw = (W - 2 * MX - gap * (k - 1)) / k
    y, ch = TOP + 1.15, 2.45
    for i, (head, body) in enumerate(s["flow"]):
        x = MX + i * (cw + gap)
        box(slide, x, y, cw, ch)
        badge(slide, x + 0.25, y + 0.25, 0.5, "abcd"[i].upper(), fill=ORANGE)
        text(slide, x + 0.25, y + 0.9, cw - 0.5, 0.45, head, size=18, color=NAVY,
             bold=True)
        text(slide, x + 0.25, y + 1.4, cw - 0.5, ch - 1.5, body, size=16)
        if i < k - 1:
            ar = slide.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW,
                                        Inches(x + cw + 0.08),
                                        Inches(y + ch / 2 - 0.15),
                                        Inches(gap - 0.16), Inches(0.3))
            ar.fill.solid()
            ar.fill.fore_color.rgb = rgb(ORANGE)
            ar.line.fill.background()
            ar.shadow.inherit = False
    callout(slide, MX, 5.7, W - 2 * MX, 0.85, s["callout"], size=18)


def k_buttons(prs, s, n, total):
    slide = frame(prs, s, n, total)
    lw = 4.9
    y = TOP
    for tag, label in s["buttons"]:
        text(slide, MX, y, lw, 0.3, tag.upper(), size=12, color=MUTE, bold=True)
        bw = 1.4 if len(label) < 8 else 4.6
        b = box(slide, MX, y + 0.36, bw, 0.6, fill="0B63CE", radius=0.06)
        tf = b.text_frame
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        tf.paragraphs[0].alignment = PP_ALIGN.CENTER
        _runs(tf.paragraphs[0], label, 16, WHITE, bold=True)
        y += 1.2
    callout(slide, MX, y + 0.4, lw, 1.2, "**" + s["line"] + "**", size=20)
    px = MX + lw + 0.4
    picture(slide, s["shot"], px, TOP, W - MX - px, 5.0, marks=s.get("marks"))


def k_unblind(prs, s, n, total):
    slide = frame(prs, s, n, total)
    callout(slide, MX, TOP, W - 2 * MX, 0.8, "**" + s["line"] + "**", size=20)
    lw = 3.7
    y = steps_panel(slide, s["steps"], MX, TOP + 1.05, lw)
    text(slide, MX, y + 0.2, lw, 3.0, s["bullets"], size=16, bullets="num",
         gap=9)
    x1 = MX + lw + 0.4
    w1 = W - MX - x1
    y1 = TOP + 1.05
    _, (_, py, _, ph) = picture(slide, s["row"], x1, y1, w1, 1.2, align="l",
                                crop=s["row_crop"], marks=s["row_marks"])
    ar = slide.shapes.add_shape(MSO_SHAPE.DOWN_ARROW, Inches(x1 + 0.5),
                                Inches(py + ph + 0.12), Inches(0.4), Inches(0.4))
    ar.fill.solid()
    ar.fill.fore_color.rgb = rgb(ORANGE)
    ar.line.fill.background()
    ar.shadow.inherit = False
    y2 = py + ph + 0.64
    _, (dx, dy, dw, dh) = picture(slide, s["dialog"], x1, y2, w1, 6.75 - y2,
                                  align="l", marks=s["dialog_marks"])
    text(slide, dx + dw + 0.3, dy, W - MX - dx - dw - 0.3, 1.2,
         "The box that opens when you press **Run…**", size=14, color=MUTE)


def k_files(prs, s, n, total):
    slide = frame(prs, s, n, total)
    lw = 3.7
    y = steps_panel(slide, s["steps"], MX, TOP, lw) + 0.3
    callout(slide, MX, y, lw, 0.9, s["callout"], size=16)
    px = MX + lw + 0.4
    pw = W - MX - px
    _, (_, py, _, ph) = picture(slide, s["shot"], px, TOP, pw, 2.6, align="l",
                                crop=s.get("crop"), marks=s.get("marks"))
    y = py + ph + 0.35
    gap = 0.3
    cw = (pw - gap) / 2
    for k, (name, body) in enumerate(s["files"]):
        x = px + k * (cw + gap)
        box(slide, x, y, cw, 2.0)
        text(slide, x + 0.3, y + 0.25, cw - 0.6, 0.4, name, size=18,
             color=INDIGO, bold=True)
        text(slide, x + 0.3, y + 0.85, cw - 0.6, 1.0, body, size=18)


def k_wide(prs, s, n, total):
    """One wide zoomed picture across the slide, short points under it."""
    slide = frame(prs, s, n, total)
    _, (_, py, _, ph) = picture(slide, s["shot"], MX, TOP + 0.45, W - 2 * MX, 2.6,
                                crop=s.get("crop"), marks=s.get("marks"))
    y = py + ph + 0.4
    k = len(s["points"])
    gap = 0.3
    cw = (W - 2 * MX - gap * (k - 1)) / k
    for i, (head, body, fill) in enumerate(s["points"]):
        x = MX + i * (cw + gap)
        box(slide, x, y, cw, 1.45)
        box(slide, x + 0.3, y + 0.3, 0.4, 0.4, fill=fill, shape=MSO_SHAPE.OVAL)
        text(slide, x + 0.9, y + 0.25, cw - 1.1, 0.5, head, size=20, color=NAVY,
             bold=True, anchor="m")
        text(slide, x + 0.3, y + 0.85, cw - 0.6, 0.5, body, size=16)


def k_problem(prs, s, n, total):
    """A wall of section tiles on the left, three short reasons on the right."""
    slide = frame(prs, s, n, total)
    cols, rows = 16, 9
    gw, gh = 6.9, 4.3
    tw, th = gw / cols, gh / rows
    for r in range(rows):
        for c in range(cols):
            x, y = MX + c * tw, TOP + r * th
            box(slide, x + 0.03, y + 0.03, tw - 0.06, th - 0.06, fill=DARK,
                radius=0.04)
            o = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(x + tw * 0.2),
                                       Inches(y + th * 0.26), Inches(tw * 0.6),
                                       Inches(th * 0.48))
            o.fill.solid()
            o.fill.fore_color.rgb = rgb("2B3F9E")
            o.line.fill.background()
            o.shadow.inherit = False
    text(slide, MX, TOP + gh + 0.12, gw, 0.3, s["caption"], size=13, color=MUTE)
    rx = MX + gw + 0.6
    rw = W - MX - rx
    y = TOP + 0.2
    for i, (head, body) in enumerate(s["cards"]):
        badge(slide, rx, y, 0.55, i + 1, size=18)
        text(slide, rx + 0.8, y - 0.02, rw - 0.8, 0.5, head, size=22, color=NAVY,
             bold=True, anchor="m")
        text(slide, rx + 0.8, y + 0.58, rw - 0.8, 0.7, body, size=17)
        y += 1.5


def k_fit(prs, s, n, total):
    slide = frame(prs, s, n, total)
    lw = 4.9
    box(slide, MX, TOP, lw, 2.35)
    text(slide, MX + 0.3, TOP + 0.22, lw - 0.6, 0.35, "FITS AS IT IS", size=12,
         color=ORANGE, bold=True)
    text(slide, MX + 0.3, TOP + 0.65, lw - 0.6, 1.6, s["fits"], size=18,
         color=NAVY, bold=True, bullets="dot", gap=10)
    box(slide, MX, TOP + 2.6, lw, 2.2, fill=WARM)
    text(slide, MX + 0.3, TOP + 2.82, lw - 0.6, 0.35, "NEEDS ONE MORE STEP",
         size=12, color=ORANGE, bold=True)
    text(slide, MX + 0.3, TOP + 3.25, lw - 0.6, 1.5, s["more"], size=18,
         color=NAVY, bold=True)
    rx = MX + lw + 0.6
    rw = W - MX - rx
    text(slide, rx, TOP, rw, 0.3, "BRING", size=12, color=MUTE, bold=True)
    y = TOP + 0.45
    for item in s["bring"]:
        badge(slide, rx, y, 0.44, "✓", size=14)
        text(slide, rx + 0.65, y - 0.08, rw - 0.65, 0.6, item, size=20,
             anchor="m")
        y += 0.88


def k_costs(prs, s, n, total):
    slide = frame(prs, s, n, total)
    top = TOP + 0.4
    k = len(s["costs"])
    gap = 0.3
    cw = (W - 2 * MX - gap * (k - 1)) / k
    for i, (head, num, body) in enumerate(s["costs"]):
        x = MX + i * (cw + gap)
        mine = head == "Curate"
        box(slide, x, top, cw, 2.9, fill=WARM if mine else TINT)
        text(slide, x, top + 0.25, cw, 0.35, head.upper(), size=12,
             color=ORANGE if mine else MUTE, bold=True, align="c")
        text(slide, x, top + 0.7, cw, 1.1, num, size=48,
             color=ORANGE if mine else INDIGO, bold=True, align="c", anchor="m")
        text(slide, x + 0.25, top + 1.95, cw - 0.5, 0.85, body, size=16,
             align="c")
    text(slide, MX, top + 3.05, W - 2 * MX, 0.3, s["caption"], size=12,
         color=MUTE)
    text(slide, MX, 5.8, W - 2 * MX, 0.9, s["line"], size=20, color=NAVY,
         bold=True, anchor="m")


def k_help(prs, s, n, total):
    slide = frame(prs, s, n, total)
    top = TOP + 0.35
    lw = 5.3
    text(slide, MX, top, lw, 0.3, "THREE HABITS", size=12, color=MUTE, bold=True)
    y = top + 0.45
    for i, (head, body) in enumerate(s["habits"]):
        box(slide, MX, y, lw, 1.3)
        badge(slide, MX + 0.3, y + 0.4, 0.5, i + 1, fill=ORANGE)
        text(slide, MX + 1.05, y + 0.2, lw - 1.3, 0.4, head, size=18, color=NAVY,
             bold=True)
        text(slide, MX + 1.05, y + 0.62, lw - 1.3, 0.6, body, size=16)
        y += 1.45
    rx = MX + lw + 0.7
    rw = W - MX - rx
    text(slide, rx, top, rw, 0.3, "WHERE TO LOOK, IN THIS ORDER", size=12,
         color=MUTE, bold=True)
    y = top + 0.45
    for i, (head, body) in enumerate(s["ladder"]):
        badge(slide, rx, y + 0.08, 0.5, i + 1)
        text(slide, rx + 0.75, y, rw - 0.75, 0.4, head, size=18, color=NAVY,
             bold=True)
        text(slide, rx + 0.75, y + 0.4, rw - 0.75, 0.5, body, size=16)
        y += 1.08


KINDS = dict(title=k_title, end=k_title, goals=k_goals, shot=k_shot,
             fluor=k_fluor, stain=k_stain, signal=k_signal, sentence=k_sentence, journey=k_journey,
             cards3=k_cards3, cards4=k_cards4, screens=k_screens,
             handson=k_handson, flow=k_flow, buttons=k_buttons,
             unblind=k_unblind, files=k_files, wide=k_wide, problem=k_problem, fit=k_fit, costs=k_costs,
             help=k_help)


def build(out_path=OUT):
    _imports()
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(W), Inches(H)
    prs.core_properties.title = "From slide to spreadsheet"
    prs.core_properties.author = ""
    for n, s in enumerate(SLIDES, 1):
        KINDS[s["kind"]](prs, s, n, len(SLIDES))
    prs.save(out_path)
    return out_path


if __name__ == "__main__":
    print("wrote", build(sys.argv[1] if len(sys.argv) > 1 else OUT))
