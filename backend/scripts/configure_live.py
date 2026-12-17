"""Explicit operator activation with approval references; keeps synthetic-only mode.

This records the operator's supplied references; it does not create approval,
grant patient consent, send requests, or authorize real patient processing.
"""
import argparse
import json
import os
from datetime import UTC, datetime
from pathlib import Path

from app.core.config import ROOT, Settings


def configure(env_path: Path, groq_reference='', sarvam_reference='', disable=False):
    if not disable and (not groq_reference.strip() or not sarvam_reference.strip()):
        raise ValueError('Both provider approval references are required')
    if any('\n' in value or '\r' in value for value in (groq_reference, sarvam_reference)):
        raise ValueError('Approval references must be single-line strings')
    enabled = 'false' if disable else 'true'
    updates = {'PROVIDER_MODE': 'mock' if disable else 'live',
               'EXTERNAL_SYNTHETIC_TESTING_ENABLED': enabled, 'PROVIDER_PRIVACY_APPROVED': enabled,
               'GROQ_CHAT_ENABLED': enabled, 'SARVAM_STT_ENABLED': enabled, 'SARVAM_TTS_ENABLED': enabled,
               'SYNTHETIC_DATA_ONLY': 'true'}
    if not disable:
        updates.update({'GROQ_APPROVAL_REFERENCE': json.dumps(groq_reference),
                        'SARVAM_APPROVAL_REFERENCE': json.dumps(sarvam_reference)})
    existing = env_path.read_text(encoding='utf-8')
    output = []
    remaining = dict(updates)
    for line in existing.splitlines():
        key = line.partition('=')[0].strip()
        output.append(f'{key}={updates[key]}' if key in updates else line)
        remaining.pop(key, None)
    output.extend(f'{key}={value}' for key, value in remaining.items())
    pending = env_path.with_name(env_path.name + '.pending')
    try:
        pending.write_text('\n'.join(output) + '\n', encoding='utf-8')
        validated = Settings(_env_file=pending)
        if validated.provider_mode != ('mock' if disable else 'live'):
            raise ValueError('Environment overrides conflict with the requested configuration')
        os.replace(pending, env_path)
    finally:
        pending.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--groq-approval', default='')
    parser.add_argument('--sarvam-approval', default='')
    parser.add_argument('--disable', action='store_true')
    args = parser.parse_args()
    try:
        configure(ROOT / '.env', args.groq_approval, args.sarvam_approval, args.disable)
    except (OSError, ValueError):
        raise SystemExit('Configuration was not activated. Check backend keys, approval references and settings; no secrets printed.') from None
    audit = ROOT / '.local' / 'provider-activation.json'
    audit.parent.mkdir(exist_ok=True)
    audit.write_text(json.dumps({'recorded_at': datetime.now(UTC).isoformat(),
                                'enabled': not args.disable, 'data_class': 'synthetic_only',
                                'groq_approval': args.groq_approval,
                                'sarvam_approval': args.sarvam_approval}, indent=2), encoding='utf-8')
    print('Backend provider configuration updated. Restart run.exe. Per-record consent is still required.')


if __name__ == '__main__':
    main()
