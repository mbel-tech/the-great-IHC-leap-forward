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
        cards=[
            ("Run a whole study", "From slide files to a results workbook, on a "
                                  "small demo study, with your own hands."),
            ("Explain it", "What the app does, where a person decides, and why the "
                           "result is blind."),
            ("Start your own", "What to bring, what to press first, and where to "
                               "look when you are stuck."),
        ],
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
        numbered=["Open **The Great IHC Leap Forward**.",
                  "On the Project screen press **Start the tutorial** "
                  "(or **Help > Tutorial…**).",
                  "If it asks for the demo study, choose the demo pack `.zip` as it "
                  "is. Stop at step 1, *Welcome*."],
        callout="Not opening? Raise a hand now and we pair you with a neighbour.",
        shot="12-tutorial.png",
        notes="Walk the room while people do this. Anyone whose app does not open, "
              "or who has no demo pack, pairs up with a neighbour now; do not debug "
              "an installer in front of the room. The demo pack is on the USB "
              "sticks. Everyone should see the tutorial panel on the right with "
              "'1 of 18, Welcome'.",
    ),
    dict(
        kind="fluor", section="Optional primer · skip if not needed",
        title="Primer: what fluorescence is",
        chain=[("Light in", "The microscope shines light of one colour on the "
                            "section."),
               ("Dye", "A fluorescent dye (fluorophore) absorbs it."),
               ("Light out", "The dye gives back light of a longer wavelength: "
                             "a different colour."),
               ("Camera", "A filter lets only that colour through. Brighter "
                          "pixel, more dye.")],
        dyes=[("DAPI", "violet in, blue out", "3B6FE0"),
              ("AF488", "blue in (about 488 nm), green out", "2E9E4F"),
              ("AF568", "yellow-green in (about 568 nm), orange-red out",
               "E8590C")],
        line="Each dye is photographed on its own, one after the other. Each "
             "picture is one **channel** of the scan.",
        notes="Optional: skip this and the next two slides if the room knows "
              "immunofluorescence. Fluorescence in one breath: light of one "
              "colour goes in, the dye absorbs it and gives back light of "
              "another, redder colour, and a filter in front of the camera lets "
              "only that through. Because each dye has its own pair of colours, "
              "several can sit in the same section and be photographed "
              "separately.",
    ),
    dict(
        kind="antibody", section="Optional primer · skip if not needed",
        title="Primer: two antibodies and a dye",
        chain=[("Target", "The protein you want to see, in the tissue.",
                "for example pERK"),
               ("Primary antibody (AB I)", "Recognises the target and binds "
                                           "to it. It carries no dye.",
                "for example made in rabbit"),
               ("Secondary antibody (AB II)", "Recognises antibodies of that "
                                              "species, and carries the dye.",
                "for example anti-rabbit with AF568")],
        points=[("Why two?", "One labelled secondary works with many primaries, "
                             "and several secondaries bind each primary, so the "
                             "signal is brighter."),
                ("DAPI needs no antibody", "It binds DNA directly, so it lights "
                                           "up every nucleus."),
                ("Controls", "A section stained without the primary shows what "
                             "the secondary and the tissue give on their own.")],
        notes="Optional. Immunohistochemistry by fluorescence is indirect: the "
              "primary antibody finds the protein, the secondary antibody finds "
              "the primary and brings the dye. DAPI is different: it is a dye "
              "that binds DNA itself, so it marks every nucleus whatever the "
              "cell is doing. A no-primary control tells you how much signal is "
              "not your protein; the app can use such controls, but that is "
              "beyond today.",
    ),
    dict(
        kind="shot", section="Optional primer · skip if not needed",
        title="Primer: from dye to channel to count",
        lead="In the app, a dye is a **channel** and you give it the "
             "**marker**'s name.",
        bullets=["**DAPI** shows where every nucleus is. The app finds nuclei "
                 "on it.",
                 "**Marker channels** (here pERK on AF568, PCNA on AF488) are "
                 "measured inside each nucleus.",
                 "A nucleus is **positive** when its marker is clearly above "
                 "that section's own background."],
        callout="Tissue also glows a little by itself, and a pure white pixel "
                "has lost its number. The app checks for both.",
        shot="15-multiplex-channels.png", crop=(0, 0, 0.36, 0.55),
        notes="Optional. This ties the biology to what they will see on screen: "
              "the channel table in Set up, where each dye the scanner recorded "
              "is given the name of the marker it carries. DAPI is the map of "
              "nuclei; the markers are measured inside those nuclei; positive "
              "means clearly above that section's own background. Autofluorescence "
              "and saturation are the two things that spoil a measurement, and "
              "the app flags both.",
    ),
    dict(
        kind="stats", section="The picture",
        title="The problem",
        stats=[("2,572", "brain sections"), ("222", "slide files"),
               ("12", "animals")],
        caption="One study: the LS study this app was built for.",
        points=["Far too many sections to measure by hand.",
                "Hand measurement drifts between people and between days.",
                "It is hard to stay blind when you look at every section "
                "yourself."],
        notes="These are the real numbers of the study the app was written for. "
              "Nobody measures two and a half thousand sections by hand and stays "
              "consistent, and nobody stays blind to treatment while doing it. That "
              "is the problem the app exists to solve.",
    ),
    dict(
        kind="sentence", section="The picture",
        title="What it does, in one sentence",
        left=("In", "Zeiss CZI whole-slide scans of brain sections"),
        right=("Out", "Counts of marker-positive cells per brain region, "
                      "per animal"),
        line="The program does the repetitive work and asks a person only where "
             "judgement is needed.",
        notes="One sentence to remember: from whole-slide scans to counts of "
              "positive cells per region per animal. Everything in between is "
              "either automatic or a decision the app asks you to make and "
              "remembers.",
    ),
    dict(
        kind="journey", section="The picture",
        title="The journey in five parts",
        parts=[("Read and check", "Every slide file is listed and checked; every "
                                  "section is saved as a small picture."),
               ("Standardise", "Each section is cleaned, turned upright, centred "
                               "and resized to the same square."),
               ("Curate", "You match each section to an atlas plate and draw the "
                          "regions to measure."),
               ("Measure", "Your regions go back onto the full-resolution scan; "
                           "every nucleus is found and the marker measured."),
               ("Unblind and report", "Only now are animals joined to their "
                                      "treatment groups; the spreadsheets are "
                                      "written.")],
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
                "Exclusions and rotations are made automatically, and you can "
                "reverse any exclusion. Atlas matching is always done by a person."),
               ("Nothing is deleted",
                "A section that is set aside keeps a flag saying so and why. You "
                "can bring it back later without re-reading any scans."),
               ("Blind until the end",
                "No stage before Unblind on the Results screen reads which "
                "treatment group an animal is in.")],
        notes="These three rules are why the numbers can be trusted. If someone "
              "asks about Shotgun: it is an optional slide deck that can use the "
              "groups earlier, only if you choose them for it in Set up; answer 'I "
              "am not using Shotgun' there and the study stays blind to the end.",
    ),
    dict(
        kind="shot", section="The picture",
        title="Where you decide",
        lead="One stop that matters: the **ROI curator**.",
        bullets=["Bring back any section that was set aside by mistake.",
                 "Match each section to its atlas plate.",
                 "Draw the outline of each brain region."],
        callout="Everything else is a button.",
        shot="11-roi-curator.png",
        notes="This is the screen where your judgement shapes the results, and it "
              "is where we will spend the longest block today. The other screens "
              "are a matter of pressing Run all remaining and reading what comes "
              "back.",
    ),
    dict(
        kind="cards4", section="The picture",
        title="What it does not do",
        cards=[("It does not match the atlas for you",
                "Automatic atlas matching was tried twice on this data and failed. "
                "A person does it, in the ROI curator."),
               ("It is not instant",
                "Nucleus detection runs on the CPU and takes hours on a real "
                "study. It can be stopped and resumed."),
               ("It does not draw the figures yet",
                "The R figure steps are switched off in the app for now. The "
                "spreadsheets are written in full."),
               ("It does not hide a failure",
                "A run that skipped work says so and shows as not done. Partial "
                "runs never replace a complete output.")],
        notes="Say these plainly; this audience will ask. The honest-failure point "
              "matters most for trust: if a stage could not do part of its work, "
              "it tells you rather than showing a green tick.",
    ),
    dict(
        kind="screens", section="The picture",
        title="Six screens, top to bottom",
        points=[("Do them in order", "Project, Set up, Prepare, Curate, Measure, "
                                     "Results. Each shows how far it has got."),
                ("Next up", "The Project screen names the one thing to do now. "
                            "Press **Go**."),
                ("Your part", "Every screen opens with a blue line saying what "
                              "you do there."),
                ("Press (i)", "Every screen, stage and setting has one, with a "
                              "plain explanation.")],
        shot="01-project.png", strip="10-step-list.png",
        notes="This is the whole map of the app. If you remember one thing from "
              "this slide: when unsure, go back to Project and read Next up. Now "
              "we stop talking and start clicking.",
    ),
    dict(
        kind="handson", section="Hands-on 1 · Project", time="0:20-0:22",
        title="Project: where the study stands",
        steps=("Welcome", "The Project screen"),
        notice=["**Next up** names the one thing to do now; **Go** takes you "
                "there.",
                "The step list on the left shows how far each screen has got."],
        done="You know which screen to go to next.",
        shot="01-project.png",
        notes="Lead tutorial steps 1 and 2 from the projector: read the panel on "
              "the right aloud, press Next. Check everyone has the orange box "
              "pointing at the step list. Two minutes; do not linger.",
    ),
    dict(
        kind="handson", section="Hands-on 1 · Set up", time="0:22-0:28",
        title="Set up: telling the app about your slides",
        steps=("Your slides", "Settings from the slides", "Markers and atlas"),
        notice=["Pixel size, the file-name rule and the channels are read from "
                "the slide files, so there is little to type.",
                "The Slides tab lists every slide file and what its name was "
                "read as. A red row needs fixing before you go on.",
                "In your own study, press **Apply** on any card you change."],
        done="No red rows on the Slides tab.",
        shot="02-setup-slides.png",
        notes="Steps 3 to 5. Everyone presses Read settings from the slides and "
              "watches it fill in. Say that the demo study is already filled in; "
              "in their own study this is where they would name the markers and "
              "choose the atlas. Commonly missed: the tabs across the top of Set "
              "up.",
    ),
    dict(
        kind="handson", section="Hands-on 2 · Prepare", time="0:28-0:35",
        title="Prepare: the automatic part",
        steps=("Prepare runs by itself", "Pictures of every scene",
               "Colour composites", "Look at the pictures"),
        notice=["Press **Run all remaining**. The quick stages run for real.",
                "On the slow steps press **Use ready-made results**.",
                "Good tissue is evenly lit. Clipped areas (pure white) cannot be "
                "measured."],
        done="The pictures are open and you have looked at a few scenes.",
        shot="05-prepare.png",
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
        notice=["Press **Build page** to open the curator.",
                "Pick the atlas plate that matches the section, with the arrows.",
                "**Guided mode** walks the plate's regions one at a time and "
                "asks you to outline each.",
                "**Review** is where whole sections are kept or excluded."],
        done="You have found the plate arrows, guided mode and Review.",
        shot="11-roi-curator.png",
        notes="Steps 10 and 11. Do one section on the projector, slowly: choose "
              "the plate, switch on guided mode, outline two regions. Say that "
              "Rotate only turns the view. This demonstration is what they copy in "
              "the next step, so do not rush it.",
    ),
    dict(
        kind="flow", section="Hands-on 3 · Curate", time="0:42-0:57",
        title="Your turn: two practice sections",
        steps=("Practise on two sections",),
        flow=[("Match the plate", "Find the atlas plate that looks like your "
                                  "section."),
              ("Outline the regions", "Every region guided mode asks for, on "
                                      "both sections."),
              ("Press Done", "In the curator's bar, when both sections are "
                             "outlined."),
              ("Compare", "How much each region overlaps an "
                                      "expert's, drawn dashed on the section.")],
        callout="**Try again** clears your outlines on the two sections. "
                "**Carry on** moves to the next step.",
        tip="About 15 minutes. The comparison is feedback, not a grade.",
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
        line="The next stages only see your curation after the export.",
        sub="Your work in the curator is saved as you go, but Measure reads the "
            "exported file. If Measure seems to ignore your latest outlines, you "
            "have not exported.",
        shot="06-curate.png",
        notes="One habit to take home. In the tutorial the button just says Done; "
              "in a real study it says Done: export and go to Measure. Forgetting "
              "to export is the most common reason a new user thinks their "
              "curation was lost.",
    ),
    dict(
        kind="handson", section="Hands-on 4 · Measure", time="0:57-1:04",
        title="Measure: counting nuclei in your regions",
        steps=("Place the regions on the slide",
               "Signal quality and detection settings", "Find and count nuclei"),
        notice=["Press **Run all remaining**: your outlines go back onto the "
                "full-resolution slide.",
                "Open the report to see what a healthy section looks like.",
                "Finding nuclei is the slowest stage. Today: **Use ready-made "
                "results**."],
        done="Every section is measured.",
        shot="07-measure.png", inset="14-overlay-crop.png",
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
        line="This is the first moment the program reads the treatment groups.",
        bullets=["Press **Run** on *Join the experiment*.",
                 "The box **Unblind the analysis?** opens and shows which "
                 "sampling workbook will be read.",
                 "Press **Unblind and run**.",
                 "**Run all remaining** never unblinds; it always waits for "
                 "you."],
        shots=("09-unblind-dialog.png", "13-sheet-match.png"),
        notes="Step 16. Pause before anyone presses the button and make the "
              "point: up to now nobody, including the program, knew which fish "
              "had which treatment. The demo workbook has made-up groups. In a "
              "real study you unblind once regions and detection settings are "
              "final.",
    ),
    dict(
        kind="files", section="Hands-on 5 · Results", time="1:08-1:12",
        title="Results: the workbook",
        steps=("Build the tables", "Done"),
        files=[("roi_dataset.xlsx",
                "One row per region per animal. **Use this one for statistics**: "
                "the animal is the unit of comparison."),
               ("roi_dataset_by_slide.xlsx",
                "One level finer, to show spread within an animal. Slides are "
                "not independent replicates; do not test on this sheet.")],
        callout="Look at the **coverage sheet** first: some animals may have few "
                "measurable sections.",
        shot="08-results.png",
        notes="Steps 17 and 18. Everyone presses Run to build the tables, then "
              "Open results, and opens roi_dataset.xlsx. Show a row on the "
              "projector: region, animal, counts. Then they press Next to reach "
              "Done. Congratulate them: that was a whole study.",
    ),
    dict(
        kind="fit", section="Your own study",
        title="Does your study fit, and what to bring",
        fits=["Zeiss CZI whole-slide scans",
              "Salmon (Vindas atlas) or zebrafish (Wullimann 1996 atlas)"],
        more="Another species? Add your own atlas first, from Fiji ROIs: see "
             "*Adding your own atlas* in the wiki.",
        bring=["A folder of CZI slides. It is read only; nothing is moved.",
               "An output folder with space: about [N] GB for [N] sections.",
               "The section thickness, the one number a slide file cannot know.",
               "A name for each marker channel, such as pERK for AF568.",
               "The sampling workbook: which animal is in which group."],
        notes="Check the fit before planning anything. CZI scans of salmon or "
              "zebrafish work today. Another species means adding an atlas first; "
              "that is documented but is not part of today. Then the five things "
              "to gather. Fill in the disk space figure from your own study "
              "before the day.",
    ),
    dict(
        kind="cards4", section="Your own study",
        title="File > New project asks for very little",
        numbered_cards=True,
        cards=[("Two folders",
                "The slides, and an output folder. Everything the study makes "
                "goes in the output folder, so a study is one folder you can "
                "move or copy."),
               ("Section thickness", "In micrometres."),
               ("Which atlas",
                "Salmon or zebrafish, both ready-made, or your own, added "
                "afterwards in Set up."),
               ("Marker names",
                "One for each marker channel. Optionally the sampling workbook, "
                "which is then checked straight away.")],
        footline="The rest is read from the slide headers. If the file names "
                 "need a rule, the file-name guide asks for one example name and "
                 "writes the pattern itself.",
        notes="Four things, then the app reads the rest from the slide files. If "
              "there is time, open File > New project on the projector and show "
              "the dialog without finishing it. Mention that File > Import "
              "settings starts a second study from the first one's settings.",
    ),
    dict(
        kind="costs", section="Your own study",
        title="What a real study costs you",
        costs=[("Prepare", "[N] h", "Runs by itself."),
               ("Curate", "[N] min", "Per section. This is your time."),
               ("Measure", "[N] h", "Unattended. Stop and resume as you like."),
               ("Disk", "[N] GB", "For the output folder.")],
        caption="Figures from [your study: N sections, N animals, which "
                "computer].",
        line="Re-running is safe: stages skip work that is already done, so "
             "running one again only fills the gaps.",
        notes="Replace the placeholders with figures from your own study before "
              "the day, and say which computer they come from. Supervisors plan "
              "people's time from this slide, so give honest numbers, not hopeful "
              "ones. This slide can be cut if the session is running late.",
    ),
    dict(
        kind="help", section="Your own study",
        title="When you are stuck",
        habits=[("Press (i)", "On every screen, stage and setting."),
                ("Always export", "The next stages only see curation after the "
                                  "export."),
                ("Run it again", "Re-running is safe; it only fills the gaps.")],
        ladder=[("In the app", "The (i) buttons and the Next up card"),
                ("Help > User guide", "Step by step, every option"),
                ("Help > Wiki", "Short question-led pages, with Troubleshooting"),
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


def picture(slide, name, x, y, w, h, align="c", border=True, crop=None):
    """Fit a screenshot inside the frame (x, y, w, h) without stretching it.

    crop is (left, top, right, bottom), each the share of the picture cut off.
    """
    path = os.path.join(SHOTS, name)
    with Image.open(path) as im:
        iw, ih = im.size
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
        text(slide, x + 0.5, yy, w - 0.5, 0.36, st, size=16, color=NAVY,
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
        box(slide, x, TOP, cw, 2.35)
        badge(slide, x + 0.3, TOP + 0.3, 0.5, i + 1)
        text(slide, x + 0.95, TOP + 0.3, cw - 1.2, 0.5, head, size=20, color=NAVY,
             bold=True, anchor="m")
        text(slide, x + 0.3, TOP + 1.0, cw - 0.6, 1.2, body, size=16)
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
    lw = 4.5
    y = TOP
    if s.get("lead"):
        text(slide, MX, y, lw, 0.9, s["lead"], size=22, color=NAVY)
        y += 1.1
    if s.get("numbered"):
        for i, item in enumerate(s["numbered"]):
            badge(slide, MX, y, 0.44, i + 1, size=14)
            text(slide, MX + 0.62, y + 0.04, lw - 0.62, 1.0, item, size=16)
            y += 1.05
    if s.get("bullets"):
        text(slide, MX, y, lw, 2.2, s["bullets"], size=16, bullets="dot", gap=10)
        y += 2.0
    if s.get("callout"):
        callout(slide, MX, 5.55, lw, 0.95, s["callout"])
    picture(slide, s["shot"], MX + lw + 0.4, TOP, W - 2 * MX - lw - 0.4, 4.75,
            crop=s.get("crop"))


def k_stats(prs, s, n, total):
    slide = frame(prs, s, n, total)
    cw, gap = 3.84, 0.3
    for i, (num, label) in enumerate(s["stats"]):
        x = MX + i * (cw + gap)
        box(slide, x, TOP, cw, 2.0)
        text(slide, x, TOP + 0.2, cw, 1.1, num, size=66, color=INDIGO, bold=True,
             align="c", anchor="m")
        text(slide, x, TOP + 1.35, cw, 0.4, label, size=16, color=INK, align="c")
    text(slide, MX, TOP + 2.15, 8, 0.3, s["caption"], size=12, color=MUTE)
    text(slide, MX, 4.75, W - 2 * MX, 1.8, s["points"], size=20, bullets="dot",
         gap=10)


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
    x, y, ch = MX, TOP + 0.55, 3.5
    for i, (head, body) in enumerate(s["parts"]):
        you = i == s["you"]
        box(slide, x, y, cw, ch, fill=WARM if you else TINT,
            line=ORANGE if you else None)
        badge(slide, x + 0.25, y + 0.25, 0.5, i + 1,
              fill=ORANGE if you else INDIGO)
        text(slide, x + 0.25, y + 0.95, cw - 0.5, 0.8, head, size=18, color=NAVY,
             bold=True)
        text(slide, x + 0.25, y + 1.75, cw - 0.5, ch - 1.9, body, size=14)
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
        text(slide, x + 0.25, y + 0.7, cw - 0.5, ch - 0.8, body, size=14)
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
        text(slide, x + 0.7, yy + 0.3, dw - 0.7, 0.6, what, size=14)
    callout(slide, MX, 5.75, W - 2 * MX, 0.8, s["line"], size=16)


def k_antibody(prs, s, n, total):
    slide = frame(prs, s, n, total)
    lw, bw = 7.0, 2.05
    gap = (lw - 3 * bw) / 2
    y = TOP + 0.3
    fills = (TINT, INDIGO, ORANGE)
    for i, (head, body, eg) in enumerate(s["chain"]):
        x = MX + i * (bw + gap)
        b = box(slide, x, y, bw, 1.1, fill=fills[i])
        tf = b.text_frame
        tf.word_wrap = True
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        tf.paragraphs[0].alignment = PP_ALIGN.CENTER
        _runs(tf.paragraphs[0], head, 15, NAVY if i == 0 else WHITE, bold=True)
        text(slide, x, y + 1.3, bw, 1.3, body, size=14)
        text(slide, x, y + 2.35, bw, 0.6, eg, size=13, color=MUTE)
        if i:
            ar = slide.shapes.add_shape(MSO_SHAPE.LEFT_ARROW,
                                        Inches(x - gap + 0.06), Inches(y + 0.4),
                                        Inches(gap - 0.12), Inches(0.3))
            ar.fill.solid()
            ar.fill.fore_color.rgb = rgb(MUTE)
            ar.line.fill.background()
            ar.shadow.inherit = False
            text(slide, x - gap, y + 0.08, gap, 0.28, "binds to", size=10,
                 color=MUTE, align="c")
    star = slide.shapes.add_shape(MSO_SHAPE.STAR_5_POINT,
                                  Inches(MX + lw - 0.42), Inches(y - 0.42),
                                  Inches(0.75), Inches(0.75))
    star.fill.solid()
    star.fill.fore_color.rgb = rgb("FFC53D")
    star.line.color.rgb = rgb(WHITE)
    star.shadow.inherit = False
    text(slide, MX + lw - 1.6, y - 0.42, 1.1, 0.3, "the dye", size=12,
         color=MUTE, align="r")
    callout(slide, MX, 5.75, lw, 0.8,
            "**AB I finds the protein. AB II finds AB I and brings the light.**",
            size=15)
    rx = MX + lw + 0.6
    rw = W - MX - rx
    yy = TOP
    for head, body in s["points"]:
        box(slide, rx, yy, rw, 1.5)
        text(slide, rx + 0.3, yy + 0.15, rw - 0.6, 0.35, head, size=17,
             color=NAVY, bold=True)
        text(slide, rx + 0.3, yy + 0.55, rw - 0.6, 0.9, body, size=14)
        yy += 1.65


def k_cards3(prs, s, n, total):
    slide = frame(prs, s, n, total)
    cw, gap, ch = 3.84, 0.3, 4.3
    for i, (head, body) in enumerate(s["cards"]):
        x = MX + i * (cw + gap)
        box(slide, x, TOP, cw, ch)
        badge(slide, x + 0.35, TOP + 0.35, 0.6, i + 1, size=20)
        text(slide, x + 0.35, TOP + 1.2, cw - 0.7, 1.0, head, size=22, color=NAVY,
             bold=True)
        text(slide, x + 0.35, TOP + 2.2, cw - 0.7, ch - 2.4, body, size=16)


def k_cards4(prs, s, n, total):
    slide = frame(prs, s, n, total)
    foot = s.get("footline")
    gap = 0.3
    cw = (W - 2 * MX - gap) / 2
    ch = 1.85 if foot else 2.2
    for i, (head, body) in enumerate(s["cards"]):
        x = MX + (i % 2) * (cw + gap)
        y = TOP + (i // 2) * (ch + gap)
        box(slide, x, y, cw, ch)
        if s.get("numbered_cards"):
            badge(slide, x + 0.3, y + 0.3, 0.5, i + 1)
        else:
            badge(slide, x + 0.3, y + 0.3, 0.5, "×", fill=ORANGE, size=20)
        text(slide, x + 1.0, y + 0.3, cw - 1.3, 0.5, head, size=20, color=NAVY,
             bold=True, anchor="m")
        text(slide, x + 1.0, y + 0.88, cw - 1.3, ch - 1.0, body, size=15)
    if foot:
        text(slide, MX, TOP + 2 * ch + gap + 0.3, W - 2 * MX, 0.8, foot, size=16,
             color=INK)


def k_screens(prs, s, n, total):
    slide = frame(prs, s, n, total)
    _, (sx, sy, sw, sh) = picture(slide, s["strip"], MX, TOP, 1.7, 4.9, align="l")
    tx = MX + sw + 0.45
    tw = 3.7
    y = TOP
    for head, body in s["points"]:
        text(slide, tx, y, tw, 0.35, head, size=18, color=NAVY, bold=True)
        text(slide, tx, y + 0.38, tw, 0.8, body, size=14)
        y += 1.22
    px = tx + tw + 0.4
    picture(slide, s["shot"], px, TOP, W - MX - px, 4.9, align="r")


def k_handson(prs, s, n, total):
    slide = frame(prs, s, n, total)
    lw = 4.6
    y = steps_panel(slide, s["steps"], MX, TOP, lw)
    y += 0.2
    text(slide, MX, y, lw, 0.3, "WHAT TO NOTICE", size=12, color=MUTE, bold=True)
    text(slide, MX, y + 0.38, lw, 5.45 - y - 0.4, s["notice"], size=14,
         bullets="dot", gap=7)
    box(slide, MX, 5.75, lw, 0.9, fill=WARM)
    text(slide, MX + 0.25, 5.75, lw - 0.5, 0.9,
         "**Done when:** " + s["done"], size=14, anchor="m")
    px = MX + lw + 0.4
    _, (ix, iy, iw, ih) = picture(slide, s["shot"], px, TOP, W - MX - px, 4.9)
    if s.get("inset"):
        d = 1.9
        fx, fy = ix + iw - d - 0.15, iy + ih - d + 0.55
        box(slide, fx - 0.06, fy - 0.06, d + 0.12, d + 0.12, fill=WHITE,
            line=LINE, radius=0.04)
        picture(slide, s["inset"], fx, fy, d, d, border=False)


def k_flow(prs, s, n, total):
    slide = frame(prs, s, n, total)
    steps_panel(slide, s["steps"], MX, TOP, 6)
    text(slide, W - MX - 6, TOP + 0.38, 6, 0.36, s["tip"], size=16, color=INK,
         align="r", anchor="m")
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
        text(slide, x + 0.25, y + 1.4, cw - 0.5, ch - 1.5, body, size=14)
        if i < k - 1:
            ar = slide.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW,
                                        Inches(x + cw + 0.08),
                                        Inches(y + ch / 2 - 0.15),
                                        Inches(gap - 0.16), Inches(0.3))
            ar.fill.solid()
            ar.fill.fore_color.rgb = rgb(ORANGE)
            ar.line.fill.background()
            ar.shadow.inherit = False
    callout(slide, MX, 5.7, W - 2 * MX, 0.85, s["callout"], size=16)


def k_buttons(prs, s, n, total):
    slide = frame(prs, s, n, total)
    lw = 5.6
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
    text(slide, MX, y + 0.15, lw, 1.0, s["line"], size=22, color=NAVY, bold=True)
    text(slide, MX, y + 1.2, lw, 1.5, s["sub"], size=15)
    px = MX + lw + 0.4
    picture(slide, s["shot"], px, TOP, W - MX - px, 4.9)


def k_unblind(prs, s, n, total):
    slide = frame(prs, s, n, total)
    callout(slide, MX, TOP, W - 2 * MX, 0.8, "**" + s["line"] + "**", size=20)
    lw = 4.3
    y = steps_panel(slide, s["steps"], MX, TOP + 1.05, lw)
    text(slide, MX, y + 0.15, lw, 3.0, s["bullets"], size=14, bullets="num",
         gap=7)
    x1 = MX + lw + 0.4
    w1 = 3.3
    _, (_, py, _, ph) = picture(slide, s["shots"][0], x1, TOP + 1.05, w1, 3.6)
    text(slide, x1, py + ph + 0.12, w1, 0.5,
         "The box that opens when you press Run", size=12, color=MUTE)
    x2 = x1 + w1 + 0.3
    _, (_, py, _, ph) = picture(slide, s["shots"][1], x2, TOP + 1.05,
                                W - MX - x2, 3.6)
    text(slide, x2, py + ph + 0.12, W - MX - x2, 0.5,
         "The sampling workbook, matched to the animals", size=12, color=MUTE)


def k_files(prs, s, n, total):
    slide = frame(prs, s, n, total)
    lw = 5.9
    y = steps_panel(slide, s["steps"], MX, TOP, lw) + 0.15
    for name, body in s["files"]:
        box(slide, MX, y, lw, 1.3)
        text(slide, MX + 0.25, y + 0.12, lw - 0.5, 0.35, name, size=16,
             color=INDIGO, bold=True)
        text(slide, MX + 0.25, y + 0.5, lw - 0.5, 0.8, body, size=13.5)
        y += 1.42
    px = MX + lw + 0.4
    picture(slide, s["shot"], px, TOP, W - MX - px, 3.75)
    callout(slide, px, 5.7, W - MX - px, 0.85, s["callout"], size=14)


def k_fit(prs, s, n, total):
    slide = frame(prs, s, n, total)
    lw = 4.9
    box(slide, MX, TOP, lw, 2.35)
    text(slide, MX + 0.3, TOP + 0.22, lw - 0.6, 0.35, "FITS AS IT IS", size=12,
         color=ORANGE, bold=True)
    text(slide, MX + 0.3, TOP + 0.65, lw - 0.6, 1.6, s["fits"], size=17,
         color=NAVY, bold=True, bullets="dot", gap=10)
    box(slide, MX, TOP + 2.6, lw, 2.2, fill=WARM)
    text(slide, MX + 0.3, TOP + 2.82, lw - 0.6, 0.35, "NEEDS ONE MORE STEP",
         size=12, color=ORANGE, bold=True)
    text(slide, MX + 0.3, TOP + 3.25, lw - 0.6, 1.5, s["more"], size=15)
    rx = MX + lw + 0.6
    rw = W - MX - rx
    text(slide, rx, TOP, rw, 0.3, "BRING", size=12, color=MUTE, bold=True)
    y = TOP + 0.45
    for item in s["bring"]:
        badge(slide, rx, y, 0.44, "✓", size=14)
        text(slide, rx + 0.65, y - 0.08, rw - 0.65, 0.6, item, size=16,
             anchor="m")
        y += 0.88


def k_costs(prs, s, n, total):
    slide = frame(prs, s, n, total)
    k = len(s["costs"])
    gap = 0.3
    cw = (W - 2 * MX - gap * (k - 1)) / k
    for i, (head, num, body) in enumerate(s["costs"]):
        x = MX + i * (cw + gap)
        mine = head == "Curate"
        box(slide, x, TOP, cw, 2.9, fill=WARM if mine else TINT)
        text(slide, x, TOP + 0.25, cw, 0.35, head.upper(), size=12,
             color=ORANGE if mine else MUTE, bold=True, align="c")
        text(slide, x, TOP + 0.7, cw, 1.1, num, size=48,
             color=ORANGE if mine else INDIGO, bold=True, align="c", anchor="m")
        text(slide, x + 0.25, TOP + 1.95, cw - 0.5, 0.85, body, size=14,
             align="c")
    text(slide, MX, TOP + 3.05, W - 2 * MX, 0.3, s["caption"], size=12,
         color=MUTE)
    text(slide, MX, 5.55, W - 2 * MX, 0.9, s["line"], size=20, color=NAVY,
         bold=True, anchor="m")


def k_help(prs, s, n, total):
    slide = frame(prs, s, n, total)
    lw = 5.3
    text(slide, MX, TOP, lw, 0.3, "THREE HABITS", size=12, color=MUTE, bold=True)
    y = TOP + 0.45
    for i, (head, body) in enumerate(s["habits"]):
        box(slide, MX, y, lw, 1.3)
        badge(slide, MX + 0.3, y + 0.4, 0.5, i + 1, fill=ORANGE)
        text(slide, MX + 1.05, y + 0.2, lw - 1.3, 0.4, head, size=18, color=NAVY,
             bold=True)
        text(slide, MX + 1.05, y + 0.62, lw - 1.3, 0.6, body, size=14)
        y += 1.45
    rx = MX + lw + 0.7
    rw = W - MX - rx
    text(slide, rx, TOP, rw, 0.3, "WHERE TO LOOK, IN THIS ORDER", size=12,
         color=MUTE, bold=True)
    y = TOP + 0.45
    for i, (head, body) in enumerate(s["ladder"]):
        badge(slide, rx, y + 0.08, 0.5, i + 1)
        text(slide, rx + 0.75, y, rw - 0.75, 0.4, head, size=18, color=NAVY,
             bold=True)
        text(slide, rx + 0.75, y + 0.4, rw - 0.75, 0.5, body, size=14)
        y += 1.08


KINDS = dict(title=k_title, end=k_title, goals=k_goals, shot=k_shot,
             stats=k_stats, fluor=k_fluor, antibody=k_antibody, sentence=k_sentence, journey=k_journey,
             cards3=k_cards3, cards4=k_cards4, screens=k_screens,
             handson=k_handson, flow=k_flow, buttons=k_buttons,
             unblind=k_unblind, files=k_files, fit=k_fit, costs=k_costs,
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
