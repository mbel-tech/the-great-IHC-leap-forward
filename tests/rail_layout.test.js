// The redesigned tool panel's behaviour: Extra commands, Landmarks, Reshape,
// and the panels that hide (docs/superpowers/specs/2026-12-15-curator-redesign-design.md).

const { env, load, chk, done } = require("./harness");
const { els, store, fire } = env;

store.ls_roi_curator_v1_side = "on";
const X = load(`{rows, select, status, expSay, selOpen, addRoi, stripToggle, coach, toggleReshapeMode, filtToggle, expToggle, plBarToggle, extraToggle, landmarksMode, toggleReshapeMode, sideToggle,
  toggleGuided, toggleMoveMode, toggleOutlineMode, railToggle,
  get guided(){return guided}, get moveMode(){return moveMode}, get reshapeOnly(){return reshapeOnly},
  get outlineMode(){return outlineMode}, get extraOpen(){return extraOpen},
  set active(v){active=v}, get active(){return active}}`);
const uid = X.rows()[0].uid; X.select(uid, true); X.active = uid;
const key = k => fire("keydown", {key: k, target: {tagName: "BODY"}, preventDefault() {}});

X.extraToggle(true);
chk("Extra commands opens its card", els.extraCard.hidden, false);
chk("...and says so", els.extraBtn.getAttribute("aria-expanded"), "true");
X.extraToggle();
chk("pressed again it closes", els.extraCard.hidden, true);

X.extraToggle(true);
X.toggleOutlineMode();
chk("picking Outline from the card closes it", X.extraOpen, false);
chk("...and Outline is on", X.outlineMode, true);
chk("the Extra button shows Outline is on", els.extraBtn.classList.contains("mode-on"), true);
key("Escape");
chk("Esc does what it did before in Outline (nothing to cancel: stays)", X.outlineMode, true);
X.toggleOutlineMode();
chk("...the card stays closed", X.extraOpen, false);

if (!X.guided) X.toggleGuided();
X.toggleMoveMode();
X.landmarksMode();
chk("Landmarks turns Guided off", X.guided, false);
chk("...and Move off", X.moveMode, false);
chk("the Landmarks button is pressed", els.lmBtn.getAttribute("aria-pressed"), "true");

X.toggleReshapeMode();
chk("Reshape is Move with whole-region drag off", X.moveMode && X.reshapeOnly, true);
chk("Reshape is pressed, Move is not", [els.reshapeBtn.getAttribute("aria-pressed"),
    els.moveBtn.getAttribute("aria-pressed")].join(), "true,false");
X.toggleMoveMode();
chk("Move from Reshape switches to plain Move", X.moveMode && !X.reshapeOnly, true);
X.toggleMoveMode();
chk("Move again leaves", X.moveMode, false);
X.toggleReshapeMode(); X.toggleReshapeMode();
chk("Reshape again leaves", X.moveMode || X.reshapeOnly, false);

X.sideToggle(false);
chk("the section panel hides", document.body.classList.contains("side-off"), true);
chk("...and remembers it", store.ls_roi_curator_v1_side, "off");
X.sideToggle();
chk("and comes back", document.body.classList.contains("side-off"), false);

X.railToggle(false);
chk("an old hidden rail still hides", document.body.classList.contains("rail-off"), true);
X.railToggle();
chk("...and p brings it back", document.body.classList.contains("rail-off"), false);

X.status();
chk("No ROI reads No ROI", els.noroiBtn.textContent, "No ROI");

X.expToggle(true);
chk("the Export menu opens", els.expMenu.hidden, false);
X.filtToggle(true);
chk("opening Filter closes Export", els.expMenu.hidden, true);
chk("...and Filter is open", els.filtPop.hidden, false);
key("Escape");
chk("Esc closes an open menu", els.filtPop.hidden, true);

X.plBarToggle(false);
chk("the plate slider bar hides", document.body.classList.contains("plbar-off"), true);
chk("...and remembers it", store.ls_roi_curator_v1_plbar, "off");
X.plBarToggle();
chk("and comes back", document.body.classList.contains("plbar-off"), false);

X.stripToggle(false);
chk("the section strip hides", document.body.classList.contains("strip-off"), true);
chk("...and remembers it", store.ls_roi_curator_v1_strip, "off");
X.stripToggle();
chk("and comes back", document.body.classList.contains("strip-off"), false);

X.toggleReshapeMode(); X.coach();
chk("the coach line names Reshape", els.coachMode.textContent, "Reshape");
chk("...and carries its words as a tooltip", els.coach.title.length > 10, true);
X.toggleReshapeMode();

// Review finding: when the header wraps, the right-anchored Export menu ran
// off the left edge of the window. It is nudged back inside.
els.expMenu.getBoundingClientRect = () => ({left: -138, right: 202, width: 340, top: 0, height: 300});
X.expToggle(true);
chk("an Export menu past the left edge is nudged inside", els.expMenu.style.transform, "translateX(146px)");
X.expToggle(false);

// Review finding: an export result written while the menu is shut (the app's
// Done button calls exportCsv) was invisible. Writing one opens the menu.
X.expSay("wrote 2 files");
chk("an export message opens the Export menu", els.expMenu.hidden, false);
X.expToggle(false);

// Review finding: the spec says picking a command in Extra commands closes
// the card; ROIs... and Add ROI left it open.
X.extraToggle(true); X.selOpen();
chk("ROIs... closes the Extra commands card", els.extraCard.hidden, true);
globalThis.prompt = () => null;   // Add ROI asks for a name when the section has a plate
globalThis.alert = () => {};
X.extraToggle(true); X.addRoi();
chk("Add ROI closes the Extra commands card", els.extraCard.hidden, true);

done();
