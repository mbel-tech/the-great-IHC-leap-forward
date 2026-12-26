// Curation feedback (the CURATION FEEDBACK block of roi_curator_page.html).
//
// Quiet progress signs that must never steer a measurement or hint at a group.
// What is pinned here:
//   - one meaning of "decided", in which a skip, No ROI and Exclude count like a
//     drawn region;
//   - a skip survives a reload, in its own key, never in the section record;
//   - the lines, the strip tick, the notes, the break suggestion, the resume
//     line, "changed since last export" and the summary at Export;
//   - the repeat check never reaches the curation or an export;
//   - every switch off puts the page back as it was;
//   - the block reads nothing about groups, nucleus counts or staining.

const fs = require("fs");
const path = require("path");
const { env, load, chk, note, done } = require("./harness");
const { els, store, blobs } = env;

const X = load(`{KEY, STUDY, PLATES, DATA, S, st, rows, select, onSlideUser, exportCsv,
  toggleGuided, skipRoi, secDown, drawSec, roisOf, usedRois, polysOf, toggleNoRoi,
  toggleExcl, toggleFav, firstUnusedRoi, status, render, capHtml,
  fbDecided, fbRegions, fbSkipped, fbHid, fbSet, fbSetOpt, fbOn, fbAfterSave,
  fbActivity, fbResumeOffer, fbSess, fbRepeatStart, fbRepeatStop, fbRepOn, fbReps,
  fbLogHtml, fbGroupTail,
  get FB_NOTE(){return FB_NOTE}, set FB_NOTE(v){FB_NOTE=v},
  set FB_SKIPS(v){FB_SKIPS=v}, set FB_SESS(v){FB_SESS=v}, set FB_WORK(v){FB_WORK=v},
  get FB_REP(){return FB_REP},
  get gTarget(){return gTarget}, get guided(){return guided},
  set active(v){active=v}, get active(){return active}}`);

const pi = X.PLATES.findIndex(P => P.labelled && (P.hulls || []).length >= 2);
const P = X.PLATES[pi];
els["animal"].value = "AN207";
const R = X.rows();
const [u1, u2, u3, u4] = R.map(d => d.uid);
const study = k => { const v = store[k]; return v ? (JSON.parse(v)._studies || {})[X.STUDY] : undefined; };
const noteText = () => X.FB_NOTE ? X.FB_NOTE.text : "";

const open = uid => { X.select(uid, true); X.active = uid; X.onSlideUser(pi); X.drawSec(); };
const click = (cx, cy) => X.secDown({clientX: cx, clientY: cy, button: 0, preventDefault(){}});
const square = (x0, y0, w) => { click(x0, y0); click(x0 + w, y0); click(x0 + w, y0 + w); click(x0, y0 + w); click(x0, y0); };
// Answer every chosen region on the open section: draw the first, skip the rest.
const finish = (skipAll) => {
  let k = 0;
  while(X.gTarget && k++ < 200){
    if(k === 1 && !skipAll) square(100, 100, 80); else X.skipRoi();
  }
};

note("\none meaning of decided\n");
chk("switches start at their defaults (work log and repeat off)",
    [X.fbOn("progress"), X.fbOn("complete"), X.fbOn("breaks"), X.fbOn("resume"),
     X.fbOn("summary"), X.fbOn("worklog"), X.fbOn("repeat")].join(), "true,true,true,true,true,false,false");
