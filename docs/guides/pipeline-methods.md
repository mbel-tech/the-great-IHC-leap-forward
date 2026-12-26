---
title: "Automated regional quantification of nuclei and marker immunofluorescence in salmon whole-brain sections"
subtitle: "Image-analysis methods, from Zeiss CZI whole-slide scans to a per-nucleus measurement table"
---

# Overview

This document describes the image-analysis workflow implemented for the whole-brain
immunofluorescence dataset, from the moment a Zeiss CZI whole-slide scan is opened to the moment
a table of individual nuclei with their marker intensities exists and has been reduced to
per-region densities. It is written to be read as the Methods section of a paper: every step is
described once, in the order it runs, and every external library is named at the point where it
does the work. A full reference list follows at the end.

The workflow has four properties that shape everything below and are stated here once.

**One reader owns the measured pixels.** Three CZI readers were benchmarked and each is used for
exactly one purpose. If a number derived from a pixel appears in a figure or a table, that pixel
was read by pylibCZIrw, Zeiss's own library.

**The pipeline proposes and an operator adjudicates.** Three steps cannot be batched — the
adjudication of excluded sections, the assignment of an atlas level, and the placement of the
regions of interest. Automatic level assignment was implemented twice and measured to fail on
these data, so it is done by hand, as the published tool for the same task also does.

**Analysis is blinded by construction.** Every intermediate file is keyed by animal identifier
alone. The treatment group is first read at stage 06b, which is beyond the scope of this
document.

**Every stage is resumable and every decision is reversible.** Long stages checkpoint per item
and atomically; exclusions are recorded as flags rather than deletions, so a section that was
set aside can be reinstated without re-reading anything.

![**Figure 1. The workflow.** Stages run top to bottom. Fill colour records which reader
decoded the pixels; a bold red outline marks a step where an operator decides; the right-hand
column names the file each stage leaves behind. The dashed line is the blinding
boundary.](img/workflow.png)

\newpage

# 1. Image acquisition

Slides were scanned on a Zeiss slide scanner as two-channel (counterstain plus one marker) tiled
mosaics, written as CZI. Acquisition settings were identical across the dataset and were read
back from the file headers rather than transcribed: a 10× objective of numerical aperture 0.45,
a Hamamatsu ORCA-Flash4.0 camera, a pixel size of 0.65 µm, and 16-bit unsigned samples. Exposure
was 5 ms for DAPI, 1000 ms for AF568 and 300 ms for AF488. Tiles are 2040 × 2040 px on an
1836 px pitch — 1193.40 µm, a nominal 10 % overlap — read from the CZI subblock directory rather
than estimated from the image. No shading reference was acquired and tiles were not blended at
acquisition; tile compression is JPEG-XR, which is typically lossy and was fixed when the files
were written. Both limitations are consequences of the acquisition and are addressed in §5 and
§15.

Because sections are consecutive rather than sampled at an interval, the section index
multiplied by 14 µm gives rostro-caudal position within the block. It also means adjacent
sections are not independent tissue, which is why the Abercrombie correction in §12 is applied
rather than offered as an option.

# 2. Reading the CZI files

Three readers were benchmarked on this dataset, and the ranking on speed is not the ranking that
decided the architecture.

| Reader | Open a file | Per section | Raw tiles | Runtime |
|---|---|---|---|---|
| Bio-Formats (Fiji) | ~56 s | ~9 s | yes | JVM |
| pylibCZIrw (Zeiss, vendor-maintained) | 0.25 s | 0.26 s | no | Python |
| czifile (third-party) | 0.00 s | 0.04 s | yes | Python |

**pylibCZIrw reads every pixel whose value reaches a result.** It is slower than czifile by
about 0.2 s per section, and that is accepted: czifile reimplements a format specification the
vendor describes as confidential, and for data that ends up in a paper, provenance outranks the
time.

**czifile is retained for instrument characterisation only.** pylibCZIrw deliberately abstracts
subblocks away, and the per-tile illumination work of §5 needs raw, unstitched tiles. czifile
therefore describes the instrument — the illumination profile and the tile geometry — and never
the specimen.

**Bio-Formats is retired from the data path.** Bio-Formats (Linkert et al., 2010) is reached
through Fiji (Schindelin et al., 2012), whose Memoizer caches reader state keyed on file path
alone. A reader saved in tile mode by another script was therefore handed back in tile mode
here, and hundreds of sections were silently exported as single 2040 × 2040 tiles instead of whole
sections. The failure produced plausible images and no error, which is why the rule above is a
rule rather than a preference. Bio-Formats survives off the data path in two places: the
registration utilities, which operate on exported PNGs, and the one-time instrument
characterisation export (`01b_export_section.groovy`, §5), which reads the CZIs through Fiji to
export a sample of sections at a stored pyramid level for building the tile field. Neither
reaches a measured value.

Every stage records which reader it used in a `reader` column, so provenance is auditable in the
output rather than remembered.

# 3. Manifest, verification and channel identity

**Stage 00 — manifest and slide reconstruction.** Every CZI header is parsed without decoding a
single pixel, producing one row per file and one row per scanned section. Because the physical
arrangement of sections on a slide is not recorded anywhere in the file, the slide grid is
reconstructed from scene stage coordinates and rendered under five candidate mounting
conventions, and no downstream stage is permitted to assume one until the convention has been
confirmed by eye. For this dataset the confirmed convention is scan order: the serial order of
sections equals the scene index as acquired.

**Stage 00b — extraction verification.** Part of the dataset arrived as archives. Extracted
files are verified against the archive central directories, optionally by CRC rather than by
size alone, so a truncated or partially written file is caught before it is measured.

**Stage 00c — channel identity.** The CZI records fluorophores, not antibodies, so nothing in
the metadata says which channel carries which marker. The two markers are separated by two
scale-free spatial statistics computed on detected objects, neither of which requires either
marker to be named in advance: a clustering index — the Clark-Evans nearest-neighbour ratio
(Clark & Evans, 1954), mean nearest-neighbour distance divided by the value expected for the
same number of objects scattered at random over the same tissue area, without edge correction
— and an edge affinity, the median distance from an object to the nearest tissue boundary as a
fraction of the tissue half-width. Proliferating cells sit in the periventricular germinal zones
and therefore score low on both; activity-dependent signal is distributed through the parenchyma
and scores near the random expectation. The stage reports the call and writes the evidence
figure but does not commit the assignment; the identification of AF568 as pERK and AF488 as PCNA
was confirmed by the operator and recorded in the configuration.

# 4. Overview export

**Stage 01.** Every section is exported once as a browsable overview at exactly 5.20 µm/px,
read with pylibCZIrw at zoom 1/8. That zoom lands exactly on a pyramid level the scanner stored,
so the overview pixels are the scanner's own 1/8 copy, at an exact pixel size. The exactness
matters: when the export snapped to a level of another pixel size, measured tissue area
ranged from 0.18 to 28.83 mm² within a single brain, which is a resolution artefact and not anatomy. The section
clipping masks and clipped fractions are computed on these same 1/8-level planes, before the
tile field, so they undercount clipping relative to native pixels (stage 01k measures the
native / overview ratio on a sample); nuclei are measured at native resolution.

**The display range is computed once and frozen across the whole dataset.** Per-image
auto-contrast would make every section look equally bright and destroy the cross-animal
comparison the overviews exist to support. The range is computed from tissue pixels only, not
from the whole frame: on many sections the AF568 background outside the tissue is brighter than
the brain itself, and sampling the frame pinned the top of the range at the 16-bit ceiling,
leaving real tissue rendering at around 20/255.

**Tissue is segmented by Otsu's method applied in log space** (Otsu, 1979). These channels are
extremely skewed — DAPI runs a median near 500 against a 99.9th percentile near 30,000 — and
plain Otsu maximises between-class variance by chasing that tail, returning a threshold above
nearly every pixel. Thresholding `log1p` of the intensity and mapping back with `expm1` gives a
mask of the actual section. The same log-space Otsu is used for the overview tissue masks and
the stages built on them; the exception is the channel-identity check (00c, §3), which masks
tissue as the Gaussian-smoothed (sigma 3 px) 8-bit DAPI overview above max(8, its 60th
percentile).

Per-section quality control is written alongside each overview: tissue area, focus, and the
fraction of pixels at the sensor ceiling.

# 5. Instrument characterisation

Because no shading reference was acquired and tiles were never blended, the illumination profile
repeats at the tile pitch across every section. Uncorrected, a fixed threshold detects
materially more objects near tile centres than near tile edges. Four stages measure this and
build a correction, and none of them touch a measured value. They read different sources: 01e
parses the CZI subblock directory itself; 01f and 01c read the sample sections that Fiji
(Bio-Formats) exported from a stored pyramid level (`01b_export_section.groovy`); only 01h reads
raw tiles, with czifile.

