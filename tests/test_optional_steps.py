"""Optional steps: the switches, what they turn off, and what an older study keeps.

Run:  python tests/test_optional_steps.py
"""
import json
import os
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "scripts"))
sys.path.insert(0, os.path.join(REPO, "app"))

import ls_steps as ST  # noqa: E402
import ls_config as LC  # noqa: E402
import stages as S  # noqa: E402
import workflow as W  # noqa: E402

FAILED = 0


def check(what, got, want=True):
    global FAILED
    ok = got == want
    FAILED += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {what:68s} {got!r}" + ("" if ok else f"  (wanted {want!r})"))


class Names:
    """The little of ls_paths.Names the stage table asks for."""
    layout = "multiplex"

    def __init__(self, out_root, markers=("AF568",)):
        self.out_root, self.markers = out_root, list(markers)

    def path(self, artifact, marker):
        return os.path.join(self.out_root, "reformatted", f"{artifact}_{marker}.csv")

    analysis_set_path = lambda self, marker: os.path.join(  # noqa: E731
        self.out_root, "reformatted", f"{marker}_analysis_set.csv")

    def legacy_path(self, artifact, marker):
        return None


def touch(root, rel):
    p = os.path.join(root, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, "w").close()
    return p


def study(root, **steps):
    cfg = {"out_root": root}
    if steps:
        cfg["steps"] = steps
    return W.Study(root, Names(root), cfg)


print("--- defaults ---")
with tempfile.TemporaryDirectory() as root:
    for name in ST.MEASURED:
        check(f"{name} is off in a new study", ST.enabled({}, name, root), False)
    for name in set(ST.STEPS) - set(ST.MEASURED):
        check(f"{name} is on unless switched off", ST.enabled({}, name, root), True)
    check("every step has a config key",
          sorted(k.path for k in LC.SPEC if k.path.startswith("steps.")),
          sorted(ST.key(n) for n in ST.STEPS))
    check("every stage a step names is a stage",
          [s for s in ST.BY_STAGE if s not in S.BY_ID], [])
    check("the measured three have no spec default (unset stays unset)",
          [k.default for k in LC.SPEC if k.path in map(ST.key, ST.MEASURED)], [None] * 3)
    check("apply_defaults leaves them unset",
          "mask_artifacts" in (LC.apply_defaults({}).get("steps") or {}), False)

print("--- a study that already ran a step keeps it on until told ---")
with tempfile.TemporaryDirectory() as root:
    touch(root, "artifacts/artifact_summary_AF568.csv")
    touch(root, "reformatted/AF568_analysis_set.csv")
    touch(root, "reformatted/exclusion_candidates.csv")
    for name in ST.MEASURED:
        check(f"{name}: on from its own files", ST.enabled({}, name, root), True)
        check(f"{name}: kept from before", ST.kept_from_before({}, name, root), True)
        check(f"{name}: an explicit false turns it off",
              ST.enabled({"steps": {name: False}}, name, root), False)
        check(f"{name}: an explicit answer is not 'from before'",
              ST.kept_from_before({"steps": {name: True}}, name, root), False)
    check("all three are asked about on open", W.steps_to_ask(study(root)), list(ST.MEASURED))
    check("answered, nothing is asked",
          W.steps_to_ask(study(root, mask_artifacts=True, censor_clipped=False,
                               propose_exclusions=True)), [])
with tempfile.TemporaryDirectory() as root:
    check("a study that ran none is asked nothing", W.steps_to_ask(study(root)), [])

print("--- the stage lists ---")
with tempfile.TemporaryDirectory() as root:
    new = study(root)
    for sid in ("artifact_perk", "censor_perk", "exclusion"):
        check(f"{sid} is Off in a new study", W.state(S.BY_ID[sid], new), "off")
        check(f"{sid} says where its switch is",
              "Set up > Optional steps" in W.applies(S.BY_ID[sid], new)[1], True)
    check("contact sheets run unless switched off",
          W.state(S.BY_ID["contactsheets"], new), "todo")
    check("contact sheets switched off",
          W.state(S.BY_ID["contactsheets"], study(root, contact_sheets=False)), "off")
    on = study(root, mask_artifacts=True, censor_clipped=True, propose_exclusions=True)
    check("switched on, 04g is a stage to run", W.state(S.BY_ID["artifact_perk"], on), "todo")
    plan, _held = W.run_plan("prepare", new)
    check("Run all remaining leaves the off stages out",
          [s for s in plan if s in ST.BY_STAGE and s not in
           ("contactsheets", "channel_identity", "saturation_map", "reagent_screen")], [])
    check("a layout's own omission is still 'notused', not 'off'",
          W.state(S.BY_ID["pair"], new), "notused")
    check("the automatic list names the pairing stage and not a switched one",
          (any("Pair" in t or "pair" in t for t, _ in W.auto_steps(new)),
           any("artifact" in t.lower() for t, _ in W.auto_steps(new))), (True, False))

