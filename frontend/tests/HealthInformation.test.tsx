import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { HealthInformation } from '../src/HealthInformation';
import { api, ApiError } from '../src/api';

vi.mock('../src/api',async()=>({...await vi.importActual('../src/api'),api:vi.fn()}));
afterEach(()=>vi.resetAllMocks());
const source={id:'glucose',title:'Blood glucose',question:'What is blood glucose?',url:'https://medlineplus.gov/bloodglucose.html',publisher:'MedlinePlus',snapshot_date:'2026-12-18'};
const consent={granted:false,policy_version:'test-policy',can_manage:true,external_processing_enabled:true};
const library={topics:[source],consent,attribution:'Source: MedlinePlus, National Library of Medicine.',sources_current:true};
const answer={kind:'general_health',topic_id:'glucose',question:source.question,processing:'groq',source,paragraphs:[{text:'Synthetic public-source explanation.',passage_id:0}],notice:'General education only.'};
const props={patientId:'p',csrf:'synthetic-csrf',onAuthError:vi.fn()};

it('requires separate consent, sends only a topic ID and displays source-linked explanation',async()=>{
  vi.mocked(api).mockImplementation(async(path,options)=>{
    if(path.endsWith('/consent')) return {...consent,granted:true};
    return options?.method==='POST'?answer:library;
  });
  render(<HealthInformation {...props}/>);
  expect(await screen.findByRole('button',{name:'Explain with Groq'})).toBeDisabled();
  expect(vi.mocked(api).mock.calls.filter(([,options])=>options?.method==='POST')).toHaveLength(0);
  fireEvent.click(screen.getByRole('button',{name:'Consent to Groq general health'}));
  await waitFor(()=>expect(screen.getByRole('button',{name:'Explain with Groq'})).toBeEnabled());
  fireEvent.click(screen.getByRole('button',{name:'Explain with Groq'}));
  expect(await screen.findByText('Synthetic public-source explanation.')).toBeInTheDocument();
  expect(screen.getByRole('link',{name:/source passage 1/})).toHaveAttribute('href',source.url);
  const call=vi.mocked(api).mock.calls.find(([path,options])=>path.endsWith('/health-information') && options?.method==='POST');
  expect(JSON.parse(String(call?.[1]?.body))).toEqual({topic_id:'glucose'});
  expect(call?.[2]).toBe('synthetic-csrf');
  expect(screen.getByText(/Source-based explanation selected by Groq/)).toBeInTheDocument();
});

it('supports local source fallback, search and empty results without implying a Groq response',async()=>{
  vi.mocked(api).mockImplementation(async(_path,options)=>options?.method==='POST'?{...answer,processing:'local_sources'}:{...library,consent:{...consent,external_processing_enabled:false}});
  render(<HealthInformation {...props}/>);
  fireEvent.click(await screen.findByRole('button',{name:'Read public explanation'}));
  expect(await screen.findByText(/no external AI request/)).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText('Search health topics'),{target:{value:'unavailable'}});
  expect(screen.getByText(/No matching topic/)).toBeInTheDocument();
});

it('cancels duplicate submissions and ignores a late reply after consent revocation',async()=>{
  let finish:((value:unknown)=>void)|undefined;
  vi.mocked(api).mockImplementation(async(path,options)=>{
    if(options?.method==='DELETE') return undefined;
    if(options?.method==='POST') return new Promise(resolve=>{finish=resolve;});
    return {...library,consent:{...consent,granted:true}};
  });
  render(<HealthInformation {...props}/>);
  const button=await screen.findByRole('button',{name:'Explain with Groq'});
  fireEvent.click(button); fireEvent.click(button);
  expect(vi.mocked(api).mock.calls.filter(([,options])=>options?.method==='POST')).toHaveLength(1);
  fireEvent.click(screen.getByRole('button',{name:'Revoke general-health consent'}));
  await act(async()=>{finish?.(answer);});
  expect(screen.queryByText('Synthetic public-source explanation.')).not.toBeInTheDocument();
  await waitFor(()=>expect(screen.getByRole('button',{name:'Explain with Groq'})).toBeDisabled());
});

it('discards pending responses when navigating away and does not accept revoked access',async()=>{
  let signal:AbortSignal|null|undefined;
  vi.mocked(api).mockImplementation(async(_path,options)=>{
    if(options?.method==='POST') {signal=options.signal; return new Promise(()=>{});}
    return {...library,consent:{...consent,granted:true}};
  });
  const view=render(<HealthInformation {...props}/>);
  fireEvent.click(await screen.findByRole('button',{name:'Explain with Groq'}));
  view.unmount();
  expect(signal?.aborted).toBe(true);
  vi.mocked(api).mockRejectedValue(new ApiError('NOT_FOUND'));
  render(<HealthInformation {...props}/>);
  expect(await screen.findByRole('alert')).toHaveTextContent(/unavailable or you do not have access/);
  expect(props.onAuthError).toHaveBeenCalled();
});

it('does not let a clinician grant consent or request expired sources',async()=>{
  vi.mocked(api).mockResolvedValue({...library,sources_current:false,consent:{...consent,can_manage:false}});
  render(<HealthInformation {...props}/>);
  expect(await screen.findByRole('button',{name:'Explain with Groq'})).toBeDisabled();
  expect(screen.queryByRole('button',{name:'Consent to Groq general health'})).not.toBeInTheDocument();
  expect(screen.getByText(/snapshots need refreshing/)).toBeInTheDocument();
});

it('shows honest provider failure status with the local source citations',async()=>{
  vi.mocked(api).mockImplementation(async(_path,options)=>options?.method==='POST'?{...answer,processing:'provider_fallback'}:{...library,consent:{...consent,granted:true}});
  render(<HealthInformation {...props}/>);
  fireEvent.click(await screen.findByRole('button',{name:'Explain with Groq'}));
  expect(await screen.findByText(/Groq was unavailable/)).toBeInTheDocument();
  expect(screen.getByRole('link',{name:/source passage 1/})).toHaveAttribute('href',source.url);
});
