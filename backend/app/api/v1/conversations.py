from uuid import UUID

from fastapi import APIRouter, Depends, Request

from app.api.v1.accounts import AUTH
from app.api.v1.setup import require_schema
from app.core.errors import reject
from app.repositories.access import Access
from app.schemas.providers import ChatRequest, ConversationCreate
from app.services.rag.chat import GroundedChat
from app.services.synthetic_demo import require_verified_or_owned_demo

router = APIRouter(prefix="/api/v1", dependencies=[Depends(require_schema)])


@router.get("/patients/{patient_id}/conversations")
async def list_conversations(patient_id: UUID, request: Request, limit: int = 30,
                            offset: int = 0, user=AUTH):
    if not 1 <= limit <= 100 or not 0 <= offset <= 10000:
        reject("INVALID_PAGINATION", 422)
    mode = "doctor" if user["role"] == "clinician" else "patient"
    db = request.app.state.db
    await require_verified_or_owned_demo(db, request.app.state.settings, user, str(patient_id))
    scope = await Access(db).authorize(user["_id"], str(patient_id), "read")
    items = [{"id": row["_id"], "mode": row["mode"], "created_at": row["created_at"]}
             async for row in db.conversations.find({
                 **scope.filter(), "owner_id": user["_id"], "active": True, "mode": mode,
             }, {"_id": 1, "mode": 1, "created_at": 1})
             .sort("created_at", -1).skip(offset).limit(limit)]
    await Access(db).audit(scope, "CONVERSATIONS_LISTED", str(patient_id))
    await Access(db).authorize(user["_id"], str(patient_id), "read")
    return {"items": items, "limit": limit, "offset": offset}


@router.post("/patients/{patient_id}/conversations", status_code=201)
async def create_conversation(patient_id: UUID, body: ConversationCreate,
                              request: Request, user=AUTH):
    if body.mode == "doctor" and user["role"] != "clinician":
        reject("VERIFIED_CLINICIAN_REQUIRED", 403)
    if body.mode == "patient" and user["role"] != "patient":
        reject("PATIENT_ROLE_REQUIRED", 403)
    db = request.app.state.db
    await require_verified_or_owned_demo(db, request.app.state.settings, user, str(patient_id))
    scope = await Access(db).authorize(user["_id"], str(patient_id), "read")
    return await GroundedChat(db, request.app.state.settings, scope).create(user["_id"], body.mode)


@router.post("/conversations/{conversation_id}/messages")
async def create_message(conversation_id: UUID, body: ChatRequest, request: Request, user=AUTH):
    db = request.app.state.db
    conversation = await db.conversations.find_one({"_id": str(conversation_id), "owner_id": user["_id"], "active": True},
                                                    {"patient_id": 1, "workspace_id": 1})
    if not conversation:
        reject("NOT_FOUND")
    await require_verified_or_owned_demo(db, request.app.state.settings, user, conversation['patient_id'])
    scope = await Access(db).authorize(user["_id"], conversation["patient_id"], "read")
    if scope.workspace_id != conversation["workspace_id"]:
        reject("NOT_FOUND")
    return await GroundedChat(db, request.app.state.settings, scope).message(
        str(conversation_id), user["_id"], body
    )


@router.get("/conversations/{conversation_id}/messages")
async def list_messages(conversation_id: UUID, request: Request, limit: int = 30,
                        offset: int = 0, user=AUTH):
    if not 1 <= limit <= 100 or not 0 <= offset <= 10000:
        reject("INVALID_PAGINATION", 422)
    db = request.app.state.db
    conversation = await db.conversations.find_one({"_id": str(conversation_id), "owner_id": user["_id"], "active": True},
                                                    {"patient_id": 1, "workspace_id": 1})
    if not conversation:
        reject("NOT_FOUND")
    await require_verified_or_owned_demo(db, request.app.state.settings, user, conversation['patient_id'])
    scope = await Access(db).authorize(user["_id"], conversation["patient_id"], "read")
    if scope.workspace_id != conversation["workspace_id"]:
        reject("NOT_FOUND")
    items = [{"id": value["_id"], "role": value["role"], "payload": value["payload"],
              "created_at": value["created_at"]} async for value in db.messages.find({
                  **scope.filter(), "conversation_id": str(conversation_id), "owner_id": user["_id"],
              }, {"_id": 1, "role": 1, "payload": 1, "created_at": 1}).sort("created_at", 1).skip(offset).limit(limit)]
    return {"items": items, "limit": limit, "offset": offset}
