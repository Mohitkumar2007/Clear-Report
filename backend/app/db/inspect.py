"""Read-only diagnostics. Never enumerate patient data or change server configuration."""
import asyncio
import json

from pymongo.errors import PyMongoError

from app.core.config import Settings
from app.db.connection import make_client


async def inspect() -> dict:
    client = make_client(Settings())
    try:
        build = await client.admin.command("buildInfo")
        hello = await client.admin.command("hello")
        return {
            "connected": True,
            "server_version": build["version"],
            "replica_set": bool(hello.get("setName")),
            "vector_backend": "numpy",
            "native_search": "not probed; not required",
            "writes_performed": False,
        }
    except PyMongoError:
        return {"connected": False, "error_code": "DATABASE_UNAVAILABLE"}
    finally:
        await client.close()


if __name__ == "__main__":
    print(json.dumps(asyncio.run(inspect()), indent=2))
