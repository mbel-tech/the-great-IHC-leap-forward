// The Shotgun deck with more than two groups: one panel each, and nothing in a
// panel crosses into the next.
//
// Two groups split the slide in half, five cells across - shotgun.test.js pins
// that and it must not move. A study that compares three or four groups used to
// get every group after the first drawn on top of the second half, because the
// layout only knew "left" and "not left". Now each group has its own panel,
// with as many cells across as fit at the SAME cell size: three, then two.
// This suite reads the positions back out of the slide XML, which is the only
// place that mistake would show.

const { load, chk, note, done } = require("./harness");

const X = load(`{DATA, PLATES, S, GROUPS, st, shotPick, shotSlides, shotBuild,
  shotCols, perHalf, SLIDE_W}`);

for (const k of Object.keys(X.S)) delete X.S[k];
const perk = X.DATA.filter(d => d.m === X.DATA[0].m);
const animals = [...new Set(perk.map(d => d.animal))];
const of = a => perk.filter(d => d.animal === a);
const BIG = animals.find(a => of(a).length >= 7);
const others = animals.filter(a => a !== BIG).slice(0, 5);
chk("the study has an animal with seven sections and five more", !!BIG && others.length, 5);

const text = f => new TextDecoder().decode(f.bytes);
// The stub Image never fires onload (see shotgun.test.js); a build needs it to.
global.Image = function () {
  const im = {naturalWidth: 768, naturalHeight: 768, addEventListener() {}};
  Object.defineProperty(im, "src", {set(v) { queueMicrotask(() => im.onload && im.onload()); }});
  return im;
};
const PLATE_BYTES = new Uint8Array([0x89, 0x50, 0x4e, 0x47, 1, 2, 3, 4]);
global.fetch = () => Promise.resolve(
  {ok: true, arrayBuffer: () => Promise.resolve(PLATE_BYTES.buffer.slice(0))});

function setGroups(names){
  X.GROUPS.order.length = 0;
  for (const k of Object.keys(X.GROUPS.by_animal)) delete X.GROUPS.by_animal[k];
  X.GROUPS.order.push(...names);
  [BIG, ...others].slice(0, names.length).forEach((a, i) => { X.GROUPS.by_animal[a] = names[i]; });
  for (const k of Object.keys(X.S)) delete X.S[k];
  const fav = d => { const s = X.st(d.uid); s.fav = true; s.plate = 0; s.assigned = true; };
  of(BIG).slice(0, 7).forEach(fav);                       // the first group: seven
  others.slice(0, names.length - 1).forEach(a => fav(of(a)[0]));
}

// Every picture on a slide as {name, x, w}; the plate picture is the one named
// after a plate, the cells are named after their section.
const pics = xml => [...xml.matchAll(
  /<p:pic><p:nvPicPr><p:cNvPr id="\d+" name="([^"]*)"\/>.*?<a:off x="(-?\d+)" y="(-?\d+)"\/><a:ext cx="(\d+)"/g)]
  .map(m => ({name: m[1], x: +m[2], w: +m[4]}));
const rules = xml => [...xml.matchAll(/name="rule"\/>.*?<a:off x="(\d+)"/g)].map(m => +m[1]);

async function deck(names, wantCols){
  note("\n" + names.length + " groups");
  setGroups(names);
  const n = names.length;
  chk("cells across one panel", X.shotCols(), wantCols);
  chk("...and a panel holds two rows of them", X.perHalf(), wantCols * 2);
  chk("...four rows on a region slide", X.perHalf("region"), wantCols * 4);
  const slides = X.shotSlides(X.shotPick().take);
  chk("one panel per group on every slide", slides.every(s => s.halves.length === n), true);
  chk("seven in the first group run on to " + Math.ceil(7 / (wantCols * 2)) + " slide(s)",
      slides.length, Math.ceil(7 / (wantCols * 2)));
  const res = await X.shotBuild();
  let outside = 0, cells = 0;
  const groupOf = uid => X.GROUPS.by_animal[X.DATA.find(d => d.uid === uid).animal];
  for (let i = 1; i <= res.slides; i++) {
    const xml = text(res.files.find(f => f.name === `ppt/slides/slide${i}.xml`));
    for (const p of pics(xml)) {
      if (!X.DATA.some(d => d.uid === p.name)) continue;          // the plate picture
      cells++;
      const k = names.indexOf(groupOf(p.name));
      const lo = X.SLIDE_W * k / n, hi = X.SLIDE_W * (k + 1) / n;
      if (p.x < lo || p.x + p.w > hi) outside++;
    }
    if (i === 1) {
      chk("a rule between each pair of panels", rules(xml).length, Math.max(1, n - 1));
      chk("...at the panel edges",
          rules(xml).join(","),
          Array.from({length: Math.max(1, n - 1)}, (_, j) =>
            Math.round(X.SLIDE_W * (j + 1) / Math.max(2, n))).join(","));
      chk("every group is named on the slide",
          names.every(g => xml.includes(g.toUpperCase())), true);
    }
  }
  chk("every section is on the deck", cells, 7 + n - 1);
  chk("no picture crosses out of its own panel", outside, 0);
}

(async () => {
  await deck(["control", "exercise"], 5);          // the layout that must not move
  await deck(["a", "b", "c"], 3);
  await deck(["a", "b", "c", "d"], 2);
  await deck(["a", "b", "c", "d", "e"], 1);
  await deck(["a", "b", "c", "d", "e", "f"], 1);       // the most the window allows
  done();
})();
