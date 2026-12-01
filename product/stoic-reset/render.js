// Render The Stoic Reset's covers and app screens to PNG (Chromium via Playwright).
// Usage: node render.js jobs.json   (written by build.py)
const fs = require("fs");
const { chromium } = require("playwright");

(async () => {
  const jobs = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
  const browser = await chromium.launch();
  for (const j of jobs) {
    const ctx = await browser.newContext({ viewport: { width: j.width, height: j.height }, deviceScaleFactor: j.scale || 1 });
    const page = await ctx.newPage();
    if (j.theme) await page.addInitScript((t) => { try { localStorage.setItem("sr.theme", JSON.stringify(t)); } catch (e) {} }, j.theme);
    await page.goto("file://" + j.html + (j.hash ? "#" + j.hash : ""));
    await page.waitForTimeout(j.wait || 800);
    if (j.scroll) {
      await page.evaluate((sel) => { const el = document.querySelector(sel); if (el) window.scrollTo(0, el.getBoundingClientRect().top + window.scrollY - 40); }, j.scroll);
      await page.waitForTimeout(300);
    }
    await page.screenshot({ path: j.out });
    console.log("rendered", j.out);
    await ctx.close();
  }
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
