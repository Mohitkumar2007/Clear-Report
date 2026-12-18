import { useEffect, useRef, useState } from 'react';
import { api, ApiError, errorMessage } from './api';
import { Icon } from './Icon';

type Source = { id:string; title:string; url:string; publisher:string; snapshot_date:string };
type Topic = Source & { question:string };
type Consent = { granted:boolean; policy_version:string; can_manage:boolean; external_processing_enabled:boolean };
type Library = { topics:Topic[]; consent:Consent; attribution:string; sources_current:boolean };
type Explanation = {
  kind:'general_health'; topic_id:string; question:string; processing:'groq'|'local_sources'|'provider_fallback';
  source:Source; paragraphs:Array<{text:string; passage_id:number}>; notice:string;
};

export function HealthInformation({patientId, csrf, onAuthError}: {
  patientId:string; csrf:string; onAuthError:(error:unknown)=>void;
}) {
  const [library,setLibrary] = useState<Library|null>(null);
  const [topicId,setTopicId] = useState('glucose');
  const [search,setSearch] = useState('');
  const [answer,setAnswer] = useState<Explanation|null>(null);
  const [error,setError] = useState('');
  const [busy,setBusy] = useState(false);
  const [consentBusy,setConsentBusy] = useState(false);
  const [loading,setLoading] = useState(true);
  const [reload,setReload] = useState(0);
  const pending = useRef<AbortController|null>(null);
  const mounted = useRef(true);
  const consentPending = useRef(false);
  const endpoint = `/patients/${patientId}/health-information`;

  useEffect(() => {
    mounted.current = true;
    const controller = new AbortController();
    setLoading(true);
    void api<Library>(endpoint,{signal:controller.signal}).then(data => {
      if (!controller.signal.aborted) { setLibrary(data); setError(''); }
    }).catch(cause => {
      if (!controller.signal.aborted) fail(cause);
    }).finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => { mounted.current=false; controller.abort(); pending.current?.abort(); };
    // Parent keys this component by patient ID; request cancellation also covers navigation.
  }, [endpoint,reload]);

  function fail(cause:unknown) {
    setError(errorMessage(cause));
    if (cause instanceof ApiError && ['AUTHENTICATION_REQUIRED','NOT_FOUND'].includes(cause.code)) {
      setAnswer(null); setLibrary(null); onAuthError(cause);
    }
    if (cause instanceof ApiError && cause.code === 'EXTERNAL_CONSENT_REQUIRED') {
      setError('General-health consent is missing, expired or revoked. Review the separate consent option above.');
      setAnswer(null); setLibrary(current=>current ? {...current,consent:{...current.consent,granted:false}} : null);
    }
  }

  function cancel() {
    pending.current?.abort(); pending.current=null; setBusy(false);
  }

  async function explain() {
    if (pending.current || !library) return;
    const controller=new AbortController(); pending.current=controller;
    setBusy(true); setError(''); setAnswer(null);
    try {
      const result=await api<Explanation>(endpoint,{
        method:'POST',body:JSON.stringify({topic_id:topicId}),signal:controller.signal,
      },csrf);
      if (mounted.current && !controller.signal.aborted) setAnswer(result);
    } catch(cause) {
      if (mounted.current && !controller.signal.aborted) fail(cause);
    } finally {
      if (mounted.current && pending.current === controller) { pending.current=null; setBusy(false); }
    }
  }

  async function consent(grant:boolean) {
    if (!library || consentPending.current) return;
    consentPending.current=true; cancel(); setAnswer(null); setConsentBusy(true); setError('');
    try {
      const result=await api<Consent|undefined>(`${endpoint}/consent`,{
        method:grant?'POST':'DELETE',
        ...(grant?{body:JSON.stringify({accepted:true,policy_version:library.consent.policy_version})}:{}),
      },csrf);
      if (mounted.current) setLibrary(current=>current ? {...current,consent:result || {...current.consent,granted:false}} : null);
    } catch(cause) { if(mounted.current) fail(cause); }
    finally { consentPending.current=false; if(mounted.current) setConsentBusy(false); }
  }

  const topics=library?.topics.filter(item=>`${item.title} ${item.question}`.toLowerCase().includes(search.toLowerCase())) || [];
  const topic=library?.topics.find(item=>item.id===topicId);
  const live=library?.consent.external_processing_enabled;
  return <section className="health-library" aria-label="General health information">
    <header className="health-intro"><span className="health-symbol"><Icon name="globe" size={28}/></span><div>
      <span className="eyebrow">PUBLIC HEALTH LIBRARY</span><h2>Understand the terms behind your tests.</h2>
      <p>Explore six introductory topics from MedlinePlus. Groq selects source passages for a short explanation. Your uploaded reports and conversation history are not included.</p>
    </div></header>
    {error && <div className="error-banner" role="alert">{error}<button className="text-button" onClick={()=>setReload(value=>value+1)}>Refresh library</button></div>}
    {loading && <p role="status">Loading public health topics…</p>}
    {library && <>
      <div className="health-consent"><div><strong>{live?'Optional Groq explanations':'Public sources · local mode'}</strong>
        <p>{live?'Only the selected public topic and its passages are sent to Groq. Separate consent lasts up to 90 days and can be revoked here.':'Groq is disabled for this feature. You can still read the attributed public passages.'}</p>
        {library.consent.granted && <span className="muted">General-health consent granted for this record.</span>}
        {!library.consent.can_manage && !library.consent.granted && <p>The record owner must grant this separate consent.</p>}
      </div>{library.consent.can_manage && (live || library.consent.granted) && <button className="secondary" disabled={consentBusy} onClick={()=>void consent(!library.consent.granted)}>{library.consent.granted?'Revoke general-health consent':'Consent to Groq general health'}</button>}</div>
      {!library.sources_current && <p role="alert" className="error-banner">These source snapshots need refreshing before explanations can be prepared. Open the original source links below.</p>}
      <div className="health-columns"><aside className="health-topics"><label>Search health topics<input value={search} onChange={event=>setSearch(event.target.value)} placeholder="Try glucose, kidney or cholesterol"/></label>
        <div className="health-topic-list">{topics.map(item=><button className="health-topic" aria-pressed={topicId===item.id} key={item.id} onClick={()=>{cancel();setTopicId(item.id);setAnswer(null);setError('');}}><Icon name="file" size={17}/><span>{item.title}</span><span aria-hidden="true">↗</span></button>)}</div>
        {!topics.length && <p className="muted">No matching topic in this starter library. Try another search.</p>}
        <p className="muted">English source excerpts. This is a curated library, not a live worldwide records search.</p>
      </aside><article className="health-explanation" aria-live="polite">
        <span className="review-tag">General education · separate from your report</span>
        <h3>{topic?.question}</h3>
        <button disabled={busy || consentBusy || !library.sources_current || Boolean(live && !library.consent.granted)} onClick={()=>void explain()}><Icon name="spark" size={17}/>{busy?'Preparing explanation…':live?'Explain with Groq':'Read public explanation'}</button>
        {busy && <button className="text-button" onClick={cancel}>Cancel explanation</button>}
        {answer && <div className="health-answer">
          <p className={answer.processing==='provider_fallback'?'provider-warning':'muted'}>{answer.processing==='groq'?'Source-based explanation selected by Groq':answer.processing==='provider_fallback'?'Groq was unavailable or its selection was rejected. Showing local source passages.':'Public-source explanation · no external AI request'}</p>
          {answer.paragraphs.map(paragraph=><blockquote key={paragraph.passage_id}><p>{paragraph.text}</p><a href={answer.source.url} target="_blank" rel="noopener noreferrer">MedlinePlus · source passage {paragraph.passage_id+1} ↗</a></blockquote>)}
          <p className="health-notice">{answer.notice}</p>
        </div>}
        {topic && <footer className="health-source"><a href={topic.url} target="_blank" rel="noopener noreferrer">Open original MedlinePlus article ↗</a><p>{library.attribution}</p><p>Source snapshot: {topic.snapshot_date} · US source · English</p><p>These excerpts have not undergone independent clinical review by ClearReport.</p></footer>}
      </article></div>
    </>}
  </section>;
}
