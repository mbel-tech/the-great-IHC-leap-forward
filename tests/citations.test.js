// The Evidence block in the ROI curator page: the published methods behind the
// curator (scripts/ls_citations.json, embedded by 04l as CITATIONS), rendered
// in the "?" card and under the interpolation (i).
//
// What matters: every link opens elsewhere (target=_blank, rel=noopener) so the
// curation never navigates away, the registry's text is escaped, and a letter
// pressed while a link has focus does not act on the section behind it.

const { env, load, chk, done } = require("./harness");
const { els, fire } = env;

const X = load(`{CITATIONS, citationsHtml, citationsRender, CITE_BOXES, st, rows, select,
  isExcl, set active(v){active=v}}`);

// ---- what 04l embedded --------------------------------------------------------
chk("CITATIONS is a list", Array.isArray(X.CITATIONS), true);
chk("...of entries with a bare DOI each",
    X.CITATIONS.every(e => /^10\.\d{4,9}\/\S+$/.test(e.doi)), true);
chk("...whose guide link, if any, is https (no file: or guide: in a browser)",
    X.CITATIONS.every(e => !e.guide || e.guide.startsWith("https://")), true);
chk("...each aimed at the curator or one of its controls",
    X.CITATIONS.every(e => e.targets.every(t => t === "stage:roi_curator"
                                           || t.startsWith("page:roi_curator."))), true);

// ---- the renderer, on fixture entries -------------------------------------
const FIX = [
  {id: "p", short: "Pub <b>2000</b>", doi: "10.1234/pub.1", why: "Why & how.",
   in_house: false, guide: "", targets: ["stage:roi_curator"]},
  {id: "h", short: "Near 2001", doi: "10.1234/near.2", why: "Closest.", in_house: true,
   guide: "https://github.com/x/y/blob/main/docs/guides/technical-guide.md#a",
   targets: ["page:roi_curator.interpolate"]},
  {id: "bad", short: "Bad", doi: "10.1234/bad.3", why: "", in_house: true,
   guide: "javascript:alert(1)", targets: ["stage:roi_curator"]},
];
const html = X.citationsHtml(["stage:roi_curator", "page:roi_curator.interpolate"], FIX);
chk("a DOI link opens in a new tab, without the opener",
    html.includes('<a href="https://doi.org/10.1234/pub.1" target="_blank" '
                  + 'rel="noopener noreferrer">doi:10.1234/pub.1</a>'), true);
chk("every link has target=_blank and rel=noopener",
    (html.match(/<a /g) || []).length,
    (html.match(/target="_blank" rel="noopener noreferrer"/g) || []).length);
chk("the registry's text is escaped", html.includes("Pub &lt;b&gt;2000&lt;/b&gt;"), true);
chk("...the why too", html.includes("Why &amp; how."), true);
chk("in-house: the badge and the nearest paper",
    html.includes("In-house method") && html.includes("Nearest paper: Near 2001"), true);
chk("in-house: an https guide link", html.includes(
    'href="https://github.com/x/y/blob/main/docs/guides/technical-guide.md#a"'), true);
chk("a guide link that is not https is left out", html.includes("javascript:"), false);
chk("in-house entries first", html.indexOf("Near 2001") < html.indexOf("Pub &lt;b"), true);
chk("only the targets asked for",
    X.citationsHtml(["page:roi_curator.sides"], FIX), "");

// ---- what the page shows ----------------------------------------------------
X.citationsRender();
const ev = els["evidence"], ie = els["interpEvidence"];
const want = X.CITATIONS.some(e => e.targets.some(t => t !== "page:roi_curator.interpolate"));
chk("the ? card shows the curator's evidence when there is some", !ev.hidden, want);
chk("...rendered from the registry", ev.innerHTML.includes("doi.org/"), want);
const interp = X.CITATIONS.some(e => e.targets.includes("page:roi_curator.interpolate"));
chk("the interpolation note shows its own, or nothing", !ie.hidden, interp);

// ---- a focused link eats the letters -----------------------------------------
els["animal"].value = "LS105";
const uid = X.rows()[0].uid; X.select(uid, true); X.active = uid;
const key = (k, extra) => fire("keydown",
  Object.assign({key: k, target: {tagName: "BODY"}, preventDefault() {}}, extra || {}));
key("x", {target: {tagName: "A"}});
chk("x while a link has focus does not exclude the section", X.isExcl(uid), false);
key("x");
chk("plain x still excludes", X.isExcl(uid), true);

done();
