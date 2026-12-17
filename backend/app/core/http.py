"""Bound external response bodies before buffering provider JSON."""
import json


async def bounded_post(client, url, *, maximum, **kwargs):
    async with client.stream('POST', url, **kwargs) as response:
        response.raise_for_status()
        chunks, size = [], 0
        async for chunk in response.aiter_bytes():
            size += len(chunk)
            if size > maximum:
                raise ValueError('Provider response exceeds size limit')
            chunks.append(chunk)
        return json.loads(b''.join(chunks))