**Tile geometry is read from the file, not estimated from the image.** The 2040 px tile on an
1836 px pitch was confirmed independently by pylibCZIrw's subblock enumeration and by parsing
the CZI directory directly. A power-spectrum estimate of the same quantity was 1–3 % off, which
accumulates to a fifth of a tile across a section.

**The correction field is built by folding in the stitched domain.** Correcting raw tiles and
re-stitching would cost roughly 27 hours across the dataset against about two for reading the
pyramid level the scanner already stored, and would still leave undetermined which tile the
stitcher kept in each overlap region. Because the tile grid is exactly regular and the stitched
image starts at the mosaic origin, tile boundaries fall at exact multiples of the pitch in
stitched coordinates, and every pitch × pitch cell sees the same illumination pattern whatever
the stitcher did. Each section is first divided by a smooth baseline estimated from tissue
pixels only (normalised Gaussian convolution, sigma 1.5 pitches), and the ratios inside tissue
are folded onto a 153 x 153 field grid. Ratios outside 0.4-2.5 are dropped, and each field cell
is the mean of the ratios that remain; averaged over many cells, spanning sections whose tissue
falls at random positions relative to the grid, this leaves anatomy alone and recovers
illumination. Cells with fewer than 30 samples are filled with the median of the other cells,
and the field is smoothed (Gaussian, sigma 1.5 cells) and normalised to mean 1.

**The artifact is measured before and after correction.** It is multiplicative and periodic at
the tile pitch, so it appears as a single sharp peak in the spatial-frequency spectrum of the
tissue-mean profile along each axis; detrending first removes real anatomy, which varies far
more slowly than the 1.19 mm pitch. Amplitude is reported as peak-to-trough of the folded tile
profile as a percentage of mean signal — that is, how much more signal a detection near a tile
centre sees than one near a tile edge.

**Saturation is mapped separately, because clipping is not correctable.** In a bright channel a
large share of sections can have more than 2 % of pixels pinned at 65,535, and the pattern is
usually animal-specific rather than uniform. Four measurements separate cosmetic clipping from consequential clipping:
what fraction of the clipping lies inside the tissue mask at all, how close it sits to the
tissue boundary, how large the connected clipped regions are — at 5.20 µm/px a 7 µm nucleus is
under one pixel, so a large clipped blob cannot be nuclei — and where it falls anatomically.
What this measurement leads to is described in §8.

# 6. Contact sheets and pairing the two marker passes

**Stage 01d — contact sheets.** The overviews are assembled into per-animal montages
ordered rostro-caudally, plus a browsable HTML gallery. Because the display range was frozen
dataset-wide in §4, brightness differences between sections on a sheet are real differences in
signal rather than auto-contrast artefacts, which is what makes the sheets worth looking at.
Sections flagged by quality control are marked rather than dropped, so a gap in a series is
never silently invented.

**Stage 02 — pairing the passes.** Both passes imaged the same physical slides, but the scan
regions were redrawn for each pass, so scene indices do not correspond — one slide has 10 scenes
in the first pass and 12 in the second. Matching therefore goes through stage coordinates. The
slide sits in a kinematic holder, so a reload displaces it by a small rigid translation; that
offset is recovered by voting, in which every candidate pairing votes for the translation it
implies and the translation with the most inliers wins. With sections 7–10 mm apart and reload
offsets far smaller, the vote is unambiguous. Assignment under the winning offset is then solved
optimally rather than greedily, using the Jonker–Volgenant variant of the Hungarian algorithm
(Kuhn, 1955; Crouse, 2016) as implemented in SciPy (Virtanen et al., 2020), so one badly matched
section cannot cascade into its neighbours. Unmatched sections are listed explicitly rather than
dropped. This stage produces the canonical section identifier that every later stage keys on.

# 7. Atlas extraction and section reformatting

## 7.1 Atlas plates and region seeds

Region identities come from a salmon brain atlas supplied as a PDF. The atlas is a working
vector document rather than a scan: every region marker is a vector dot with a distinct fill
colour, and each page carries a legend mapping colours to region names, which makes the whole
document machine-readable. Plates and region markers were extracted with PyMuPDF.

Markers are located by size rather than by colour, and grouped by overlap. Size, because a
colour filter is not safe here: in the atlas as it stood before 2026-09 black was the posterior
tuberculum, and the hatched anterior tuberal nucleus was a pattern fill that also reported as
black, so filtering on colour discarded both and removed every labelled plate caudal to a
certain point. The 2026-09 revision redrew both regions in solid colour, so neither case is
live, but the size rule is kept because it does not depend on that remaining true.

Overlap, because a marker is not one path. The 2026-09 atlas was re-exported from PowerPoint,
which draws each marker as three stacked paths spread over about 9.5 pt where the previous
export drew two coincident to within 0.08 pt. Grouping paths whose centres fall within half the
larger one's diameter recovers one marker per dot; the path closest to the nominal 22.7 pt
marker size is taken as the marker itself, which reproduces the previous extraction's seed
positions to 0.00 pt on the pages whose layout did not change.

That re-export also flattened parts of some plates into bitmap overlays, taking 66 vector
markers on pages 5 to 8 with them — a third of the telencephalic seeds. Those are recovered from
a render of the page by matching the page's own legend colours inside the flattened areas at
marker size. The recovery is reported per run, and is restricted to colours the page already
names, so it can restore a marker the export lost but cannot introduce a region.

Extraction yields 47 raw plates from 31 pages. After reframing plate boundaries, the working set
is 64 plates carrying 362 region seed points across 13 named regions, on 31 of those plates.

The atlas labels the telencephalon and preoptic area (Dl, Dm, Vd, Vl, Vv, Vs, Vc, POA), the
raphe (Rm), and — added in the 2026-09 revision — four tuberal regions: the nucleus anterior
tuberal, the nucleus lateral tuberal, the migrated posterior tuberal nucleus and the nucleus
posterior tuberal. Region names are recorded exactly as the atlas writes them, so the anatomy
stays the atlas author's statement rather than this pipeline's. Two changes in that revision are
not additions: the region labelled "posterior tuberculum" on pages 18 to 20 of the previous
atlas is absent, its territory now labelled nucleus lateral tuberal, and posterior tuberal has
moved to a page of its own. That was read as a correction by the atlas author and the previous
label is not carried forward.

Half the plates still carry no region identification, which bounds regional quantification to
the forebrain and the tuberal hypothalamus (§15). The periaqueductal grey, the remaining
social-behaviour-network node on the original list, is still unlabelled. Extending the labelling
is guided by Wullimann et al. (1996) and Nieuwenhuys (1982), which are the comparative
references the atlas itself is read against.

### Exports

Each export writes into its own folder under `config.export_dir`, named for the minute it was
taken - `DD.MM.YYYY_HH.MM` - with the same stamp on every file inside it. One export is one
folder, so the three CSVs that describe a single set of decisions stay together and a later
export cannot overwrite an earlier one.

Where a browser supports the File System Access API the page writes into a directory the
operator picked, and remembers it. Where it does not - Firefox, Safari, and the QtWebEngine
view inside the app - the file is downloaded with the stamp in its name and the host files it;
the app reads the stamp back off the name and rebuilds the same folder, so both routes produce
the same layout. A folder that has become unwritable falls back to the download rather than
losing the export.

## 7.2 Section reformatting

Sections are normalised into a common frame before anything is compared, an approach adopted
from BrainJ (Hammond), whose second pipeline step likewise centres each section, rotates it
horizontal and removes surrounding debris before any analysis.

The reason is that the alternative was tried first. Atlas matching originally compared raw,
hand-drawn scan regions against arbitrarily cropped atlas plates, leaving position, scale,
rotation and debris all free — which is why it needed an eight-way orientation search, and why
the search returned nothing useful. Normalising removes those parameters instead of searching
over them.

Each section is reduced to a tissue mask and then: connected components below a fraction of the
largest are discarded, so a fleck of tissue cannot drag the centroid or the principal axis;
the section is rotated so the principal axis of the mask lies along x, regardless of how it was
mounted; it is centred and cropped to the tissue bounding box; padded square; and resized to a
256 px frame. Robust statistics are used throughout — the intensity rescaling uses the median
and the median absolute deviation rather than extremes or percentiles, so bright debris left in
the frame cannot darken the real tissue.

