// The shortcuts pop-up is generated from ONE table, KEYS, and this suite keeps
// that table honest: every key the keydown handler acts on must have a row, on
// the right screen. Review reuses letters (d k v c m f u mean other things
// there), so a row names its screen and keys are matched per screen.

const fs = require("fs");
const { env, load, chk, done, CURATOR_JS } = require("./harness");
const { els } = env;

const X = load(`{KEYS, keysRender}`);

const src = fs.readFileSync(CURATOR_JS, "utf8");
const at = src.indexOf('addEventListener("keydown"');
const body = src.slice(at, src.indexOf("\n});", at));
const split = body.indexOf("if(revOn){");
const revEnd = body.indexOf("\n    return;\n  }", split);
const parts = {review: body.slice(split, revEnd),
               curate: body.slice(0, split) + body.slice(revEnd)};

const ALIAS = {"=": "+", "_": "-", "<": ",", ">": "."};
const norm = k => { k = k.length === 1 ? k.toLowerCase() : k; return ALIAS[k] || k; };
const listed = {curate: new Set(), review: new Set()};
for (const r of X.KEYS) for (const k of r.keys) listed[r.screen].add(norm(k));

for (const screen of ["curate", "review"]) {
  const used = new Set([...parts[screen].matchAll(/e\.key\s*===\s*"([^"]+)"/g)].map(m => norm(m[1])));
  // ? opens the list itself; it sits above the Review branch, so it counts for both.
  if (screen === "review") used.delete("?");
  const missing = [...used].filter(k => !listed[screen].has(k)).sort();
  chk(`every ${screen} key has a KEYS row`, missing.join(" "), "");
}

chk("every row names a known screen", X.KEYS.every(r => r.screen === "curate" || r.screen === "review"), true);
chk("every row has a group and words", X.KEYS.every(r => r.group && r.words && r.keys.length), true);
const groups = [...new Set(X.KEYS.map(r => r.group))].join("|");
chk("groups in work order", groups,
    "Move around|Slide|Plate|Annotate|Extra commands|This section|Undo and panels|Review screen");

X.keysRender("");
const all = els["keysList"].innerHTML;
chk("the list names every row", X.KEYS.every(r => all.includes(r.words)), true);
X.keysRender("undo");
const some = els["keysList"].innerHTML;
chk("search keeps the undo rows", some.includes("Undo last"), true);
chk("search drops the rest", some.includes("Favourite"), false);
chk("b is not a shortcut (it was the disc key)", listed.curate.has("b"), false);

done();