chk("a section nobody touched is not decided", X.fbDecided(u1), false);
open(u1);
chk("with a plate but nothing drawn it is not decided", X.fbDecided(u1), false);
const n1 = X.roisOf(X.st(u1)).length;
chk("the Curate header counts the regions to decide", els["curateStat"].textContent, `0 of ${n1} regions decided \u00b7 0 discs`);
square(100, 100, 80);
chk("one drawn region counts", X.fbRegions(u1).done, 1);
X.skipRoi();
chk("...and so does a skipped one", X.fbRegions(u1).done, 2);
const keyBefore = JSON.stringify(X.S[u1]);
finish(true);
chk("every chosen region drawn or skipped = decided", X.fbDecided(u1), true);
chk("the Curate header says so", els["curateStat"].textContent, `${n1} of ${n1} regions decided \u00b7 0 discs`);
chk("a skip writes nothing into the section record", JSON.stringify(X.S[u1]).length, keyBefore.length);
const sk = study(X.KEY + "_skips");
chk("skips live in their own key, filed per study", !!(sk && sk[u1] && sk[u1][P.id] && sk[u1][P.id].length), true);
chk("the section complete line is said", noteText().startsWith(`\u2713 Section complete: ${n1} of ${n1} regions decided, 0 background discs.`), true);
chk("...and tells the way on", noteText().includes("Press \u2193 for the next section."), true);
chk("the strip cell gets a tick", X.capHtml(u1, R[0]).includes('class="fbtick'), true);
chk("...that fades in once", X.capHtml(u1, R[0]).includes("fbnew"), false);

note("\na skip survives a reload\n");
X.FB_SKIPS = undefined;                       // as a fresh page reads the key again
X.select(u2, true); X.select(u1, true); X.active = u1;
chk("after a reload the section is still decided", X.fbDecided(u1), true);
chk("...and the walk does not ask for a skipped region again", X.firstUnusedRoi(X.st(u1)), 0);
const skippedHull = X.roisOf(X.st(u1)).find(h => X.fbSkipped(u1).has(X.fbHid(h)));
chk("a skipped region is known by its outline, not its number", !!skippedHull, true);

note("\nNo ROI and Exclude count as decided\n");
open(u2); X.toggleNoRoi();
chk("No ROI = decided", X.fbDecided(u2), true);
chk("...said as such", noteText(), "\u2713 Section decided: no ROI. Press \u2193 for the next section.");
chk("...and its cell has no tick (it already says no ROI)", X.capHtml(u2, R[1]).includes("fbtick"), false);
open(u3); X.toggleExcl();
chk("Exclude = decided", X.fbDecided(u3), true);
chk("the Plate header leaves No ROI and excluded out",
    els["plateStat"].textContent, `1 of ${R.length - 2} with a plate`);
chk("the strip label counts decided sections", X.fbGroupTail(R.map(d => d.uid)), " \u00b7 3 decided");

note("\nchanged since last export, and the summary at Export\n");
chk("three sections changed since last export", els["fbChanged"].textContent, "3 changed since export");
chk("...said in full in the tooltip", els["fbChanged"].title, "3 sections changed since the last export");
X.exportCsv();
chk("export clears it", els["fbChanged"].textContent, "");
chk("the summary counts this session's decisions",
    noteText().startsWith("This session: 3 sections decided, 1 of them without background discs."), true);
chk("...and never reads like a score (no rate, no best)", /per hour|best|record|streak/i.test(noteText()), false);
const regs = () => (blobs.find(b => /roi_regions/.test(b.name)) || {}).text || "";
const regsAfter = regs();

note("\nthe break suggestion\n");
X.FB_WORK = undefined; X.FB_NOTE = null;
const t0 = 1e12;
// A decision every three minutes: steady work.
for(let m = 0; m <= 39; m += 3) X.fbActivity(t0 + m * 60000);
chk("no suggestion before 40 minutes", noteText(), "");
X.fbActivity(t0 + 41 * 60000);
chk("one at 40 minutes", noteText(), "Good place to pause: 41 minutes of work since your last break.");
X.FB_NOTE = null; X.fbActivity(t0 + 43 * 60000);
chk("...said once per stretch", noteText(), "");
X.fbActivity(t0 + 50 * 60000);            // seven minutes without a decision: a pause
for(let m = 53; m <= 86; m += 3) X.fbActivity(t0 + m * 60000);
chk("a five-minute gap is a pause, so the count restarts", noteText(), "");
X.fbActivity(t0 + 92 * 60000 - 60000);
chk("...and runs again from the pause", noteText().startsWith("Good place to pause: 41 minutes"), true);