print("--- an off step still stands in the run order ---")
with tempfile.TemporaryDirectory() as root:
    new = study(root)
    # reformat_perk_final needs artifact_perk (off) and censor_perk (off, which
    # needs saturation_raw and propagate_perk): with nothing run it waits.
    st = S.BY_ID["reformat_pcna_final"]
    check("the final reformat waits for what the off step waited for",
          W.waits_for(st, new) in ("overviews", "saturation_raw", "exclusion", "reformat_pcna"),
          True)

print("--- flipping a switch puts its readers out of date ---")
with tempfile.TemporaryDirectory() as root:
    touch(root, "reformatted/sections")
    touch(root, "artifacts/artifact_summary.csv")
    st = S.BY_ID["reformat_pcna_final"]
    kept = study(root)
    check("masked before the switch existed, unanswered: current", W.outdated(st, kept), None)
    off = study(root, mask_artifacts=False)
    check("switched off since: out of date",
          W.outdated(st, off), '"Mask artifacts" was switched off since it ran')
    off.cfg["project"] = {"runs": [{"stage": st.sid, "ok": True,
                                    "steps": ST.resolved(off.cfg, root)}]}
    check("run again under the new switch: current", W.outdated(st, off), None)
    two = W.Study(root, Names(root, ("AF568", "AF488")),
                  {"out_root": root, "steps": {"mask_artifacts": False}})
    check("the state word follows", W.state(st, two), "outdated")

print("--- runs record the switches ---")
import ls_project as LP  # noqa: E402
p = LP.Project.new("t")
p.set("steps.mask_artifacts", True, record=False)
rec = p.record_run("detect", True, "a", "b")
check("a run record carries every step", sorted(rec["steps"]), sorted(ST.STEPS))
check("as the study had them", (rec["steps"]["mask_artifacts"], rec["steps"]["censor_clipped"]),
      (True, False))

print("--- an older study's file is rewritten without changing what it does ---")
with tempfile.TemporaryDirectory() as root:
    touch(root, "artifacts/artifact_summary_AF568.csv")
    touch(root, "reformatted/AF568_analysis_set.csv")
    old = study(root)
    before = ST.resolved(old.cfg, root)
    later = W.steps_to_write(old, None)
    check("unanswered: the measured three are left unwritten (still on, asked again)",
          sorted(n for n in ST.STEPS if n not in later),
          ["censor_clipped", "mask_artifacts", "propose_exclusions"])
    check("the checks are written on", later["contact_sheets"], True)
    old.cfg["steps"] = dict(later)
    check("...and the study does exactly what it did", ST.resolved(old.cfg, root), before)
    kept = W.steps_to_write(study(root), {"mask_artifacts": True, "censor_clipped": True,
                                          "propose_exclusions": True})
    check("answered 'keep on': every step written", sorted(kept), sorted(ST.STEPS))
    check("...as it stood", kept, before)
    off = W.steps_to_write(study(root), {"mask_artifacts": False, "censor_clipped": True,
                                         "propose_exclusions": True})
    check("answered 'off': only that step changes",
          {k for k in off if off[k] != before[k]}, {"mask_artifacts"})
    done = study(root, **kept)
    check("a file that says everything is not written again", W.steps_to_write(done), {})
    check("the block is only `steps` bools (an older app ignores it)",
          all(isinstance(v, bool) for v in kept.values()), True)

print("--- an older study half way through keeps the steps it has not reached ---")
with tempfile.TemporaryDirectory() as root:
    touch(root, "artifacts/artifact_summary_AF568.csv")      # ran 04g, not 04j or 04f
    old = study(root)
    for name in ST.MEASURED:
        check(f"{name}: on, as the study was set up to run it", ST.enabled(old.cfg, name, root), True)
    check("all three are asked about", W.steps_to_ask(old), list(ST.MEASURED))
    check("unanswered, none of the three is written off",
          [n for n, v in W.steps_to_write(old, None).items() if n in ST.MEASURED], [])
    check("one explicit answer ends the inference for the others",
          ST.enabled({"steps": {"mask_artifacts": True}}, "censor_clipped", root), False)

print("--- an output folder that cannot be reached writes nothing ---")
with tempfile.TemporaryDirectory() as parent:
    gone = os.path.join(parent, "unplugged-drive", "study")
    old = study(gone)
    check("not asked", W.steps_to_ask(old), [])
    check("nothing written", W.steps_to_write(old, None), {})
    check("nothing written even with an answer",
          W.steps_to_write(old, {"mask_artifacts": False}), {})
    check("reachable() says so", (ST.reachable(gone), ST.reachable(parent), ST.reachable("")),
          (False, True, False))

print()
print("ALL PASS" if not FAILED else f"{FAILED} FAILED")
sys.exit(1 if FAILED else 0)
