import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { VoiceInput } from '../src/VoiceInput';
vi.mock('../src/audio', () => ({ convertBrowserAudioToWav: vi.fn(async () => new Blob(['synthetic wav'], {type:'audio/wav'})) }));
const defaultProps = { onTranscribe: vi.fn(async () => ({transcript:'',status:'mocked' as const})), externalEnabled:false, consentGranted:false };

afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals(); });

it('does not request microphone access until the user asks and supports editable text fallback', () => {
  const getUserMedia = vi.fn();
  Object.defineProperty(navigator, 'mediaDevices', { configurable:true, value:{getUserMedia} });
  const useTranscript = vi.fn();
  render(<VoiceInput {...defaultProps} onUseTranscript={useTranscript} />);
  expect(getUserMedia).not.toHaveBeenCalled();
  fireEvent.change(screen.getByLabelText('Editable transcript'), { target:{value:'Synthetic question'} });
  fireEvent.click(screen.getByRole('button', {name:'Confirm transcript and ask'}));
  expect(useTranscript).toHaveBeenCalledWith('Synthetic question', 'en-IN');
});

it('stops local recording at thirty seconds and stops microphone tracks', async () => {
  vi.useFakeTimers();
  const stopTrack = vi.fn();
  const getUserMedia = vi.fn(async () => ({getTracks:() => [{stop:stopTrack}]} as unknown as MediaStream));
  Object.defineProperty(navigator, 'mediaDevices', { configurable:true, value:{getUserMedia} });
  vi.stubGlobal('URL', { ...URL, createObjectURL:vi.fn(()=>'blob:local-audio'), revokeObjectURL:vi.fn() });
  class TestRecorder {
    state: RecordingState = 'inactive';
    mimeType = 'audio/webm';
    ondataavailable: ((event: BlobEvent) => void) | null = null;
    onstop: (() => void) | null = null;
    start() { this.state = 'recording'; }
    stop() { this.state = 'inactive'; this.ondataavailable?.({data:new Blob(['synthetic audio'])} as BlobEvent); this.onstop?.(); }
  }
  vi.stubGlobal('MediaRecorder', TestRecorder);
  render(<VoiceInput {...defaultProps} onUseTranscript={vi.fn()} />);
  await act(async () => { fireEvent.click(screen.getByRole('button', {name:'Start microphone recording'})); await Promise.resolve(); });
  expect(getUserMedia).toHaveBeenCalledTimes(1);
  expect(screen.getByRole('button', {name:'Stop recording'})).toBeInTheDocument();
  await act(async () => { await vi.advanceTimersByTimeAsync(30_000); });
  expect(screen.getByText(/Recording stopped/)).toBeInTheDocument();
  expect(stopTrack).toHaveBeenCalledOnce();
  expect(screen.getByLabelText('Optional local voice input').querySelector('audio')).toHaveAttribute('src','blob:local-audio');
});

it('handles microphone permission denial without losing the text fallback', async () => {
  const getUserMedia = vi.fn(async () => { throw new DOMException('denied','NotAllowedError'); });
  Object.defineProperty(navigator, 'mediaDevices', { configurable:true, value:{getUserMedia} });
  vi.stubGlobal('MediaRecorder', class UnsupportedButPermissionIsTested {});
  render(<VoiceInput {...defaultProps} onUseTranscript={vi.fn()} />);
  fireEvent.click(screen.getByRole('button', {name:'Start microphone recording'}));
  expect(await screen.findByText('Microphone permission was unavailable. Type your question instead.')).toBeInTheDocument();
  expect(getUserMedia).toHaveBeenCalledOnce();
  expect(screen.getByLabelText('Editable transcript')).toBeInTheDocument();
});

it('returns a selected-language transcript for review without submitting the question', async () => {
  const getUserMedia=vi.fn(async()=>({getTracks:()=>[{stop:vi.fn()}]} as unknown as MediaStream));
  Object.defineProperty(navigator,'mediaDevices',{configurable:true,value:{getUserMedia}});
  vi.stubGlobal('URL',{...URL,createObjectURL:vi.fn(()=>'blob:local'),revokeObjectURL:vi.fn()});
  class TestRecorder {
    state:RecordingState='inactive'; mimeType='audio/webm';
    ondataavailable:((event:BlobEvent)=>void)|null=null; onstop:(()=>void)|null=null;
    start(){this.state='recording';}
    stop(){this.state='inactive';this.ondataavailable?.({data:new Blob(['audio'])} as BlobEvent);this.onstop?.();}
  }
  vi.stubGlobal('MediaRecorder',TestRecorder);
  const onTranscribe=vi.fn(async()=>({transcript:'Synthetic lab value 12',status:'transcribed' as const}));
  const onUseTranscript=vi.fn();
  render(<VoiceInput {...defaultProps} onTranscribe={onTranscribe} onUseTranscript={onUseTranscript} externalEnabled consentGranted />);
  await act(async()=>{fireEvent.click(screen.getByRole('button',{name:'Start microphone recording'}));await Promise.resolve();});
  fireEvent.click(screen.getByRole('button',{name:'Stop recording'}));
  fireEvent.change(screen.getByLabelText('Spoken language'),{target:{value:'kn-IN'}});
  fireEvent.click(screen.getByRole('button',{name:'Transcribe audio'}));
  await waitFor(()=>expect(screen.getByLabelText('Editable transcript')).toHaveValue('Synthetic lab value 12'));
  expect(onTranscribe).toHaveBeenCalledWith(expect.any(Blob),'kn-IN',expect.any(AbortSignal));
  expect(onUseTranscript).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole('button',{name:'Confirm transcript and ask'}));
  expect(onUseTranscript).toHaveBeenCalledWith('Synthetic lab value 12', 'kn-IN');
});

