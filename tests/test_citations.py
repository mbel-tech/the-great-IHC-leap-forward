"""The citations registry (scripts/ls_citations.json) against the code it names.

The drift test: every target is a stage, setting, stage option or curator
control that exists today; every DOI has the shape of a DOI; every "why" is one
short plain sentence; every in-house entry points at a heading that is really
in the technical guide. A renamed stage, key or flag fails here.

Coverage (every scientific stage, setting and option has a citation or a
reason in NOT_SCIENTIFIC) runs in REPORT-ONLY mode: it prints the gaps and does
not fail. Set LS_CITATIONS_STRICT=1 to make it fail.

No Qt, no config, no network: whether a DOI is real is the appraisal's job,
recorded in each entry's verified_by.

Run:  python tests/test_citations.py
"""
import json
import os
import re
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "scripts"))
sys.path.insert(0, os.path.join(REPO, "app"))
os.environ.pop("LS_CONFIG_STRICT", None)

import ls_citations as CIT                                      # noqa: E402
import ls_config as LC                                          # noqa: E402
import stages as S                                              # noqa: E402
import workflow as W                                            # noqa: E402

FAILED = 0


def check(what, got, want=True):
    global FAILED
    ok = got == want
    FAILED += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {what:66s} {got!r}" + ("" if ok else f"  (wanted {want!r})"))


OPTIONS = {sid: [o.flag.lstrip("-") for o in opts] for sid, opts in W.OPTIONS.items()}

print("--- the file ---")
entries = CIT.load()
check("the registry loads and is not empty", len(entries) > 0)
raw = open(CIT.PATH, encoding="utf-8").read()
check("the file is plain ASCII (no em dashes, smart quotes, micro signs)",
      all(ord(c) < 128 for c in raw))
check("load() is cached (same list twice)", CIT.load() is entries)

print("--- the checks, on the real registry ---")
probs = CIT.problems(list(S.BY_ID), list(LC.BY_PATH), OPTIONS)
for p in probs:
    print("     ", p)
check("problems() finds nothing in the real registry", probs, [])

print("--- the checks catch what they should (fixture entries) ---")
good = {"id": "a_2000", "short": "A et al. 2000, J", "doi": "10.1234/abc.5",
        "verified_by": "PMID 1", "why": "Plain.", "in_house": False,
        "targets": ["stage:detect"]}


def probs_of(**change):
    e = dict(good, **change)
    return CIT.problems(list(S.BY_ID), list(LC.BY_PATH), OPTIONS, entries=[e])


check("a good fixture entry has no problems", probs_of(), [])
check("an unknown stage is caught", bool(probs_of(targets=["stage:no_such_stage"])))
check("an unknown key is caught", bool(probs_of(targets=["key:no.such.key"])))
check("an unknown option is caught", bool(probs_of(targets=["option:detect.no-such"])))
check("an option spelled with its dashes is caught",
      bool(probs_of(targets=["option:worklist.--min-sections"])))
check("a real option is accepted", probs_of(targets=["option:worklist.min-sections"]), [])
check("a page: target from PAGE_TARGETS is accepted",
      probs_of(targets=["page:roi_curator.bg_disc"]), [])
check("an unknown page: target is caught", bool(probs_of(targets=["page:roi_curator.nope"])))
check("an unknown prefix is caught", bool(probs_of(targets=["script:04e.py"])))
check("a DOI given as a URL is caught", bool(probs_of(doi="https://doi.org/10.1234/x")))
check("a DOI with trailing punctuation is caught", bool(probs_of(doi="10.1234/x.")))
check("a why over 160 characters is caught", bool(probs_of(why="x" * 161)))
check("HTML in a why is caught", bool(probs_of(why="See <b>this</b>.")))
check("an em dash in a why is caught", bool(probs_of(why="a — b")))
check("a missing field is caught", bool(CIT.problems(
    list(S.BY_ID), list(LC.BY_PATH), OPTIONS,
    entries=[{k: v for k, v in good.items() if k != "short"}])))
