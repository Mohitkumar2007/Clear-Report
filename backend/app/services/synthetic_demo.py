"""Clinician demo access is limited to explicitly marked, owned synthetic records."""
from app.core.errors import reject


async def require_verified_or_owned_demo(db, settings, user, patient_id):
    if user['role'] != 'clinician' or user['clinician_verified']:
        return
    demo = await db.patients.find_one({
        '_id': patient_id, 'workspace_id': user['workspace_id'], 'owner_id': user['_id'],
        'active': True, 'synthetic_demo': True,
    }, {'_id': 1}) if settings.synthetic_data_only else None
    if not demo:
        reject('VERIFIED_CLINICIAN_REQUIRED', 403)
