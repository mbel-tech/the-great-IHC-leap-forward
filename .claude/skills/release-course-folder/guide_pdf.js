// Print a standalone HTML user guide to an A4 PDF with the preinstalled Playwright.
//   node guide_pdf.js <guide.html> <guide.pdf>
const { chromium } = require('playwright');
const path = require('path');
(async () => {
  const [src, out] = process.argv.slice(2);
  const browser = await chromium.launch();
  const page = await browser.newPage();
  await page.goto('file://' + path.resolve(src), { waitUntil: 'networkidle' });
  await page.pdf({ path: out, format: 'A4', printBackground: true,
                   margin: { top: '1.5cm', bottom: '1.5cm', left: '0.5cm', right: '0.5cm' } });
  await browser.close();
})();
