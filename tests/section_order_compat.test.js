// A study started before the strip could be reordered keeps working unchanged:
// its curation (no order key at all) opens in scanner order, ordinary curation
// writes nothing to the new key, and every export column it had is still there,
// in the same place, with the same values. The only addition is the appended
// scan_section_order, equal to section_order when nothing was moved.

const fs = require("fs");
const path = require("path");
const { env, load, chk, note, done } = require("./harness");
const { els, blobs, store } = env;

// Curation as an older page saved it: filed per study, a favourite on the
// first section, and no ls_roi_curator_v1_order key anywhere.
const js = fs.readFileSync(path.join(__dirname, "build", "curator.js"), "utf8");
const STUDY = JSON.parse(js.match(/const STUDY = (".*?");/)[1]);
const first = js.match(/"uid": ?"(LS105_[^"]+)"/)[1];
store.ls_roi_curator_v1 = JSON.stringify({_studies: {[STUDY]: {[first]:
  {plate: 0, pairs: [], assigned: false, noroi: false, fav: true, rot: 0, excl: false}}}});

const X = load(`{DATA, ORD, rows, select, toggleFav, toggleHard, exportCsv, st,
  set active(v){active=v}, get active(){return active}}`);
els["animal"].value = "LS105";

note("\nopening an older study\n");
const list = X.rows();
chk("no section is moved", list.every(d => d.order === d.scan), true);
chk("the strip is in scanner order",
    list.map(d => d.order).join(","), list.map(d => d.scan).sort((a, b) => a - b).join(","));
chk("its saved favourite is still there", !!X.st(first).fav, true);
chk("nothing is written to the new key on load", "ls_roi_curator_v1_order" in store, false);

note("\ncurating as before\n");
const b = list[1].uid;
X.select(b, true); X.active = b; X.toggleHard();
chk("ordinary curation does not write the new key", "ls_roi_curator_v1_order" in store, false);

note("\nthe export\n");
blobs.length = 0;
X.exportCsv();
const pl = blobs[0].split("\n").filter(Boolean).map(l => l.split(","));
// roi_plates.csv's columns before this change, in order.
const OLD = ["scene_uid", "animal", "marker", "subset", "section_order", "plate_set",
  "plate_id", "plate_index", "plate_fp", "plate_px", "plate_verified", "plate_has_seeds",
  "n_landmarks", "n_background", "transform", "status", "favorite", "view_rotation_deg",
  "excluded", "difficult", "not_carried"];
chk("every old column is where it was", pl[0].slice(0, OLD.length), OLD);
chk("the one new column is appended last", pl[0].slice(OLD.length), ["scan_section_order"]);
const so = pl[0].indexOf("section_order"), sc = pl[0].indexOf("scan_section_order");
chk("section_order is unchanged (the scanner's) on every row",
    pl.slice(1).every(r => r[so] === r[sc]), true);
chk("both curated sections are exported", pl.slice(1).map(r => r[0]).sort(), [first, b].sort());

done();
