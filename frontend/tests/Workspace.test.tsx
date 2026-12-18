import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { Workspace } from '../src/Workspace';
import { api, ApiError } from '../src/api';

vi.mock('../src/api', async () => {
  const actual = await vi.importActual('../src/api');
  return { ...actual, api: vi.fn() };
});
vi.mock('../src/audio', () => ({ convertBrowserAudioToWav:vi.fn(async()=>new Blob(['synthetic wav'],{type:'audio/wav'})) }));
afterEach(() => { vi.clearAllMocks(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });

it('restores an existing cookie session and creates a record without asking for credentials', async () => {
  vi.mocked(api).mockImplementation(async (path, options) => {
    if (path === '/auth/session') return { csrf_token: 'restored-csrf', user: { id: 'u', role: 'patient' } };
    if (path === '/patients' && options?.method === 'POST') return { id: 'new-patient', label: 'SYNTHETIC-Demo' };
    if (path === '/patients') return { items: [] };
    if (path.endsWith('/documents') || path.endsWith('/conversations')) return { items: [] };
    return { granted: false, external_processing_enabled: false };
  });
  render(<Workspace />);
  expect(await screen.findByText('Signed in as patient.')).toBeInTheDocument();
  fireEvent.submit(screen.getByRole('button', { name: /^Create synthetic patient$/ }).closest('form')!);
  expect(await screen.findByRole('button', { name: 'Upload synthetic report' })).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: /^Sign in$/ })).not.toBeInTheDocument();
  const create = vi.mocked(api).mock.calls.find(([path, options]) => path === '/patients' && options?.method === 'POST');
  expect(create?.[2]).toBe('restored-csrf');
  expect(vi.mocked(api).mock.calls.some(([path]) => path === '/auth/login')).toBe(false);
  expect(localStorage.length).toBe(0);
  expect(sessionStorage.length).toBe(0);
});

it('keeps an authenticated workspace visible after a rejected CSRF token', async () => {
  vi.mocked(api).mockImplementation(async (path, options) => {
    if (path === '/auth/session') throw new ApiError('AUTHENTICATION_REQUIRED');
    if (path === '/auth/login') return { csrf_token: 'csrf' };
    if (path === '/me') return { id: 'u', role: 'patient' };
    if (path === '/patients' && options?.method === 'POST') throw new ApiError('CSRF_REJECTED');
    if (path === '/patients') return { items: [] };
    return undefined;
  });
  render(<Workspace />);
  await submitLogin();
  fireEvent.submit((await screen.findByRole('button', { name: /^Create synthetic patient$/ })).closest('form')!);
  expect(await screen.findByRole('alert')).toHaveTextContent('security token was rejected');
  expect(screen.getByText('Signed in as patient.')).toBeInTheDocument();
  expect(screen.getByLabelText('Record label')).toHaveValue('Demo');
  expect(screen.queryByRole('button', { name: /^Sign in$/ })).not.toBeInTheDocument();
});

it('clears the old patient view if a CSRF failure reveals a different account cookie', async () => {
  let changedAccount = false;
  vi.mocked(api).mockImplementation(async (path, options) => {
    if (path === '/auth/session') throw new ApiError('AUTHENTICATION_REQUIRED');
    if (path === '/auth/login') return { csrf_token: 'csrf' };
    if (path === '/me') return { id: changedAccount ? 'different-user' : 'original-user', role: 'patient' };
    if (path === '/patients' && options?.method === 'POST') {
      changedAccount = true;
      throw new ApiError('CSRF_REJECTED');
    }
    if (path === '/patients') return { items: [] };
    return undefined;
  });
  render(<Workspace />);
  await submitLogin();
  fireEvent.submit((await screen.findByRole('button', { name: /^Create synthetic patient$/ })).closest('form')!);
  expect(await screen.findByRole('alert')).toHaveTextContent('account changed in another tab');
  expect(screen.getByRole('button', { name: /^Sign in$/ })).toBeInTheDocument();
  expect(screen.queryByText('Signed in as patient.')).not.toBeInTheDocument();
});

async function submitLogin() {
  await screen.findByRole('button', { name: 'Sign in' });
  fireEvent.change(screen.getByLabelText('Login'), { target: { value: 'synthetic-demo' } });
  fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'synthetic-password-123' } });
  fireEvent.submit(screen.getByRole('button', { name: 'Sign in' }).closest('form')!);
}

