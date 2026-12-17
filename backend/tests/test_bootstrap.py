from unittest.mock import AsyncMock

from app.db.bootstrap import schema_ready


async def test_uninitialized_schema_cannot_be_used():
    db = AsyncMock()
    db.name = "clearreport"

    async def empty():
        if False:
            yield

    db.list_collections.return_value = empty()
    assert await schema_ready(db) is False
    db.create_collection.assert_not_called()
    db.command.assert_not_called()


async def test_preflight_rejects_other_databases():
    db = AsyncMock()
    db.name = "other"
    assert await schema_ready(db) is False
    db.list_collections.assert_not_called()
