from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response

from app.api.v1.setup import require_schema
from app.core.errors import reject
from app.core.security import now, uid
from app.repositories.access import Access, Scope
from app.schemas.accounts import Credentials, GrantInput, PatientInput, Registration
from app.services.accounts import COOKIE, Accounts
from app.services.patient_deletion import delete_patient

router = APIRouter(prefix="/api/v1", dependencies=[Depends(require_schema)])


def accounts(request: Request):
    return Accounts(request.app.state.db, request.app.state.settings)


async def current_user(request: Request):
    return await accounts(request).authenticate(request)


AUTH = Depends(current_user)


def public_user(user):
    return {"id": user["_id"], "role": user["role"], "language": user["language"],
            "clinician_verified": user["clinician_verified"]}


@router.post("/auth/register", status_code=201)
async def register(data: Registration, request: Request):
    service = accounts(request)
    await service.limit('register-address:' + (request.client.host if request.client else 'local'),
                        maximum=20, seconds=300)
    return await service.register(data)


@router.post("/auth/login")
async def login(data: Credentials, request: Request, response: Response):
    service = accounts(request)
    await service.limit('login-address:' + (request.client.host if request.client else 'local'), maximum=30)
    await service.limit("login-account:" + data.login, maximum=10)
    token, csrf, expires = await service.login(data)
    # Replace and revoke a previous session in this browser on successful login.
    previous = request.cookies.get(COOKIE)
    if previous:
        from app.core.security import digest
        await service.db.sessions.update_one(
            {"token_hash": digest(service.secret, previous)}, {"$set": {"revoked": True}},
        )
    response.set_cookie(COOKIE, token, httponly=True, samesite="strict", secure=False,
                        max_age=service.settings.session_minutes * 60, path="/api/v1")
    return {"csrf_token": csrf, "expires_at": expires}


@router.post("/auth/logout", status_code=204)
async def logout(request: Request, response: Response, user=AUTH):
    await accounts(request).audit_auth("SESSION_REVOKED", user)
    await request.app.state.db.sessions.update_one(
        {"_id": request.state.session["_id"], "user_id": user["_id"]}, {"$set": {"revoked": True}},
    )
    response.delete_cookie(COOKIE, path="/api/v1", httponly=True, samesite="strict")


@router.get("/me")
async def me(user=AUTH):
    return public_user(user)


@router.get('/auth/session')
async def restore_session(request: Request, user=AUTH):
    # The response carries CSRF material: retain strict cookie/CORS boundaries
    # and explicitly reject cross-site reads without changing session lifetime.
    origin = request.headers.get('origin')
    if (origin and origin not in request.app.state.settings.allowed_origins
            or request.headers.get('sec-fetch-site') == 'cross-site'):
        reject('ORIGIN_REJECTED', 403)
    service = accounts(request)
    return {
        'user': public_user(user),
        'csrf_token': service.session_csrf(request.state.session),
        'expires_at': request.state.session['expires_at'],
    }


@router.post("/patients", status_code=201)
async def create_patient(data: PatientInput, request: Request, user=AUTH):
    if user['role'] != 'patient' and not request.app.state.settings.synthetic_data_only:
        reject("PATIENT_ROLE_REQUIRED", 403)
    db = request.app.state.db
    membership = await db.memberships.find_one({
        "workspace_id": user["workspace_id"], "user_id": user["_id"], "status": "active", "role": "owner",
    })
    workspace = await db.workspaces.find_one({"_id": user["workspace_id"], "status": "active"})
    if not membership or not workspace:
        reject("NOT_FOUND")
    patient_id = uid()
    scope = Scope(user["workspace_id"], patient_id, user["_id"])
    await Access(db).audit(scope, "PATIENT_CREATED", patient_id)
    await db.patients.insert_one({
        "_id": patient_id, "workspace_id": scope.workspace_id, "owner_id": user["_id"],
        "label": data.label, "active": True, "created_at": now(),
        'synthetic_demo': True,
    })
    return {"id": patient_id, "label": data.label}