it('creates a clinician-owned synthetic record directly without signing out', async () => {
  vi.mocked(api).mockImplementation(async (path, options) => {
    if (path === '/auth/session') return { csrf_token: 'doctor-csrf', user: { id: 'doctor', role: 'clinician', clinician_verified: false } };
    if (path === '/patients' && options?.method === 'POST') return { id: 'demo', label: 'SYNTHETIC-Demo' };
    if (path === '/patients') return { items: [] };
    if (path.endsWith('/documents') || path.endsWith('/conversations')) return { items: [] };
    return { granted: false, external_processing_enabled: false };
  });
  render(<Workspace />);
  const create = await screen.findByRole('button', { name: /^Create synthetic patient$/ });
  fireEvent.submit(create.closest('form')!);
  expect(await screen.findByRole('button', { name: 'Upload synthetic report' })).toBeInTheDocument();
  expect(screen.getByText('Signed in as clinician.')).toBeInTheDocument();
  expect(vi.mocked(api).mock.calls.some(([path]) => path === '/auth/logout')).toBe(false);
  expect(screen.queryByRole('button', { name: /^Sign in$/ })).not.toBeInTheDocument();
});

it('signs in, selects an authorized patient, uploads and shows unextracted status', async () => {
  vi.mocked(api).mockImplementation(async (path) => {
    if (path === '/auth/login') return { csrf_token: 'synthetic-csrf' };
    if (path === '/me') return { id: 'u', role: 'patient' };
    if (path === '/patients') return { items: [{ id: 'p', label: 'SYNTHETIC-A' }] };
    if (path === '/patients/p/dashboard') return {
      patient_id: 'p', patient_label: 'SYNTHETIC-A', generated_at: '2026-12-16T00:00:00Z',
      reports: [], observations: [], comparisons: [], medications: [], findings: [], review_queue: [],
      summary_status: 'not_available',
    };
    if (path === '/patients/p/conversations') return { items: [] };
    if (path === '/patients/p/consents/sarvam-stt' || path === '/patients/p/consents/sarvam-tts') return { granted:false, policy_version:'synthetic-policy', expires_at:null, external_processing_enabled:false };
    if (path === '/jobs/j') return { state: 'REVIEW_REQUIRED', delivery_pending: false, error_code: 'VISION_PROVIDER_UNAVAILABLE' };
    if (path === '/patients/p/documents') {
      const calls = vi.mocked(api).mock.calls.filter(call => call[0] === path && call[1]?.method === 'POST');
      return calls.length ? { job_id: 'j', items: [{ id: 'd', page_count: 1, status: 'QUEUED' }] } : { items: [] };
    }
    return undefined;
  });
  render(<Workspace />);
  await submitLogin();
  await screen.findByText('Signed in as patient.');
  fireEvent.change(screen.getByLabelText('Patient record'), { target: { value: 'p' } });
  fireEvent.click(screen.getByRole('button', { name: 'Overview' }));
  expect(await screen.findByRole('heading', { name: 'Your report overview' })).toBeInTheDocument();
  expect(await screen.findByText('No reports on this record yet.')).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: /^Conversation$/ }));
  const button = await screen.findByRole('button', { name: 'Upload synthetic report' });
  fireEvent.submit(button.closest('form')!);
  expect(await screen.findByText(/Scanned-page OCR is unavailable/)).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: /^Reports/ }));
  expect(await screen.findByRole('link', { name: 'Download original report 1' })).toHaveAttribute('href', '/api/v1/documents/d/file');
  const upload = vi.mocked(api).mock.calls.find(call => call[1]?.method === 'POST' && call[0].includes('/documents'));
  expect(upload?.[2]).toBe('synthetic-csrf');
  expect(upload?.[1]?.headers).toHaveProperty('Idempotency-Key');
  expect(localStorage.length).toBe(0);
  expect(sessionStorage.length).toBe(0);
});

it('shows sanitized login failure and keeps the sign-in form', async () => {
  vi.mocked(api).mockRejectedValue(new ApiError('INVALID_CREDENTIALS'));
  render(<Workspace />);
  await submitLogin();
  expect(await screen.findByRole('alert')).toHaveTextContent('The login or password was not accepted.');
  expect(screen.getByLabelText('Password')).toBeInTheDocument();
});

it('clears patient views when the session expires', async () => {
  vi.mocked(api).mockImplementation(async (path) => {
    if (path === '/auth/login') return { csrf_token: 'csrf' };
    if (path === '/me') return { id: 'u', role: 'patient' };
    if (path === '/patients') return { items: [{ id: 'p', label: 'SYNTHETIC-A' }] };
    if (path === '/patients/p/documents') throw new ApiError('AUTHENTICATION_REQUIRED');
    if (path === '/patients/p/conversations') return { items: [] };
    if (path === '/patients/p/consents/sarvam-stt' || path === '/patients/p/consents/sarvam-tts') return { granted:false, policy_version:'synthetic-policy', expires_at:null, external_processing_enabled:false };
    if (path === '/patients/p/consents/groq-chat') {
      return { granted: false, policy_version: 'synthetic-policy', expires_at: null,
        external_processing_enabled: false };
    }
    return undefined;
  });
  render(<Workspace />);
  await submitLogin();
  // The first authorized record is selected automatically after sign-in.
  await waitFor(() => expect(screen.getByRole('button', { name: 'Sign in' })).toBeInTheDocument());
  expect(screen.queryByText('SYNTHETIC-A')).not.toBeInTheDocument();
  expect(screen.getByRole('alert')).toHaveTextContent('Your session ended');
});

