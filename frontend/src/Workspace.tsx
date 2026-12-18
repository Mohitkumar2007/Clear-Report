import { useEffect, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import { api, ApiError, errorMessage } from './api';
import { Dashboard, type DashboardData } from './Dashboard';
import { VoiceInput } from './VoiceInput';
import { Icon } from './Icon';
import { HealthInformation } from './HealthInformation';
import { chatStatus, type ChatProcessing } from './chatStatus';

type User = { id: string; role: 'patient' | 'clinician'; clinician_verified: boolean };
type Session = { csrf: string; user: User };
type Patient = { id: string; label: string };
type Document = { id: string; status: string; page_count: number; job_id: string };
type Job = { state: string; delivery_pending: boolean; error_code: string | null };
type Page = { page_number: number; review_status: string; extraction_method: string; raw_text: string; normalized_text: string; uncertainties: Array<{ field: string; reason: string }> };
type AiConsent = { granted: boolean; policy_version: string; expires_at: string | null; external_processing_enabled: boolean };
type SpeechConsent = { granted:boolean; policy_version:string; expires_at:string|null; external_processing_enabled:boolean };
type ChatResult = { processing?: ChatProcessing; answer: { answer: string; status: string; language:'en-IN'|'kn-IN'|'hi-IN'; uncertainties: string[]; citations: Array<{ source_id: string; page: number }> }; retrieved_evidence: Array<{ document_id: string; page: number; text: string; source_ids: string[]; review_status: string }>; assistant_message_id:string };
type ChatEntry = { id: string; role: 'user' | 'assistant'; payload: { processing?: ChatResult['processing']; question?: string; answer?: ChatResult['answer']; retrieved_evidence?: ChatResult['retrieved_evidence'] } };

export function Workspace() {
  const [session, setSession] = useState<Session | null>(null);
  const [restoringSession, setRestoringSession] = useState(true);
  const authEpoch = useRef(0);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [patients, setPatients] = useState<Patient[]>([]);
  const [selected, setSelected] = useState('');
  const [documents, setDocuments] = useState<Document[]>([]);
  const [job, setJob] = useState<Job | null>(null);
  const [jobId, setJobId] = useState('');
  const [createAccount, setCreateAccount] = useState(false);
  const [accountRole, setAccountRole] = useState<'patient' | 'clinician'>('patient');
  const [tab, setTab] = useState<'chat' | 'reports' | 'insights' | 'settings' | 'health'>('chat');
  const [creatingRecord, setCreatingRecord] = useState(false);
  const [activeDocument, setActiveDocument] = useState('');
  const [page, setPage] = useState<Page | null>(null);
  const [conversation, setConversation] = useState('');
  const [chatHistory, setChatHistory] = useState<ChatEntry[]>([]);
  const [conversationList, setConversationList] = useState<Array<{id:string;mode:string;created_at:string}>>([]);
  const [chatLoading, setChatLoading] = useState(false);
  const [conversationMode, setConversationMode] = useState<'text'|'voice'>('text');
  const [chatLanguage, setChatLanguage] = useState<'en-IN'|'kn-IN'|'hi-IN'>('en-IN');
  const [speaking, setSpeaking] = useState(false);
  const [speechError, setSpeechError] = useState('');
  const [questionText, setQuestionText] = useState('');
  const [aiConsent, setAiConsent] = useState<AiConsent | null>(null);
  const [sttConsent, setSttConsent] = useState<SpeechConsent | null>(null);
  const [ttsConsent, setTtsConsent] = useState<SpeechConsent | null>(null);
  const [speechAudioUrl, setSpeechAudioUrl] = useState('');
  const [speechProvider, setSpeechProvider] = useState<'mocked'|'sarvam'>('mocked');
  const speechAudio = useRef<HTMLAudioElement>(null);
  const autoPlaySpeech = useRef(false);
  const conversationModeRef = useRef<'text'|'voice'>('text');
  const contextKey = useRef('');
  const chatSubmitting = useRef(false);
  const conversationRequest = useRef(0);
  const speechRequest = useRef(0);
  const reportRequest = useRef(0);
  contextKey.current = `${selected}|${conversation}`;
  const [dashboard, setDashboard] = useState<DashboardData | null>(null);
  const [dashboardLoading, setDashboardLoading] = useState(false);
  const chatScroll = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const container = chatScroll.current;
    if (!container) return;
    const latest = container.querySelector<HTMLElement>('.message:last-child');
    // Scroll only the conversation, leaving page position and keyboard focus alone.
    container.scrollTop = latest && !chatLoading
      ? Math.max(0, latest.offsetTop - 16) : container.scrollHeight;
  }, [chatHistory, chatLoading, tab]);

  function failure(cause: unknown) {
    if (cause instanceof ApiError && cause.code === 'AUTHENTICATION_REQUIRED') {
      authEpoch.current += 1;
      setSession(null); setPatients([]); setDocuments([]); setSelected(''); setJob(null); setJobId('');
    }
    if (cause instanceof ApiError && cause.code === 'CSRF_REJECTED' && session) {
      const epoch = authEpoch.current;
      // Another tab may have signed in as a different account. Keep the view
      // only while the current cookie still belongs to this authenticated user.
      void api<User>('/me').then(active => {
        if (authEpoch.current === epoch && active.id !== session.user.id) {
          authEpoch.current += 1;
          setSession(null); setPatients([]); setDocuments([]); setSelected(''); setJob(null); setJobId('');
          setError('The signed-in account changed in another tab. Refresh to open its workspace.');
        }
      }).catch(error => {
        if (authEpoch.current === epoch && error instanceof ApiError && error.code === 'AUTHENTICATION_REQUIRED') failure(error);
      });
    }
    setError(errorMessage(cause));
  }

  useEffect(() => {
    let cancelled = false;
    const epoch = authEpoch.current;
    async function restore() {
      try {
        const existing = await api<{ csrf_token: string; user: User }>('/auth/session');
        if (cancelled || authEpoch.current !== epoch || !existing?.csrf_token || !existing.user) return;
        const records = await api<{ items: Patient[] }>('/patients');
        if (cancelled || authEpoch.current !== epoch) return;
        setSession({ csrf: existing.csrf_token, user: existing.user });
        setPatients(records.items); setSelected(records.items[0]?.id || '');
      } catch (cause) {
        if (!cancelled && authEpoch.current === epoch &&
          !(cause instanceof ApiError && cause.code === 'AUTHENTICATION_REQUIRED')) {
          setError(errorMessage(cause));
        }
      } finally { if (!cancelled) setRestoringSession(false); }
    }
    void restore();
    return () => { cancelled = true; };
  }, []);

  async function signIn(event: FormEvent<HTMLFormElement>) {
    authEpoch.current += 1;
    event.preventDefault(); setError(''); setBusy(true);
    const form = event.currentTarget;
    const data = new FormData(form);
    const credentials = { login: data.get('login'), password: data.get('password') };
    try {
      if (createAccount) await api('/auth/register', { method: 'POST', body: JSON.stringify({ ...credentials, role: data.get('role') }) });
      const login = await api<{ csrf_token: string }>('/auth/login', { method: 'POST', body: JSON.stringify(credentials) });
      const user = await api<User>('/me');
      setSession({ csrf: login.csrf_token, user });
      form.reset();
      const records = (await api<{ items: Patient[] }>('/patients')).items;
      setPatients(records); setSelected(records[0]?.id || '');
    } catch (cause) { failure(cause); }
    finally { setBusy(false); }
  }

  useEffect(() => {
    reportRequest.current += 1;
    setDocuments([]); setJob(null); setJobId(''); setActiveDocument(''); setPage(null); setConversation(''); setChatHistory([]); setConversationList([]); setAiConsent(null); setSttConsent(null); setTtsConsent(null); setDashboard(null); setDashboardLoading(false);
    if (!selected || !session) return;
    let cancelled = false;
    setDashboardLoading(true);
    api<DashboardData>(`/patients/${selected}/dashboard`)
      .then(result => { if (!cancelled) setDashboard(result); })
      .catch(cause => { if (!cancelled) failure(cause); })
      .finally(() => { if (!cancelled) setDashboardLoading(false); });
    api<{ items: Document[] }>(`/patients/${selected}/documents`)
      .then(result => { if (!cancelled) { setDocuments(result.items); setJobId(result.items.find(item => ['QUEUED','EXTRACTING','UPLOADED'].includes(item.status))?.job_id || ''); } })
      .catch(cause => { if (!cancelled) failure(cause); });
    api<{items:Array<{id:string;mode:string;created_at:string}>}>(`/patients/${selected}/conversations`)
      .then(async result => {
        if (cancelled) return;
        setConversationList(result.items);
        const first = result.items[0];
        if (first) {
          setConversation(first.id);
          const messages = await api<{items:ChatEntry[]}>(`/conversations/${first.id}/messages`);
          if (!cancelled) setChatHistory(messages.items);
        }
      }).catch(cause => { if (!cancelled) failure(cause); });
    api<SpeechConsent>(`/patients/${selected}/consents/sarvam-stt`)
      .then(result => { if (!cancelled) setSttConsent(result); })
      .catch(cause => { if (!cancelled) failure(cause); });
    api<SpeechConsent>(`/patients/${selected}/consents/sarvam-tts`)
      .then(result => { if (!cancelled) setTtsConsent(result); })
      .catch(cause => { if (!cancelled) failure(cause); });
    {
      api<AiConsent>(`/patients/${selected}/consents/groq-chat`)
        .then(result => { if (!cancelled) setAiConsent(result); })
        .catch(cause => { if (!cancelled && !(cause instanceof ApiError && cause.code === 'PATIENT_OWNER_REQUIRED')) failure(cause); });
    }
    return () => { cancelled = true; };
  }, [selected, session]);

  useEffect(() => {
    if (!jobId || !selected || !session) return;
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout>;
    async function poll() {
      try {
        const result = await api<Job>(`/jobs/${jobId}`);
        if (cancelled) return;
        setJob(result);
        if (['REVIEW_REQUIRED','READY','FAILED','DELETED'].includes(result.state)) {
          const reports = await api<{ items: Document[] }>(`/patients/${selected}/documents`);
          if (cancelled) return;
          setDocuments(reports.items);
          const details = await api<DashboardData>(`/patients/${selected}/dashboard`);
          if (!cancelled) setDashboard(details);
        } else timer = setTimeout(() => void poll(), 2500);
      } catch (cause) { if (!cancelled) failure(cause); }
    }
    void poll();
    return () => { cancelled = true; clearTimeout(timer); };
  }, [jobId, selected, session]);

  useEffect(() => () => {
    speechAudio.current?.pause();
    if (speechAudioUrl) URL.revokeObjectURL(speechAudioUrl);
  }, [speechAudioUrl]);

  useEffect(() => {
    if (!speechAudioUrl || !autoPlaySpeech.current) return;
    autoPlaySpeech.current = false;
    const requestId = speechRequest.current;
    void speechAudio.current?.play().catch(() => {
      if (speechRequest.current === requestId) {
        setSpeechError('Your voice reply is ready. Automatic playback was blocked; press Play to listen.');
      }
    });
  }, [speechAudioUrl]);

  async function createPatient(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); if (!session) return;
    const form = event.currentTarget;
    const rawLabel = String(new FormData(form).get('label') ?? '').trim();
    const label = rawLabel.startsWith('SYNTHETIC-') ? rawLabel : `SYNTHETIC-${rawLabel}`;
    if (!/^SYNTHETIC-[A-Za-z0-9 _-]+$/.test(label) || label.length > 60) {
      setError('Use a label starting with SYNTHETIC-, for example SYNTHETIC-DEMO. Only letters, numbers, spaces, underscores and hyphens are allowed (60 characters maximum).');
      return;
    }
    setError(''); setBusy(true);
    try {
      const patient = await api<Patient>('/patients', { method: 'POST', body: JSON.stringify({ label }) }, session.csrf);
      setPatients(current => [...current, patient]); setSelected(patient.id); setCreatingRecord(false); form.reset();
    } catch (cause) { failure(cause); }
    finally { setBusy(false); }
  }

  async function upload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); if (!session || !selected) return;
    setError(''); setBusy(true);
    const form = event.currentTarget;
    const data = new FormData(form);
    data.delete('synthetic');
    try {
      const result = await api<{ job_id: string }>(`/patients/${selected}/documents`, {
        method: 'POST', body: data, headers: { 'Idempotency-Key': crypto.randomUUID() },
      }, session.csrf);
      setJobId(result.job_id);
      setJob(await api<Job>(`/jobs/${result.job_id}`));
      setDocuments((await api<{ items: Document[] }>(`/patients/${selected}/documents`)).items);
      form.reset();
    } catch (cause) { failure(cause); }
    finally { setBusy(false); }
  }

  async function refresh() {
    if (!jobId) return;
    setError(''); setBusy(true);
    try {
      setJob(await api<Job>(`/jobs/${jobId}`));
      setDocuments((await api<{ items: Document[] }>(`/patients/${selected}/documents`)).items);
    }
    catch (cause) { failure(cause); }
    finally { setBusy(false); }
  }

  async function openReport(documentId: string, pageNumber = 1) {
    const requestId = ++reportRequest.current;
    setTab('reports'); setError(''); setPage(null); setActiveDocument(documentId);
    try {
      const result = await api<Page>(`/documents/${documentId}/pages/${pageNumber}`);
      if (requestId === reportRequest.current) setPage(result);
    }
    catch (cause) { if (requestId === reportRequest.current) failure(cause); }
  }

  async function askQuestion(question: string, language: 'en-IN'|'kn-IN'|'hi-IN') {
    if (!session || !selected || !question.trim() || chatSubmitting.current) return;
    chatSubmitting.current = true;
    const patientId = selected;
    const startingConversation = conversation;
    const startingContext = `${patientId}|${startingConversation}`;
    const requestId = ++conversationRequest.current;
    speechRequest.current += 1;
    stopSpeech(); setSpeechAudioUrl('');
    setError(''); setSpeechError(''); setChatLoading(true);
    try {
      let id = conversation;
      if (!id) {
        const created = await api<{ id: string }>(`/patients/${selected}/conversations`, {
          method: 'POST', body: JSON.stringify({ mode: session.user.role === 'clinician' ? 'doctor' : 'patient' }),
        }, session.csrf);
        if (conversationRequest.current !== requestId || contextKey.current !== startingContext) return;
        id = created.id; setConversation(id); contextKey.current = `${selected}|${id}`;
        setConversationList(current => [{id,mode:session.user.role === 'clinician' ? 'doctor' : 'patient',created_at:new Date().toISOString()},...current]);
      }
      const result = await api<ChatResult>(`/conversations/${id}/messages`, {
        method: 'POST', body: JSON.stringify({ question: question.trim(), language, mode: session.user.role === 'clinician' ? 'doctor' : 'patient' }),
      }, session.csrf);
      if (conversationRequest.current !== requestId || contextKey.current !== `${patientId}|${id}`) return;
      setChatHistory(current => [...current,
        {id:crypto.randomUUID(),role:'user',payload:{question:question.trim()}},
        {id:result.assistant_message_id,role:'assistant',payload:{answer:result.answer,retrieved_evidence:result.retrieved_evidence,processing:result.processing}},
      ]);
      setQuestionText('');
      if (conversationModeRef.current === 'voice') await synthesizeAnswer(result.assistant_message_id, result.answer.language, id, false, true);
    } catch (cause) { failure(cause); }
    finally { chatSubmitting.current = false; setChatLoading(false); }
  }

  async function ask(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    await askQuestion(questionText, chatLanguage);
  }

  async function openConversation(id: string) {
    const patientId = selected;
    const requestId = ++conversationRequest.current;
    speechRequest.current += 1;
    contextKey.current = `${patientId}|${id}`;
    stopSpeech(); setSpeechAudioUrl(''); setSpeechError('');
    setChatLoading(true); setError('');
    try {
      const result = await api<{items:ChatEntry[]}>(`/conversations/${id}/messages`);
      if (conversationRequest.current !== requestId || selected !== patientId) return;
      setConversation(id); setChatHistory(result.items);
    } catch (cause) { failure(cause); }
    finally { setChatLoading(false); }
  }

  function newConversation() { conversationRequest.current += 1; speechRequest.current += 1; contextKey.current = `${selected}|`; stopSpeech(); setSpeechAudioUrl(''); setSpeechError(''); setConversation(''); setChatHistory([]); }

  async function transcribeAudio(audio: Blob, language:'en-IN'|'kn-IN'|'hi-IN', signal: AbortSignal) {
    if (!session || !selected) throw new Error('No active session');
    const body = new FormData();
    body.append('audio', audio, 'recording.wav');
    return await api<{transcript:string;status:'transcribed'|'mocked'}>(
      `/patients/${selected}/voice/transcribe?language=${encodeURIComponent(language)}`,
      { method:'POST', body, signal }, session.csrf,
    );
  }

  async function synthesizeAnswer(messageId: string, language:'en-IN'|'kn-IN'|'hi-IN', conversationId = conversation, reportError = true, autoPlay = false) {
    if (!session || !selected || !conversationId) return;
    const patientId = selected;
    const requestedContext = `${patientId}|${conversationId}`;
    const requestId = ++speechRequest.current;
    stopSpeech();
    setSpeechError('');
    try {
      const response = await fetch(`/api/v1/patients/${patientId}/voice/synthesize`, {
        method:'POST', credentials:'same-origin', cache:'no-store',
        headers:{'Content-Type':'application/json','X-CSRF-Token':session.csrf},
        body:JSON.stringify({conversation_id:conversationId,message_id:messageId,language}),
      });
      if (!response.ok) {
        let code='REQUEST_REJECTED';
        try { code=(await response.json()).error.code; } catch { /* Keep sanitized fallback. */ }
        throw new ApiError(code);
      }
      const audioUrl = URL.createObjectURL(await response.blob());
      if (contextKey.current !== requestedContext || speechRequest.current !== requestId) { URL.revokeObjectURL(audioUrl); return; }
      autoPlaySpeech.current = autoPlay;
      setSpeechAudioUrl(audioUrl);
      setSpeechProvider(response.headers?.get('X-Speech-Mode') === 'sarvam' ? 'sarvam' : 'mocked');
    } catch (cause) {
      if (contextKey.current !== requestedContext || speechRequest.current !== requestId) return;
      setSpeechError('Speech generation failed. The validated text and citations remain available; retry or continue in text mode.');
      if (reportError) failure(cause);
    }
  }

  function playSpeech(restart = false) {
    const player = speechAudio.current;
    if (!player) return;
    if (restart) player.currentTime = 0;
    void player.play().catch(() => setSpeechError('Audio playback is unavailable in this browser. The answer text and citations remain available.'));
  }

  function stopSpeech() {
    autoPlaySpeech.current = false;
    const player = speechAudio.current;
    if (player) { player.pause(); player.currentTime = 0; }
    setSpeaking(false);
  }

  async function updateSpeechConsent(kind:'stt'|'tts', grant:boolean) {
    if (!session || !selected) return;
    const state=kind==='stt'?sttConsent:ttsConsent;
    if (!state) return;
    setBusy(true); setError('');
    try {
      const path=`/patients/${selected}/consents/sarvam-${kind}`;
      if (grant) {
        const result=await api<SpeechConsent>(path,{method:'POST',body:JSON.stringify({accepted:true,policy_version:state.policy_version})},session.csrf);
        kind==='stt'?setSttConsent(result):setTtsConsent(result);
      } else {
        await api<void>(path,{method:'DELETE'},session.csrf);
        const result={...state,granted:false,expires_at:null};
        kind==='stt'?setSttConsent(result):setTtsConsent(result);
      }
    } catch (cause) { failure(cause); }
    finally { setBusy(false); }
  }

  async function updateAiConsent(grant: boolean) {
    if (!session || !selected || !aiConsent) return;
    setError(''); setBusy(true);
    try {
      const result = grant
        ? await api<AiConsent>(`/patients/${selected}/consents/groq-chat`, {
          method: 'POST', body: JSON.stringify({ accepted: true, policy_version: aiConsent.policy_version }),
        }, session.csrf)
        : (await api<void>(`/patients/${selected}/consents/groq-chat`, { method: 'DELETE' }, session.csrf),
          { ...aiConsent, granted: false, expires_at: null });
      setAiConsent(result);
    } catch (cause) { failure(cause); }
    finally { setBusy(false); }
  }

  const externalConfigured = Boolean(aiConsent?.external_processing_enabled || sttConsent?.external_processing_enabled || ttsConsent?.external_processing_enabled);
  const record = patients.find(item => item.id === selected);
  const statusLabel = (value: string) => ({ QUEUED: 'Waiting to process', EXTRACTING: 'Reading report', REVIEW_REQUIRED: 'Needs review', READY: 'Ready', FAILED: 'Processing failed', UPLOADED: 'Uploaded' }[value] || value.replaceAll('_', ' ').toLowerCase());
  const recordForm = <form onSubmit={createPatient} className="record-form">
    <label>Record label<input name="label" required maxLength={50} defaultValue="Demo" placeholder="e.g. Demo or Sample A" aria-describedby="record-label-help"/></label>
    <p id="record-label-help" className="muted">We add the SYNTHETIC- prefix automatically. Use a fictional label.</p>
    <button disabled={busy} className="primary"><Icon name="plus" size={17}/>Create synthetic patient</button>
  </form>;
  const uploadForm = <form onSubmit={upload} className="upload-form">
    <label className="upload-drop"><span className="upload-symbol"><Icon name="upload" size={24}/></span><strong>Add a report</strong><span>PDF, PNG or JPG · up to 20 MB</span><input type="file" name="file" accept=".pdf,.png,.jpg,.jpeg" required aria-label="Synthetic report · PDF, PNG or JPEG · up to 20 MB and 50 pages"/></label>
    <label className="checkbox-label"><input type="checkbox" name="synthetic" required/>This file contains synthetic data only</label>
    <button className="primary" disabled={busy}>{busy ? 'Please wait…' : 'Upload synthetic report'}</button>
  </form>;
  const logout = async () => {
    setBusy(true); setError('');
    try { await api('/auth/logout', { method: 'POST' }, session?.csrf); authEpoch.current += 1; setSession(null); setPatients([]); setDocuments([]); setSelected(''); setJob(null); setJobId(''); }
    catch (cause) { failure(cause); } finally { setBusy(false); }
  };

  if (restoringSession) return <section className="onboarding-card" role="status">Restoring your workspace…</section>;

  if (!session) return <div className="welcome-layout">
    <section className="welcome-story"><span className="eyebrow">A LITTLE MORE CLARITY</span><h1>Your reports.<br/>A clearer picture.</h1><p>A quiet space to keep reports together, find the original details, and ask questions with the source in view.</p><div className="welcome-preview"><div className="preview-icon"><Icon name="file" size={26}/></div><div><strong>Every detail has a source.</strong><p>Your reports stay connected to their original pages.</p></div><span className="preview-check"><Icon name="check"/></span></div><div className="welcome-steps"><span><b>01</b>Add a report</span><span><b>02</b>Find the details</span><span><b>03</b>Ask a question</span></div><div className="privacy-note"><Icon name="shield"/><p>Local prototype · synthetic records only<br/><span>Provider processing requires operator approval and separate record consent.</span></p></div></section>
    <section className="auth-card" aria-labelledby="workspace-title"><span className="eyebrow">YOUR WORKSPACE</span><h2 id="workspace-title">{createAccount ? 'Let’s get started' : 'Welcome back'}</h2><p className="muted">{createAccount ? 'Create an account to try the synthetic demo.' : 'Sign in to your reports and conversations.'}</p>{error && <p role="alert" className="error-banner">{error}</p>}<form onSubmit={signIn} className="auth-form">
      <label>Login<input name="login" autoComplete="username" required maxLength={120} placeholder="Your username"/></label>
      <label>Password<input name="password" type="password" autoComplete={createAccount ? 'new-password' : 'current-password'} required minLength={12} maxLength={128} placeholder="At least 12 characters"/></label>
      <label className="checkbox-label"><input type="checkbox" checked={createAccount} onChange={e => setCreateAccount(e.target.checked)}/>Create a synthetic account</label>
      {createAccount && <label>Role<select name="role" aria-label="Role" value={accountRole} onChange={event => setAccountRole(event.target.value as 'patient'|'clinician')}><option value="patient">Patient</option><option value="clinician">Clinician</option></select><span className="field-hint">Both roles can create their own synthetic demo records.</span></label>}
      <button className="primary" disabled={busy}>{busy ? 'Please wait…' : createAccount ? 'Create account and sign in' : 'Sign in'}<Icon name="arrow" size={17} style={{ transform: 'rotate(90deg)' }}/></button>
    </form><p className="auth-footnote">Your session stays in this browser. External processing requires approval and your record-specific consent.</p></section>
  </div>;

  return <div className="workspace-shell">
    <aside className="workspace-sidebar"><div className="sidebar-caption">WORKSPACE</div><label className="record-select">Patient record<select disabled={busy} value={selected} onChange={e => { conversationRequest.current++; speechRequest.current++; stopSpeech(); contextKey.current = `${e.target.value}|`; setSpeechAudioUrl(''); setSelected(e.target.value); setError(''); }}><option value="">Select a record</option>{patients.map(patient => <option key={patient.id} value={patient.id}>{patient.label}</option>)}</select></label>
      {<button className="new-record" onClick={() => setCreatingRecord(!creatingRecord)}><Icon name="plus" size={16}/>New record</button>}
      <nav className="main-nav" aria-label="Workspace navigation">{([['chat','chat','Conversation'],['reports','file','Reports'],['insights','chart','Overview'],['health','globe','Health information'],['settings','settings','Privacy & settings']] as const).map(([id, icon, label]) => <button key={id} aria-current={tab === id ? 'page' : undefined} onClick={() => setTab(id)}><Icon name={icon}/>{label}{id === 'reports' && <span className="nav-count">{documents.length}</span>}</button>)}</nav>
      <div className="sidebar-note"><Icon name="shield" size={18}/><strong>Local & private</strong><p>Synthetic demo. Your original pages stay available for review. External processing requires approval and consent.</p></div>
      <div className="sidebar-account"><span className="avatar">{session.user.role === 'patient' ? 'P' : 'D'}</span><div><strong>{session.user.role === 'patient' ? 'Patient workspace' : 'Clinician workspace'}</strong><span>Signed in as {session.user.role}.</span></div><button className="icon-button" aria-label="Sign out" disabled={busy} onClick={() => void logout()}><Icon name="logout" size={18}/></button></div>
    </aside>
    <section className="workspace-main">
      <header className="workspace-heading"><div><span className="eyebrow">{record?.label || 'LET’S BEGIN'}</span><h1>{tab === 'chat' ? 'A conversation with your reports.' : tab === 'health' ? 'Explore health information.' : tab === 'reports' ? 'Your report library.' : tab === 'insights' ? 'The details, together.' : 'You’re in control.'}</h1></div><span className="local-badge"><i/>Local demo</span></header>
      {error && <div role="alert" className="error-banner">{error}<button className="icon-button" aria-label="Dismiss error" onClick={() => setError('')}><Icon name="close" size={16}/></button></div>}
      {creatingRecord && <section className="new-record-panel"><div className="section-heading"><h2>Create a synthetic patient record</h2><button className="icon-button" aria-label="Cancel record creation" onClick={() => setCreatingRecord(false)}><Icon name="close"/></button></div>{recordForm}</section>}
      {!selected ? <section className="onboarding-card"><span className="onboarding-icon"><Icon name="file" size={32}/></span><h2>Start with a demo record</h2><p className="muted">Give your fictional record a label, then add a report. Everything stays in this workspace.</p>{session.user.role === 'clinician' && <p className="muted">You can create your own synthetic demo records. Access to another patient?s records still requires clinician verification and permission.</p>}{!creatingRecord && recordForm}</section> : <>
        {tab === 'chat' && <div className="conversation-layout"><section className="conversation-card" aria-label="Report questions"><div className="conversation-top"><div><span className="chat-dot"/>Report conversation</div><button className="text-button" onClick={newConversation} disabled={chatLoading}><Icon name="plus" size={15}/>New chat</button></div>
          {conversationList.length > 0 && <label className="history-select">Conversation history<select disabled={chatLoading} value={conversation} onChange={e => e.target.value ? void openConversation(e.target.value) : newConversation()}><option value="">New conversation</option>{conversationList.map(item => <option key={item.id} value={item.id}>{new Date(item.created_at).toLocaleString()}</option>)}</select></label>}
          <div className="chat-scroll" ref={chatScroll} aria-live="polite">{chatHistory.length === 0 ? <div className="chat-welcome"><span className="assistant-mark"><Icon name="spark" size={30}/></span><h2>Let’s look at your report.</h2><p>Ask about a value, find a detail, or read the original text.<br/>Matching excerpts stay linked to the source page.</p><div className="suggestion-grid">{['What does my report say about glucose?','Find the hemoglobin result','Show the creatinine measurement'].map(question => <button key={question} onClick={() => setQuestionText(question)}><Icon name="chat" size={16}/>{question}<span>↗</span></button>)}</div></div> : <ol aria-label="Conversation messages" className="message-list">{chatHistory.map(entry => <li key={entry.id} className={`message ${entry.role}`}><span className="message-avatar">{entry.role === 'user' ? 'Y' : <Icon name="spark" size={16}/>}</span><div className="message-body"><strong>{entry.role === 'user' ? 'You' : 'ClearReport'}</strong><p className="message-text">{entry.role === 'user' ? entry.payload.question : entry.payload.answer?.answer}</p>{entry.role === 'assistant' && <><p className={entry.payload.processing?.status.startsWith("provider_") ? "provider-warning" : "muted"}>{chatStatus(entry.payload.processing)}</p><span className="review-tag">{entry.payload.answer?.status === 'unsupported_request' ? 'Medical decision · speak with a clinician' : entry.payload.retrieved_evidence?.length ? 'Original excerpts · needs review' : 'No matching evidence'}</span>{entry.payload.retrieved_evidence?.map((item,i) => <blockquote key={i}><span>REPORT EXCERPT · PAGE {item.page}</span><p>{item.text}</p><button className="citation-button" onClick={() => void openReport(item.document_id,item.page)}><Icon name="file" size={14}/>View cited page {item.page}</button></blockquote>)}{entry.payload.answer?.citations.filter(citation => !entry.payload.retrieved_evidence?.some(item => item.page === citation.page && item.source_ids.includes(citation.source_id))).map((citation,i) => <p key={i} className="muted">Citation source unavailable · page {citation.page}</p>)}{entry.payload.answer?.uncertainties?.length ? <details className="answer-notes"><summary>Response limitations</summary>{entry.payload.answer.uncertainties.map((item,i) => <p key={i}>{item}</p>)}</details> : null}<button className="text-button" disabled={chatLoading} onClick={() => entry.payload.answer?.language && void synthesizeAnswer(entry.id,entry.payload.answer.language)}><Icon name="voice" size={14}/>Prepare answer audio</button></>}</div></li>)}</ol>}{chatLoading && <p role="status" className="thinking-indicator"><span/>Checking your report sources…</p>}</div>
          <div className="composer-area"><div className="composer-options"><div className="mode-switch" role="group" aria-label="Conversation input mode"><button aria-pressed={conversationMode === 'text'} onClick={() => { speechRequest.current++; conversationModeRef.current = 'text'; stopSpeech(); setConversationMode('text'); }}>Text conversation</button><button aria-pressed={conversationMode === 'voice'} onClick={() => { speechRequest.current++; conversationModeRef.current = 'voice'; stopSpeech(); setConversationMode('voice'); }}><Icon name="voice" size={14}/>Voice conversation</button></div><label className="language-select"><span className="sr-only">Answer language</span><select value={chatLanguage} onChange={e => setChatLanguage(e.target.value as typeof chatLanguage)}><option value="en-IN">English</option><option value="kn-IN">ಕನ್ನಡ</option><option value="hi-IN">हिन्दी</option></select></label></div>
          {conversationMode === 'text' ? <form onSubmit={ask} className="chat-composer"><label className="sr-only" htmlFor="question">Question</label><textarea id="question" name="question" placeholder="Ask a question about your report…" value={questionText} onChange={e => setQuestionText(e.target.value)} required maxLength={2000} rows={2}/><button className="send-button" disabled={chatLoading || busy || !questionText.trim()} aria-label="Ask about reports"><Icon name="arrow"/></button></form> : <VoiceInput key={selected} onUseTranscript={(value, language) => askQuestion(value,language)} onTranscribe={transcribeAudio} externalEnabled={sttConsent?.external_processing_enabled ?? false} consentGranted={sttConsent?.granted ?? false} thinking={chatLoading} speaking={speaking}/>}
          <p className="composer-note">{aiConsent?.external_processing_enabled ? (aiConsent.granted ? 'Groq is enabled for this record. Unsupported answers are rejected; local lookup remains the fallback.' : 'External AI is ready. Grant this record’s Groq consent in Privacy & settings to use it.') : 'Local report lookup. External AI is disabled.'}</p>
          {((aiConsent?.external_processing_enabled && !aiConsent.granted) || (conversationMode === 'voice' && ((sttConsent?.external_processing_enabled && !sttConsent.granted) || (ttsConsent?.external_processing_enabled && !ttsConsent.granted)))) && <button className="text-button" type="button" onClick={() => setTab('settings')}>Review AI and speech consent</button>}
          {speechError && <p role="alert" className="error-banner">{speechError}<button className="text-button" onClick={() => { const last = [...chatHistory].reverse().find(item => item.role === 'assistant'); if (last?.payload.answer) void synthesizeAnswer(last.id,last.payload.answer.language); }}>Retry speech</button></p>}
          {speechAudioUrl && <div className="speech-player" aria-label="Synthesized assistant audio"><span>{speechProvider === 'sarvam' ? 'Sarvam voice reply' : 'Mock audio · silent test clip'}</span><audio ref={speechAudio} src={speechAudioUrl} controls onPlay={() => setSpeaking(true)} onPause={() => setSpeaking(false)} onEnded={() => setSpeaking(false)} onError={() => setSpeechError('Audio playback failed. Continue with the text response.')}/><div><button className="text-button" disabled={speaking} onClick={() => playSpeech()}>Play</button><button className="text-button" disabled={!speaking} onClick={() => speechAudio.current?.pause()}>Pause</button><button className="text-button" onClick={stopSpeech}>Stop</button><button className="text-button" disabled={speaking} onClick={() => playSpeech(true)}>Replay</button></div></div>}
          </div></section><aside className="report-rail"><div className="section-heading"><h2>Your sources</h2><span className="count-badge">{documents.length}</span></div>{uploadForm}{documents.length ? <div className="rail-documents">{documents.map((document,index) => <button className="rail-document" key={document.id} onClick={() => void openReport(document.id)}><span className="file-icon"><Icon name="file"/></span><span><strong>Report {index+1}</strong><small>{document.page_count} pages · {statusLabel(document.status)}</small></span></button>)}</div> : <p className="rail-empty">No reports yet. Add your first synthetic report to get started.</p>}<div className="source-note"><Icon name="shield" size={16}/><p>Excerpts are unreviewed report text. Always check the original before relying on a value.</p></div></aside></div>}
        {job && <div role="status" className="processing-banner"><Icon name="file" size={18}/><span><strong>{statusLabel(job.state)}</strong>{job.delivery_pending && ' · Waiting for the local worker.'}{job.error_code === 'VISION_PROVIDER_UNAVAILABLE' && ' · Scanned-page OCR is unavailable; use a PDF with selectable text.'}{job.error_code === 'HUMAN_REVIEW_REQUIRED' && ' · Text is available for source review.'}</span><button className="text-button" disabled={busy} onClick={() => void refresh()}>Refresh processing status</button></div>}
        {tab === 'reports' && <section className="reports-page"><div className="report-library"><div><h2>Report library <span className="count-badge">{documents.length}</span></h2><p className="muted">Open a report to inspect the original page and extracted text.</p></div>{documents.map((document,index) => <article key={document.id} className="library-row"><span className="file-icon"><Icon name="file"/></span><div><strong>Report {index+1}</strong><p>{document.page_count} page(s) · {statusLabel(document.status)}</p></div><button className="secondary" onClick={() => void openReport(document.id)}>Review report {index+1}</button><a className="text-button" href={`/api/v1/documents/${document.id}/file`}>Download original report {index+1}</a></article>)}{!documents.length && <p className="empty-note">No reports uploaded.</p>}{uploadForm}</div>{activeDocument && <section className="source-viewer" aria-label="Authorized report source viewer"><div className="section-heading"><h2>Source page {page?.page_number ?? 1}</h2><button className="icon-button" aria-label="Close report" onClick={() => { setActiveDocument(''); setPage(null); }}><Icon name="close"/></button></div>{!page ? <p className="empty-note">{error ? 'The page is unavailable. Check the processing status above.' : 'Loading source page…'}</p> : <><div className="source-toolbar"><span className="review-tag">{page.review_status.replaceAll('_',' ')}</span><span>Extracted using {page.extraction_method.replaceAll('_',' ')}</span><div className="page-controls"><button className="secondary" disabled={page.page_number <= 1} onClick={() => void openReport(activeDocument,page.page_number-1)}>Previous page</button><button className="secondary" disabled={page.page_number >= (documents.find(item => item.id === activeDocument)?.page_count || 1)} onClick={() => void openReport(activeDocument,page.page_number+1)}>Next page</button></div></div>{page.uncertainties.length > 0 && <div className="warning-banner" role="status"><strong>Extraction warnings</strong>{page.uncertainties.map((item,index) => <p key={index}>{item.field}: {item.reason}</p>)}</div>}<div className="source-columns"><figure><figcaption>Original report page</figcaption><img src={`/api/v1/documents/${activeDocument}/pages/${page.page_number}/image`} alt={`Original report page ${page.page_number}`}/></figure><section aria-label="Extracted information"><h3>Extracted information</h3><pre>{page.normalized_text || 'No readable text extracted from this page.'}</pre></section></div></>}</section>}</section>}
        {tab === 'insights' && <Dashboard data={dashboard} loading={dashboardLoading} role={session.user.role} onOpenSource={(documentId,pageNumber) => void openReport(documentId,pageNumber)}/>}
        {tab === 'health' && <HealthInformation key={selected} patientId={selected} csrf={session.csrf} onAuthError={failure}/>}
        {tab === 'settings' && <section className="settings-page"><h2>Privacy & processing</h2><div className="settings-notice"><Icon name="shield" size={28}/><div><strong>{externalConfigured ? 'Approved external processing is configured' : 'External processing is disabled'}</strong><p>Only synthetic data belongs in this prototype. Giving consent here does not enable a provider.</p></div></div>{aiConsent && <article className="settings-row"><div><h3>Report Q&A · Groq</h3><p>Questions and relevant excerpts would be sent to Groq only after operator approval and active consent. Consent expires after 90 days.</p><a href="https://console.groq.com/docs/your-data" target="_blank" rel="noreferrer">Provider data controls ↗</a><p>Consent: {aiConsent.granted ? 'Granted' : 'Not granted'}</p></div><button className="secondary" disabled={busy} onClick={() => void updateAiConsent(!aiConsent.granted)}>{aiConsent.granted ? 'Revoke external AI consent' : 'Consent to optional Groq report Q&A'}</button></article>}{([['stt',sttConsent,'Speech recognition'],['tts',ttsConsent,'Speech playback']] as const).map(([kind,state,title]) => state && <article key={kind} className="settings-row"><div><h3>{title} · Sarvam</h3><p>{state.external_processing_enabled ? (kind === 'stt' ? 'Audio is sent to Sarvam only with separate consent. Review and confirm the transcript before sending.' : 'Only a stored, validated assistant response can be sent to Sarvam for speech.') : (kind === 'stt' ? 'Mock recognition does not transcribe. Review and confirm a typed transcript before sending.' : 'Mock playback uses silent audio. Live synthesis requires a validated, authorized response.')}</p><p>Consent: {state.granted ? 'Granted' : 'Not granted'}</p></div>{aiConsent && <button className="secondary" disabled={busy} onClick={() => void updateSpeechConsent(kind,!state.granted)}>{state.granted ? `Revoke Sarvam ${kind.toUpperCase()} consent` : `Consent to Sarvam ${kind.toUpperCase()}`}</button>}</article>)}</section>}
      </>}
    </section>
  </div>;
}