check("a non snake_case id is caught", bool(probs_of(id="Bad-Id")))
check("a duplicate id is caught", bool(CIT.problems(
    list(S.BY_ID), list(LC.BY_PATH), OPTIONS, entries=[good, dict(good)])))
check("in_house without a guide is caught", bool(probs_of(in_house=True)))
check("a guide anchor that is no heading is caught",
      bool(probs_of(in_house=True, guide="technical-guide.md#no-such-heading")))
check("a guide file that does not exist is caught",
      bool(probs_of(in_house=True, guide="nope.md#x")))
check("a real guide heading is accepted",
      probs_of(in_house=True, guide="technical-guide.md#37-detection-and-measurement-05b-05c"),
      [])

print("--- GitHub's heading slug ---")
check("slug of a numbered heading", CIT.slug("3.7 Detection and measurement (05b, 05c)"),
      "37-detection-and-measurement-05b-05c")
check("slug of a script heading", CIT.slug("`00d_czi_selftest.py`"), "00d_czi_selftestpy")
check("slug keeps a hyphen and an underscore", CIT.slug("A-b_c d"), "a-b_c-d")

print("--- what reaches an (i) ---")
shown = [e for t in CIT.all_targets() for e in CIT.for_target(t)]
check("every entry for_target returns has a DOI and a verified_by",
      all(e.get("doi") and e.get("verified_by") for e in shown))
unverified = dict(good, id="u_1", verified_by="")
nodoi = dict(good, id="u_2", doi="")
check("an entry with no verified_by is never shown",
      CIT.for_target("stage:detect", entries=[unverified]), [])
check("an entry with no DOI is never shown",
      CIT.for_target("stage:detect", entries=[nodoi]), [])
inh = dict(good, id="z_inhouse", doi="10.1234/other", in_house=True,
           guide="technical-guide.md#x")
check("an in-house entry comes first",
      [e["id"] for e in CIT.for_target("stage:detect", entries=[good, inh])],
      ["z_inhouse", "a_2000"])
check("'order' sorts within the published ones",
      [e["id"] for e in CIT.for_target("stage:detect", entries=[
          dict(good, id="b", order=20), dict(good, id="c", doi="10.1/c", order=10)])],
      ["c", "b"])
check("the same paper twice on one target is shown once (in-house wins)",
      [e["id"] for e in CIT.for_target("stage:detect", entries=[good, dict(inh, doi=good["doi"])])],
      ["z_inhouse"])
check("all_targets maps a target to entry ids",
      "schmidt_2018_stardist" in CIT.all_targets().get("stage:detect", []))
check("the owner's decision: statistics sit on stage:build_results",
      any("bates" in i for i in CIT.all_targets().get("stage:build_results", [])))

print("--- coverage (REPORT-ONLY) ---")
universe = (["stage:" + s for s in S.BY_ID]
            + ["key:" + k.path for k in LC.dialog_fields()]
            + ["key:" + p for p in CIT.NO_ROW_KEYS]
            + [f"option:{sid}.{f}" for sid, flags in OPTIONS.items() for f in flags])
gaps = CIT.coverage_gaps(universe)
check("every waiver in NOT_SCIENTIFIC has a reason",
      all(isinstance(v, str) and v.strip() for v in CIT.NOT_SCIENTIFIC.values()))
check("every NO_ROW_KEYS entry is a real key", [p for p in CIT.NO_ROW_KEYS
                                                if p not in LC.BY_PATH], [])
print(f"     {len(universe)} targets; {len(gaps)} with no citation and no waiver:")
for g in gaps:
    print("       GAP", g)
if os.environ.get("LS_CITATIONS_STRICT") == "1":
    check("coverage: no gaps (strict)", gaps, [])

print()
print("FAILED: %d" % FAILED if FAILED else "all passed")
sys.exit(1 if FAILED else 0)