**All of this geometry is computed on DAPI, never on the marker channel**, because the marker is
a sparse signal and a poor silhouette. That choice turns out to protect the measurement in a way
nobody designed for: a marker channel can carry a PAP pen stroke around the tissue on most
sections, often brighter than the tissue. Nothing masks it. What removes it is this crop: the
stroke lies outside the DAPI silhouette, so after the crop the intensity outside the tissue mask
is near zero. The safeguard holds
only as long as no geometry is computed on the marker channel.

# 8. Exclusion, artifact masking and censoring

Three separate mechanisms remove unmeasurable data, and they are kept separate because they mean
different things: a whole section can be unusable, a region inside an otherwise good section can
be unusable, or an individual pixel value can be lost.

**Stage 04f — section exclusion, proposed conservatively and adjudicated by hand.** Judging
a thousand or more sections by eye is slow and, worse, inconsistent, because the twelfth animal is judged by
a more tired standard than the first. This stage proposes only the unambiguous cases so the
manual pass becomes adjudication rather than search. The asymmetry is deliberate: a wrongly
included section adds a little noise to a group mean and remains visible in the data, whereas a
wrongly excluded section vanishes silently and takes its evidence with it. Only sections with no
tissue worth the name are proposed — the largest connected tissue component below 2.5 mm²,
measured at a known 5.20 µm/px so the criterion is a physical size — and torn-but-substantial
sections are left to the eye. Every proposal carries the numbers that produced it and every one
is reversible.

**Stage 04g — artifact masking.** Sections that are fine overall but carry bubbles, antibody
aggregates or fibres inside otherwise good tissue cannot be dropped, only masked. The scale of
the problem was measured before anything was built, on a random sample of sections: **most
sections carry at least one bright artifact strictly inside the tissue**, usually a few objects.
The masked area is small in most sections — under 1 % of tissue area — but can reach several
percent. For a density per mm² that is a minor
correction; for anything driven by intensity it is not, because these are by construction the
brightest pixels in the section. Andhari et al. (2024) showed artifact-inflated intensities
skewing normalisation badly enough to change cell labels outside the artifact regions, which is
why the mask is applied before normalisation rather than after. Detection runs on DAPI only, so
the mask is the same for both marker passes and cannot encode anything about the marker; the
tissue rim is protected by eroding before seeding and aborting any growth that escapes along the
bright edge.

**Stages 04j and 06f — clipped-pixel censoring.** A pixel pinned at the 16-bit ceiling has lost
its value, and no normalisation recovers it; this is information loss rather than
miscalibration. Two mechanisms are applied and are deliberately distinct. At section level, a
section with 1 % or more of its pixels at the ceiling is set aside — recorded with a flag rather
than deleted, so the decision is visible and reversible. Within the sections that remain,
clipped pixels are marked **right-censored**: the true value is unknown but is at least the
ceiling. That is a different statement from the artifact mask, where the pixel is simply not
measured.

**Censoring applies to the pERK pass only.** It is the AF568 exposure of 1000 ms, against 300 ms
for AF488, whose pixels pin at the ceiling; PCNA clipping has not been measured and no censor
masks exist for it. Every PCNA nucleus therefore carries an unset censoring flag, and the rule
in §12 that treats a censored nucleus as positive by construction is inert for that marker. If
PCNA turns out to clip, this stage has to be run for it before that rule means anything.

The consequence of getting this wrong was measured. Restricted to clip-free sections, two
apparent "staining batches" in the pERK data turn out to be identical, so the entire 1.86-fold
background gap between them is produced by clipped pixels dragging the mean up, not by a gain
difference. Stage 06f later recomputed the per-nucleus censoring flag from the raw clipping
mask rather than from the corrected 8-bit export: dividing by an illumination gain above 1 lifts
a pixel off the ceiling so it stops reading as clipped while its value is exactly as lost, and
the correction field exceeds 1.0 over about half its area, so the earlier mask held only about
half of the clipped pixels. Recomputation does not require re-segmentation, because segmentation runs
on DAPI, which does not clip — raw DAPI clipping was measured as negligible.

Every scanned section of a marker ends in exactly one of three states: measurable, reformatted
but censored out, or excluded. Re-running the censoring stage on an improved clipping mask can
move sections between the first two; the excluded count does not change.

Censoring can be very unevenly distributed across animals — some lose nothing, others more than
half their sections — which splits the animals on an axis unrelated to biology and must be checked against
experimental group at unblinding.

# 9. Regional ROI annotation

*Wording.* Versions up to 2.17 called this hand work *curation* (the ROI curator). For a methods
section: "ROIs were annotated by hand in the app's ROI annotation page (called curation in versions
up to 2.17)."

Anatomical regions are delineated by hand on each section by an operator, guided by the atlas
(manual atlas-guided delineation); the plate is chosen by eye, as in SHARCQ (Lauridsen et al.,
2022). Unlike SHARCQ, no registration warps the atlas onto the section or places a region.
SHARCQ itself cannot be used here — it is MATLAB and is bound to the Allen or Franklin–Paxinos 3D atlases, and no digital atlas exists for
a salmonid — but its division of labour is the right one, and the important thing about it is
what it does *not* automate: its user scrolls to the correct antero-posterior level by eye and
clicks numbered corresponding points between the slice and the atlas. What it automates is the
landmark registration, the warping and the per-region counting.

**Automatic level assignment was implemented and measured to fail, twice.** Silhouette
intersection-over-union between reformatted sections and atlas plates gave correlations between
serial order and best-matching plate of −0.05, 0.00, 0.17 and −0.04 across animals; a
registered-intensity cross-correlation approach after giRAff (Piluso et al., 2024) gave −0.18 to
+0.09 in both polarities. The reason lies in the data rather than the algorithm, and is
documented in the literature: DAPI sections and Nissl-stained atlas plates have poor
morphological correspondence, a limitation AnNoBrainer (Peter et al., 2024) states explicitly
and DeepSlice (Carey et al., 2023) reports as underperformance where neuroanatomical landmarks
are obscured. Silhouette IoU on this dataset tops out near 0.51.

Annotation therefore runs in a browser tool. The operator scrubs an atlas plate slider until the
plate matches the section, then clicks matching points alternately on the section and on the
plate. **Three or more pairs determine an affine by least squares; from six pairs the tool
switches to a thin-plate spline** (Bookstein, 1989), and the header states which is live. The
gate is the whole argument: a thin-plate spline interpolates its landmarks exactly and invents
deformation between them, which needs enough real correspondences to be worth having, while an
affine genuinely cannot follow the local distortion that sectioning and mounting introduce.
BigWarp and VisuAlign use a thin-plate spline for exactly this task.

The per-landmark residual is shown, so a mis-clicked pair is visible as a large error rather than
quietly degrading the fit. Nothing is warped onto the section: an earlier version drew every atlas
seed through the fit, which turned ten placed ROIs into thirty on screen and twenty-seven in the
export, and the ones nobody had touched were extrapolation past the edge of the landmarks that
read as measurement.

**A region of interest is an area, and the atlas numbers the areas.** The atlas marks each region
with several vector dots — 142 for Dl across its plates, five or six per lobe — and measuring each
dot as its own small circle measured circles rather than the region. The dots of one region on one
side of the brain are therefore grouped into a single ROI, every dot carries that ROI's number, and
the operator outlines the area as a polygon: each corner clicked in turn, closed on the first corner
or with a keystroke. The atlas plate shows each ROI as a shaded shape in the atlas's own colour for
it, so what is being asked for is visible rather than inferred from a scatter of numbered dots.
There are 139 such ROIs over the 31 seeded plates, a median of four per plate against eleven dots.

Grouping splits a region's dots by lobe before shaping them, because these regions are bilateral
and one shape over both lobes spans the midline gap — the same failure documented for section
solidity in §8. Without the split the widest shape covers 0.90 of a plate; with it, 0.20. The
numbering follows the reading order the dots already had, down each column and columns left to
right, so an ROI's number is stable across runs and across every export.

A finished outline stays editable — corners moved, added and removed — for as long as no new one is
being drawn. Circular ROIs are no longer placed for anatomy at all; the disc survives only for the
background reference regions of §11, which are measured by the same detector and report its
false-positive rate, and are a different quantity rather than a different shape of the same one.

Landmarks are placed separately, by clicking a point on the section and the matching point on the
plate. Nothing positions an ROI by the transform, so the landmarks exist for the plate assignment
and the residual rather than for placing anything.

Sections are exported with their plate assignment, their landmark pairs and residuals, and their
ROIs — each as a vertex list with the number of the atlas ROI it answers — in the normalised 256 px
frame.

