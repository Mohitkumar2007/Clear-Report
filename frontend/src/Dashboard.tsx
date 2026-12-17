import { useEffect, useState } from 'react';

export type SourceLink = { source_id: string; document_id: string; document_version: number; page: number };
export type DashboardData = {
  patient_id: string; patient_label: string; generated_at: string;
  reports: Array<{ document_id: string; document_version: number; uploaded_at: string; page_count: number; status: string; report_date_as_written?: string | null }>;
  observations: Array<{ test_name: string; value_as_written: string | null; unit_as_written: string | null; reference_range_as_written: string | null; flag_as_written: string | null; review_status: string; source: SourceLink; report_date_as_written?: string | null; lab_as_written?: string | null; specimen_as_written?: string | null }>;
  comparisons: Array<{ test_name_as_written: string; unit_as_written: string; lab_as_written: string; specimen_as_written: string; points: Array<{ report_date_as_written: string; value_as_written: string; unit_as_written: string; source: SourceLink }>; reference_range_as_written: string | null }>;
  medications: Array<{ name_as_written: string | null; strength_as_written: string | null; route_as_written: string | null; frequency_as_written: string | null; duration_as_written: string | null; instructions_as_written: string | null; review_status: string; source: SourceLink }>;
  findings: Array<{ text_as_written: string; section_as_written: string | null; review_status: string; source: SourceLink }>;
  review_queue: Array<{ document_id: string; document_version: number; page: number; uncertainties: Array<{ field: string; reason: string; source_id: string }> }>;
  summary_status: 'not_available';
};
type Props = { data: DashboardData | null; loading: boolean; role: 'patient' | 'clinician'; onOpenSource: (documentId: string, page: number) => void };
const PAGE_SIZE = 10;

function LabChart({ series, onOpenSource }: { series: DashboardData['comparisons'][number]; onOpenSource: Props['onOpenSource'] }) {
  const values = series.points.map(p => Number(p.value_as_written));
  const valid = values.every(Number.isFinite);
  const min = Math.min(...values), max = Math.max(...values), span = max - min || Math.abs(max) || 1;
  const y = (value: number) => 150 - ((value - (min - span * .1)) / (span * 1.2)) * 120;
  const parsedRange = series.reference_range_as_written?.match(/^\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+))\s*[-–]\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+))\s*$/);
  const range = parsedRange ? [Number(parsedRange[1]), Number(parsedRange[2])] as const : null;
  return <div className="mt-3 overflow-x-auto rounded border border-slate-200 bg-white p-3">
    {valid ? <svg role="img" aria-label={`${series.test_name_as_written} history in ${series.unit_as_written}${range && range[0] <= range[1] ? ` with printed reference range ${series.reference_range_as_written}` : ''}`} viewBox={`0 0 ${Math.max(320, series.points.length * 130)} 190`} className="h-48 min-w-[320px] w-full">
      {range && range[0] <= range[1] && <rect x="30" y={y(range[1])} width={Math.max(250, series.points.length * 120)} height={Math.max(0, y(range[0])-y(range[1]))} fill="#14b8a6" opacity="0.12" />}
      <polyline fill="none" stroke="#0f766e" strokeWidth="3" points={series.points.map((point, i) => `${60 + i * 120},${y(values[i])}`).join(' ')} />
      {series.points.map((point, i) => <g key={`${point.source.source_id}-${i}`}>
        <circle cx={60 + i * 120} cy={y(values[i])} r="7" fill="#0f766e" />
        <text x={60 + i * 120} y={y(values[i]) - 14} textAnchor="middle" fontSize="12">{point.value_as_written}</text>
        <text x={60 + i * 120} y="174" textAnchor="middle" fontSize="11">{point.report_date_as_written}</text>
      </g>)}
    </svg> : <p role="status">Chart unavailable: at least one reported value is not a plain numeric value.</p>}
    {series.reference_range_as_written && <p className="text-sm">Printed reference range (as recorded): {series.reference_range_as_written}. This display does not infer or assess normality.</p>}
    <ol className="mt-2 flex flex-wrap gap-2">{series.points.map((point, i) => <li key={`${point.source.source_id}-${i}`}><button className="underline" type="button" onClick={() => onOpenSource(point.source.document_id, point.source.page)}>{point.report_date_as_written}: {point.value_as_written} {point.unit_as_written} · Page {point.source.page}</button></li>)}</ol>
  </div>;
}

