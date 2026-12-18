import { expect, test } from '@playwright/test';

const patientId = 'synthetic-patient-001';
const documentId = 'synthetic-report-001';
const conversationId = 'synthetic-conversation-001';
const sourceId = 'synthetic-source-001';

function silentWav() {
  const bytes = Buffer.alloc(44 + 320);
  bytes.write('RIFF', 0); bytes.writeUInt32LE(bytes.length - 8, 4); bytes.write('WAVE', 8);
  bytes.write('fmt ', 12); bytes.writeUInt32LE(16, 16); bytes.writeUInt16LE(1, 20);
  bytes.writeUInt16LE(1, 22); bytes.writeUInt32LE(16000, 24); bytes.writeUInt32LE(32000, 28);
  bytes.writeUInt16LE(2, 32); bytes.writeUInt16LE(16, 34); bytes.write('data', 36);
  bytes.writeUInt32LE(bytes.length - 44, 40);
  return bytes;
}

const dashboard = {
  patient_id: patientId,
  patient_label: 'SYNTHETIC-DEMO-PATIENT',
  generated_at: '2026-12-16T00:00:00Z',
  reports: [
    { document_id: documentId, document_version: 1, uploaded_at: '2026-12-10T00:00:00Z', page_count: 1, status: 'REVIEW_REQUIRED', report_date_as_written: '2026-11-20' },
    { document_id: 'synthetic-report-002', document_version: 1, uploaded_at: '2026-12-12T00:00:00Z', page_count: 1, status: 'REVIEW_REQUIRED', report_date_as_written: '2026-12-01' },
  ],
  observations: [
    { test_name: 'Glucose', value_as_written: '7.2', unit_as_written: 'mmol/L', reference_range_as_written: '3.9-5.5 mmol/L', flag_as_written: null, review_status: 'review_required', report_date_as_written: '2026-11-20', source: { source_id: sourceId, document_id: documentId, document_version: 1, page: 1 } },
    { test_name: 'Glucose', value_as_written: '6.8', unit_as_written: 'mmol/L', reference_range_as_written: '3.9-5.5 mmol/L', flag_as_written: null, review_status: 'review_required', report_date_as_written: '2026-12-01', source: { source_id: 'synthetic-source-002', document_id: 'synthetic-report-002', document_version: 1, page: 1 } },
  ],
  comparisons: [{
    test_name_as_written: 'Glucose', unit_as_written: 'mmol/L', lab_as_written: 'Synthetic lab', specimen_as_written: 'Synthetic specimen',
    points: [
      { report_date_as_written: '2026-11-20', value_as_written: '7.2', unit_as_written: 'mmol/L', source: { source_id: sourceId, document_id: documentId, page: 1 } },
      { report_date_as_written: '2026-12-01', value_as_written: '6.8', unit_as_written: 'mmol/L', source: { source_id: 'synthetic-source-002', document_id: 'synthetic-report-002', page: 1 } },
    ], reference_range_as_written: '3.9-5.5',
  }],
  medications: [{ name_as_written: 'Synthetic medication name', strength_as_written: '250 mg', route_as_written: null, frequency_as_written: null, duration_as_written: null, instructions_as_written: null, review_status: 'review_required', source: { source_id: 'synthetic-med-source', document_id: documentId, document_version: 1, page: 1 } }],
  findings: [],
  review_queue: [{ document_id: documentId, document_version: 1, page: 1, uncertainties: [{ field: 'page', reason: 'Synthetic demo requires review.', source_id: 'page' }] }],
  summary_status: 'not_available',
};

