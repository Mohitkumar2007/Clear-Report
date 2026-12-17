from dataclasses import dataclass

from app.core.errors import reject
from app.core.security import now, uid


@dataclass(frozen=True)
class Scope:
    workspace_id: str
    patient_id: str
    actor_id: str

    def filter(self):
        return {"workspace_id": self.workspace_id, "patient_id": self.patient_id}


class Access:
    def __init__(self, db):
        self.db = db

    async def authorize(self, actor_id: str, patient_id: str, permission="read") -> Scope:
        user = await self.db.users.find_one({"_id": actor_id, "status": "active"})
        patient = await self.db.patients.find_one({"_id": patient_id, "active": True})
        if not user or not patient:
            reject("NOT_FOUND")
        workspace_id = patient["workspace_id"]
        membership = await self.db.memberships.find_one({
            "workspace_id": workspace_id, "user_id": actor_id, "status": "active",
        })
        workspace = await self.db.workspaces.find_one({"_id": workspace_id, "status": "active"})
        if not membership or not workspace:
            reject("NOT_FOUND")
        if patient["owner_id"] != actor_id:
            if permission == "manage" or user["role"] != "clinician" or not user["clinician_verified"]:
                reject("NOT_FOUND")
            grant = await self.db.patient_access_grants.find_one({
                "workspace_id": workspace_id, "patient_id": patient_id, "user_id": actor_id,
                "revoked": False, "expires_at": {"$gt": now()}, "permissions": permission,
            })
            if not grant:
                reject("NOT_FOUND")
        return Scope(workspace_id, patient_id, actor_id)

    async def object_scope(self, collection, object_id: str, actor_id: str, permission="read"):
        # Metadata-only resolver. No content is fetched until scope is authorized.
        locator = await self.db[collection].find_one(
            {"_id": object_id}, {"patient_id": 1, "workspace_id": 1}
        )
        if not locator:
            reject("NOT_FOUND")
        scope = await self.authorize(actor_id, locator["patient_id"], permission)
        if scope.workspace_id != locator["workspace_id"]:
            reject("NOT_FOUND")
        return scope

    async def audit(self, scope: Scope, event: str, object_id: str):
        await self.db.audit_events.insert_one({
            "_id": uid(), "created_at": now(), "actor_id": scope.actor_id,
            **scope.filter(), "event": event, "object_id": object_id,
        })


class PatientRepository:
    """Every content operation rechecks current authorization; never cache grants."""

    def __init__(self, db, scope: Scope):
        self.db, self.scope = db, scope
        self.access = Access(db)

    async def check(self, permission="read"):
        current = await self.access.authorize(self.scope.actor_id, self.scope.patient_id, permission)
        if current != self.scope:
            reject("NOT_FOUND")

    async def document(self, document_id, permission="read"):
        await self.check(permission)
        result = await self.db.documents.find_one({
            **self.scope.filter(), "_id": document_id, "active": True,
        })
        if not result:
            reject("NOT_FOUND")
        return result

    async def job(self, job_id):
        await self.check()
        result = await self.db.ingestion_jobs.find_one({**self.scope.filter(), "_id": job_id})
        if not result:
            reject("NOT_FOUND")
        await self.document(result["document_id"])
        return result
