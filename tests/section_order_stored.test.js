// A section order set by hand comes back on reload - and only when it still
// fits. A stored order whose numbers are no longer the series' own (a section
// added or dropped since) would leave a hole or a repeat; the series goes back
// to the scanner order instead, and the header says so.

const fs = require("fs");
const path = require("path");
const { env, load, chk, note, done } = require("./harness");
const { els, store } = env;

// The study the page was built for, read from the page itself, so the stored
// value is filed exactly where the page will look for it.
const js = fs.readFileSync(path.join(__dirname, "build", "curator.js"), "utf8");
const STUDY = JSON.parse(js.match(/const STUDY = (".*?");/)[1]);
const uids = [...js.matchAll(/"uid": ?"(AN207_[^"]+)"/g)].map(m => m[1]);
const [u0, u1, u2, u3] = [...new Set(uids)];
// AN207's first two swapped: numbers the series already has, so it fits.
// LS_STALE=1 stores a repeat instead (both claim 1), which must not be applied.
const STALE = process.env.LS_STALE === "1";
store.ls_roi_curator_v1_order = JSON.stringify({_studies: {[STUDY]:
  STALE ? {[u0]: 1, [u1]: 1} : {[u0]: 2, [u1]: 1}}});

const X = load(`{DATA, ORD, rows, ORDER_NOTE: () => ORDER_NOTE}`);
els["animal"].value = "AN207";
if (STALE) {
  note("\na stored order that does not fit\n");
  chk("is not applied", X.rows().slice(0, 3).map(d => d.uid), [u0, u1, u2]);
  chk("the series is back to scanner numbers", X.rows().every(d => d.order === d.scan), true);
  chk("the header says so", /AN207/.test(X.ORDER_NOTE()), true);
  chk("and the stale entries are dropped", Object.keys(X.ORD).length, 0);
  done();
  return;
}
note("\na stored order that fits\n");
chk("is applied on load", X.rows().slice(0, 3).map(d => d.uid), [u1, u0, u2]);
chk("and no note is raised", X.ORDER_NOTE(), "");
chk("u3 keeps its scanner number", X.DATA.find(d => d.uid === u3).order,
    X.DATA.find(d => d.uid === u3).scan);

done();
