"""Standalone subprocess: metadata validation only, no OCR or medical extraction."""
import json
import logging
import sys
import warnings


def inspect_file(path, max_pages, max_pixels):
    from PIL import Image
    from pypdf import PdfReader

    logging.disable(logging.CRITICAL)
    warnings.simplefilter("error")
    with open(path, "rb") as source:
        signature = source.read(8)
    if signature.startswith(b"%PDF-"):
        reader = PdfReader(path, strict=True)
        if reader.is_encrypted:
            return {"error": "ENCRYPTED_DOCUMENT"}
        count = len(reader.pages)
        if not 1 <= count <= max_pages:
            return {"error": "PAGE_LIMIT"}
        root = reader.trailer["/Root"]
        if any(key in root for key in ["/OpenAction", "/AA"]) or any(
            key in root.get("/Names", {}) for key in ["/JavaScript", "/EmbeddedFiles"]
        ):
            return {"error": "ACTIVE_PDF_CONTENT"}
        for page in reader.pages:
            width, height = float(page.mediabox.width), float(page.mediabox.height)
            if not (0 < width <= 20000 and 0 < height <= 20000) or "/AA" in page:
                return {"error": "INVALID_DIMENSIONS"}
        return {"media_type": "application/pdf", "page_count": count}
    if signature == b"\x89PNG\r\n\x1a\n" or signature.startswith(b"\xff\xd8\xff"):
        Image.MAX_IMAGE_PIXELS = max_pixels
        with Image.open(path) as image:
            if image.format not in {"PNG", "JPEG"} or getattr(image, "n_frames", 1) != 1:
                return {"error": "UNSUPPORTED_IMAGE"}
            if not 0 < image.width * image.height <= max_pixels:
                return {"error": "PIXEL_LIMIT"}
            media = "image/png" if image.format == "PNG" else "image/jpeg"
            image.verify()
        with Image.open(path) as image:
            image.load()
        return {"media_type": media, "page_count": 1}
    return {"error": "INVALID_SIGNATURE"}


if __name__ == "__main__":
    try:
        # POSIX hard limits supplement cross-platform parent monitoring.
        if sys.platform != "win32":
            import resource
            memory = int(sys.argv[4]) * 1024 * 1024
            resource.setrlimit(resource.RLIMIT_AS, (memory, memory))
            resource.setrlimit(resource.RLIMIT_CPU, (5, 5))
        result = inspect_file(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]))
    except Exception:  # noqa: BLE001 -- parser boundary must not expose arbitrary library errors
        result = {"error": "MALFORMED_DOCUMENT"}
    print(json.dumps(result))