async function installSyntheticApi(page, role = 'patient') {
  await page.route('**/api/v1/**', async route => {
    const request = route.request();
    const path = new URL(request.url()).pathname.replace('/api/v1', '');
    const json = (body, status = 200) => route.fulfill({ status, contentType: 'application/json', body: JSON.stringify(body) });
    if (path === '/health/live') return json({ status: 'ok', phase: 6, provider_mode: 'mock', synthetic_only: true });
    if (path === '/auth/login') return json({ csrf_token: 'synthetic-e2e-csrf' });
    if (path === '/auth/session') return json({ error: { code: 'AUTHENTICATION_REQUIRED' } }, 401);
    if (path === '/auth/logout') return route.fulfill({ status: 204 });
    if (path === '/me') return json({ id: `synthetic-${role}`, role, clinician_verified: role === 'clinician' });
    if (path === '/patients') return json({ items: [{ id: patientId, label: 'SYNTHETIC-DEMO-PATIENT' }] });
    if (path === `/patients/${patientId}/dashboard`) return json(dashboard);
    if (path === `/patients/${patientId}/documents`) return json({ items: [{ id: documentId, page_count: 1, status: 'REVIEW_REQUIRED', job_id: 'synthetic-job' }] });
    if (path === `/patients/${patientId}/conversations` && request.method() === 'GET') return json({ items: [] });
    if (path === `/patients/${patientId}/conversations` && request.method() === 'POST') return json({ id: conversationId, mode: role === 'clinician' ? 'doctor' : 'patient' }, 201);
    if (path === `/patients/${patientId}/consents/groq-chat`) return json({ granted: false, policy_version: 'synthetic-policy', expires_at: null, external_processing_enabled: false });
    if (path === `/patients/${patientId}/consents/sarvam-stt` || path === `/patients/${patientId}/consents/sarvam-tts`) return json({ granted: false, policy_version: 'synthetic-speech-policy', expires_at: null, external_processing_enabled: false });
    if (path === `/documents/${documentId}/pages/1`) return json({ document_id: documentId, page_number: 1, review_status: 'review_required', extraction_method: 'native_text', raw_text: 'Synthetic report excerpt: Glucose 7.2 mmol/L.', normalized_text: 'Synthetic report excerpt: Glucose 7.2 mmol/L.', uncertainties: [] });
    if (path === `/documents/${documentId}/pages/1/image`) return route.fulfill({ contentType: 'image/png', body: Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jWZQAAAAASUVORK5CYII=', 'base64') });
    if (path.endsWith('/voice/transcribe')) return json({ transcript: '', detected_language: null, requested_language: 'kn-IN', review_required: true, status: 'mocked' });
    if (path === `/patients/${patientId}/conversations` && request.method() === 'POST') return json({ id: conversationId, mode: 'patient' }, 201);
    if (path === `/conversations/${conversationId}/messages` && request.method() === 'POST') {
      return json({
        answer: { answer: 'The synthetic report excerpt records glucose as 7.2 mmol/L.', status: 'answered', language: 'kn-IN', review_required: true, uncertainties: [], citations: [{ source_id: sourceId, page: 1 }] },
        retrieved_evidence: [{ document_id: documentId, page: 1, text: 'Synthetic report excerpt: Glucose 7.2 mmol/L.', source_ids: [sourceId], review_status: 'review_required' }],
        assistant_message_id: 'synthetic-assistant-message-001',
      });
    }
    if (path === `/patients/${patientId}/voice/synthesize`) return route.fulfill({ status: 200, contentType: 'audio/wav', headers: { 'Cache-Control': 'no-store' }, body: silentWav() });
    return json({ error: { code: 'NOT_FOUND' } }, 404);
  });
}

async function installMockMicrophone(page, denied = false) {
  await page.addInitScript(({ denied: shouldDeny }) => {
    const state = window;
    state.__micRequestCount = 0;
    state.__micTrackStopCount = 0;
    Object.defineProperty(navigator, 'mediaDevices', { configurable: true, value: {
      getUserMedia: async () => {
        state.__micRequestCount += 1;
        if (shouldDeny) throw new DOMException('Synthetic permission denial', 'NotAllowedError');
        const track = { stop: () => { state.__micTrackStopCount += 1; }, getSettings: () => ({}) };
        return { getTracks: () => [track] };
      },
    } });
    class MockRecorder {
      state = 'inactive'; mimeType = 'audio/webm'; ondataavailable = null; onstop = null;
      start() { this.state = 'recording'; }
      stop() {
        if (this.state !== 'recording') return;
        this.state = 'inactive';
        this.ondataavailable?.({ data: new Blob(['synthetic-only-audio'], { type: this.mimeType }) });
        this.onstop?.();
      }
    }
    Object.defineProperty(window, 'MediaRecorder', { configurable: true, value: MockRecorder });
    class MockAudioContext {
      async decodeAudioData() { return { numberOfChannels: 1, length: 32, sampleRate: 16000, getChannelData: () => new Float32Array(32) }; }
      async close() {}
    }
    Object.defineProperty(window, 'AudioContext', { configurable: true, value: MockAudioContext });
  }, { denied });
}

async function signInAndSelectPatient(page) {
  await page.goto('/');
  await expect(page.getByText('API: available')).toBeVisible();
  await page.getByLabel('Login').fill('synthetic-demo-account');
  await page.getByLabel('Password').fill('synthetic-demo-password-123');
  await page.getByRole('button', { name: 'Sign in' }).click();
  await page.getByLabel('Patient record').selectOption(patientId);
}

test('synthetic patient dashboard, source viewer and multilingual mocked voice conversation', async ({ page }) => {
  await installSyntheticApi(page);
  await installMockMicrophone(page);
  await signInAndSelectPatient(page);
  await page.screenshot({ path: 'test-results/dark-conversation.png', fullPage: true });

  await page.getByRole('button', { name: 'Overview', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Your report overview' })).toBeVisible();
  await expect(page.getByText(/Your reports and source-linked measurements/)).toBeVisible();
  await expect(page.getByText('Glucose', { exact: true }).first()).toBeVisible();
  await expect(page.getByRole('img', { name: /Glucose history/ })).toBeVisible();
  await page.screenshot({ path: 'test-results/dark-dashboard.png', fullPage: true });
  await page.getByLabel('Search measurements').fill('glucose');
  await expect(page.getByRole('row', { name: /Glucose/ }).first()).toBeVisible();
  await page.getByRole('button', { name: /^Reports/ }).click();
  await page.getByRole('button', { name: 'Review report 1', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Source page 1' })).toBeVisible();
  await expect(page.getByText('Synthetic report excerpt: Glucose 7.2 mmol/L.').first()).toBeVisible();

  expect(await page.evaluate(() => window.__micRequestCount)).toBe(0);
  await page.getByRole('button', { name: 'Conversation', exact: true }).click();
  await page.getByRole('button', { name: 'Voice conversation' }).click();
  await page.getByRole('button', { name: 'Start microphone recording' }).click();
  await expect(page.getByRole('status').filter({ hasText: 'Recording' })).toBeVisible();
  await page.getByRole('button', { name: 'Stop recording' }).click();
  expect(await page.evaluate(() => window.__micTrackStopCount)).toBe(1);
  await page.getByLabel('Spoken language').selectOption('kn-IN');
  await page.getByRole('button', { name: 'Transcribe audio' }).click();
  await expect(page.getByText(/Mock STT did not interpret the audio/)).toBeVisible();
  await page.getByLabel('Editable transcript').fill('ಈ synthetic report ನಲ್ಲಿ glucose 7.2 mmol/L ಇದೆಯೇ?');
  await page.getByRole('button', { name: 'Confirm transcript and ask' }).click();
  await expect(page.getByText('The synthetic report excerpt records glucose as 7.2 mmol/L.')).toBeVisible();
  await expect(page.getByRole('button', { name: 'View cited page 1' })).toBeVisible();
  await expect(page.getByLabel('Synthesized assistant audio')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Replay' })).toBeVisible();
  await expect(page.getByLabel('Synthesized assistant audio').locator('audio')).toHaveAttribute('src', /^blob:/);
  await page.getByRole('button', { name: 'Text conversation' }).click();
  await expect(page.getByLabel('Answer language')).toBeVisible();
});

test('microphone denial keeps the text fallback usable', async ({ page }) => {
  await installSyntheticApi(page);
  await installMockMicrophone(page, true);
  await signInAndSelectPatient(page);
  await page.getByRole('button', { name: 'Voice conversation' }).click();
  await page.getByRole('button', { name: 'Start microphone recording' }).click();
  await expect(page.getByText('Microphone permission was unavailable. Type your question instead.')).toBeVisible();
  await expect(page.getByLabel('Editable transcript')).toBeVisible();
});

test('public health information has separate consent, citations and responsive layout', async ({ page }) => {
  await installSyntheticApi(page);
  let granted = false;
  let requests = 0;
  const source = { id:'glucose', title:'Blood glucose', question:'What is blood glucose?', url:'https://medlineplus.gov/bloodglucose.html', publisher:'MedlinePlus', snapshot_date:'2026-12-18' };
  await page.route('**/health-information*', async route => {
    const request = route.request();
    const consent = () => ({granted, policy_version:'synthetic-policy', can_manage:true, external_processing_enabled:true});
    const json = body => route.fulfill({status:200, contentType:'application/json', body:JSON.stringify(body)});
    if (request.url().endsWith('/consent')) {
      granted = request.method() === 'POST';
      return granted ? json(consent()) : route.fulfill({status:204});
    }
    if (request.method() === 'POST') {
      requests++;
      expect(request.postDataJSON()).toEqual({topic_id:'glucose'});
      return json({kind:'general_health', topic_id:'glucose', question:source.question, processing:'groq', source,
        paragraphs:[{text:'Synthetic public-source explanation for the browser test.',passage_id:0}], notice:'General education only.'});
    }
    return json({topics:[source], consent:consent(), attribution:'Source: MedlinePlus, National Library of Medicine.', sources_current:true});
  });
  // Match consent's extra path segment as well as the library route.
  await page.route('**/health-information/consent', async route => {
    granted = route.request().method() === 'POST';
    if (!granted) return route.fulfill({status:204});
    return route.fulfill({status:201,contentType:'application/json',body:JSON.stringify({granted,policy_version:'synthetic-policy',can_manage:true,external_processing_enabled:true})});
  });
  await signInAndSelectPatient(page);
  await page.getByRole('button',{name:'Health information',exact:true}).click();
  await expect(page.getByRole('button',{name:'Explain with Groq'})).toBeDisabled();
  expect(requests).toBe(0);
  await page.getByRole('button',{name:'Consent to Groq general health'}).click();
  await page.getByRole('button',{name:'Explain with Groq'}).click();
  await expect(page.getByText('Synthetic public-source explanation for the browser test.')).toBeVisible();
  await expect(page.getByRole('link',{name:/source passage 1/})).toHaveAttribute('href',source.url);
  expect(requests).toBe(1);
  await page.screenshot({path:'test-results/public-health-desktop.png',fullPage:true});
  await page.setViewportSize({width:390,height:844});
  await expect(page.getByRole('button',{name:'Revoke general-health consent'})).toBeVisible();
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth)).toBe(true);
  await page.screenshot({path:'test-results/public-health-mobile.png',fullPage:true});
  await page.getByRole('button',{name:'Revoke general-health consent'}).click();
  await expect(page.getByRole('button',{name:'Explain with Groq'})).toBeDisabled();
  await expect(page.getByText('Synthetic public-source explanation for the browser test.')).toHaveCount(0);
});

test('clinician receives a role-specific dashboard for an authorized synthetic record', async ({ page }) => {
  await installSyntheticApi(page, 'clinician');
  await signInAndSelectPatient(page);
  await page.getByRole('button', { name: 'Overview', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Patient dashboard' })).toBeVisible();
  await expect(page.getByText(/Review queue: 1 page/)).toBeVisible();
});
