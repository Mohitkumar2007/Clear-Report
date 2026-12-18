import { useEffect, useRef, useState } from 'react';
import { convertBrowserAudioToWav } from './audio';

const MAX_RECORDING_MS = 30_000;

type Props = {
  onUseTranscript: (value: string, language: 'en-IN' | 'kn-IN' | 'hi-IN') => Promise<void> | void;
  onTranscribe: (audio: Blob, language: 'en-IN' | 'kn-IN' | 'hi-IN', signal: AbortSignal) => Promise<{ transcript:string; status:'transcribed'|'mocked' }>;
  externalEnabled: boolean;
  consentGranted: boolean;
  thinking?: boolean;
  speaking?: boolean;
};

/** Consent-gated short capture; provider submission is explicit and backend-mediated. */
export function VoiceInput({ onUseTranscript, onTranscribe, externalEnabled, consentGranted, thinking = false, speaking = false }: Props) {
  const [recording, setRecording] = useState(false);
  const [status, setStatus] = useState('Microphone is off. Audio is not uploaded.');
  const [transcript, setTranscript] = useState('');
  const [previewUrl, setPreviewUrl] = useState('');
  const [audioBlob, setAudioBlob] = useState<Blob | null>(null);
  const [language, setLanguage] = useState<'en-IN'|'kn-IN'|'hi-IN'>('en-IN');
  const [transcribing, setTranscribing] = useState(false);
  const recorder = useRef<MediaRecorder | null>(null);
  const stream = useRef<MediaStream | null>(null);
  const chunks = useRef<Blob[]>([]);
  const stopTimer = useRef<number | null>(null);
  const transcription = useRef<AbortController | null>(null);
  const mounted = useRef(true);
  const previewUrlRef = useRef('');

  function clearPreview() {
    if (previewUrlRef.current) URL.revokeObjectURL(previewUrlRef.current);
    previewUrlRef.current = '';
    setPreviewUrl('');
  }

  function release() {
    stream.current?.getTracks().forEach(track => track.stop());
    stream.current = null;
    recorder.current = null;
    setRecording(false);
    if (stopTimer.current !== null) window.clearTimeout(stopTimer.current);
    stopTimer.current = null;
  }

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      transcription.current?.abort();
      if (recorder.current?.state === 'recording') recorder.current.stop();
      stream.current?.getTracks().forEach(track => track.stop());
      if (stopTimer.current !== null) window.clearTimeout(stopTimer.current);
      if (previewUrlRef.current) URL.revokeObjectURL(previewUrlRef.current);
      previewUrlRef.current = '';
    };
  }, []);

  async function start() {
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === 'undefined') {
      setStatus('This browser does not support local audio recording. Type your question instead.');
      return;
    }
    clearPreview();
    setAudioBlob(null);
    chunks.current = [];
    try {
      stream.current = await navigator.mediaDevices.getUserMedia({ audio: true });
      const instance = new MediaRecorder(stream.current);
      recorder.current = instance;
      instance.ondataavailable = event => { if (event.data.size) chunks.current.push(event.data); };
      instance.onstop = () => {
        const clip = new Blob(chunks.current, { type: instance.mimeType || 'audio/webm' });
        if (clip.size) { const url=URL.createObjectURL(clip); previewUrlRef.current=url; setPreviewUrl(url); setAudioBlob(clip); }
        release();
        setStatus('Recording stopped. Choose Transcribe audio, then review the words and select Confirm transcript and ask. Audio stays local until you request transcription.');
      };
      instance.start();
      setRecording(true);
      setStatus('Recording locally. It will stop automatically at 30 seconds.');
      stopTimer.current = window.setTimeout(() => {
        if (recorder.current?.state === 'recording') recorder.current.stop();
      }, MAX_RECORDING_MS);
    } catch {
      release();
      setStatus('Microphone permission was unavailable. Type your question instead.');
    }
  }

  function stop() {
    if (recorder.current?.state === 'recording') recorder.current.stop();
  }

  function cancelRecording() {
    if (stopTimer.current !== null) window.clearTimeout(stopTimer.current);
    stopTimer.current = null;
    chunks.current = [];
    if (recorder.current?.state === 'recording') {
      recorder.current.ondataavailable = null;
      recorder.current.onstop = () => release();
      recorder.current.stop();
    } else release();
    setAudioBlob(null);
    setTranscript('');
    setStatus('Recording cancelled. Temporary audio was discarded.');
  }

  function discard() {
    clearPreview();
    setAudioBlob(null);
    chunks.current = [];
    transcription.current?.abort();
    transcription.current = null;
    setTranscript('');
    setStatus('Local audio discarded. Microphone is off.');
  }

  async function transcribe() {
    if (!audioBlob || transcribing) return;
    const controller = new AbortController();
    transcription.current = controller;
    setTranscribing(true);
    try {
      const wav = await convertBrowserAudioToWav(audioBlob);
      if (controller.signal.aborted) return;
      const result = await onTranscribe(wav, language, controller.signal);
      if (!mounted.current || controller.signal.aborted) return;
      setTranscript(result.transcript);
      setStatus(result.status === 'mocked'
        ? 'Mock STT did not interpret the audio. Type your transcript manually; no audio was sent externally.'
        : 'Transcript ready for your review. Check all names, medication words, numbers and units before using it.');
      clearPreview();
      setAudioBlob(null);
    } catch {
      if (mounted.current && !controller.signal.aborted) setStatus('Transcription failed. The temporary clip is available for retry or discard.');
    } finally {
      if (transcription.current === controller) transcription.current = null;
      if (mounted.current) setTranscribing(false);
    }
  }

  function cancelTranscription() {
    transcription.current?.abort();
    transcription.current = null;
    setTranscribing(false);
    setStatus('Transcription cancelled. Temporary clip retained only for retry or discard.');
  }

  return <section className="mt-3 rounded border border-slate-300 bg-slate-50 p-3" aria-label="Optional local voice input">
    <h5 className="font-medium">Voice conversation</h5><p className="mt-1 text-sm">Record, transcribe, then confirm your question. The answer will play aloud when ready; if playback is blocked, press Play.</p>
    <p className="mt-1 text-sm">Microphone access starts only when requested. Recording is limited to 30 seconds. Audio is sent only to the authenticated backend after you request transcription; Sarvam processing is currently {externalEnabled ? 'enabled' : 'disabled (mock mode)'}. Review or correct the transcript before submitting a report question.</p>
    <p role="status" className="mt-2 text-sm">{recording ? 'Recording' : transcribing ? 'Transcribing' : thinking ? 'Thinking' : speaking ? 'Speaking' : status}</p>
    {!recording ? <button type="button" className="mt-2" disabled={transcribing || thinking} onClick={() => void start()}>Start microphone recording</button> : <><button type="button" className="mt-2" onClick={stop}>Stop recording</button><button type="button" className="ml-2 mt-2" onClick={cancelRecording}>Cancel recording</button></>}
    {previewUrl && <div className="mt-2"><audio controls src={previewUrl}>Audio preview unavailable in this browser.</audio><button type="button" className="ml-3 underline" onClick={discard}>Discard local audio</button></div>}
    <div className="mt-3 flex flex-wrap items-center gap-2"><label>Spoken language<select className="ml-2 rounded border p-1" value={language} onChange={event=>setLanguage(event.target.value as typeof language)}><option value="en-IN">English</option><option value="kn-IN">Kannada</option><option value="hi-IN">Hindi</option></select></label><button type="button" disabled={!audioBlob || transcribing || (externalEnabled && !consentGranted)} onClick={()=>void transcribe()}>{transcribing ? 'Transcribing…' : status.startsWith('Transcription failed') ? 'Retry transcription' : 'Transcribe audio'}</button>{transcribing && <button type="button" onClick={cancelTranscription}>Cancel transcription</button>}</div>
    {externalEnabled && !consentGranted && <p role="status" className="mt-2 text-sm">Speech recognition needs separate Sarvam STT consent for this record. Open Privacy & processing to review it.</p>}
    <label className="mt-3 block">Editable transcript<textarea value={transcript} onChange={event => setTranscript(event.target.value)} maxLength={2000} rows={3} className="mt-1 w-full rounded border p-2" placeholder="Type or correct what you heard; check names, numbers and units." /></label>
    <button type="button" className="mt-2" disabled={!transcript.trim() || thinking} onClick={() => void onUseTranscript(transcript.trim(), language)}>{thinking ? 'Thinking…' : 'Confirm transcript and ask'}</button>
  </section>;
}
