import { chromium } from "@playwright/test";
const [inp, out] = process.argv.slice(2);
const b = await chromium.launch(); const p = await b.newPage();
await p.goto("file://" + inp); await p.pdf({ path: out, format: "Letter", printBackground: true,
  margin: { top: "0.5in", bottom: "0.5in", left: "0.65in", right: "0.65in" }, displayHeaderFooter: true,
  headerTemplate: "<span></span>", footerTemplate: '<div style="font-size:8px;width:100%;text-align:center;color:#666"><span class="pageNumber"></span></div>' });
await b.close();
