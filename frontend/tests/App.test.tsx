import { render, screen } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { App } from '../src/App';

afterEach(() => vi.unstubAllGlobals());

it('shows the synthetic boundary and a verified API status', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
    ok: true, json: async () => ({ phase: 6, provider_mode: 'mock', synthetic_only: true }),
  }));
  render(<App />);
  expect(screen.getByText(/Use synthetic data only/)).toBeInTheDocument();
  expect(await screen.findByText('API: available')).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Sign in' })).toBeInTheDocument();
});

it.each(['offline', 'wrong-service'])('handles %s without exposing errors', async scenario => {
  vi.stubGlobal('fetch', vi.fn().mockImplementation(async () => {
    if (scenario === 'offline') throw new Error('sensitive diagnostics');
    return { ok: true, json: async () => ({ phase: 9 }) };
  }));
  render(<App />);
  expect(await screen.findByText('API: unavailable')).toBeInTheDocument();
  expect(screen.queryByText(/sensitive diagnostics/)).not.toBeInTheDocument();
});
