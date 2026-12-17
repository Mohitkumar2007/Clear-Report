"""Versioned, idempotent clearreport bootstrap with a scoped consent migration."""
import asyncio
import json

from pymongo import ASCENDING, IndexModel

from app.core.config import Settings
from app.db.connection import make_client

S = {"bsonType": "string", "minLength": 1}
D = {"bsonType": "date"}
DATE_OR_NULL = {"bsonType": ["date", "null"]}
B = {"bsonType": "bool"}
N = {"bsonType": "int", "minimum": 0}
A = {"bsonType": "array", "items": S}
SCOPE = {"workspace_id": S, "patient_id": S}


def schema(fields):
    fields = {"_id": S, "created_at": D, **fields}
    return {"$jsonSchema": {"bsonType": "object", "required": list(fields), "properties": fields}}


SCHEMAS = {
    "users": schema({"login": S, "password_hash": S, "role": {"enum": ["patient", "clinician"]},
                     "workspace_id": S, "status": {"enum": ["provisioning", "active", "disabled"]},
                     "clinician_verified": B, "language": S}),
    "workspaces": schema({"owner_id": S, "status": S}),
    "memberships": schema({"workspace_id": S, "user_id": S, "status": S, "role": S}),
    "patients": schema({"workspace_id": S, "owner_id": S, "label": S, "active": B}),
    "sessions": schema({"user_id": S, "token_hash": S, "csrf_hash": S, "expires_at": D, "revoked": B}),
    "patient_access_grants": schema({**SCOPE, "user_id": S, "granted_by": S,
                                      "permissions": A, "expires_at": D, "revoked": B}),
    "consent_records": schema({
        **SCOPE, "user_id": S, "purpose": S, "provider": S,
        "authorization_scope": S, "policy_version": S, "consented_at": D,
        "expires_at": D, "revoked": B, "revoked_at": DATE_OR_NULL,
    }),
    "documents": schema({**SCOPE, "uploaded_by": S, "storage_key": S, "sha256": S,
                         "media_type": S, "size_bytes": N, "page_count": N,
                         "document_version": {"bsonType": "int", "minimum": 1},
                         "idempotency_keys": A, "active": B, "status": S, "job_id": S,
                         "purge_pending": B}),
    "ingestion_jobs": schema({**SCOPE, "document_id": S, "document_version": N,
                              "requested_by": S, "state": S, "attempts": N,
                              "delivery_pending": B, "lease_until": D, "lease_token": S,
                              "next_dispatch_at": D, "page_count": N, "pages_processed": N,
                              "error_code": {"bsonType": ["string", "null"]}}),
    "document_pages": schema({**SCOPE, "document_id": S, "document_version": N,
                               "page_number": {"bsonType": "int", "minimum": 1},
                               "extraction_method": S, "raw_text": {"bsonType": "string"},
                               "normalized_text": {"bsonType": "string"}, "review_status": S,
                               "uncertainties": {"bsonType": "array"}, "provider_version": S}),
    "sources": schema({**SCOPE, "document_id": S, "document_version": N,
                       "page_number": {"bsonType": "int", "minimum": 1},
                       "exact_excerpt": {"bsonType": "string"},
                       "coordinates": {"bsonType": ["array", "null"]}, "active": B}),
    "observations": schema({**SCOPE, "document_id": S, "document_version": N,
                            "source_id": S, "raw_test_name": S, "value_raw": {"bsonType": ["string", "null"]},
                            "numeric_value": {"bsonType": ["double", "int", "null"]},
                            "unit_raw": {"bsonType": ["string", "null"]}, "review_status": S}),
    "medications": schema({**SCOPE, "document_id": S, "document_version": N,
                            "source_id": S, "raw_name": {"bsonType": ["string", "null"]}, "review_status": S}),
    "findings": schema({**SCOPE, "document_id": S, "document_version": N,
                         "source_id": S, "text_as_written": S, "review_status": S}),
    "review_events": schema({**SCOPE, "document_id": S, "document_version": N,
                              "source_id": S, "actor_id": S, "reason": S,
                              "before": {"bsonType": "object"}, "after": {"bsonType": "object"}}),
    "chunks": schema({**SCOPE, "document_id": S, "document_version": N,
                      "page_number": {"bsonType": "int", "minimum": 1}, "source_ids": A,
                      "text": S, "embedding_model": S, "embedding": {"bsonType": "array", "minItems": 1024, "maxItems": 1024,
                      "items": {"bsonType": ["double", "int"]}}, "review_status": S, "active": B}),
    "conversations": schema({**SCOPE, "owner_id": S, "mode": S, "active": B}),
    "messages": schema({**SCOPE, "conversation_id": S, "owner_id": S, "role": S,
                         "payload": {"bsonType": "object"}}),
    "audit_events": schema({"actor_id": S, "event": S, "workspace_id": S,
                            "patient_id": S, "object_id": S}),
    "rate_limits": schema({"count": N, "expires_at": D}),
}


