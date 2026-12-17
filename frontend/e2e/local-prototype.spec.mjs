import { test, expect } from '@playwright/test';
import { mkdir, writeFile, unlink } from 'node:fs/promises';

// The actual prototype origin is allowlisted by the backend's CSRF middleware.
const localURL = process.env.CLEARREPORT_LIVE_URL || 'http://127.0.0.1:8000';
test.use({ baseURL: localURL });

for (const role of ['patient', 'clinician']) {
test(`real local ${role} account, record, upload, extraction, search and source page`, async ({ page }) => {
  test.skip(process.env.CLEARREPORT_LIVE_E2E !== '1', 'Explicit opt-in: existing local API + Mongo + local worker required');
  const login = `synthetic-ui-${role}-${Date.now()}`;
  const password = 'Synthetic-UI-Demo-Only-2026!';
  let patientId;
  const artifact = `playwright-report/session-watch-${Date.now()}.html`;
  try {
    await page.goto('/');
    await expect(page.getByText('API: available')).toBeVisible();
    await page.screenshot({ path: 'test-results/redesign-welcome.png', fullPage: true });
    await page.getByLabel('Create a synthetic account').check();
    await page.getByLabel('Role', { exact: true }).selectOption(role);
    await page.getByLabel('Login', { exact: true }).fill(login);
    await page.getByLabel('Password', { exact: true }).fill(password);
    await page.getByRole('button', { name: 'Create account and sign in' }).click();
    await page.getByLabel('Record label').fill('Browser Demo');
    await page.getByRole('button', { name: 'Create synthetic patient', exact: true }).click();
    await expect(page.getByRole('heading', { name: 'A conversation with your reports.' })).toBeVisible();
    await expect(page.getByLabel('Patient record')).not.toHaveValue('');
    await expect(page.getByText(`Signed in as ${role}.`)).toBeVisible();
    patientId = await page.getByLabel('Patient record').inputValue();
    // A valid cookie must restore the workspace after a real page reload.
    await page.reload();
    await expect(page.getByRole('heading', { name: 'A conversation with your reports.' })).toBeVisible();
    await expect(page.getByLabel('Patient record')).toHaveValue(patientId);
    await expect(page.getByRole('button', { name: 'Sign in', exact: true })).toHaveCount(0);
    // Test report writes must not reload the development app or erase a draft.
    await page.getByLabel('Question', { exact: true }).fill('Synthetic draft retained');
    let reloads = 0;
    page.on('framenavigated', frame => { if (frame === page.mainFrame()) reloads++; });
    await mkdir('playwright-report', { recursive: true });
    await writeFile(artifact, '<!doctype html><title>Synthetic watcher regression</title>');
    // A fixed settling interval is intentional here: exercise Vite's file watcher.
    await page.waitForTimeout(2000);
    expect(reloads).toBe(0);
    await expect(page.getByLabel('Question', { exact: true })).toHaveValue('Synthetic draft retained');
    await page.getByLabel('Synthetic report · PDF, PNG or JPEG · up to 20 MB and 50 pages').setInputFiles('../demo/synthetic-demo-report.pdf');
    await page.getByLabel('This file contains synthetic data only').check();
    await page.getByRole('button', { name: 'Upload synthetic report' }).click();
    await expect(page.getByRole('status').filter({ hasText: 'Needs review' })).toBeVisible({ timeout: 25000 });
    await page.reload();
    await expect(page.getByRole('heading', { name: 'A conversation with your reports.' })).toBeVisible();
    await expect(page.getByLabel('Patient record')).toHaveValue(patientId);
    await page.getByLabel('Question', { exact: true }).fill('What does my report say about glucose?');
    await page.getByRole('button', { name: 'Ask about reports' }).click();
    await expect(page.locator('.message.assistant .message-text')).toHaveText('Glucose 7.2 mmol/L');
    await expect(page.locator('blockquote').filter({ hasText: '7.2 mmol/L' })).toBeVisible();
    await page.getByLabel('Question', { exact: true }).fill('So is the glucose level normal?');
    await page.getByRole('button', { name: 'Ask about reports' }).click();
    await expect(page.locator('.message.assistant .message-text').last()).toContainText('can’t determine');
    await expect(page.locator('.message.assistant .message-text').last()).toContainText('reference range');
    await page.getByLabel('Question', { exact: true }).fill('Is that normal?');
    await page.getByRole('button', { name: 'Ask about reports' }).click();
    await expect(page.locator('.message.assistant')).toHaveCount(3);
    await expect(page.locator('.message.assistant blockquote').last()).toContainText('7.2 mmol/L');
    await page.getByLabel('Question', { exact: true }).fill('So how is glucose spike');
    await page.getByRole('button', { name: 'Ask about reports' }).click();
    await expect(page.locator('.message.assistant .message-text').last()).toContainText('comparable dated measurements');
    await expect(page.locator('.message.assistant')).toHaveCount(4);
    await expect(page.locator('.message.assistant blockquote').last()).toContainText('7.2 mmol/L');
    // Explicit opt-in only: proves the browser's actual server reaches Groq.
    // Consent applies solely to the test-created fictional patient record.
    if (process.env.CLEARREPORT_EXTERNAL_E2E === '1' && role === 'patient') {
      await page.getByRole('button', { name: 'Privacy & settings', exact: true }).click();
      await page.getByRole('button', { name: 'Consent to optional Groq report Q&A' }).click();
      await expect(page.getByRole('button', { name: 'Revoke external AI consent' })).toBeVisible();
      await page.getByRole('button', { name: 'Conversation', exact: true }).click();
      await page.getByLabel('Question', { exact: true }).fill('Find the hemoglobin result');
      const responsePromise = page.waitForResponse(response =>
        response.url().endsWith('/messages') && response.request().method() === 'POST');
      await page.getByRole('button', { name: 'Ask about reports' }).click();
      const response = await responsePromise;
      expect(response.ok()).toBe(true);
      expect((await response.json()).processing.provider).toBe('groq');
      const assistant = page.locator('.message.assistant').last();
      await expect(assistant).toContainText('13.4');
      await expect(assistant).toContainText('g/dL');
      await expect(assistant).toContainText('Groq response with checked source citations');
      await expect(assistant.getByText('Groq response with checked source citations')).toBeInViewport();
      await page.screenshot({ path: 'test-results/live-rag-dark.png', fullPage: true });
    }
    await page.screenshot({ path: 'test-results/redesign-conversation.png', fullPage: true });
    await page.getByRole('button', { name: 'View cited page 1' }).last().click();
    await expect(page.getByRole('heading', { name: 'Source page 1', exact: true })).toBeVisible();
    await expect(page.getByRole('img', { name: 'Original report page 1' })).toBeVisible();
    await page.getByRole('button', { name: 'Next page' }).click();
    await expect(page.getByRole('heading', { name: 'Source page 2', exact: true })).toBeVisible();
    await page.getByRole('button', { name: 'Conversation', exact: true }).click();
    await page.setViewportSize({ width: 390, height: 844 });
    await expect(page.getByLabel('Question', { exact: true })).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
    await page.screenshot({ path: 'test-results/redesign-mobile.png', fullPage: true });
  } finally {
    await unlink(artifact).catch(() => {});
    if (patientId) {
      const auth = await page.request.post('/api/v1/auth/login', { data: { login, password }, headers: { Origin: localURL } });
      if (auth.ok()) {
        const { csrf_token } = await auth.json();
        const removed = await page.request.delete(`/api/v1/patients/${patientId}`, { headers: { Origin: localURL, 'X-CSRF-Token': csrf_token } });
        expect(removed.ok()).toBe(true);
      }
    }
  }
});
}
