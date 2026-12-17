export type ChatProcessing = { provider: string; status: string; reason?: string };

export function chatStatus(processing?: ChatProcessing): string {
  if (processing?.provider === 'groq') return 'Groq response with checked source citations';
  switch (processing?.status) {
    case 'consent_required': return 'Local lookup: AI consent is required for this record';
    case 'provider_rejected': return 'Local fallback: the AI answer failed source-evidence checks';
    case 'provider_abstained': return 'Local fallback: AI could not answer from the available report evidence';
    case 'provider_unavailable': {
      const reasons: Record<string, string> = {
        PROVIDER_TIMEOUT: 'the AI service timed out; try again',
        PROVIDER_CONNECTION_FAILED: 'the AI service could not be reached; try again',
        PROVIDER_RATE_LIMITED: 'the AI service is busy; wait a moment and retry',
        PROVIDER_AUTHENTICATION_FAILED: 'the backend AI credentials were rejected',
        INVALID_PROVIDER_RESPONSE: 'the AI service returned an invalid response',
      };
      return `Local fallback: ${reasons[processing.reason ?? ''] ?? 'the AI service is unavailable; try again'}`;
    }
    // Stored messages from older builds retain their original, less specific status.
    case 'provider_unavailable_or_rejected': return 'Local fallback: external AI was unavailable or its answer could not be supported';
    default: return 'Local report lookup';
  }
}
