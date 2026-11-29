// Print the two handouts to PDF (one A4 page each).
//   node docs/workshop/build_handouts.js
// Needs Playwright with Chromium. Without it, open each .html in a browser and
// print to PDF: the pages carry their own A4 rules.
const path = require("path");
const { chromium } = require("playwright");

(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage();
  for (const name of ["cheat-sheet", "first-study-checklist"]) {
    await page.goto("file://" + path.join(__dirname, name + ".html"));
    await page.pdf({ path: path.join(__dirname, name + ".pdf"), format: "A4",
                     printBackground: true, preferCSSPageSize: true });
    console.log("wrote", name + ".pdf");
  }
  await browser.close();
})();