export function Dashboard({ data, loading, role, onOpenSource }: Props) {
  const [query, setQuery] = useState('');
  const [reviewFilter, setReviewFilter] = useState('all');
  const [page, setPage] = useState(0);
  useEffect(() => { setPage(0); }, [query, reviewFilter, data?.patient_id]);
  if (loading) return <section className="mt-6 rounded-xl border p-5" aria-labelledby="dashboard-title"><h3 id="dashboard-title">{role === 'clinician' ? 'Patient dashboard' : 'Your report overview'}</h3><p role="status">Loading authorized report details…</p></section>;
  if (!data) return <section className="mt-6 rounded-xl border p-5"><p role="alert">Dashboard details are unavailable for this record.</p></section>;
  const q = query.trim().toLocaleLowerCase();
  const filtered = data.observations.filter(item => (!q || `${item.test_name} ${item.value_as_written} ${item.unit_as_written}`.toLocaleLowerCase().includes(q)) && (reviewFilter === 'all' || item.review_status === reviewFilter));
  const pageCount = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  return <section className="mt-6 rounded-xl border border-slate-300 bg-slate-50 p-5" aria-labelledby="dashboard-title">
    <h3 id="dashboard-title" className="text-lg font-semibold">{role === 'clinician' ? 'Patient dashboard' : 'Your report overview'}</h3>
    <p className="mt-2 text-sm">{role === 'clinician' ? 'Authorized patient record for source review.' : 'Your reports and source-linked measurements.'} Record: {data.patient_label}. Synthetic development records only. Data marked verified reflects the stored review label; this interface does not establish clinical accuracy.</p>
    {role === 'clinician' && <p className="mt-2 rounded border border-amber-300 bg-amber-50 p-3">Review queue: {data.review_queue.length} page(s) need review. Open the source before relying on extracted entries.</p>}
    <nav aria-label={role === 'clinician' ? 'Clinician dashboard sections' : 'Patient dashboard sections'} className="mt-3 flex flex-wrap gap-3">{[['Reports','history'],['Measurements','labs'],['Comparisons','comparisons'],['Review queue','review']].map(([label,id]) => <a className="underline" key={id} href={`#dashboard-${id}`}>{label}</a>)}</nav>
    <section id="dashboard-history" className="mt-5"><h4 className="font-semibold">Report history</h4>
      {!data.reports.length ? <p className="mt-2">No reports on this record yet.</p> : <ol className="divide-y divide-slate-200">{data.reports.map(report => <li key={report.document_id} className="flex flex-wrap items-center justify-between gap-3 py-3"><div><p>Report date: {report.report_date_as_written || 'Not available in the report metadata'} · Uploaded {new Date(report.uploaded_at).toLocaleDateString()} · {report.page_count} page(s)</p><p className="text-sm">{report.status} · version {report.document_version}</p></div><button className="underline" type="button" onClick={() => onOpenSource(report.document_id,1)}>Review report</button></li>)}</ol>}</section>
    <section id="dashboard-labs" className="mt-5"><h4 className="font-semibold">Reported measurements</h4>
      <div className="mt-2 flex flex-wrap gap-3"><label>Search measurements<input className="ml-2 rounded border p-1" value={query} onChange={e => setQuery(e.target.value)} /></label><label>Review status<select className="ml-2 rounded border p-1" value={reviewFilter} onChange={e => setReviewFilter(e.target.value)}><option value="all">All</option><option value="verified">Verified</option><option value="review_required">Needs review</option><option value="not_reviewed">Not reviewed</option></select></label></div>
      {!filtered.length ? <p className="mt-2">{data.observations.length ? 'No measurements match these filters.' : 'No structured measurements are available.'}</p> : <div className="mt-2 overflow-x-auto"><table className="min-w-full border-collapse text-left text-sm"><thead><tr className="border-b"><th className="p-2">Test as written</th><th className="p-2">Report date · result</th><th className="p-2">Printed range/flag</th><th className="p-2">Review</th><th className="p-2">Evidence</th></tr></thead><tbody>{filtered.slice(page*PAGE_SIZE,(page+1)*PAGE_SIZE).map((item,index)=><tr key={`${item.source.source_id}-${index}`} className="border-b"><th className="p-2">{item.test_name}</th><td className="p-2">{item.report_date_as_written || 'Date not stated'} · {item.value_as_written ?? 'Not stated'} {item.unit_as_written ?? ''}</td><td className="p-2">{[item.reference_range_as_written,item.flag_as_written].filter(Boolean).join(' · ') || 'Not printed'}</td><td className="p-2">{item.review_status}</td><td className="p-2"><button className="underline" type="button" onClick={()=>onOpenSource(item.source.document_id,item.source.page)}>Page {item.source.page}</button></td></tr>)}</tbody></table></div>}
      <div className="mt-2 flex items-center gap-3"><button type="button" disabled={page===0} onClick={()=>setPage(p=>Math.max(0,p-1))}>Previous</button><span>Page {page+1} of {pageCount}</span><button type="button" disabled={page+1>=pageCount} onClick={()=>setPage(p=>Math.min(pageCount-1,p+1))}>Next</button></div>
    </section>
    <section id="dashboard-comparisons" className="mt-5"><h4 className="font-semibold">Comparable laboratory history</h4>{!data.comparisons.length ? <p className="mt-2">No verified results with matching analyte, exact unit, report date, laboratory and specimen context are available for comparison.</p> : data.comparisons.map((series,i)=><article key={`${series.test_name_as_written}-${i}`} className="mt-3 rounded border border-slate-200 bg-white p-3"><h5 className="font-medium">{series.test_name_as_written} · {series.unit_as_written}</h5><p className="text-sm">Lab: {series.lab_as_written} · Specimen: {series.specimen_as_written}</p><LabChart series={series} onOpenSource={onOpenSource}/></article>)}</section>
    <section className="mt-5"><h4 className="font-semibold">Medication text on record</h4>{!data.medications.length ? <p>No structured medication entries are available.</p> : <ul className="mt-2 space-y-3">{data.medications.map((item,index)=><li key={`${item.source.source_id}-${index}`} className="rounded border bg-white p-3"><p>{[item.name_as_written,item.strength_as_written].filter(Boolean).join(' · ') || 'Name not stated'}</p><p>As written: {[item.route_as_written,item.frequency_as_written,item.duration_as_written,item.instructions_as_written].filter(Boolean).join(' · ') || 'No instructions available'}</p><p>Review: {item.review_status} · <button className="underline" type="button" onClick={()=>onOpenSource(item.source.document_id,item.source.page)}>View page {item.source.page}</button></p></li>)}</ul>}</section>
    <section className="mt-5"><h4 className="font-semibold">Findings as written</h4>{!data.findings.length ? <p>No structured findings are available.</p> : <ul>{data.findings.map((item,index)=><li key={`${item.source.source_id}-${index}`} className="mt-2 rounded border bg-white p-3">{item.text_as_written}<p>{item.section_as_written || 'Section not identified'} · {item.review_status} · <button className="underline" type="button" onClick={()=>onOpenSource(item.source.document_id,item.source.page)}>View page {item.source.page}</button></p></li>)}</ul>}</section>
    <section id="dashboard-review" className="mt-5"><h4 className="font-semibold">Pages needing review ({data.review_queue.length})</h4>{!data.review_queue.length ? <p>No pages are currently in the review queue.</p> : <ul>{data.review_queue.map((item,index)=><li key={`${item.document_id}-${item.page}-${index}`}><button className="underline" type="button" onClick={()=>onOpenSource(item.document_id,item.page)}>Review page {item.page}</button>{item.uncertainties.map((u,i)=><p key={i}>Uncertain · {u.reason}</p>)}</li>)}</ul>}</section>
    <section className="mt-5 border-t pt-4"><h4 className="font-semibold">Summary</h4><p>No generated summary is available in this increment. Entries remain linked to their report pages.</p></section>
  </section>;
}