@router.delete("/patients/{patient_id}")
async def delete_patient_record(patient_id: UUID, request: Request, user=AUTH):
    return await delete_patient(
        request.app.state.db, request.app.state.settings, user, str(patient_id),
    )


@router.get("/patients")
async def list_patients(request: Request, limit: int = 30, offset: int = 0, user=AUTH):
    if not 1 <= limit <= 100 or not 0 <= offset <= 10000:
        reject("INVALID_PAGINATION", 422)
    db = request.app.state.db
    # Candidate IDs are derived from membership + ownership/grants, never all patients.
    workspaces = [m["workspace_id"] async for m in db.memberships.find(
        {"user_id": user["_id"], "status": "active"}, {"workspace_id": 1}
    ).limit(200)]
    if user["role"] == "patient":
        query = {"workspace_id": {"$in": workspaces}, "owner_id": user["_id"], "active": True}
    else:
        grants = [g["patient_id"] async for g in db.patient_access_grants.find({
            "workspace_id": {"$in": workspaces}, "user_id": user["_id"], "revoked": False,
            "expires_at": {"$gt": now()}, "permissions": "read",
        }, {"patient_id": 1}).limit(1000)] if user['clinician_verified'] else []
        query = {'workspace_id': {'$in': workspaces}, 'active': True, '$or': [
            {'owner_id': user['_id'], 'synthetic_demo': True}, {'_id': {'$in': grants}},
        ]}
    items = []
    async for patient in db.patients.find(query).sort("_id", 1).skip(offset).limit(limit):
        try:
            scope = await Access(db).authorize(user["_id"], patient["_id"])
        except Exception as error:
            from fastapi import HTTPException
            if isinstance(error, HTTPException) and error.status_code == 404:
                continue
            raise
        await Access(db).audit(scope, "PATIENT_VIEWED", patient["_id"])
        items.append({"id": patient["_id"], "label": patient["label"]})
    return {"items": items, "limit": limit, "offset": offset}


@router.post("/patients/{patient_id}/grants", status_code=201)
async def grant(patient_id: UUID, data: GrantInput, request: Request, user=AUTH):
    db = request.app.state.db
    access = Access(db)
    scope = await access.authorize(user["_id"], str(patient_id), "manage")
    target = await db.users.find_one({
        "_id": str(data.clinician_id), "role": "clinician", "status": "active", "clinician_verified": True,
    })
    if not target:
        reject("VERIFIED_CLINICIAN_REQUIRED", 422)
    membership = await db.memberships.find_one({"workspace_id": scope.workspace_id, "user_id": target["_id"]})
    if membership and membership["status"] != "active":
        reject("MEMBERSHIP_DISABLED", 403)
    await db.memberships.update_one(
        {"workspace_id": scope.workspace_id, "user_id": target["_id"]},
        {"$setOnInsert": {"_id": uid(), "role": "viewer", "status": "active", "created_at": now()}},
        upsert=True,
    )
    grant_id = uid()
    await access.audit(scope, "GRANT_CREATED", grant_id)
    await db.patient_access_grants.insert_one({
        "_id": grant_id, **scope.filter(), "user_id": target["_id"], "granted_by": user["_id"],
        "permissions": data.permissions, "expires_at": data.expires_at,
        "revoked": False, "created_at": now(),
    })
    return {"id": grant_id, "expires_at": data.expires_at, "permissions": data.permissions}


@router.delete("/patients/{patient_id}/grants/{grant_id}", status_code=204)
async def revoke(patient_id: UUID, grant_id: UUID, request: Request, user=AUTH):
    db = request.app.state.db
    access = Access(db)
    scope = await access.authorize(user["_id"], str(patient_id), "manage")
    await access.audit(scope, "GRANT_REVOKED", str(grant_id))
    result = await db.patient_access_grants.update_one(
        {**scope.filter(), "_id": str(grant_id)}, {"$set": {"revoked": True, "revoked_at": now()}},
    )
    if not result.matched_count:
        reject("NOT_FOUND")