it('loads scoped conversation history and opens the answer citation source', async () => {
  vi.mocked(api).mockImplementation(async (path) => {
    if (path === '/auth/login') return { csrf_token: 'csrf' };
    if (path === '/me') return { id: 'u', role: 'patient' };
    if (path === '/patients') return { items: [{ id: 'p', label: 'SYNTHETIC-A' }] };
    if (path === '/patients/p/dashboard') return { patient_id:'p', patient_label:'SYNTHETIC-A',
      generated_at:'2026-12-16T00:00:00Z', reports:[], observations:[], comparisons:[], medications:[], findings:[], review_queue:[], summary_status:'not_available' };
    if (path === '/patients/p/documents') return { items: [] };
    if (path === '/patients/p/conversations') return { items: [{ id:'c1', mode:'patient', created_at:'2026-12-16T00:00:00Z' }] };
    if (path === '/conversations/c1/messages') return { items: [
      { id:'m1', role:'user', payload:{ question:'What does this report say?' } },
      { id:'m2', role:'assistant', payload:{ processing:{provider:'groq',status:'evidence_validated'}, answer:{ answer:'The synthetic report states a value.', status:'answered', uncertainties:[], citations:[{source_id:'s1',page:1}] }, retrieved_evidence:[{document_id:'d1',page:1,text:'Synthetic evidence excerpt',source_ids:['s1'],review_status:'review_required'}] } },
    ] };
    if (path === '/patients/p/consents/groq-chat') return { granted:false, policy_version:'test', expires_at:null, external_processing_enabled:false };
    if (path === '/patients/p/consents/sarvam-stt' || path === '/patients/p/consents/sarvam-tts') return { granted:false, policy_version:'test', expires_at:null, external_processing_enabled:false };
    if (path === '/documents/d1/pages/1') return { document_id:'d1', page_number:1, review_status:'review_required', extraction_method:'native', raw_text:'Synthetic evidence excerpt', normalized_text:'Synthetic evidence excerpt', uncertainties:[] };
    return undefined;
  });
  render(<Workspace />);
  await submitLogin();
  fireEvent.change(await screen.findByLabelText('Patient record'), { target:{ value:'p' } });
  expect(await screen.findByText('What does this report say?')).toBeInTheDocument();
  expect(screen.getByText('The synthetic report states a value.')).toBeInTheDocument();
  expect(screen.getByText('Groq response with checked source citations')).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name:'View cited page 1' }));
  expect(await screen.findByText('Synthetic evidence excerpt')).toBeInTheDocument();
});