it('cancels a recording, discards its chunks and stops microphone tracks', async () => {
  const stopTrack=vi.fn();
  Object.defineProperty(navigator,'mediaDevices',{configurable:true,value:{getUserMedia:vi.fn(async()=>({getTracks:()=>[{stop:stopTrack}]} as unknown as MediaStream))}});
  class TestRecorder {
    state:RecordingState='inactive'; mimeType='audio/webm'; ondataavailable:((event:BlobEvent)=>void)|null=null; onstop:(()=>void)|null=null;
    start(){this.state='recording';} stop(){this.state='inactive';this.onstop?.();}
  }
  vi.stubGlobal('MediaRecorder',TestRecorder);
  render(<VoiceInput {...defaultProps} onUseTranscript={vi.fn()} />);
  await act(async()=>{fireEvent.click(screen.getByRole('button',{name:'Start microphone recording'}));await Promise.resolve();});
  fireEvent.click(screen.getByRole('button',{name:'Cancel recording'}));
  expect(await screen.findByText('Recording cancelled. Temporary audio was discarded.')).toBeInTheDocument();
  expect(stopTrack).toHaveBeenCalledOnce();
  expect(screen.getByLabelText('Editable transcript')).toHaveValue('');
});

it('cancels an in-flight transcription and allows a failed transcription to be retried', async () => {
  vi.stubGlobal('URL',{...URL,createObjectURL:vi.fn(()=>'blob:retry-audio'),revokeObjectURL:vi.fn()});
  Object.defineProperty(navigator,'mediaDevices',{configurable:true,value:{getUserMedia:vi.fn(async()=>({getTracks:()=>[{stop:vi.fn()}]} as unknown as MediaStream))}});
  class TestRecorder {
    state:RecordingState='inactive'; mimeType='audio/webm'; ondataavailable:((event:BlobEvent)=>void)|null=null; onstop:(()=>void)|null=null;
    start(){this.state='recording';} stop(){this.state='inactive';this.ondataavailable?.({data:new Blob(['synthetic audio'])} as BlobEvent);this.onstop?.();}
  }
  vi.stubGlobal('MediaRecorder',TestRecorder);
  let seenSignal:AbortSignal|undefined;
  const onTranscribe=vi.fn((_blob:Blob,_language:'en-IN'|'kn-IN'|'hi-IN',signal:AbortSignal)=>{
    seenSignal=signal;
    return new Promise<{transcript:string;status:'mocked'}>((_resolve,reject)=>signal.addEventListener('abort',()=>reject(new DOMException('cancelled','AbortError')),{once:true}));
  });
  const props={onUseTranscript:vi.fn(),onTranscribe,externalEnabled:false,consentGranted:false};
  const view=render(<VoiceInput {...props} />);
  await act(async()=>{fireEvent.click(screen.getByRole('button',{name:'Start microphone recording'}));await Promise.resolve();});
  fireEvent.click(screen.getByRole('button',{name:'Stop recording'}));
  fireEvent.click(screen.getByRole('button',{name:'Transcribe audio'}));
  fireEvent.click(await screen.findByRole('button',{name:'Cancel transcription'}));
  expect(seenSignal?.aborted).toBe(true);
  expect(await screen.findByRole('button',{name:'Transcribe audio'})).toBeEnabled();
  view.unmount();

  const retryProvider=vi.fn().mockRejectedValueOnce(new Error('synthetic failure')).mockResolvedValueOnce({transcript:'Synthetic retry transcript',status:'mocked' as const});
  render(<VoiceInput {...props} onTranscribe={retryProvider} />);
  await act(async()=>{fireEvent.click(screen.getByRole('button',{name:'Start microphone recording'}));await Promise.resolve();});
  fireEvent.click(screen.getByRole('button',{name:'Stop recording'}));
  fireEvent.click(screen.getByRole('button',{name:'Transcribe audio'}));
  fireEvent.click(await screen.findByRole('button',{name:'Retry transcription'}));
  await waitFor(()=>expect(screen.getByLabelText('Editable transcript')).toHaveValue('Synthetic retry transcript'));
  expect(retryProvider).toHaveBeenCalledTimes(2);
});
