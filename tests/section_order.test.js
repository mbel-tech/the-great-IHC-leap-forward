// Moving a section in the strip, for a slide whose scan regions were drawn out of
// turn. The strip's order comes from the scanner (00_manifest's section_order);
// Earlier / Later (and , / .) move the selected section one place, the order is
// saved per study in its own key, walked by the arrow keys, and written to the
// exports as section_order, with the scanner's number beside it.

const { env, load, chk, note, done } = require("./harness");
const { els, blobs, store, fire } = env;

const X = load(`{DATA, ORD, st, rows, select, render, moveSection, resetOrder, dropSection,
  exportCsv, toggleFav, stepSection, isMoved, revList,
  set active(v){active=v}, get active(){return active}}`);

els["animal"].value = "AN207";
const before = X.rows().map(d => d.uid);
const nums = X.rows().map(d => d.order);
if (before.length < 3) { console.error("needs three sections in the strip"); process.exit(2); }
const [a, b, c] = before;
const orderOf = u => X.DATA.find(d => d.uid === u && d.m === X.rows()[0].m).order;
const key = k => fire("keydown", {key: k, target: {tagName: "BODY"}, preventDefault() {}});

note("\nmoving a section\n");
X.select(b, true); X.active = b;
X.moveSection(-1);
chk("Earlier puts it before its neighbour", X.rows().slice(0, 3).map(d => d.uid), [b, a, c]);
chk("it takes the neighbour's number", orderOf(b), nums[0]);
chk("...and the neighbour takes its", orderOf(a), nums[1]);
chk("the strip's numbers are the same set, reshuffled",
    X.rows().map(d => d.order), nums);
chk("both are marked as moved", [X.isMoved(X.DATA.find(d => d.uid === a)),
                                 X.isMoved(X.DATA.find(d => d.uid === b))], [true, true]);
chk("an untouched section is not", X.isMoved(X.DATA.find(d => d.uid === c)), false);
chk("the move is saved under its own key",
    Object.values(JSON.parse(store.ls_roi_curator_v1_order)._studies)[0],
    {[a]: nums[1], [b]: nums[0]});
chk("...and not as a section record", X.st(b).order, undefined);

note("\nthe keys\n");
X.active = b;
key(".");
chk(". moves it later again", X.rows().slice(0, 3).map(d => d.uid), [a, b, c]);
chk("back where it was is no longer 'moved'", Object.keys(X.ORD).length, 0);
key(".");
chk(". once more", X.rows().slice(0, 3).map(d => d.uid), [a, c, b]);
key(",");
chk(", moves it earlier", X.rows().slice(0, 3).map(d => d.uid), [a, b, c]);
X.active = a;
key(",");
chk("the first section cannot go earlier", X.rows()[0].uid, a);

note("\nwalking the strip follows the new order\n");
X.active = c; X.moveSection(-1); X.moveSection(-1);
chk("c is now first", X.rows()[0].uid, c);
X.select(c, true); X.active = c;
X.stepSection(1);
chk("down arrow from c goes to a", X.active, a);
chk("the Review grid follows too",
    X.revList().map(p => p.scene_uid).filter(u => [a, b, c].includes(u)), [c, a, b]);

note("\nthe export\n");
X.select(c, true); X.active = c; X.toggleFav();
blobs.length = 0;
X.exportCsv();
const pl = blobs[0].split("\n").map(l => l.split(","));
const col = n => pl[0].indexOf(n);
const row = u => pl.slice(1).find(r => r[0] === u);
chk("roi_plates.csv has scan_section_order", col("scan_section_order") > -1, true);
chk("...appended last", col("scan_section_order"), pl[0].length - 1);
chk("section_order is the moved number", row(c)[col("section_order")], String(nums[0]));
chk("scan_section_order is the scanner's", row(c)[col("scan_section_order")], String(nums[2]));

note("\nscanner order\n");
X.resetOrder();
chk("puts the whole animal back", X.rows().map(d => d.uid), before);
chk("and clears what was saved", Object.keys(X.ORD).length, 0);

note("\ndragging a section in the strip\n");
X.select(a, true); X.active = a;
chk("dropped after the third", X.dropSection(a, c, true), true);
chk("...lands after it", X.rows().map(d => d.uid).slice(0, 3), [b, c, a]);
chk("...saved like Earlier / Later", X.ORD[a], nums[2]);
chk("dropped back before the first", X.dropSection(a, b, false), true);
chk("...is the scanner order again", X.rows().map(d => d.uid), before);
chk("...and nothing left saved", Object.keys(X.ORD).length, 0);
chk("onto itself does nothing", X.dropSection(a, a, true), false);
X.resetOrder();

done();
