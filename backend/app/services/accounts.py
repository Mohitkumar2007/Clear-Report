import secrets
from datetime import timedelta

from fastapi import Request
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError
from starlette.concurrency import run_in_threadpool

from app.core.errors import reject
from app.core.security import DUMMY_HASH, HASHER, digest, now, uid, verify_password

COOKIE = "clearreport_session"


class Accounts:
    def __init__(self, db, settings):
        self.db, self.settings = db, settings
        self.secret = settings.app_secret.get_secret_value()

    def session_csrf(self, session):
        """Recover a session-bound CSRF token without rotating other tabs' tokens."""
        return digest(self.secret, 'session-csrf:' + session['_id'])

    async def audit_auth(self, event, user=None):
        await self.db.audit_events.insert_one({
            "_id": uid(), "created_at": now(), "actor_id": user["_id"] if user else "anonymous",
            "workspace_id": user["workspace_id"] if user else "none", "patient_id": "none",
            "event": event, "object_id": user["_id"] if user else "none",
        })

    async def limit(self, key, maximum=20, seconds=60):
        moment = now()
        bucket = int(moment.timestamp()) // seconds
        value = await self.db.rate_limits.find_one_and_update(
            {"_id": digest(self.secret, f"{key}:{bucket}")},
            {"$inc": {"count": 1}, "$setOnInsert": {
                "created_at": moment, "expires_at": moment + timedelta(seconds=seconds * 2),
            }}, upsert=True, return_document=ReturnDocument.AFTER,
        )
        if value["count"] > maximum:
            reject("RATE_LIMITED", 429)

    async def register(self, data):
        user_id, workspace_id = uid(), uid()
        hashed = await run_in_threadpool(HASHER.hash, data.password.get_secret_value())
        user = {
            "_id": user_id, "login": data.login, "password_hash": hashed,
            "role": data.role, "language": data.language, "workspace_id": workspace_id,
            "clinician_verified": False, "status": "provisioning", "created_at": now(),
        }
        try:
            await self.db.users.insert_one(user)
        except DuplicateKeyError:
            existing = await self.db.users.find_one({"login": data.login, "status": "provisioning"})
            if not existing or not await run_in_threadpool(
                verify_password, existing["password_hash"], data.password.get_secret_value()
            ):
                reject("REGISTRATION_UNAVAILABLE", 409)
            user = existing
            user_id, workspace_id = user["_id"], user["workspace_id"]
        # A partially provisioned account cannot authenticate; no transaction is assumed.
        await self.db.workspaces.update_one({"_id": workspace_id, "owner_id": user_id}, {"$setOnInsert": {
            "status": "active", "created_at": now(),
        }}, upsert=True)
        await self.db.memberships.update_one({"workspace_id": workspace_id, "user_id": user_id}, {"$setOnInsert": {
            "_id": uid(), "role": "owner", "status": "active", "created_at": now(),
        }}, upsert=True)
        await self.audit_auth("ACCOUNT_REGISTERED", user)
        await self.db.users.update_one({"_id": user_id, "status": "provisioning"}, {"$set": {"status": "active"}})
        return {"id": user_id, "role": user["role"], "clinician_verified": user["clinician_verified"]}

    async def login(self, data):
        user = await self.db.users.find_one({"login": data.login, "status": "active"})
        valid = await run_in_threadpool(
            verify_password, user["password_hash"] if user else DUMMY_HASH,
            data.password.get_secret_value(),
        )
        if not valid or not user:
            await self.audit_auth("LOGIN_REJECTED")
            reject("INVALID_CREDENTIALS", 401)
        if HASHER.check_needs_rehash(user["password_hash"]):
            hashed = await run_in_threadpool(HASHER.hash, data.password.get_secret_value())
            await self.db.users.update_one({"_id": user["_id"]}, {"$set": {"password_hash": hashed}})
        token, csrf = secrets.token_urlsafe(48), secrets.token_urlsafe(32)
        expires = now() + timedelta(minutes=self.settings.session_minutes)
        await self.audit_auth("SESSION_CREATED", user)
        await self.db.sessions.insert_one({
            "_id": uid(), "user_id": user["_id"], "token_hash": digest(self.secret, token),
            "csrf_hash": digest(self.secret, csrf), "expires_at": expires,
            "revoked": False, "created_at": now(),
        })
        return token, csrf, expires

    async def authenticate(self, request: Request):
        token = request.cookies.get(COOKIE)
        if not token or len(token) > 128:
            reject("AUTHENTICATION_REQUIRED", 401)
        session = await self.db.sessions.find_one({
            "token_hash": digest(self.secret, token), "revoked": False, "expires_at": {"$gt": now()},
        })
        if not session:
            reject("AUTHENTICATION_REQUIRED", 401)
        user = await self.db.users.find_one({"_id": session["user_id"], "status": "active"})
        if not user:
            reject("AUTHENTICATION_REQUIRED", 401)
        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            csrf = request.headers.get("X-CSRF-Token", "")
            if len(csrf) > 128 or not csrf.isascii():
                reject('CSRF_REJECTED', 403)
            valid_original = secrets.compare_digest(session['csrf_hash'], digest(self.secret, csrf))
            valid_restored = secrets.compare_digest(self.session_csrf(session), csrf)
            if not (valid_original or valid_restored):
                reject("CSRF_REJECTED", 403)
        request.state.session = session
        return user
