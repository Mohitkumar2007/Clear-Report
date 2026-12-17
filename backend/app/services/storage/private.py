import asyncio
import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path

import psutil

from app.core.errors import reject
from app.core.security import uid


class PrivateStorage:
    def __init__(self, settings):
        self.settings = settings
        self.root = settings.document_storage_root.resolve()

    def path(self, key):
        if not isinstance(key, str) or not re.fullmatch(r"[0-9a-f]{32}", key):
            reject("INVALID_STORAGE_KEY", 400)
        path = self.root / key
        if path.is_symlink() or path.resolve().parent != self.root:
            reject("INVALID_STORAGE_KEY", 400)
        return path

    async def stage(self, upload):
        extensions = {"pdf": "application/pdf", "png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg"}
        name = upload.filename or ""
        extension = name.rsplit(".", 1)[-1].lower()
        if any(value in name for value in ["/", "\\", "\x00"]) or extensions.get(extension) != upload.content_type:
            reject("UNSUPPORTED_FILE_TYPE", 415)
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        key = uid().replace("-", "")
        path = self.path(key)
        size, sha = 0, hashlib.sha256()
        try:
            with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as target:
                while chunk := await upload.read(65536):
                    size += len(chunk)
                    if size > self.settings.max_upload_mb * 1024 * 1024:
                        reject("FILE_TOO_LARGE", 413)
                    sha.update(chunk)
                    target.write(chunk)
                target.flush()
                os.fsync(target.fileno())
            if size == 0:
                reject("EMPTY_DOCUMENT", 422)
            metadata = await self.validate(key)
            if metadata["media_type"] != upload.content_type:
                reject("CONTENT_TYPE_MISMATCH", 415)
            return key, size, sha.hexdigest(), metadata
        except BaseException:
            path.unlink(missing_ok=True)
            raise

    async def validate(self, key):
        path = self.path(key)
        if not path.is_file():
            reject("STORAGE_UNAVAILABLE", 503)
        parser = Path(__file__).with_name("parser.py")
        process = await asyncio.create_subprocess_exec(
            sys.executable, "-I", str(parser), str(path), str(self.settings.max_pages),
            str(self.settings.max_image_pixels), str(self.settings.parser_memory_mb),
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
        )
        start = time.monotonic()
        try:
            try:
                monitor = psutil.Process(process.pid)
            except psutil.NoSuchProcess:
                monitor = None
            while process.returncode is None:
                if time.monotonic() - start > self.settings.parser_timeout_seconds:
                    reject("PARSER_RESOURCE_LIMIT", 422)
                try:
                    if monitor is None:
                        break
                    times = monitor.cpu_times()
                    if (monitor.memory_info().rss > self.settings.parser_memory_mb * 1024 * 1024
                            or times.user + times.system > 5):
                        reject("PARSER_RESOURCE_LIMIT", 422)
                except psutil.NoSuchProcess:
                    break
                await asyncio.sleep(0.025)
            output, _ = await process.communicate()
            if process.returncode != 0 or len(output) > 2048:
                reject("PARSER_RESOURCE_LIMIT", 422)
            try:
                result = json.loads(output)
            except (ValueError, UnicodeError):
                reject("MALFORMED_DOCUMENT", 422)
            if "error" in result:
                reject(result["error"], 422)
            return result
        finally:
            if process.returncode is None:
                process.kill()
            await process.wait()

    def remove(self, key):
        self.path(key).unlink(missing_ok=True)

    def read(self, key):
        path = self.path(key)
        if not path.is_file() or path.stat().st_size > self.settings.max_upload_mb * 1024 * 1024:
            reject("STORAGE_UNAVAILABLE", 503)
        return path.read_bytes()
