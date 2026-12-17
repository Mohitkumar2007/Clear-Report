import asyncio

from pymongo import AsyncMongoClient
from pymongo.errors import PyMongoError

from app.core.config import Settings


def make_client(settings: Settings) -> AsyncMongoClient:
    return AsyncMongoClient(
        settings.mongodb_uri.get_secret_value(),
        appname="clearreport-phase0",
        serverSelectionTimeoutMS=2000,
        connectTimeoutMS=2000,
        socketTimeoutMS=2000,
        tz_aware=True,
    )


async def is_ready(client: AsyncMongoClient) -> bool:
    try:
        await asyncio.wait_for(client.admin.command("ping"), timeout=3)
        return True
    except (PyMongoError, TimeoutError):
        return False
