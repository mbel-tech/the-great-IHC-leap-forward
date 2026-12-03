"""The optional steps of a study, and whether each is switched on.

One table, read by the stage scripts and by the app, so the sidebar, Run all
remaining and the scripts themselves cannot disagree about what a study does.
Like ls_layouts it reads no config at import and decodes no pixel.

A step is a `steps.<name>` bool in the study's config. Three of them change
what is measured and are OFF unless the study says otherwise:

  mask_artifacts      04g masks bright objects inside the tissue; the final
                      reformat blanks them and 05c drops the nuclei on them.
  censor_clipped      04j sets sections with too many clipped pixels aside and
                      marks the surviving clipped pixels as censored.
  propose_exclusions  04f proposes unmeasurable sections, which the final
                      reformat applies as exclusions.

The rest are checks nothing measured reads, and are ON unless switched off.

A STUDY THAT ALREADY RAN ONE OF THE THREE KEEPS IT ON. Its config was written
before the switch existed and says nothing, so "unset" cannot be read as "off"
there: the next reformat would quietly put masked pixels, censored sections and
excluded sections back into results already produced. Unset is therefore
answered from the output folder - the step's own summary file being there means
it ran - and only an explicit false turns it off. A study that ran any of the
three keeps all three on (older_study_measured): it was set up before there was
a switch, so it was going to run the rest too. Set up writes the value out
when the card is applied, and a new study has all of them written at birth.
"""

import glob
import os

#: name -> (default when the config is silent and nothing on disk says it ran,
#:          the app's stage ids the switch turns off, label, one plain line).
STEPS = {
    "mask_artifacts": (
        False, ("artifact_pcna", "artifact_perk"), "Mask artifacts",
        "Find bright objects inside the tissue (bubbles, aggregates, fibres), blank "
        "them in the analysis pictures and leave the nuclei on them out of the counts."),
    "censor_clipped": (
        False, ("censor_pcna", "censor_perk"), "Censor clipped pixels",
        "Set aside sections with 1% or more of their tissue at the camera's ceiling, "
        "and mark nuclei holding a clipped pixel so their intensity is not used."),
    "propose_exclusions": (
        False, ("exclusion",), "Propose unmeasurable sections",
        "Exclude sections with no tissue worth the name or no nuclear detail. Off, "
        "every section is kept unless you exclude it in the ROI curator."),
    "contact_sheets": (
        True, ("contactsheets",), "Contact sheets and gallery",
        "Pictures of every section side by side, for looking through the study."),
    "marker_identity": (
        True, ("channel_identity",), "Marker identity check",
        "Checks from the pictures which dye is which marker. Reports only."),
    "clipping_map": (
        True, ("saturation_map",), "Clipping map",
        "A figure of where clipped pixels fall across the slides."),
    "reagent_screen": (
        True, ("reagent_screen",), "Screen for negative reagent controls",
        "Looks for sections that were stained without the primary antibody."),
    "tissue_outlines": (
        True, ("tissue_outlines",), "Tissue outlines",
        "Draws an outline of the tissue on every section in the ROI curator, for "
        "you to check and correct in Outline mode. Measures nothing."),
}

#: The three that change what is measured.
MEASURED = ("mask_artifacts", "censor_clipped", "propose_exclusions")

#: stage id -> step name.
BY_STAGE = {sid: name for name, spec in STEPS.items() for sid in spec[1]}


def key(name):
    return "steps." + name


def label(name):
    return STEPS[name][2]


def ran(name, out_root):
    """True when the output folder holds the summary file a run of the step writes."""
    if not out_root:
        return False
    if name == "mask_artifacts":
        pattern = os.path.join(out_root, "artifacts", "artifact_summary*.csv")
    elif name == "censor_clipped":
        pattern = os.path.join(out_root, "reformatted", "*analysis_set*.csv")
    elif name == "propose_exclusions":
        pattern = os.path.join(out_root, "reformatted", "exclusion_candidates.csv")
    else:
        return False
    return bool(glob.glob(pattern))


def reachable(out_root):
    """True when `out_root` is set and is a folder this computer can see now."""
    return bool(out_root) and os.path.isdir(out_root)


def older_study_measured(cfg, out_root):
    """True when the study predates the switches and ran any of the measured three.

    Its file says nothing about all three, and one of them left its summary
    file. Such a study was set up to run all three (there was no switch), so
    the ones it has not reached yet stay on too: otherwise a study half way
    through would come out masked but not censored, a mix no earlier version
    could produce. A new study has all three written at birth, so this never
    applies to it.
    """
    if any(explicit(cfg, n) is not None for n in MEASURED):
        return False
    return any(ran(n, out_root) for n in MEASURED)


def explicit(cfg, name):
    """What the config says: True, False, or None when it is silent."""
    value = ((cfg or {}).get("steps") or {}).get(name)
    return value if isinstance(value, bool) else None


def enabled(cfg, name, out_root=None):
    """Whether step `name` is on for this study.

    `out_root` None takes the config's own; pass "" to ask what the config
    alone says (a study with no output folder yet).
    """
    said = explicit(cfg, name)
    if said is not None:
        return said
    if out_root is None:
        out_root = (cfg or {}).get("out_root") or ""
    if STEPS[name][0] or ran(name, out_root):
        return True
    return name in MEASURED and older_study_measured(cfg, out_root)


def kept_from_before(cfg, name, out_root=None):
    """True when the step is on only because the study already ran it."""
    return (explicit(cfg, name) is None and not STEPS[name][0]
            and enabled(cfg, name, out_root))


def resolved(cfg, out_root=None):
    """{name: on} for every step - what is written into a study's config."""
    return {name: enabled(cfg, name, out_root) for name in STEPS}


def stage_enabled(cfg, sid, out_root=None):
    """True unless stage `sid` belongs to a step that is switched off."""
    name = BY_STAGE.get(sid)
    return True if name is None else enabled(cfg, name, out_root)
