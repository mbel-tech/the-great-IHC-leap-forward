"""Atlas regions a study can choose to treat as one.

A REGION GROUP pools several of an atlas's own regions under one name, when a
study cannot or does not want to tell them apart. Each group has its own switch
under `atlas_region_groups` in the study config, off unless set.

    tuberal   the salmon atlas's four tuberal nuclei, as TN

Two places read this table, and both have to agree:

  04l (ROI curator)  renames the members' seeds to the group's name before the
                     region outlines are built, so a plate shows ONE outline for
                     the group and an ROI drawn on it is recorded under that name.
  06a (results)      passes every region it reads through `pooled_name`, so
                     ROIs curated under the members' own names, before the
                     switch existed or while it was off, are counted as the
                     group too. Per-region h, areas, counts and densities pool.

The atlas files are never touched: switching a group off shows the members
again. ROIs drawn on the group's outline while it was on stay under the group's
name, because one outline over four regions cannot be split back.

A new group is one more line in GROUPS and one more `atlas_region_groups.<key>`
setting in ls_config. Names are compared exactly, as the atlas writes them.

Standard library only, so ls_config, the stages and the app can all import it.
"""

#: key -> (pooled name, the atlas's own region names it pools)
GROUPS = {
    "tuberal": ("TN", (
        "Nucleus Anterior tuberal",
        "Nucleus Lateral tuberal",
        "Nucleus Posterior Tuberal",
        "Migrated posterior tuberal nucleus",
    )),
}

#: 05a appends these to a region measured one side at a time (split_sides).
SIDE_SUFFIXES = ("_left", "_right")


def active(cfg):
    """{atlas region name: pooled name} for every group the study switches on.

    Empty when none is on, which is every study that never set one: then
    `pooled_name` returns every name unchanged.
    """
    on = (cfg or {}).get("atlas_region_groups") or {}
    out = {}
    if not isinstance(on, dict):
        return out
    for key, (name, members) in GROUPS.items():
        if on.get(key) is True:
            for m in members:
                out[m] = name
    return out


def pooled_name(region, mapping):
    """The name `region` is reported under: its group's, or itself.

    A side-split name keeps its side: "Nucleus Lateral tuberal_left" -> "TN_left",
    so a study that exports sides apart still gets one column per side.
    """
    if not mapping or not region:
        return region
    hit = mapping.get(region)
    if hit is not None:
        return hit
    for suf in SIDE_SUFFIXES:
        if region.endswith(suf):
            base = mapping.get(region[:-len(suf)])
            if base is not None:
                return base + suf
    return region