**An affine and B-spline registration with elastix** (Klein et al., 2010), following BrainJ and
paralleling AnNoBrainer's registration stage, is implemented and was evaluated, including a
variant seeded and constrained by the operator's own landmarks. It registers the plate as fixed
and the section as moving, so that the resulting transform carries atlas seed points into
section space rather than the reverse. **It is not on the data path.** Its outputs are quality
control only and nothing downstream reads them. The regions that reach the measurements are the
outlines the operator drew on the section; the curator's landmark transform only reports a
residual per landmark.

**The annotation queue is ordered so that stopping early still yields a usable dataset.** Worked
through in animal order, annotating half the queue would finish five animals entirely and leave
six untouched, which supports no comparison at all. The worklist instead advances every animal
in proportion to the length of its own series, so after any number of sections every animal sits
at about the same fraction of its series; and within an animal it uses farthest-point ordering
over section index, taking the two ends first and then repeatedly whichever section is furthest
from everything already taken, so the first handful span the brain rather than clustering at one
end. The sections are the same either way; what changes is what a prefix of the queue is worth.

# 10. ROI geometry

The operator draws regions of interest on a 256 px normalised frame in which one pixel spans
about 25 µm, while a nucleus is 7 µm. Nothing can be counted there. Detection has to read the
CZI at its native 0.65 µm/px, so every ROI has to come back out of the normalised frame and land
on real slide pixels.

Stage 05a inverts the reformat. That transformation composed six operations — overview PNG,
resize into a square grid, rotate, flip, crop to the tissue bounding box, pad square, resize to
256 px — and every one of them is affine, so the composition is affine and reduces to a single
2 × 3 matrix per section. Rather than expand that algebra by hand, which offers six chances to
transpose an axis and a wrong answer that still looks plausible, the matrix is obtained by
evaluating the composition at three points and reading off its columns. The reformat function
itself is imported and re-run rather than reimplemented, so the same Pillow resize and SciPy
rotation that built the annotation frame produce the parameters being inverted.

A verification mode checks the matrix against the real thing by pushing two coordinate planes
through the same rotate, flip, crop, pad and resize and comparing with what the matrix predicts,
over every pixel of the frame. Agreement is 0.04 to 0.15 px, and that residual is Pillow's own
downscale filter rather than an error in the inverse: the same filter deviates from an ideal
centre-aligned mapping by 0.12 px on a plain linear ramp with no composition involved at all.

Two consequences are worth stating because they affect the reported areas. A circle drawn in the
curator is an **ellipse** on the slide, because the composed transform is not isotropic, so a
disc's area is computed from the two semi-axes the affine implies and never from πr² in curator
pixels. A drawn region is a polygon on the slide, and its area is the shoelace over its mapped
vertices — which is the same statement, since an affine multiplies every area by |det A|.

Neither shape is mapped by its radius. The stage already turned a disc into a 128-point outline
before mapping it, precisely because mapping a radius would assume the transform is a similarity;
a polygon arrives as an outline already, so it takes the same path. The stage writes one affine
matrix per section and one bounding box in native CZI pixels per ROI, together with the measured
area for either shape, refusing sections whose geometry cannot be reconstructed — and ROI rows
carrying neither a radius nor a vertex list — rather than guessing at them.

# 11. Nuclei detection and marker measurement

This is the quantification step. For each region of interest, stage 05c reads the corresponding
box out of the CZI at native 0.65 µm/px with pylibCZIrw, one read per channel, requesting only
that box — a few hundred kilobytes out of a 1–2 GB file, which is what makes several thousand
ROIs tractable. There is no downsampling and no pyramid-level snapping.

The box is a rectangle and the ROI is not, so a nucleus found inside the box is kept only if it
falls inside the ROI itself. That is decided by mapping the nucleus centroid back to the 256 px
frame and testing it there — against the radius for a disc, and as a point-in-polygon for a drawn
region — rather than against any radius in slide pixels, which would assume the transform is a
similarity. The QC overlay draws the kept nuclei in green and the rejected ones in red, so a box
that is mostly red says the shape is misplaced relative to what was segmented.

**By default nuclei are segmented on DAPI, not on the marker.** Detecting on the marker channel
would define the number of marker-positive cells by the threshold twice over — once to find the
object and again to call it positive — so the count and the cut could never be varied
independently. On this default (nuclear) route the counterstain finds the objects; the marker is
measured afterwards; positivity is decided last, in a later stage, and can be changed without
re-reading a single CZI. The exception is a marker that `acquisition.marker_segmentation`
declares `segment: own`: it is segmented on its own channel. The LS configuration documents this
for PCNA (AF488), whose DAPI plane is noise at native resolution, with StarDist, defensible only
because PCNA is a nuclear antigen. For such a marker the object count and the positivity cut
come off the same channel, there is no count of all cells, and 06a withholds the fraction
positive and the total cell density and reports positive density. Each row records the route it
took (`segmented_on`, `backend`, `nucleus_shaped`); which markers took which route must be
stated from the study's configuration.

**Normalisation.** The DAPI crop is normalised with csbdeep (Weigert et al., 2018) by mapping
its 1st percentile to 0 and its 99.8th to 1, linearly, leaving values outside that range where
they fall. Percentiles rather than min and max, because one hot or dead pixel would otherwise
set the whole scale; and per ROI rather than per section or per dataset, because the pretrained
network expects input in roughly this range and a disc in dim tissue and a disc in bright tissue
must both arrive looking like that. This is deliberately not the frozen dataset-wide display
range of §4, which exists for visual comparison. **On the nuclear route the marker channel is
not normalised**, because it is not segmented on. A marker segmented on its own channel is
normalised only for the network's input, and not per crop: every crop of a section is scaled by
one range, the 1st and 99.8th percentiles of all that marker's boxes in the section pooled,
recorded in `results/roi_normalisation.csv`. On both routes the marker's raw 16-bit values go
into the output table, which is what makes the positivity cut a decision about real intensities
rather than about a rescaling.

**Segmentation.** Nuclei are segmented with StarDist (Schmidt et al., 2018) running on
TensorFlow (Abadi et al., 2016), using the pretrained `2D_versatile_fluo` model without
retraining. That model was trained on a subset of the 2018 Data Science Bowl nuclei images
(Caicedo et al., 2019); the StarDist method is described by Schmidt et al. (2018) and Weigert
et al. (2020). StarDist predicts, for every pixel, an object probability and
the distances to the object boundary along a fixed set of radial directions — a star-convex
polygon — and non-maximum suppression keeps the best non-overlapping polygons. The decisive
property for this dataset is that each nucleus is proposed as a whole shape, so two nuclei in
contact become two polygons rather than one region a watershed has to guess how to split. The
model's own parameters, read from its shipped configuration, are 32 rays per object, a U-Net
backbone of depth 3, a 2 × 2 prediction grid, single-channel input, 256 × 256 training patches,
a probability threshold of 0.479 and a non-maximum-suppression threshold of 0.3. These are the
model's optimised defaults, but the probability threshold actually used per marker can differ:
05c takes a value set in `detection.stardist.prob_thresh`; else, with
`detection.stardist.use_auto` on (the default), the value stage 05b chose for that marker from a
sample of sections (05b keeps the model's 0.479 unless another cut is clearly flatter on the
count-versus-threshold curve); else the model's 0.479. The non-maximum-suppression threshold is
the model's 0.3 unless set in `detection.stardist.nms_thresh`; 05b never tunes it. The values
used, and where each came from, are written to `results/detection_settings.json`, and these are
the numbers to report. Large ROIs are processed in tiles,
with the tile count chosen as the smallest square grid keeping each tile near 300,000 pixels;
tiling changes runtime by more than an order of magnitude and does not change the result.

**The choice of StarDist over threshold-and-watershed is a bias argument, not a preference.**
Watershed under-segments where nuclei touch, and Vv, Vd and POA are periventricular. The error
would therefore be worst in exactly those regions and mild in Dm and Dl, and a region-correlated
counting bias survives into the results looking like an anatomical finding.

**Measurement.** Object measurement uses `regionprops` from scikit-image (van der Walt et al.,
2014), called twice on the same label image with two different intensity images — once with the
marker channel and once with the counterstain — so that the DAPI and marker statistics describe
exactly the same pixels of exactly the same nucleus. For each nucleus the table records its
centroid in both CZI stage pixels and normalised section coordinates, its area in µm² from the
pixel count and the known pixel size, its equivalent circular diameter computed from that area,
the mean DAPI intensity, and the mean, median and 90th percentile of the marker. Intensities are
taken from the pixels under the region's **mask**, not its bounding box: a nucleus is not a
rectangle, and averaging over the box would mix in whatever sits in the corners. Each nucleus is
also flagged for whether it falls under an artifact mask or a censored region from §8.

