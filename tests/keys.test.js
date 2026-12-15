// Shortcuts fire on plain keys only, and never while a form control has focus.

const { env, load, chk, note, done } = require("./harness");
const { els, fire } = env;

const X = load(`{st, rows, select, isExcl, toggleOutlineMode, toggleReview,
  get moveMode(){return moveMode}, get reshapeOnly(){return reshapeOnly}, get outlineMode(){return outlineMode},
  get oNew(){return oNew}, set revOn(v){revOn=v},
  set active(v){active=v}, get active(){return active}}`);
els["animal"].value = "AN207";
const uid = X.rows()[0].uid; X.select(uid, true); X.active = uid;
const key = (k, extra) => fire("keydown",
  Object.assign({key: k, target: {tagName: "BODY"}, preventDefault() {}}, extra || {}));

key("x", {ctrlKey: true});  chk("ctrl+x is the browser's", X.isExcl(uid), false);
key("x", {metaKey: true});  chk("cmd+x too", X.isExcl(uid), false);
key("x", {altKey: true});   chk("alt+x too", X.isExcl(uid), false);
key("x", {target: {tagName: "INPUT", type: "text"}});
chk("typing in a text box is typing", X.isExcl(uid), false);
key("x");                   chk("plain x excludes", X.isExcl(uid), true);
key("X", {shiftKey: true}); chk("shift is not a modifier here", X.isExcl(uid), false);


// The redesign's keys (docs/superpowers/specs/2026-12-15-curator-redesign-design.md).
key("e");                   chk("e is Reshape", X.moveMode && X.reshapeOnly, true);
key("e");                   chk("e again leaves it", X.moveMode, false);
key("e", {target: {tagName: "INPUT", type: "search"}});
chk("e while typing in a search box types", X.moveMode, false);
key("l");                   chk("l hides the section panel", document.body.classList.contains("side-off"), true);
key("l");                   chk("l again shows it", document.body.classList.contains("side-off"), false);
key("p");                   chk("p hides the tool panel", document.body.classList.contains("rail-off"), true);
key("p");                   chk("p again shows it", document.body.classList.contains("rail-off"), false);
X.toggleOutlineMode();
key("w");                   chk("w in Outline starts a new piece", !!X.oNew, true);
key("Escape");
key("p");                   chk("p in Outline still starts a piece (old habit)", !!X.oNew, true);
chk("...and leaves the tool panel alone", document.body.classList.contains("rail-off"), false);
key("Escape"); X.toggleOutlineMode();
key("b");                   chk("b stays unbound (it was the disc key)", X.isExcl(uid) || X.moveMode, false);
X.revOn = true;
key("e");                   chk("Review: e does nothing", X.moveMode, false);
key("l");                   chk("Review: l does nothing", document.body.classList.contains("side-off"), false);
X.revOn = false;

done();
