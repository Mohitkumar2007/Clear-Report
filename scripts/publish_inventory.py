"""Build a bounded source-only publishing inventory and reject secret matches.

Outputs are stored in ignored .local; this script makes no network requests.
"""
import argparse
import base64
import json
import re
import zipfile
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / '.local' / 'publish-inventory.json'


def prepare():
    roots = ['backend/app', 'backend/tests', 'backend/scripts', 'frontend/src',
             'frontend/tests', 'frontend/e2e', 'docs', 'evaluation', 'scripts/windows']
    candidates = set()
    for name in roots:
        for path in (ROOT / name).rglob('*'):
            if (path.is_file()
                    and not any(part in {'__pycache__', '.pytest_cache', '.ruff_cache'} for part in path.parts)
                    and path.suffix.lower() in {'.py', '.tsx', '.ts', '.css', '.mjs', '.js', '.md', '.json', '.csv', '.ps1', '.txt'}):
                candidates.add(path)
    named = ['.gitignore', '.dockerignore', '.env.example', 'README.md', 'project.md',
             'ClearReport_Project_Plan.md', 'docker-compose.yml', 'backend/Dockerfile',
             'backend/pyproject.toml', 'backend/requirements.lock', 'frontend/Dockerfile',
             'frontend/package.json', 'frontend/package-lock.json', 'frontend/index.html',
             'frontend/tsconfig.json', 'frontend/vite.config.ts', 'frontend/playwright.config.mjs',
             'tools/launcher.cs', 'tools/build-launchers.ps1', 'tools/setup.exe', 'tools/run.exe',
             'scripts/publish_inventory.py', 'demo/synthetic-demo-report.pdf']
    candidates.update(ROOT / name for name in named if (ROOT / name).is_file())
    secrets = [value.encode() for key, value in dotenv_values(ROOT / '.env').items()
               if value and ('KEY' in key or key == 'APP_SECRET') and len(value) >= 12]
    forbidden = re.compile(rb'(?:gh[pousr]_[A-Za-z0-9]{25,}|gsk_[A-Za-z0-9]{30,}|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----)')
    entries = []
    for path in sorted(candidates):
        relative = path.relative_to(ROOT).as_posix()
        data = path.read_bytes()
        if any(secret in data for secret in secrets) or forbidden.search(data):
            raise SystemExit(f'Publishing blocked: potential secret in {relative}. No secret value printed.')
        if len(data) > 1_000_000:
            raise SystemExit(f'Publishing blocked: unexpected large source file {relative}')
        binary = path.suffix.lower() in {'.pdf', '.exe'}
        entries.append({'path': relative, 'mode': '100644', 'type': 'blob',
                        'encoding': 'base64' if binary else 'utf-8',
                        'content': base64.b64encode(data).decode() if binary else data.decode('utf-8')})
    MANIFEST.parent.mkdir(exist_ok=True)
    MANIFEST.write_text(json.dumps(entries, ensure_ascii=False), encoding='utf-8')
    print(json.dumps({'file_count': len(entries), 'secret_scan': 'passed',
                      'excluded': ['.env', 'private_uploads', '.local', 'node_modules', '.venv',
                                   'model weights', 'logs', 'test artifacts', 'frontend/dist']}))


def batches(entries):
    output, batch, size = [], [], 0
    for entry in entries:
        content = entry['content']
        parts = [content[start:start + 6000] for start in range(0, len(content), 6000)] or ['']
        for index, part in enumerate(parts):
            fragment = {**entry, 'content': part, '_part': index, '_total': len(parts)}
            length = len(json.dumps(fragment, ensure_ascii=True))
            if batch and size + length > 22000:
                output.append(batch)
                batch, size = [], 0
            batch.append(fragment)
            size += length
    if batch:
        output.append(batch)
    return output


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--batch', type=int)
    parser.add_argument('--count', action='store_true')
    parser.add_argument('--export', action='store_true')
    args = parser.parse_args()
    if args.export:
        destination = ROOT / '.local' / 'release-source'
        if destination.exists():
            raise SystemExit('Release export already exists; use the existing reviewed snapshot or a fresh directory')
        entries = json.loads(MANIFEST.read_text(encoding='utf-8'))
        archive = ROOT / '.local' / 'ClearReport-source.zip'
        with zipfile.ZipFile(archive, 'w', compression=zipfile.ZIP_DEFLATED) as output:
            for entry in entries:
                target = (destination / entry['path']).resolve()
                if not target.is_relative_to(destination.resolve()):
                    raise SystemExit('Unsafe inventory path')
                payload = (base64.b64decode(entry['content']) if entry['encoding'] == 'base64'
                           else entry['content'].encode('utf-8'))
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(payload)
                output.writestr(entry['path'], payload)
        print(json.dumps({'files': len(entries), 'archive': str(archive), 'checkout': str(destination)}))
    elif args.batch is None and not args.count:
        prepare()
    else:
        data = batches(json.loads(MANIFEST.read_text(encoding='utf-8')))
        print(len(data) if args.count else json.dumps(data[args.batch], ensure_ascii=True))
