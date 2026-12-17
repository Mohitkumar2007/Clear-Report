import { expect, it } from 'vitest';
import { chatStatus } from '../src/chatStatus';

it.each([
  ['provider_rejected', undefined, 'failed source-evidence checks'],
  ['provider_abstained', undefined, 'available report evidence'],
  ['consent_required', undefined, 'AI consent is required'],
  ['provider_unavailable', 'PROVIDER_TIMEOUT', 'timed out'],
  ['provider_unavailable', 'PROVIDER_CONNECTION_FAILED', 'could not be reached'],
  ['provider_unavailable', 'PROVIDER_RATE_LIMITED', 'wait a moment'],
  ['provider_unavailable', 'PROVIDER_AUTHENTICATION_FAILED', 'credentials were rejected'],
  ['provider_unavailable', 'INVALID_PROVIDER_RESPONSE', 'invalid response'],
])('distinguishes %s / %s without echoing provider data', (status, reason, expected) => {
  expect(chatStatus({ provider: 'local', status, reason })).toContain(expected);
});

it('does not render an unknown diagnostic as provider text', () => {
  expect(chatStatus({ provider: 'local', status: 'provider_unavailable', reason: 'PRIVATE_PAYLOAD' }))
    .not.toContain('PRIVATE_PAYLOAD');
  expect(chatStatus()).toBe('Local report lookup');
});