def index(keys, name, **kwargs):
    return IndexModel([(key, ASCENDING) for key in keys], name=name, **kwargs)


INDEXES = {
    "users": [index(["login"], "unique_login", unique=True)],
    "memberships": [index(["workspace_id", "user_id"], "unique_membership", unique=True)],
    "patients": [index(["workspace_id", "owner_id", "active"], "patient_owner")],
    "sessions": [index(["token_hash"], "unique_session", unique=True),
                 index(["expires_at"], "expired_sessions", expireAfterSeconds=0)],
    "patient_access_grants": [index(["workspace_id", "patient_id", "user_id", "revoked", "expires_at"], "grant_access")],
    "consent_records": [
        index(["workspace_id", "patient_id", "user_id", "purpose"], "purpose_consent"),
        index(["workspace_id", "patient_id", "provider", "purpose", "policy_version",
               "revoked", "expires_at"], "active_provider_consent", unique=True,
              partialFilterExpression={"revoked": False}),
    ],
    "documents": [
        index(["workspace_id", "patient_id", "idempotency_keys"], "scoped_upload_key", unique=True),
        index(["workspace_id", "patient_id", "sha256"], "scoped_active_hash", unique=True,
              partialFilterExpression={"active": True}),
        index(["workspace_id", "patient_id", "report_date"], "document_history"),
    ],
    "ingestion_jobs": [
        index(["workspace_id", "patient_id", "document_id", "document_version"], "unique_document_job", unique=True),
        index(["state", "next_dispatch_at", "lease_until"], "dispatch_recovery"),
    ],
    "document_pages": [index(["workspace_id", "patient_id", "document_id", "document_version", "page_number"], "unique_scoped_page", unique=True)],
    "sources": [index(["workspace_id", "patient_id", "document_id", "document_version", "page_number"], "scoped_source_page")],
    "observations": [index(["workspace_id", "patient_id", "document_id", "document_version"], "scoped_observation")],
    "medications": [index(["workspace_id", "patient_id", "document_id", "document_version"], "scoped_medication")],
    "findings": [index(["workspace_id", "patient_id", "document_id", "document_version"], "scoped_finding")],
    "review_events": [index(["workspace_id", "patient_id", "document_id", "document_version"], "scoped_review")],
    "chunks": [index(["workspace_id", "patient_id", "document_id", "document_version", "active"], "scoped_chunk"),
               index(["workspace_id", "patient_id", "page_number"], "patient_chunk_page"),
               IndexModel([("workspace_id", ASCENDING), ("patient_id", ASCENDING), ("text", "text")],
                          name="scoped_chunk_text", default_language="none")],
    "conversations": [index(["workspace_id", "patient_id", "owner_id", "active"], "scoped_conversation")],
    "messages": [index(["workspace_id", "patient_id", "conversation_id", "created_at"], "conversation_messages")],
    "audit_events": [index(["workspace_id", "patient_id", "created_at"], "audit_scope")],
    "rate_limits": [index(["expires_at"], "ephemeral_limits", expireAfterSeconds=0)],
}


