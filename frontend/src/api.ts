export class ApiError extends Error {
  constructor(public code: string) { super(code); }
}

export async function api<T>(path: string, options: RequestInit = {}, csrf?: string): Promise<T> {
  const headers = new Headers(options.headers);
  if (csrf) headers.set('X-CSRF-Token', csrf);
  if (typeof options.body === 'string') headers.set('Content-Type', 'application/json');
  let response: Response;
  try {
    response = await fetch(`/api/v1${path}`, { ...options, headers, credentials: 'same-origin', cache: 'no-store' });
  } catch { throw new ApiError('UNAVAILABLE'); }
  if (!response.ok) {
    let code = 'REQUEST_REJECTED';
    try { code = (await response.json()).error.code; } catch { /* Keep sanitized fallback. */ }
    throw new ApiError(code);
  }
  if (response.status === 204) return undefined as T;
  return response.json();
}

export function errorMessage(error: unknown): string {
  const messages: Record<string, string> = {
    INVALID_CREDENTIALS: 'The login or password was not accepted.',
    AUTHENTICATION_REQUIRED: 'Your session ended. Please sign in again.',
    CSRF_REJECTED: 'The security token was rejected. Refresh this page to restore your session, then try again.',
    NOT_FOUND: 'This record is unavailable or you do not have access.',
    RATE_LIMITED: 'Too many requests. Please wait a minute and try again.',
    HEALTH_TOPIC_UNAVAILABLE: 'This topic is not available in the public health library yet.',
    PUBLIC_SOURCES_EXPIRED: 'The public source snapshots need refreshing. Open the original article for current information.',
    CONSENT_POLICY_VERSION_STALE: 'The consent policy changed. Refresh this page before consenting again.',
    INVALID_REQUEST: 'Check the fields and try again.',
    UNAVAILABLE: 'The service is unavailable. Please try again.',
    DATABASE_UNAVAILABLE: 'The service is unavailable. Please try again.',
    REGISTRATION_UNAVAILABLE: 'That account cannot be registered. Try signing in.',
    UNSUPPORTED_FILE_TYPE: 'Choose a PDF, PNG or JPEG with a matching file extension.',
    FILE_TOO_LARGE: 'The file exceeds the 20 MB limit.',
    ENCRYPTED_DOCUMENT: 'Password-protected PDFs are not supported.',
    MALFORMED_DOCUMENT: 'The document could not be read. Please try a clearer, valid file.',
    VERIFIED_CLINICIAN_REQUIRED: 'Sharing requires a verified clinician account.',
    EXTERNAL_CONSENT_REQUIRED: 'Grant the separate provider consent for this record in Privacy & settings first.',
    SYNTHETIC_DEMO_REQUIRED: 'Live testing requires a newly created, explicitly synthetic demo record.',
    SARVAM_STT_DISABLED_OR_UNAPPROVED: 'Speech recognition is not enabled or its operator approval is incomplete.',
    SARVAM_TTS_DISABLED_OR_UNAPPROVED: 'Speech playback is not enabled or its operator approval is incomplete.',
    SPEECH_PROVIDER_UNAVAILABLE: 'The speech provider is unavailable. Please retry or use text.',
  };
  return error instanceof ApiError ? messages[error.code] || 'The request could not be completed.' : 'The request could not be completed.';
}
