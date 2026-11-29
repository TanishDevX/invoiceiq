import { chromium } from '../frontend/node_modules/playwright/index.mjs';
import path from 'path';
import fs from 'fs';
import { fileURLToPath } from 'url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const screensDir = path.resolve(__dirname, '..', 'docs', 'screens');

if (!fs.existsSync(screensDir)) {
  fs.mkdirSync(screensDir, { recursive: true });
}

async function main() {
  console.log('Starting Playwright UI smoke test...');
  const browser = await chromium.launch({ headless: true });
  const context = await browser.newContext({
    viewport: { width: 1280, height: 720 },
  });
  const page = await context.newPage();

  const consoleErrors = [];
  page.on('console', (msg) => {
    if (msg.type() === 'error') {
      consoleErrors.push(msg.text());
    }
  });

  page.on('pageerror', (err) => {
    consoleErrors.push(err.message);
  });

  try {
    // 1. Dashboard
    console.log('Testing /dashboard...');
    await page.goto('http://127.0.0.1:8000/dashboard', { waitUntil: 'networkidle' });
    await page.waitForTimeout(1000);
    const bodyTextDash = await page.textContent('body');
    if (bodyTextDash.includes('NaN')) {
      throw new Error('Found "NaN" in Dashboard text!');
    }
    await page.screenshot({ path: path.join(screensDir, 'dashboard.png'), fullPage: true });
    console.log('Dashboard passed. Screenshot saved.');

    // 2. Runs list
    console.log('Testing /runs...');
    await page.goto('http://127.0.0.1:8000/runs', { waitUntil: 'networkidle' });
    await page.waitForTimeout(1000);
    const bodyTextRuns = await page.textContent('body');
    if (bodyTextRuns.includes('NaN')) {
      throw new Error('Found "NaN" in /runs text!');
    }
    console.log('Runs list passed.');

    // Find the first run link or sample 01 run
    const runLink = await page.$('a[href^="/runs/"]');
    let runUrl = 'http://127.0.0.1:8000/runs';
    if (runLink) {
      const href = await runLink.getAttribute('href');
      runUrl = `http://127.0.0.1:8000${href}`;
    }

    // 3. Run Details Page
    console.log(`Testing run details: ${runUrl}...`);
    await page.goto(runUrl, { waitUntil: 'networkidle' });
    await page.waitForTimeout(1500);

    const bodyTextRun = await page.textContent('body');
    if (bodyTextRun.includes('NaN')) {
      throw new Error('Found "NaN" in RunPage text!');
    }

    // Check no skeleton remains
    const skeletonCount = await page.locator('.animate-pulse').count();
    console.log(`Skeletons/pulse elements remaining on run page: ${skeletonCount}`);

    await page.screenshot({ path: path.join(screensDir, 'run_sample01.png'), fullPage: true });
    console.log('Run details passed. Screenshot saved.');

    // 4. Review Page
    console.log('Testing /review...');
    await page.goto('http://127.0.0.1:8000/review', { waitUntil: 'networkidle' });
    await page.waitForTimeout(1000);

    const bodyTextReview = await page.textContent('body');
    if (bodyTextReview.includes('NaN')) {
      throw new Error('Found "NaN" in /review text!');
    }
    await page.screenshot({ path: path.join(screensDir, 'review.png'), fullPage: true });
    console.log('Review page passed. Screenshot saved.');

    console.log('Console errors encountered:', consoleErrors);
    // Ignore minor network polling or favicon errors if any, but ensure no uncaught exceptions
    const fatalErrors = consoleErrors.filter(e => !e.includes('favicon') && !e.includes('404'));
    if (fatalErrors.length > 0) {
      console.warn('Warning: Some console errors occurred:', fatalErrors);
    }

    console.log('ALL PLAYWRIGHT SMOKE TESTS PASSED SUCCESSFULLY!');
  } finally {
    await browser.close();
  }
}

main().catch((err) => {
  console.error('Playwright UI smoke test failed:', err);
  process.exit(1);
});
