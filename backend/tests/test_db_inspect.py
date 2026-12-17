from unittest.mock import AsyncMock, call, patch

from pymongo.errors import OperationFailure

from app.db.inspect import inspect


async def test_inspection_only_uses_read_only_commands(settings):
    client = AsyncMock()
    client.admin.command.side_effect = [{"version": "8.2.6"}, {"isWritablePrimary": True}]
    with patch("app.db.inspect.Settings", return_value=settings), patch(
        "app.db.inspect.make_client", return_value=client
    ):
        result = await inspect()
    assert result["writes_performed"] is False
    assert result["replica_set"] is False
    assert client.admin.command.await_args_list == [call("buildInfo"), call("hello")]
    client.close.assert_awaited_once()


async def test_inspection_sanitizes_errors_and_closes(settings):
    client = AsyncMock()
    client.admin.command.side_effect = OperationFailure("SECRET_URI")
    with patch("app.db.inspect.Settings", return_value=settings), patch(
        "app.db.inspect.make_client", return_value=client
    ):
        result = await inspect()
    assert result == {"connected": False, "error_code": "DATABASE_UNAVAILABLE"}
    client.close.assert_awaited_once()
