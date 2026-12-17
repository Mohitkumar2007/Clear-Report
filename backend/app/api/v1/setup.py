from fastapi import Request

from app.core.errors import reject
from app.db.bootstrap import schema_ready
from app.services.accounts import Accounts


async def require_schema(request: Request):
    if not await schema_ready(request.app.state.db):
        reject("DATABASE_SETUP_REQUIRED", 503)
    if request.method == "POST" and request.url.path.startswith("/api/v1/auth/"):
        await Accounts(request.app.state.db, request.app.state.settings).limit(
            "auth-ip:" + (request.client.host if request.client else "unknown"), maximum=20,
        )