**Background reference discs are measured identically to real ROIs** — same read, same
segmentation, same statistics — and are distinguished only by a kind label. Two things come out
of that. The first is a per-section reference level that is measured rather than assumed. The
second is a false-positive rate, because the same detector is run over tissue the operator
called empty. **A background disc is not a negative control**: the primary antibody is on that
tissue too, so it measures non-specific binding plus genuine low-level signal, and the
distinction matters for what can be claimed (§15).

The stage is resumable per section and writes atomically, so an interrupted run costs one
section rather than the whole run. Optional overlay images are written per ROI showing the DAPI
crop with nucleus boundaries drawn, counted objects in one colour and objects found outside the
disc in another; nuclear diameter says the segmentation is finding objects of the right size,
but only the overlay says they are in the right places.

**The resulting per-nucleus table is the artefact everything downstream depends on.** Everything
after it is arithmetic on a table, so changing one's mind about where positivity falls costs a
re-run of the next stage rather than a re-read of the CZI scenes.

# 12. Per-ROI quantification

Stage 06a reduces the per-nucleus table to one row per region of interest. It reads no group
label and is still blind.

**Where the positivity cut comes from.** Each section's own background discs give a robust upper
bound on what the detector sees where the operator judged there to be no signal:

$$\text{cut} = \operatorname{median}(\text{background}) + 3 \times 1.4826 \times \operatorname{MAD}(\text{background})$$

The scale factor 1.4826 makes the median absolute deviation a consistent estimator of the
standard deviation under normality (Rousseeuw and Croux, 1993). The cut is computed **per
section**, because this is a high-baseline marker and the background level moves from section to
section.

**A spread and not a percentile, deliberately.** A percentile cut would fix the false-positive
rate by construction. With a spread-based cut, how many background nuclei land above it is a
*measurement*, though an **in-sample** one: the cut is fitted to those same nuclei, so it is not an
independent check. The independent check is the leave-one-disc-out rate
(`loo_false_positive_rate`): each background disc counted against the cut formed from the
section's other discs, by the same rule. The in-sample measurement is the median false-positive rate across sections — and, the number
that decides whether positivity is usable at all, whether it is correlated with treatment group.
Pooled positivity inside the anatomical ROIs is then reported against it.

**Two densities are reported side by side.** One counts every DAPI nucleus; the other counts the
subset above that section's own cut. Both are divided by the ROI area computed from the elliptic
semi-axes of §10.

**A censored nucleus is counted as positive by construction.** Its true intensity is unknown but
is at least the 16-bit ceiling, which is above any cut, so calling it anything else would be a
statement the data does not support. In practice the rule is often inert, because §8 removes the sections where clipping was severe
and what survives rarely reaches the annotated ROIs. The rule is stated because it governs, not
because it acts often.

**Abercrombie correction.** These are single-plane images of a 14 µm section, so what is counted
is nuclear *profiles*, not nuclei: a section of thickness $T$ contains profiles of every nucleus
whose centre lies within $T + h$ of it, so profile counts overestimate nuclei by $(T + h)/T$.
This holds for each section on its own, whether or not neighbouring sections are counted. The
correction (Abercrombie, 1946) is

$$N = n \times \frac{T}{T + h}$$

with $T$ the section thickness, 14 µm, and $h$ the mean diameter of the counted object along the
axis perpendicular to the section. **$h$ is measured, not assumed**: it is taken per marker and
region from the DAPI segmentation itself, because the correction is sensitive to it and using an
assumed value would put an unmeasured constant into every density. For 14 µm sections and nuclei of 8–9 µm the correction factors fall near 0.6. That the segmentation independently returns a diameter of this order, from a
model told nothing about expected size, is also the check that it is finding nuclei: the
configuration assumed 7.0 µm on separate grounds.

Abercrombie assumes spherical, randomly positioned objects and applies no lost-caps correction.
The unbiased alternative is the optical or physical disector, which requires z-stacks this
dataset does not have. Raw and corrected counts are therefore both reported, and which is which
is stated. Because $h$ is similar between groups, the correction acts close to a constant
multiplier and barely moves the group contrast; what it changes is whether a density can be
quoted as cells per mm² at all. It is a reporting fix, not a statistical one.

Alongside the per-ROI table the stage writes a detector specificity table, one row per section
and marker, carrying the background nucleus count, the background area, the false-positive count
and rate, the background level and spread, and the positivity cut — so the cut applied to each
section and the evidence for it travel together.

**One stage owns every per-ROI number.** Later stages group and format this output; they do not
re-derive it. They used to, and the two implementations had drifted — the Abercrombie $h$ was
computed per marker and region in one and per animal and region in the other, with nothing
comparing them. A regression test now does.

## 12.1 Negative reagent controls

A negative reagent control is a section stained without the primary antibody (secondary only), without
the secondary antibody (primary only), with a non-immune IgG of the primary's isotype, with an antibody pre-adsorbed against its peptide, or
not stained at all. The kinds, and what each tests, follow Burry (2011), Hewitt et al. (2014) and
Torlakovic et al. (2014): omitting the primary tests the secondary and the detection, while an isotype
or pre-adsorbed control tests the specificity of the antibody itself. Omitting the secondary of an
unconjugated primary leaves nothing that fluoresces for the marker, so a primary-only section, like an
unstained one, shows the tissue's autofluorescence (with a directly conjugated primary it would be a
stained section, not a control). That holds only when no labelled tertiary reagent for the marker
(streptavidin-fluorophore, tyramide) was applied and no other marker's secondary on the section can
bind the primary; otherwise the operator records the section as "other". Knockout or non-expressing
tissue is not a negative reagent control here; it is experimental tissue stained normally. The background
reference discs are not negative reagent controls either.

*Naming.* The operator says whether the slide folder holds negative reagent controls (no, yes, or not sure).
On every answer the slide file names (and, for a .zip, the archive and member names) are scanned
against a fixed set of tokens
(no primary, secondary only, a marker named after "no", isotype or IgG, pre-adsorbed, unstained,
negative control); each match is confirmed by the operator, with its kind and the markers it controls.
Looser tokens such as `NC` or `ctrl` are only listed, never pre-ticked, and a token that is also a
group label is not proposed. The flag is stored per scene and marker, so a section with the primary
omitted on a slide of stained sections, and a multiplex slide that omits one primary, are both
representable. It describes how the section was stained, not the animal or the treatment, and is not
blinding information. A control file whose name has no animal ID is given one by the operator, and a
control forms a series of its own in stage 04, so it cannot disturb the level order of the animal it
came from.

*The signal screen.* When the study is not sure, or says yes but names none, stage 01m reads twelve
512 px tiles per section from inside the tissue at native resolution, skips tiles with clipped pixels,
and ranks sections that look like a control. Three features are used, each unchanged by an additive
offset or a multiplicative gain of the channel, because the background differs by about a factor of two
between animal batches and any measure of absolute level or of tissue-to-background contrast would
find the batch rather than a control. F1 is the fraction of bright local maxima that fall inside DAPI
nuclei, over the nuclear area fraction: a nuclear stain is enriched, autofluorescent specks are not.
It is skipped for a marker segmented on its own channel or whose DAPI plane is unusable. F2
is the Spearman correlation between two marker channels over tissue pixels, median over tiles, which
is high when autofluorescence, broad-band across 425 to 738 nm (Wizenty et al., 2018), dominates
both; it is undefined for a single-marker scan. F3 is log(p99.5 − p50) − log(p50 − p5) of the section's pooled tissue pixels, the weight of
the bright tail, heavy for a specific stain. Each feature becomes a robust z across the study's
sections of that marker (median and 1.4826 × MAD), signed so that control-like is positive. A section
is a candidate when every available z is at least 3 and at least two features are available, and its
tissue area and exposure time are ordinary for the study; it is ranked by its weakest z. The screen
proposes and the operator confirms. It cannot see isotype or pre-adsorbed controls, it cannot tell a
section stained without the primary from a failed stain or from an animal that does not express the
marker, and its thresholds are provisional until it has been run on a study with known controls.

*Keeping them out.* Confirmed controls are left out of the display ranges, the detection-tuning
sample and every experimental output; they are still annotated and detected, and 05c measures them
first so that a partial run reports them. Because the flag is not blinding information, the stages
before the unblinding step read it.