async def migrate_consent_v3_to_v4(db):
    """Revoke legacy consent rows; old records lack the provider-specific scope."""
    legacy = schema({**SCOPE, "user_id": S, "purpose": S, "version": S, "revoked": B})
    existing = {item["name"]: item async for item in await db.list_collections()}
    options = existing.get("consent_records", {}).get("options", {})
    if options.get("validator") != legacy:
        return False
    await db.consent_records.update_many({}, [{"$set": {
        "provider": "legacy",
        "authorization_scope": "legacy_unscoped",
        "policy_version": "legacy_revoked",
        "consented_at": "$created_at",
        "expires_at": "$created_at",
        "revoked": True,
        "revoked_at": "$created_at",
    }}])
    await db.command({
        "collMod": "consent_records", "validator": SCHEMAS["consent_records"],
        "validationLevel": "strict", "validationAction": "error",
    })
    return True


async def bootstrap(db):
    if db.name != "clearreport":
        raise RuntimeError("Bootstrap is restricted to clearreport")
    existing = {item["name"]: item async for item in await db.list_collections()}
    legacy_consent_schema = schema({**SCOPE, "user_id": S, "purpose": S, "version": S, "revoked": B})
    for name, validator in SCHEMAS.items():
        if name in existing:
            options = existing[name].get("options", {})
            if name == "consent_records" and options.get("validator") == legacy_consent_schema:
                continue
            if (options.get("validator") != validator
                    or options.get("validationLevel", "strict") != "strict"
                    or options.get("validationAction", "error") != "error"):
                raise RuntimeError(f"Schema mismatch in {name}; explicit migration required")
    await migrate_consent_v3_to_v4(db)
    existing = {item["name"]: item async for item in await db.list_collections()}
    for name, validator in SCHEMAS.items():
        if name in existing:
            options = existing[name].get("options", {})
            if (options.get("validator") != validator
                    or options.get("validationLevel", "strict") != "strict"
                    or options.get("validationAction", "error") != "error"):
                raise RuntimeError(f"Schema mismatch in {name}; explicit migration required")
        else:
            await db.create_collection(name, validator=validator, validationLevel="strict", validationAction="error")
        if name in INDEXES:
            await db[name].create_indexes(INDEXES[name])
    return {"database": "clearreport", "schema_version": 4, "collections": len(SCHEMAS)}


async def schema_ready(db):
    """Read-only preflight prevents writes to implicitly created, unvalidated collections."""
    if db.name != "clearreport":
        return False
    existing = {item["name"]: item async for item in await db.list_collections()}
    for name, validator in SCHEMAS.items():
        options = existing.get(name, {}).get("options", {})
        if (options.get("validator") != validator
                or options.get("validationLevel", "strict") != "strict"
                or options.get("validationAction", "error") != "error"):
            return False
        if name in INDEXES:
            actual = await db[name].index_information()
            for model in INDEXES[name]:
                expected = dict(model.document)
                match = actual.get(expected.pop("name"), {})
                for key, value in expected.items():
                    if key == "key":
                        value = list(value.items())
                        if any(direction == "text" for _, direction in value):
                            prefix = value[:-1]
                            actual_key = match.get("key", [])
                            if (actual_key[:len(prefix)] != prefix
                                    or actual_key[len(prefix):] != [("_fts", "text"), ("_ftsx", 1)]):
                                return False
                            continue
                    if match.get(key) != value:
                        return False
    return True


async def main():
    client = make_client(Settings())
    try:
        print(json.dumps(await bootstrap(client.clearreport)))
    finally:
        await client.close()


if __name__ == "__main__":
    asyncio.run(main())
