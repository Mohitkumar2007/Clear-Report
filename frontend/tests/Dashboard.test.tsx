import { fireEvent, render, screen } from '@testing-library/react';
import { expect, it, vi } from 'vitest';
import { Dashboard, type DashboardData } from '../src/Dashboard';

const fixture: DashboardData = {
  patient_id: 'synthetic-patient', patient_label: 'SYNTHETIC-DEMO',
  generated_at: '2026-12-16T00:00:00Z',
  reports: [{ document_id: 'synthetic-report', document_version: 1,
    uploaded_at: '2026-12-15T00:00:00Z', page_count: 1, status: 'REVIEW_REQUIRED' }],
  comparisons: [{ test_name_as_written: 'Glucose', unit_as_written: 'mmol/L',
    lab_as_written: 'Synthetic lab', specimen_as_written: 'Serum',
    points: [
      { report_date_as_written: '2026-01-02', value_as_written: '5.0', unit_as_written: 'mmol/L',
        source: { source_id: 'source-1', document_id: 'report-1', document_version: 1, page: 1 } },
      { report_date_as_written: '2026-02-02', value_as_written: '5.5', unit_as_written: 'mmol/L',
        source: { source_id: 'source-2', document_id: 'report-2', document_version: 1, page: 2 } },
    ], reference_range_as_written: '3.9-6.1' }],
  observations: [{ test_name: 'Glucose', value_as_written: '5.20', unit_as_written: 'mmol/L',
    reference_range_as_written: null, flag_as_written: null, review_status: 'review_required',
    source: { source_id: 'synthetic-source', document_id: 'synthetic-report',
      document_version: 1, page: 1 } }],
  medications: [{ name_as_written: 'Examplemed', strength_as_written: '10 mg',
    route_as_written: null, frequency_as_written: null, duration_as_written: null,
    instructions_as_written: null, review_status: 'review_required',
    source: { source_id: 'synthetic-source', document_id: 'synthetic-report',
      document_version: 1, page: 1 } }],
  findings: [], review_queue: [{ document_id: 'synthetic-report', document_version: 1,
    page: 1, uncertainties: [{ field: 'page', reason: 'Synthetic page needs review.', source_id: 'page' }] }],
  summary_status: 'not_available',
};

it.each([
  ['patient', 'Your report overview'],
  ['clinician', 'Patient dashboard'],
] as const)('renders the %s evidence dashboard without interpreting records', (role, heading) => {
  const openSource = vi.fn();
  render(<Dashboard data={fixture} loading={false} role={role} onOpenSource={openSource} />);
  expect(screen.getByRole('heading', { name: heading })).toBeInTheDocument();
  expect(screen.getByText(/5\.20/)).toBeInTheDocument();
  expect(screen.getAllByText('review_required').length).toBeGreaterThan(0);
  expect(screen.getByRole('img', { name: /Glucose history in mmol\/L with printed reference range/ })).toBeInTheDocument();
  expect(screen.getByText('No generated summary is available in this increment. Entries remain linked to their report pages.')).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Page 1' }));
  expect(openSource).toHaveBeenCalledWith('synthetic-report', 1);
  fireEvent.click(screen.getByRole('button', { name: /2026-02-02: 5.5 mmol\/L/ }));
  expect(openSource).toHaveBeenCalledWith('report-2', 2);
});