*What is reported.* Stage 06a writes `results/reagent_controls.csv`, one row per control section,
marker and region, from the same nuclei and the same cut machinery as the stained sections, and the
control's own cuts to `results/reagent_control_cuts.csv`. Part A is the share of the control's nuclei
that its own per-section cut (median + k × 1.4826 × MAD of its own background-disc nuclei, k the marker's `positivity.cut_k`, 3 by default) calls
positive: the false-positive rate of the positivity rule where there is no specific signal, including
autofluorescence and non-specific secondary binding that is not uniform. It is shown beside the
paired stained sections' rate in the same region and their difference, as a margin (a density per mm²
for a marker segmented on its own channel). Part B compares levels: the control's median nuclear
marker intensity over the stained sections', their ratio, and the share of the control's nuclei above
the cut of each paired stained section, reported as the median and the minimum to maximum across those
sections, never as one pooled cut. Pairing is, in order, stained scenes on the same file, then of the
same animal and marker, then all stained sections of the marker; the operator can override it. Under
that last, study-wide pairing, Part B is left empty with a note, because across batches a level ratio
measures the batch and not the reagent. The 06c workbook carries the table as a "Negative reagent controls"
sheet; with a no-primary control reported, its limitation text points there instead of saying that
absolute rates are not defensible.

*The k check (provisional).* With a no-primary control measured, stage 06a tests the positivity cut's
multiplier against the no-primary controls, per marker, at each k of the grid {2.0, 2.5, 3.0, 3.5, 4.0,
4.5, 5.0} (`results/reagent_cut_check.csv`). At each k every control section's ROI nuclei are counted
against its own cut, median + k × 1.4826 × MAD of its own background-disc nuclei (a control with fewer
than 5 usable background nuclei has no cut and is left out, named), and the counts are pooled over the
control sections into a false-positive rate with a Wilson 95% score interval (z = 1.96). Beside it is the
stained sections' leave-one-disc-out rate at the same k, pooled, as an in-study comparison; at the k in
force the stage says whether that rate falls inside the controls' interval. The suggested k is the
smallest k on the grid whose control rate (the point estimate) is at most `positivity.fp_target` (0.01 by
default). There is no rate, and so no suggestion, when the controls have fewer than
`positivity.fp_min_nuclei` (50) ROI nuclei in all, and none for a marker segmented on its own channel,
which has no fraction; when no k meets the target the rows say so. The check never changes the cut. The
operator applies a suggestion in the app, which records the checksum of the check it was taken from in
`positivity.cut_k_source` and refuses when the check has changed since it was shown; after the
unblinding step it asks for a typed confirmation and records that the multiplier was changed after
unblinding. Every cut stays relative to its section's own background: k is the only thing the controls
inform.

*The admissibility constraint on a marker segmented on its own channel (provisional).* For such a marker
(e.g. PCNA with a noisy DAPI plane) the detection threshold, not a cut on a nuclear stain, decides what is counted, so
stage 05b holds its chosen StarDist probability cut to the no-primary controls. Each control paired with a
stained section (the operator's pairing, the same file or the same animal, never study-wide) is read in
its ROI windows at the range of that stained section, as detection reads it, and the model's objects
are counted at every cut of the tuning grid on the controls and on the stained sample alike. A cut is
admissible when the controls' objects per mm² are at most `positivity.fp_target` times the stained
sample's; with no stained objects nothing is admissible. The plateau-chosen cut is kept when admissible;
otherwise the lowest admissible cut above it is taken (a higher cut keeps fewer objects on both), and with
none the chosen cut is kept and the record says so. The densities, the controls used and those skipped,
with the reason, are recorded with the tuned setting. Without a usable control the tuning is unchanged.

*Corrected positive rate (provisional).* With a no-primary control measured, stage 06a also writes
`results/roi_corrected.csv`: for each stained section, marker and region, the raw positive rate pooled
over the section's ROIs, beside a corrected rate. The correction is Rogan–Gladen,
p_corr = (p_obs − f) / (1 − f), where f is the false-positive rate of the no-primary controls paired with
that section (the operator's pairing, else the same slide file, else the same animal; never all sections
of the study, so a batch difference cannot enter), each control's nuclei counted against its own cut, in
the same region, or over all its regions when that region has fewer than `positivity.fp_min_nuclei`
control nuclei. It assumes sensitivity 1, that every truly positive nucleus is called positive: it removes
the control's false positives and adds back nothing missed, so it is a lower-bound adjustment. The 95%
interval is the 2.5–97.5 percentiles of 4000 Monte-Carlo draws from Jeffreys posteriors of p_obs and f
(fixed seed), clipped to [0, 1]. The corrected rate is blank, with the reason, when p_obs ≤ f, when no
control is paired, or when too few control nuclei exist; for a marker segmented on its own channel the
positive density less the controls' is given instead, with a Poisson interval and no minimum object
count (a good control has few objects). A control the operator pairs is used only for the sections it
is paired with. The raw values are not changed. The 06c workbook
shows it on a "corrected_rate" sheet.

*Negative reagent controls in detection: the autofluorescence flag (provisional).* Stage 06k flags nuclei of
stained sections that look like the nuclei a negative reagent control calls positive; it changes no count. Per
marker it fits a positive-unlabelled logistic regression: the labelled class is the nuclei above their own
section's cut on the study's unstained and primary-only controls together (the autofluorescence
baseline: neither carries a fluorophore for the marker), when there are at least 200 of them; otherwise those on the no-primary controls (autofluorescence or non-specific secondary
binding), also at least 200. The baseline and the no-primary controls are never pooled, isotype and pre-adsorbed controls are not
used, and below 200 of either kind nothing is fitted. The unlabelled class is the above-cut nuclei of the
stained sections. Every feature is relative to the nucleus's own section, so the batch difference in
background between animals cannot enter: the marker median in spreads (1.4826 × MAD) above the section's
own background discs, the DAPI mean as a robust z among the section's nuclei, the nucleus's area,
equivalent diameter, roundness and solidity, the ratio of its marker p90 to its median, the coefficient
of variation of the marker above the region's own background and its count of bright spots (stage 06l,
which re-reads the saved outlines and never segments again), and, for several markers on one scan, the
other marker's median in spreads above its own discs. The features are standardised, the classes weighted
equally, and the L2-penalised model fitted by iteratively reweighted least squares in NumPy from a zero
start, so it is deterministic. A stained nucleus is flagged at a score of 0.5, as `af_suspect` when the
model was trained on unstained controls and `control_like` when on no-primary ones. The 06c workbook
shows, per animal, marker and region, the positive rate with the flagged nuclei left out of both the
count and the denominator, beside the raw rate, on an `af_flag` sheet. *Validation criterion.* The flag
stays a flag until it has been validated on a study with known controls: the operator hand-labels the
review strip (per marker, the 24 highest-scoring stained nuclei, shown for orientation, and 24 drawn at
random with a fixed seed from the flagged nuclei, score ≥ 0.5, not among them; all of them when fewer are
left), and the flag must reach a precision of at least 0.8 at a score of 0.5, measured on the random
flagged half. Until then nothing is censored by
it, and its rate is reported as provisional.

## 12.2 Validation against hand counts

Totals can agree while the detections do not: a missed nucleus in one place and a spurious one in another cancel in a sum. The count check therefore compares nuclei one by one. Stage 05e draws a stratified, blind sample of crops from the regions of interest (plus a few background crops), going round the animals first and then round region and detected-density tertile within each animal, so even a small sample covers every animal. Each crop is cut at native pixel size; it stays 1:1 and the 8-bit stretch used to show it is for display only. Crops sit at the most central valid position of each ROI box (one nucleus diameter from its edge, centre inside the drawn region), so ROI edges are under-sampled. The page shows no group, treatment or detection. A person clicks every nucleus on each crop; each person's clicks are kept under their own name.

What this validates is nucleus detection on the plane 05c segments for the marker, not the positivity cut: a nucleus counts whether or not it is above the marker's cut. It also scores every saved label centred in the crop window, including labels that 06a later leaves out of the per-ROI counts (outside the ROI shape, on an artifact, off the tissue); 06m reports how many of the scored detections are absent from `results/roi_nuclei.csv`.