it.each([{speechMode:'mocked',blocked:false},{speechMode:'sarvam',blocked:false},{speechMode:'sarvam',blocked:true}])('completes a mocked voice flow with $speechMode and autoplay blocked=$blocked', async ({speechMode,blocked}) => {
  const play=vi.spyOn(HTMLMediaElement.prototype,'play').mockResolvedValue();
  if (blocked) play.mockRejectedValueOnce(new DOMException('Blocked', 'NotAllowedError'));
  vi.spyOn(HTMLMediaElement.prototype,'pause').mockImplementation(()=>{});
  vi.mocked(api).mockImplementation(async (path, options) => {
    if (path === '/auth/login') return { csrf_token: 'synthetic-csrf' };
    if (path === '/me') return { id: 'u', role: 'patient' };
    if (path === '/patients') return { items: [{ id: 'p', label: 'SYNTHETIC-VOICE' }] };
    if (path === '/patients/p/dashboard') return { patient_id:'p', patient_label:'SYNTHETIC-VOICE', generated_at:'2026-12-16T00:00:00Z', reports:[], observations:[], comparisons:[], medications:[], findings:[], review_queue:[], summary_status:'not_available' };
    if (path === '/patients/p/documents') return { items: [] };
    if (path === '/patients/p/conversations' && options?.method !== 'POST') return { items: [] };
    if (path === '/patients/p/conversations' && options?.method === 'POST') return { id:'synthetic-conversation' };
    if (path === '/patients/p/consents/sarvam-stt' || path === '/patients/p/consents/sarvam-tts') return { granted:false, policy_version:'synthetic-policy', expires_at:null, external_processing_enabled:false };
    if (path.includes('/voice/transcribe')) return { transcript:'Synthetic question: glucose was 7.2 mmol/L?', status:'mocked' };
    if (path === '/conversations/synthetic-conversation/messages') return {
      processing:{provider:'local',status:'provider_unavailable_or_rejected'},
      answer:{answer:'The synthetic report shows glucose 7.2 mmol/L.',status:'answered',language:'kn-IN',uncertainties:[],citations:[]},
      retrieved_evidence:[],assistant_message_id:'synthetic-assistant-message',
    };
    return undefined;
  });
  const fetchMock = vi.fn(async () => ({ ok:true, headers:new Headers({'X-Speech-Mode':speechMode}), blob:async()=>new Blob(['synthetic mock audio'],{type:'audio/wav'}) } as Response));
  vi.stubGlobal('fetch', fetchMock);
  vi.stubGlobal('URL', { ...URL, createObjectURL:vi.fn(()=>'blob:synthetic-tts'), revokeObjectURL:vi.fn() });
  vi.stubGlobal('AudioContext', class { decodeAudioData=async()=>({numberOfChannels:1,length:1,sampleRate:16000,getChannelData:()=>new Float32Array([0])}); close=vi.fn(); });
  Object.defineProperty(navigator,'mediaDevices',{configurable:true,value:{getUserMedia:vi.fn(async()=>({getTracks:()=>[{stop:vi.fn()}]} as unknown as MediaStream))}});
  class TestRecorder {
    state:RecordingState='inactive'; mimeType='audio/webm'; ondataavailable:((event:BlobEvent)=>void)|null=null; onstop:(()=>void)|null=null;
    start(){this.state='recording';} stop(){this.state='inactive';this.ondataavailable?.({data:new Blob(['synthetic audio'])} as BlobEvent);this.onstop?.();}
  }
  vi.stubGlobal('MediaRecorder',TestRecorder);

  render(<Workspace />);
  await submitLogin();
  fireEvent.change(await screen.findByLabelText('Patient record'),{target:{value:'p'}});
  fireEvent.click(await screen.findByRole('button',{name:'Voice conversation'}));
  await act(async()=>{fireEvent.click(screen.getByRole('button',{name:'Start microphone recording'}));await Promise.resolve();});
  fireEvent.click(screen.getByRole('button',{name:'Stop recording'}));
  fireEvent.change(screen.getByLabelText('Spoken language'),{target:{value:'kn-IN'}});
  fireEvent.click(screen.getByRole('button',{name:'Transcribe audio'}));
  await waitFor(()=>expect(screen.getByLabelText('Editable transcript')).toHaveValue('Synthetic question: glucose was 7.2 mmol/L?'));
  const confirm=screen.getByRole('button',{name:'Confirm transcript and ask'});
  fireEvent.click(confirm);
  fireEvent.click(confirm);
  expect(await screen.findByText('The synthetic report shows glucose 7.2 mmol/L.')).toBeInTheDocument();
  expect(screen.getByText('Local fallback: external AI was unavailable or its answer could not be supported')).toBeInTheDocument();
  await waitFor(()=>expect(fetchMock).toHaveBeenCalledWith('/api/v1/patients/p/voice/synthesize',expect.objectContaining({method:'POST'})));
  const chatCall=vi.mocked(api).mock.calls.find(([path])=>path==='/conversations/synthetic-conversation/messages');
  expect(vi.mocked(api).mock.calls.filter(([path])=>path==='/conversations/synthetic-conversation/messages')).toHaveLength(1);
  expect(JSON.parse(String(chatCall?.[1]?.body))).toMatchObject({question:'Synthetic question: glucose was 7.2 mmol/L?',language:'kn-IN'});
  expect(await screen.findByLabelText('Synthesized assistant audio')).toBeInTheDocument();
  expect(screen.getByText(speechMode === 'sarvam' ? 'Sarvam voice reply' : 'Mock audio · silent test clip')).toBeInTheDocument();
  await waitFor(()=>expect(play).toHaveBeenCalledOnce());
  if (blocked) expect(await screen.findByText(/Automatic playback was blocked/)).toBeInTheDocument();
  play.mockClear();
  expect(screen.getByRole('button',{name:'Text conversation'})).toBeInTheDocument();
  const player=screen.getByLabelText('Synthesized assistant audio').querySelector('audio')!;
  fireEvent.click(screen.getByRole('button',{name:'Play'}));
  expect(play).toHaveBeenCalledOnce();
  fireEvent.play(player);
  expect(screen.getByRole('button',{name:'Play'})).toBeDisabled();
  fireEvent.click(screen.getByRole('button',{name:'Pause'}));
  fireEvent.pause(player);
  expect(screen.getByRole('button',{name:'Play'})).toBeEnabled();
  Object.defineProperty(player,'currentTime',{configurable:true,writable:true,value:4});
  fireEvent.click(screen.getByRole('button',{name:'Stop'}));
  expect(player.currentTime).toBe(0);
  fireEvent.click(screen.getByRole('button',{name:'Replay'}));
  expect(play).toHaveBeenCalledTimes(2);
});
