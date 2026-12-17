import io
from unittest.mock import Mock

import pytest
from fastapi import HTTPException
from PIL import Image
from pypdf import PdfWriter
from starlette.datastructures import Headers, UploadFile

from app.services.storage.private import PrivateStorage


def pdf_bytes(pages=1, encrypted=False):
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=200, height=200)
    if encrypted:
        writer.encrypt("synthetic-password")
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()


def image_bytes(format="PNG", size=(16, 16)):
    output = io.BytesIO()
    Image.new("RGB", size, "white").save(output, format=format)
    return output.getvalue()


def upload_file(data, name="synthetic.pdf", media="application/pdf"):
    return UploadFile(io.BytesIO(data), filename=name, headers=Headers({"content-type": media}))


@pytest.fixture
def storage(settings, tmp_path):
    settings.document_storage_root = tmp_path / "private"
    return PrivateStorage(settings)


@pytest.mark.parametrize("data,name,media,pages", [
    (pdf_bytes(2), "synthetic.pdf", "application/pdf", 2),
    (image_bytes(), "synthetic.png", "image/png", 1),
    (image_bytes("JPEG"), "synthetic.jpg", "image/jpeg", 1),
])
async def test_valid_upload_preserves_original(storage, data, name, media, pages):
    key, size, sha, metadata = await storage.stage(upload_file(data, name, media))
    assert size == len(data)
    assert len(sha) == 64
    assert metadata == {"page_count": pages, "media_type": media}
    assert storage.read(key) == data
    assert name not in str(storage.path(key))


@pytest.mark.parametrize("data,name,media", [
    (b"", "synthetic.pdf", "application/pdf"),
    (b"not a report", "synthetic.pdf", "application/pdf"),
    (b"%PDF-corrupt", "synthetic.pdf", "application/pdf"),
    (pdf_bytes(encrypted=True), "synthetic.pdf", "application/pdf"),
    (image_bytes(), "synthetic.pdf", "application/pdf"),
    (image_bytes()[:40], "synthetic.png", "image/png"),
    (pdf_bytes(), "../../synthetic.pdf", "application/pdf"),
    (pdf_bytes(), "synthetic.exe", "application/pdf"),
])
async def test_invalid_upload_is_rejected_and_removed(storage, data, name, media):
    with pytest.raises(HTTPException):
        await storage.stage(upload_file(data, name, media))
    assert not storage.root.exists() or list(storage.root.iterdir()) == []


async def test_size_page_and_pixel_limits(storage):
    storage.settings.max_upload_mb = 1
    for data in [b"x" * (1024 * 1024 + 1), pdf_bytes(2), image_bytes(size=(32, 32))]:
        storage.settings.max_pages = 1
        storage.settings.max_image_pixels = 100
        media, name = ("image/png", "synthetic.png") if data.startswith(b"\x89PNG") else ("application/pdf", "synthetic.pdf")
        with pytest.raises(HTTPException):
            await storage.stage(upload_file(data, name, media))
    assert list(storage.root.iterdir()) == []


@pytest.mark.parametrize("key", ["../outside", "a" * 32 + "/x", "C:\\outside", "", "g" * 32])
def test_storage_key_cannot_escape(storage, key):
    with pytest.raises(HTTPException):
        storage.path(key)


async def test_parser_resource_limits_remove_file(storage, monkeypatch):
    monitor = Mock()
    monitor.memory_info.return_value.rss = 1024 * 1024 * 1024
    monitor.cpu_times.return_value.user = 0
    monitor.cpu_times.return_value.system = 0
    monkeypatch.setattr("app.services.storage.private.psutil.Process", lambda pid: monitor)
    with pytest.raises(HTTPException) as error:
        await storage.stage(upload_file(pdf_bytes()))
    assert error.value.detail["code"] == "PARSER_RESOURCE_LIMIT"
    assert list(storage.root.iterdir()) == []