Stage 06m matches each click to a detected nucleus in the saved outlines: a click that falls under an outline counts for that nucleus, otherwise the nearest centroid within `count_check.match_tol_frac` times the nucleus diameter. A nucleus takes one click as a hit; further clicks on the same detected nucleus count as a merge (two nuclei found as one), and the extra clicks as misses. From the matches it reports recall (clicked nuclei that were found) and precision (detections that were clicked), each with a percentile bootstrap 95% CI that resamples animals (2000 resamples, seeded by `count_check.seed`; shown only with 6 or more animals, and approximate); the count bias, the mean of log(detected + 0.5) minus log(human + 0.5) over crops, with a 95% CI from the same animal bootstrap (animals resampled, mean of their crops' log ratios; same 6-animal minimum), its 95% limits and a Bland and Altman (1986) plot of those per-crop differences; and the density bias, the slope of that log ratio on the mean of the two densities, ((human + detected) / 2) / crop area, per 1000 nuclei/mm², as information. The crops of one animal are not independent, which the bootstrap intervals respect; the density slope's interval does not, and is optimistic when a few animals give most crops. With two annotators it also reports their agreement on the crops both marked done, using each annotator's newest export. It adds recall by intensity tertile, the intensity of each click being relative to the median of the clicks in the same crop, so a brighter section does not fill the top tertile (a crop with fewer than 5 clicks is left out of the tertiles; the same division removes between-section brightness by design, so the table cannot show lower recall in globally dim sections). Pass or fail is judged on the point estimates, not the intervals. A crop whose saved outlines are missing or no longer match the sampled box is skipped with a reason, never scored against the wrong labels.

The acceptance criteria (`count_check.accept.*`) are recorded in the sample file when the sample is drawn, and the report says when the config differs; pass or fail is judged on the point estimates. Stage 06n re-runs StarDist on the annotated crops over the probability-cut grid of the tuning stage and at scales 1.0, 1.5 and 2.0; it only advises, and only for new studies, and its best setting is chosen on the same crops it is scored on, so it is optimistic. None of this changes a count, a cut or an exported value: it adds files, and 06a adds the columns `qc_merge_frac` and `qc_merge_flag` after its existing ones (in `roi_dataset.csv`, 06b puts them last, after the sampling columns). A nucleus counts as possibly merged when its area is more than `qc.merge.area_factor` times the marker's study-wide median nucleus area, or, when 06l's `nucleus_features.csv` exists, its solidity is below `qc.merge.solidity_min`; `qc_merge_frac` is the share of such nuclei in the ROI, and the ROI is flagged when that share is strictly above `qc.merge.frac_flag`. Caicedo et al. (2019, *Cytometry A*) also score nucleus segmentation against hand annotation by matching objects.

# 13. Blinding

No stage described in this document reads the treatment group. Every intermediate file is keyed
by animal identifier alone, and the group key is first joined at stage 06b.

Two stages read the key earlier, both deliberately, both documented in the configuration, and
neither in a way that touches a measurement. The detection stage uses it to choose the *order*
in which sections are measured, so that any prefix of a long run is a balanced dataset; an
option restores blind ordering, and the finished file is identical either way. The annotation tool
uses it to lay out a slide deck by treatment, which is not something a group comparison figure
can be built without. Leaving the key empty in the configuration disables both.

# 14. What follows

Beyond the scope of this document, the per-ROI table is joined to the experimental sampling
workbook (the unblinding step), exported as per-sample and per-slide workbooks, and plotted in R
(R Core Team, 2026) with ggplot2 (Wickham, 2016). The figure deck is drawn at the level of the
animal: one point per animal per region, that animal's nuclei pooled over its discs and divided
by the area those discs covered, so the points, the reported group sizes and the degrees of
freedom all count the experimental unit. The model is chosen on whether an animal contributes
more than one row, which at that level it does not: a linear model for the figure deck, and a
mixed model fitted with lme4 (Bates et al., 2015) and tested with lmerTest (Kuznetsova et al.,
2017) for the finer per-slide and per-section tables, where several rows share an animal. Both
are followed by estimated marginal means and multiplicity-adjusted contrasts (Hothorn et al.,
2008); contrasts that the group sizes leave inestimable are reported as such rather than
drawn. A refresh loop rebuilds the workbooks and every figure while
detection is still running, once per measured marker.

# 15. Limitations

**Without no-primary controls,** non-specific secondary binding therefore
cannot be separated from genuine low-level specific signal, and **absolute positivity rates are
not defensible**: "X % of cells in region R are marker-positive" is not a claim the data
support. Relative comparisons between groups at matched anatomical levels are, because the
non-specific component is shared. Three internal references stand in for the missing control —
optical zero from off-tissue glass, a tissue-negative floor from nuclei-poor fibre tracts within
the same section, and object-level annulus background — but none of them is a no-primary
control.

A study with confirmed negative reagent controls has a number in their place; see §12.1. The paragraph above is
for a study without them, and a background disc is still not a negative control.

**Tiles are JPEG-XR compressed**, typically lossy, and this was fixed at acquisition.

**No shading correction was applied at acquisition and tiles were never blended**, so the
illumination profile repeats at the tile pitch across every section. It is corrected as
described in §5, but a correction estimated from the data is not the same as a reference
acquired on the instrument.

**Clipping is unevenly distributed across animals**, which splits the animals on an axis
unrelated to biology. Two animals yield too few measurable sections to support a per-animal
estimate at all. This must be checked against experimental group at unblinding.

**The atlas covers the forebrain and the tuberal hypothalamus.** The 2026-09 revision added
four tuberal regions, but 33 of the 64 plates still carry no region identification and the
periaqueductal grey remains unlabelled, so extending regional quantification further caudally
still requires labelling that does not yet exist. The quantification reported here predates the
revision (§7.1).

**Counts are Abercrombie-corrected, not stereological.** See §12.

**Automatic atlas-level assignment is not solved here.** It is done by hand, and the level
assigned to a section is an expert judgement. That is worth stating plainly, because expert
judgement on brain annotation is far from unanimous: two experts rating the quality of
automatic region annotations agreed only slightly (Cohen's κ = 0.17 on a five-point scale,
0.38 on two categories; Peter et al., 2024). This pipeline has not measured its own
inter-rater agreement for plate choice or region drawing. That is the argument for the propose-then-adjudicate design
used throughout this pipeline, and against treating any single expert pass as ground truth.

# 16. Software

Every stage is written in Python and rests on the standard numerical stack: NumPy
(Harris et al., 2020) for arrays and the affine algebra, SciPy (Virtanen et al., 2020) for
filtering, rotation and optimal assignment, and matplotlib (Hunter, 2007) for every figure
including Figure 1. Tables are read and written as CSV with Python's own `csv` module.

Versions are those installed in the analysis environment and are read from it rather than
transcribed.

<!-- BEGIN software-versions -->

| Software | Version | What it does here |
|---|---|---|
| Python | 3.13.15 | the interpreter every stage runs under |
| pylibCZIrw | 6.1.0 | reads every CZI pixel whose value reaches a result |
| czifile | 2026.8.16 | raw per-tile pixels, for instrument characterisation only |
| imagecodecs | 2026.8.16 | JPEG-XR decoding, required by czifile |
| NumPy | 2.5.2 | arrays, the affine algebra, the mask lookups |
| SciPy | 1.18.1 | rotation, filtering, optimal assignment |
| Pillow | 12.3.0 | image resizing in the reformat and its inverse |
| scikit-image | 0.26.0 | per-object measurement (regionprops) |
| StarDist | 0.9.2 | nucleus segmentation |
| csbdeep | 0.8.2 | percentile intensity normalisation before segmentation |
| TensorFlow | 2.21.0 | the neural-network backend StarDist runs on |
| Keras | 3.15.1 | model API above TensorFlow |
| PyMuPDF | 1.28.2 | atlas plate and region-seed extraction from the PDF |
| itk-elastix | 0.25.4 | affine and B-spline registration (assessed, QC only) |
| OpenCV | 5.0.0.93 | connected components and morphology |
| tifffile | 2026.8.23 | TIFF interchange with Fiji |
| matplotlib | 3.11.1 | QC figures and the workflow diagram |
| openpyxl | 3.1.5 | the output workbooks |
| PySide6 | 6.11.2 | the desktop application shell |
| R | 4.6.0 | the statistics and figure layer |
| ggplot2 (R) | 4.0.3 | the figures |
| ggtext (R) | 0.1.2 | rich-text axis and panel labels |
| lme4 (R) | 2.0.1 | mixed models where an animal contributes more than one row |
| lmerTest (R) | 3.2.1 | degrees of freedom and p-values for those models |
| emmeans (R) | 2.0.3 | estimated marginal means and contrasts |
| multcomp (R) | 1.4.30 | multiplicity adjustment across contrasts |
| officer (R) | 0.7.4 | writing the figure deck |
| readxl (R) | 1.4.5 | reading the workbooks back in |

<!-- END software-versions -->

# 17. References

## Methods and prior work

Abercrombie M (1946). Estimation of nuclear population from microtome sections. *Anatomical
Record* 94(2):239–247. https://doi.org/10.1002/ar.1090940210

Andhari MD, Rinaldi G, Nazari P, Vets J, Shankar G, Dubroja N, Ostyn T, Vanmechelen M, Decraene
B, Arnould A, Mestdagh W, De Moor B, De Smet F, Bosisio F, Antoranz A (2024). Quality control of
immunofluorescence images using artificial intelligence. *Cell Reports Physical Science*
5(10):102220. https://doi.org/10.1016/j.xcrp.2024.102220

Bland JM, Altman DG (1986). Statistical methods for assessing agreement between two methods of
clinical measurement. *Lancet* 1(8476):307–310. https://doi.org/10.1016/S0140-6736(86)90837-8

Bookstein FL (1989). Principal warps: thin-plate splines and the decomposition of deformations.
*IEEE Transactions on Pattern Analysis and Machine Intelligence* 11(6):567–585.

Burry RW (2011). Controls for immunocytochemistry: an update. *Journal of Histochemistry and
Cytochemistry* 59(1):6–12. https://doi.org/10.1369/jhc.2010.956920

Caicedo JC, Goodman A, Karhohs KW, et al. (2019). Nucleus segmentation across imaging
experiments: the 2018 Data Science Bowl. *Nature Methods* 16(12):1247–1253.
https://doi.org/10.1038/s41592-019-0612-7

Caicedo JC, Roth J, Goodman A, et al. (2019). Evaluation of deep learning strategies for nucleus
segmentation in fluorescence images. *Cytometry Part A* 95(9):952–965.
https://doi.org/10.1002/cyto.a.23863

Carey H, Pegios M, Martin L, Saleeba C, Turner AJ, Everett NA, Bjerke IE, Puchades MA, Bjaalie
JG, McMullan S (2023). DeepSlice: rapid fully automatic registration of mouse brain imaging to a
volumetric atlas. *Nature Communications* 14:5884. https://doi.org/10.1038/s41467-023-41645-4

Crouse DF (2016). On implementing 2D rectangular assignment algorithms. *IEEE Transactions on
Aerospace and Electronic Systems* 52(4):1679–1696.

Clark PJ, Evans FC (1954). Distance to nearest neighbor as a measure of spatial relationships in
populations. *Ecology* 35(4):445–453. https://doi.org/10.2307/1931034

Hammond L. *Automated Imaging and BrainJ Analysis Pipeline*, guide v9.3. Cellular Imaging
Platform. ImageJ/Fiji plugin.

Klein S, Staring M, Murphy K, Viergever MA, Pluim JPW (2010). elastix: a toolbox for
intensity-based medical image registration. *IEEE Transactions on Medical Imaging* 29(1):196–205.
https://doi.org/10.1109/TMI.2009.2035616

Hewitt SM, Baskin DG, Frevert CW, Stahl WL, Rosa-Molinar E (2014). Controls for
immunohistochemistry: the Histochemical Society's standards of practice for validation of
immunohistochemical assays. *Journal of Histochemistry and Cytochemistry* 62(10):693–697.
https://doi.org/10.1369/0022155414545224

Kuhn HW (1955). The Hungarian method for the assignment problem. *Naval Research Logistics
Quarterly* 2(1–2):83–97.

Lauridsen K, Ly A, Prévost ED, McNulty C, McGovern DJ, Tay JW, Dragavon J, Root DH (2022). A
semi-automated workflow for brain slice histology alignment, registration, and cell
quantification (SHARCQ). *eNeuro* 9(2):ENEURO.0483-21.2022.

Nieuwenhuys R (1982). An overview of the organization of the brain of actinopterygian fishes.
*American Zoologist* 22(2):287–310.

Otsu N (1979). A threshold selection method from gray-level histograms. *IEEE Transactions on
Systems, Man, and Cybernetics* 9(1):62–66.

Peter R, Hrobar P, Navratil J, Vagenknecht M, Soukup J, Tsuji K, Barrezueta NX, Stoll AC,
Gentzel RC, Sugam JA, Marcus J, Bitton DA (2024). AnNoBrainer, an automated annotation of mouse
brain images using deep learning. *Neuroinformatics* 22(4):719–730.
https://doi.org/10.1007/s12021-024-09679-1

Piluso S, Souedet N, Jan C, Hérard A-S, et al. (2024). giRAff: an automated atlas segmentation
tool adapted to single histological slices. *Frontiers in Neuroscience* 17:1230814.

Rousseeuw PJ, Croux C (1993). Alternatives to the median absolute deviation. *Journal of the
American Statistical Association* 88(424):1273–1283.

Schmidt U, Weigert M, Broaddus C, Myers G (2018). Cell detection with star-convex polygons.
*Medical Image Computing and Computer Assisted Intervention (MICCAI) 2018*, LNCS 11071:265–273.
https://doi.org/10.1007/978-3-030-00934-2_30

Torlakovic EE, et al. (2014). Standardization of negative controls in diagnostic
immunohistochemistry: recommendations from the international ad hoc expert panel. *Applied
Immunohistochemistry and Molecular Morphology* 22(4):241–252.
https://doi.org/10.1097/PAI.0000000000000069

Weigert M, Schmidt U, Boothe T, Müller A, Dibrov A, Jain A, Wilhelm B, Schmidt D, Broaddus C,
Culley S, Rocha-Martins M, Segovia-Miranda F, Norden C, Henriques R, Zerial M, Solimena M, Rink
J, Tomancak P, Royer L, Jug F, Myers EW (2018). Content-aware image restoration: pushing the
limits of fluorescence microscopy. *Nature Methods* 15:1090–1097.
https://doi.org/10.1038/s41592-018-0216-7

Weigert M, Schmidt U, Haase R, Sugawara K, Myers G (2020). Star-convex polyhedra for 3D object
detection and segmentation in microscopy. *2020 IEEE Winter Conference on Applications of
Computer Vision (WACV)*. https://doi.org/10.1109/WACV45572.2020.9093435

Wizenty J, et al. (2018). Autofluorescence: a potential pitfall in immunofluorescence-based
inflammation grading. *Journal of Immunological Methods*.

Wullimann MF, Rupp B, Reichert H (1996). *Neuroanatomy of the Zebrafish Brain: A Topological
Atlas*. Birkhäuser Verlag, Basel.

## Software

Abadi M, Agarwal A, Barham P, et al. (2016). TensorFlow: large-scale machine learning on
heterogeneous distributed systems. arXiv:1603.04467.

Bates D, Mächler M, Bolker B, Walker S (2015). Fitting linear mixed-effects models using lme4.
*Journal of Statistical Software* 67(1):1–48. https://doi.org/10.18637/jss.v067.i01

Harris CR, Millman KJ, van der Walt SJ, et al. (2020). Array programming with NumPy. *Nature*
585:357–362. https://doi.org/10.1038/s41586-020-2649-2

Hothorn T, Bretz F, Westfall P (2008). Simultaneous inference in general parametric models.
*Biometrical Journal* 50(3):346–363. https://doi.org/10.1002/bimj.200810425

Hunter JD (2007). Matplotlib: a 2D graphics environment. *Computing in Science & Engineering*
9(3):90–95.

Kuznetsova A, Brockhoff PB, Christensen RHB (2017). lmerTest package: tests in linear mixed
effects models. *Journal of Statistical Software* 82(13):1–26.
https://doi.org/10.18637/jss.v082.i13

Linkert M, Rueden CT, Allan C, et al. (2010). Metadata matters: access to image data in the real
world. *Journal of Cell Biology* 189(5):777–782.

R Core Team (2026). *R: A Language and Environment for Statistical Computing*. R Foundation for
Statistical Computing, Vienna, Austria.

Schindelin J, Arganda-Carreras I, Frise E, et al. (2012). Fiji: an open-source platform for
biological-image analysis. *Nature Methods* 9:676–682. https://doi.org/10.1038/nmeth.2019

van der Walt S, Schönberger JL, Nunez-Iglesias J, Boulogne F, Warner JD, Yager N, Gouillart E,
Yu T (2014). scikit-image: image processing in Python. *PeerJ* 2:e453.
https://doi.org/10.7717/peerj.453

Virtanen P, Gommers R, Oliphant TE, et al. (2020). SciPy 1.0: fundamental algorithms for
scientific computing in Python. *Nature Methods* 17:261–272.
https://doi.org/10.1038/s41592-019-0686-2

Wickham H (2016). *ggplot2: Elegant Graphics for Data Analysis*. Springer-Verlag, New York.

*pylibCZIrw*: a Python wrapper around the libCZI library for reading and writing CZI. Carl Zeiss
Microscopy GmbH. https://pypi.org/project/pylibCZIrw/

*czifile*: read Carl Zeiss Image (CZI) files. Gohlke C. https://pypi.org/project/czifile/

*PyMuPDF*: Python bindings for the MuPDF library. Artifex Software.
https://pymupdf.readthedocs.io/