note("\nresume where you left off\n");
X.FB_NOTE = null; X.select(u4, true); X.active = u4;
X.fbSess().last = u1;
X.fbResumeOffer();
chk("the resume line names the section", noteText().startsWith("You stopped at AN207, section #"), true);
chk("...with a button to go there", noteText().includes('id="fbGoBtn"'), true);

note("\nthe repeat check\n");
open(u4); finish(false);
chk("a second finished section to compare", X.fbDecided(u4), true);
const recs = JSON.stringify([X.S[u1], X.S[u4]]);
chk("off by default: it does not start", X.fbRepeatStart(), false);
X.fbSetOpt("repeat", true);
const finished = R.map(d => d.uid).filter(u => X.fbDecided(u) && (X.S[u].polys || []).length);
chk("switched on, it starts", X.fbRepeatStart(5, () => 0.3), true);
const batch = X.FB_REP.batch;
chk("its batch holds finished sections with outlines", batch.length >= 1 && batch.every(u => finished.includes(u)), true);
const first = batch[0];
chk("the open section shows none of your outlines", X.polysOf(X.st(first)).length, 0);
chk("...while the record keeps them", X.S[first].polys.length > 0, true);
X.drawSec();
square(100, 100, 80);
chk("a repeat ring is drawn into the check's own list", X.FB_REP.shadow[first].length, 1);
chk("...and the section record is untouched", JSON.stringify(X.S[first].polys), JSON.stringify(JSON.parse(recs)[first === u1 ? 0 : 1].polys));
X.toggleFav();                             // any other edit while the check is open
chk("an export stops the check first", (X.exportCsv(), X.fbRepOn()), false);
chk("...so the export holds only the curation", regs(), regsAfter);
chk("...and the other edit was put back", JSON.stringify([X.S[u1], X.S[u4]]), recs);
chk("the comparison is kept in its own key", (study(X.KEY + "_repeat") || {runs: []}).runs.length, 1);
const run = X.fbReps().runs[0];
chk("...the same square twice overlaps fully (Dice 1)",
    run.pairs.length >= 1 && run.pairs.every(p => p.dice > 0.99) && !!first, true);
// The run names its section since the repeat check became a measuring tool
// (a planned sample is split by section afterwards, tests/repeat_measure.test.js).
// What it must still never hold is anything about groups or what was counted.
chk("...stored by region and section, with no group or count named",
    /group|treat|nuclei|count|marker_/i.test(JSON.stringify(run)), false);

note("\nevery switch off\n");
for(const k of ["progress", "complete", "breaks", "resume", "summary", "worklog", "repeat"]) X.fbSetOpt(k, false);
X.FB_NOTE = null; open(u1); X.status();
chk("no progress lines", els["plateStat"].textContent + els["curateStat"].textContent, "");
chk("no tick in the strip", X.capHtml(u1, R[0]).includes("fbtick"), false);
chk("no strip count", X.fbGroupTail(R.map(d => d.uid)), "");
X.fbResumeOffer();
chk("no resume line", noteText(), "");
chk("the switches are a plain preference of their own",
    JSON.parse(store[X.KEY + "_feedback"]).progress, false);

note("\nthe work log\n");
X.fbSess().days = {"2026-12-01": 1};
const log = X.fbLogHtml(new Date(2026, 11, 23));
chk("worked days are shaded", (log.match(/fbday on/g) || []).length, 1);
chk("...with no numbers or chains", /streak|best|\d+ sections/i.test(log), false);

note("\nblind and outcome-free by construction\n");
const page = fs.readFileSync(path.join(__dirname, "..", "scripts", "roi_curator_page.html"), "utf8");
const a = page.indexOf("// CURATION FEEDBACK"), b = page.indexOf("function fbInit(){");
const code = page.slice(a, b).split("\n").filter(l => !/^\s*\/\//.test(l)).join("\n");
chk("the feedback code was found", a > 0 && b > a, true);
for(const w of ["GROUPS", "PROV", "mark_gain", "n_nuclei", "areaQc", "polyArea"])
  chk(`...and never reads ${w}`, new RegExp("\\b" + w + "\\b").test(code), false);

done();
