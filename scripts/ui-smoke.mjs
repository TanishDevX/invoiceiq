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

async function api(pathUrl, method = 'GET', body = null) {
  const res = await fetch(`http://127.0.0.1:8000${pathUrl}`, {
    method,
    headers: body ? { 'Content-Type': 'application/json' } : {},
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) throw new Error(`API ${method} ${pathUrl} failed: ${res.status}`);
  return res.json();
}

async function waitForInvoice(id) {
  for (let i = 0; i < 60; i++) {
    const inv = await api(`/api/invoices/${id}`);
    if (inv.status === 'completed' || inv.status === 'failed') return inv;
    await new Promise(r => setTimeout(r, 500));
  }
  throw new Error(`Timeout waiting for invoice ${id}`);
}

async function main() {
  console.log('Starting Phase 6.7 Playwright UI smoke test...');

  // 1. Reset demo DB & process samples 01 and 02
  console.log('Resetting demo DB and processing samples 01 and 02...');
  await api('/api/admin/reset', 'POST');
  const p1 = await api('/api/samples/01_inv_northwind_clean.pdf/process', 'POST');
  await waitForInvoice(p1.id);
  const p2 = await api('/api/samples/02_inv_brightline_variance.pdf/process', 'POST');
  await waitForInvoice(p2.id);

  const browser = await chromium.launch({ headless: true });
  const context = await browser.newContext({ viewport: { width: 1280, height: 800 } });
  const page = await context.newPage();

  const consoleErrors = [];
  page.on('console', msg => { if (msg.type() === 'error') consoleErrors.push(msg.text()); });
  page.on('pageerror', err => consoleErrors.push(err.message));

  try {
    // 2. Approve Sample 02 through the real /review UI
    console.log('Navigating to /review to approve sample 02...');
    await page.goto('http://127.0.0.1:8000/review', { waitUntil: 'networkidle' });
    await page.waitForSelector('button:has-text("Approve Overrides")');
    await page.click('button:has-text("Approve Overrides")');

    await page.fill('#reviewer-name-input', 'Test Reviewer');
    await page.fill('#review-note-input', 'Approved via Playwright UI smoke');
    await page.click('div[role="dialog"] button:has-text("Approve")');

    await page.waitForSelector('text=No invoices awaiting review', { timeout: 10000 });
    console.log('Sample 02 approved via UI.');

    // Check Reviewed tab shows it
    await page.click('button[role="tab"]:has-text("Reviewed")');
    await page.waitForSelector('text=Test Reviewer');
    await page.waitForSelector('text=Approved via Playwright UI smoke');
    await page.screenshot({ path: path.join(screensDir, 'review.png'), fullPage: true });
    console.log('Reviewed tab verified & screenshot saved.');

    // 3. Verify Dashboard reflects 01 + 02 ($21,274.50), Awaiting Review = 0, Recent human reviews
    console.log('Navigating to /dashboard...');
    await page.goto('http://127.0.0.1:8000/dashboard', { waitUntil: 'networkidle' });
    await page.waitForTimeout(800);
    const dashText = await page.textContent('body');
    if (dashText.includes('NaN')) throw new Error('Found NaN on Dashboard!');
    if (!dashText.includes('$21,274.50')) throw new Error('Dashboard Total Approved did not equal $21,274.50!');
    if (!dashText.includes('Recent human reviews') || !dashText.includes('Test Reviewer')) {
      throw new Error('Dashboard Recent human reviews missing Test Reviewer!');
    }
    await page.screenshot({ path: path.join(screensDir, 'dashboard.png'), fullPage: true });
    console.log('Dashboard verified ($21,274.50 Total Approved, Recent human reviews). Screenshot saved.');

    // 4. Verify /runs/<id of 02> shows Human review card
    console.log(`Navigating to /runs/${p2.id}...`);
    await page.goto(`http://127.0.0.1:8000/runs/${p2.id}`, { waitUntil: 'networkidle' });
    await page.waitForSelector('text=Human review');
    const run2Text = await page.textContent('body');
    if (run2Text.includes('NaN')) throw new Error('Found NaN on RunPage!');
    if (!run2Text.includes('Test Reviewer') || !run2Text.includes('System recommended: REVIEW')) {
      throw new Error('Human review card missing reviewer or System recommended: REVIEW!');
    }
    await page.screenshot({ path: path.join(screensDir, 'run_sample02_reviewed.png'), fullPage: true });
    console.log('RunPage Human review card verified. Screenshot saved.');

    // 5. Reject path for Sample 06 (or a pending review invoice)
    console.log('Processing sample 06 for reject path...');
    const p6 = await api('/api/samples/06_inv_orion_scanned.pdf/process', 'POST');
    const inv6 = await waitForInvoice(p6.id);
    if (inv6.final_status === 'PENDING_REVIEW') {
      await page.goto('http://127.0.0.1:8000/review', { waitUntil: 'networkidle' });
      await page.waitForSelector('button:has-text("Reject")');
      await page.click('button:has-text("Reject")');
      await page.fill('#reviewer-name-input', 'Test Reviewer');
      await page.fill('#review-note-input', 'Rejected scanned invoice via Playwright');
      await page.click('div[role="dialog"] button:has-text("Reject")');
      await page.waitForSelector('text=No invoices awaiting review', { timeout: 10000 });
      console.log('Sample 06 rejected via UI.');
    } else {
      console.log(`Sample 06 finished with ${inv6.final_status} (not PENDING_REVIEW), skipping reject UI step.`);
    }

    const fatalErrors = consoleErrors.filter(e => !e.includes('favicon') && !e.includes('404'));
    if (fatalErrors.length > 0) {
      throw new Error(`Console/page errors detected: ${fatalErrors.join('; ')}`);
    }
    console.log('ALL PHASE 6.7 PLAYWRIGHT SMOKE TESTS PASSED!');
  } finally {
    await browser.close();
  }
}

main().catch((err) => {
  console.error('Playwright UI smoke test failed:', err);
  process.exit(1);
});
