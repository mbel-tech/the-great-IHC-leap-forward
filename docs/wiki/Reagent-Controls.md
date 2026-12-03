# Negative reagent controls

A negative reagent control is a slide or section put through the same staining run as your samples, but stained without the primary antibody (secondary only), without the secondary antibody (primary only), with an isotype or non-immune IgG instead of it, with the primary pre-adsorbed with its peptide, or with no antibodies at all (unstained). Signal in that marker's channel is not expected to be specific staining: it is background from the secondary antibody, the detection system or the tissue's own autofluorescence.

The app keeps confirmed controls out of every group result, measures them on their own sheet, uses the secondary-only (no primary) ones to check how many nuclei the positivity cut wrongly calls positive, and uses the primary-only and unstained ones as the autofluorescence baseline for the autofluorescence flag.

## Which kind is it, and what is it used for?

| Kind in the list | What was left out | What it tests | What the app uses it for |
|---|---|---|---|
| Secondary only (no primary antibody) | The primary | The secondary binding on its own, plus autofluorescence | The reagent k check of the positivity cut, the corrected rate, and the autofluorescence flag when there is no baseline |
| Primary only (no secondary antibody) | The secondary | Autofluorescence (with an unconjugated primary nothing fluoresces for the marker) | The autofluorescence baseline the flag (06k) learns from, with unstained sections. Never the k check |
| Unstained (no antibodies at all) | Both | Autofluorescence only | The autofluorescence baseline, as above |
| Isotype / non-immune IgG | The specific primary, replaced | Specificity of the primary | Reported on its own; no check uses it |
| Primary pre-adsorbed with its peptide | The primary's target binding | Specificity of the primary | Reported on its own; no check uses it |

A "primary only" section counts as an autofluorescence baseline only for a plain indirect stain: no labelled tertiary reagent for that marker (streptavidin-fluorophore, tyramide) was applied, and no other marker's secondary on the same section can bind this primary (same host species). Otherwise choose **Other**. If your primary is directly conjugated to a fluorophore, a "primary only" section is a stained section, not a control.

The corrected rate subtracts the secondary-only controls' false positives. Those controls do not test non-specific binding of the primary itself, so their rate is a floor and the corrected rate can still be too high where the primary binds non-specifically.

## What a negative reagent control is not

- **Not a background disc.** The positivity cut comes from each section's own background discs, which are drawn on stained sections. The controls only check that cut and can suggest a multiplier; they never set it by themselves.
- **Not negative tissue.** Tissue that does not express the marker, stained normally, is a negative *tissue* control. The app treats it as an ordinary section.
- **Not your Control group.** "Control" in the sampling workbook is a treatment group. A negative reagent control says how a section was stained, not which animal or treatment it is.

This page says how to tell the app which sections are controls and what it does with them. The full detail is in the user guide's [Slides tab](https://github.com/mbel-tech/the-great-IHC-leap-forward/blob/main/docs/guides/user-guide.md#slides-tab) and [Choosing the multiplier from the negative reagent controls](https://github.com/mbel-tech/the-great-IHC-leap-forward/blob/main/docs/guides/user-guide.md#choosing-the-multiplier-from-the-negative-reagent-controls).

## How does the app know which sections are controls?

You tell it. **New study** asks **Negative reagent controls in this folder?** (**No**, the default, **Yes**, or **Not sure, check for me**); the answer is kept as *Negative reagent controls in this study* on the Study and folders card. Whatever the answer, the slide file names are scanned for words such as "no primary", "secondary only", "isotype", "pre-adsorbed", "unstained" and "negative control". With **Yes** or **Not sure**, or when a name clearly marks a control that is not yet answered, the list opens as the study is made. Later, open it from **Set up > Slides > Negative reagent controls…**.

**Does your lab mark controls its own way?** New study also asks **How does your lab mark negative reagent controls in file names?**, and the list has the same choice at its top:

- **Nothing special** (the default): only the name scan above.
- **A '-' at the end of the name**: `LS45_3a-.czi` or `LS53_2b-_A568.czi` is a clear no-primary match, ticked for you. It is off unless you choose it, because in the LS study a trailing `-` marks a re-scan, not a control.
- **Other text…**: your lab's own mark (for example `NEG2`), matched as a whole part of the name.

## What is in the list?

One row per candidate: a file whose name matched (the matching part highlighted), one already confirmed, one you added with **Add a file…**, or a section the signal screen proposed. For each row choose its **Kind**, the markers it controls, and **Accept**, **Not a control** or **Decide later**. A clear name match starts ticked as Accept; looser tokens (`NC`, `ctrl`, `neg`) are marked *ambiguous* and wait for you, as does everything the signal screen proposes. **Un-confirm** takes back a confirmed row. Nothing is decided until you press **Save**.

## What if I am not sure?

With **Not sure**, or **Yes** with nothing confirmed, *Screen for negative reagent controls* (01m, on Prepare) looks at the pictures and ranks sections that look like controls. They appear in the list as *proposed by the signal screen*, with its strip of pictures (`qc/reagent_screen.png`) at the top. It proposes; you decide. It cannot see isotype or pre-adsorbed controls, cannot tell a no-primary section from a failed stain or a non-expressing animal, and its thresholds are provisional. While the study says **Not sure** and some candidates are unanswered, 05b and 05c print a warning naming them and carry on: answer them, then run those stages again.

## Which stained sections is a control compared with?

The ones you pick with **Change pairing…** on its row come first. Otherwise: the stained sections on the same slide file, else the same animal's, else every stained section of the marker (study-wide, which crosses batches, so the level comparison is left out). Only sections with regions placed count. Choosing none in **Change pairing…** goes back to the default. After a change in pairing only, Save asks you to run *06a Per-ROI dataset* again (or *Build results*).

## What do I run again after Save?

When Save changes which sections are controls, it lists the stages to run again, in order, and the activity log repeats the list: 00 Read slide headers, 02 Pair the two marker passes (paired studies), 01 Export section overviews, 04n Order the ROI queue, 05b if you have tuned detection already, then 05c and the results. 05c and 06a also show Out of date by themselves; the earlier stages do not, which is why the list is given.

## What happens to a confirmed control?

It is curated, detected and measured like any other section, but kept out of every group comparison and out of the samples that set brightness and tune detection. It goes first in the ROI queue and is measured first, so a stopped run still reports it. Results reports it on its own: see [Results](Results#what-do-the-negative-reagent-controls-add-to-the-results).

## Can the controls set the positivity cut?

They can suggest it. With a no-primary control measured, 06a checks the multiplier k against it and the Results screen shows a **Reagent k check (provisional)** panel. **Use the suggested multiplier…** is the only way to change k. Settle it before you unblind. See [Results](Results#should-i-use-the-suggested-multiplier).

## What is the autofluorescence flag?

An optional, provisional flag on positive nuclei that look like the controls' false positives. Run *Per-nucleus shape and texture* (06l) and then *Autofluorescence flag* (06k) on Measure; see [Measure](Measure#the-autofluorescence-flag-06l-then-06k). No count changes.
