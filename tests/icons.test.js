// Button icons (scripts/ls_icons.py): the icon is CSS, drawn from data-ic, so
// what this suite checks is what the SCRIPT does to the buttons - plain labels
// (no ✓ ★ ⚑ ✕ tacked on), aria-pressed on every on/off button, and the
// counterstain and marker buttons named by their channel alone, lit while that
// channel is shown.

const { env, load, chk, note, done } = require("./harness");
const { els } = env;

const X = load(`{DATA, st, rows, select, toggleFav, toggleHard, toggleExcl,
  toggleHulls, toggleGuided, toggleDapi, toggleMarker, dapiBtnState, markBtnState,
  status, FILTERS, MARKERS, D_BY, hasRgb,
  set active(v){active=v}, get active(){return active}}`);

els["animal"].value = "AN207";
const a = X.rows()[0].uid;
X.select(a, true); X.active = a;

note("\nmarks keep a plain label and say on/off to a screen reader\n");
X.toggleFav();
chk("Favourite has no star in its label", els["favBtn"].textContent, "Favourite");
chk("...and is pressed", els["favBtn"].getAttribute("aria-pressed"), "true");
X.toggleFav();
chk("...and unpressed again", els["favBtn"].getAttribute("aria-pressed"), "false");
X.toggleHard();
chk("Hard to attribute has no flag in its label", els["hardBtn"].textContent, "Hard to attribute");
chk("...and is pressed", els["hardBtn"].getAttribute("aria-pressed"), "true");
X.toggleExcl();
chk("Exclude says Excluded, without a cross", els["exclBtn"].textContent, "Excluded");
chk("...and is pressed", els["exclBtn"].getAttribute("aria-pressed"), "true");
X.toggleExcl();

note("\nmodes\n");
// Hulls may start on or off; what matters is that the button follows it.
X.status();
const was = els["hullBtn"].getAttribute("aria-pressed");
X.toggleHulls();
chk("Hulls has no tick", els["hullBtn"].textContent, "Hulls");
chk("...and says it changed", els["hullBtn"].getAttribute("aria-pressed"), was === "true" ? "false" : "true");
X.toggleHulls();
chk("...and back", els["hullBtn"].getAttribute("aria-pressed"), was);

note("\nthe counterstain and marker buttons\n");
// Force a composite so the buttons are live, whatever the synthetic study built.
X.D_BY[a].rgb = X.D_BY[a].rgb || "x.png";
X.dapiBtnState(); X.markBtnState();
chk("the counterstain button is just the channel's name",
    els["dapiBtn"].textContent, X.FILTERS.nuclearLabel);
chk("...lit while shown", els["dapiBtn"].classList.contains("mode-on"), true);
chk("...and pressed", els["dapiBtn"].getAttribute("aria-pressed"), "true");
X.toggleDapi();
chk("hiding it keeps the name", els["dapiBtn"].textContent, X.FILTERS.nuclearLabel);
chk("...unlit", els["dapiBtn"].classList.contains("mode-on"), false);
chk("...and unpressed", els["dapiBtn"].getAttribute("aria-pressed"), "false");
X.toggleDapi();
chk("the marker button has no Show/Hide", /^(Show|Hide) /.test(els["markBtn"].textContent), false);
chk("...lit while shown", els["markBtn"].classList.contains("mode-on"), true);
X.toggleMarker();
chk("...unlit when hidden", els["markBtn"].classList.contains("mode-on"), false);
chk("...and unpressed", els["markBtn"].getAttribute("aria-pressed"), "false");
X.toggleMarker();

done();
