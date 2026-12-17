"""Explicit operator verification for synthetic demo accounts; no self-verification route."""
import argparse
import asyncio
from uuid import UUID

from app.core.config import Settings
from app.core.security import now, uid
from app.db.connection import make_client


async def verify(user_id):
    client = make_client(Settings())
    try:
        db = client.clearreport
        user = await db.users.find_one({"_id": user_id, "role": "clinician", "status": "active"})
        if not user:
            raise SystemExit("Active synthetic clinician account not found")
        await db.audit_events.insert_one({
            "_id": uid(), "actor_id": "local-operator", "event": "CLINICIAN_VERIFIED_SYNTHETIC",
            "workspace_id": user["workspace_id"], "patient_id": "none", "object_id": user_id,
            "created_at": now(),
        })
        await db.users.update_one({"_id": user_id}, {"$set": {"clinician_verified": True}})
        print("Synthetic clinician verified; this does not verify a professional license.")
    finally:
        await client.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("user_id", type=UUID)
    args = parser.parse_args()
    asyncio.run(verify(str(args.user_id)))
