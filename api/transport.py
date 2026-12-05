"""HTTP request body handling and frontend file serving."""

from collections.abc import AsyncGenerator
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from python_multipart.exceptions import FormParserError
from python_multipart.multipart import parse_options_header
from starlette._utils import get_route_path
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser
from starlette.requests import ClientDisconnect
from starlette.responses import FileResponse
from starlette.types import Receive, Scope, Send

from models.schemas import MAX_PDF_BYTES, ErrorCode, ResearchPilotError, ServiceError


UPLOAD_OPENAPI = {
    "requestBody": {
        "required": True,
        "content": {"multipart/form-data": {"schema": {
            "type": "object",
            "required": ["paper_id", "file"],
            "properties": {
                "paper_id": {"type": "string"},
                "file": {"type": "string", "format": "binary"},
            },
        }}},
    },
}

_MULTIPART_OVERHEAD_BYTES = 64 * 1024
_TOO_LARGE_MESSAGE = "PDF exceeds the 25 MB upload limit."


class _UploadTooLarge(MultiPartException):
    pass


async def _bounded_upload(request: Request) -> AsyncGenerator[bytes, None]:
    limit = MAX_PDF_BYTES + _MULTIPART_OVERHEAD_BYTES
    declared = request.headers.get("content-length", "").strip()
    if declared.isascii() and declared.isdecimal():
        digits = declared.lstrip("0") or "0"
        if len(digits) > len(str(limit)) or int(digits) > limit:
            raise _UploadTooLarge(_TOO_LARGE_MESSAGE)

    received = 0
    try:
        async for chunk in request.stream():
            received += len(chunk)
            if received > limit:
                raise _UploadTooLarge(_TOO_LARGE_MESSAGE)
            yield chunk
    except ClientDisconnect:
        raise MultiPartException("The upload was interrupted.") from None


class _PDFMultipartParser(MultiPartParser):
    def __init__(self, request: Request) -> None:
        super().__init__(request.headers, _bounded_upload(request), max_files=1, max_fields=1)
        self.file_bytes = 0
        self.complete = False

    def on_part_data(self, data: bytes, start: int, end: int) -> None:
        # Starlette's multipart part-size setting alone does not bound file parts.
        if self._current_part.file is not None:
            self.file_bytes += end - start
            if self.file_bytes > MAX_PDF_BYTES:
                raise _UploadTooLarge(_TOO_LARGE_MESSAGE)
        elif len(self._current_part.data) + end - start > _MULTIPART_OVERHEAD_BYTES:
            raise MultiPartException("The paper ID field is too long.")
        super().on_part_data(data, start, end)

    def on_end(self) -> None:
        self.complete = True

    def close_spools(self) -> None:
        # A truncated part may own a spool before it appears in the form data.
        for spool in self._files_to_close_on_error:
            if not spool.closed:
                spool.close()


def _invalid_form() -> RequestValidationError:
    return RequestValidationError([{
        "loc": ("body",), "msg": "Expected one paper_id field and one file in a complete multipart form.",
    }])


async def read_pdf_upload(request: Request) -> tuple[str, bytes, str]:
    media_type, params = parse_options_header(request.headers.get("content-type"))
    if media_type != b"multipart/form-data" or not params.get(b"boundary"):
        raise _invalid_form()

    parser = _PDFMultipartParser(request)
    try:
        form = await parser.parse()
        paper_id, file = form.get("paper_id"), form.get("file")
        if not parser.complete or not isinstance(paper_id, str) or not isinstance(file, UploadFile):
            raise _invalid_form()
        return paper_id, await file.read(), file.filename or "upload.pdf"
    except _UploadTooLarge:
        raise ResearchPilotError(ServiceError(
            code=ErrorCode.RP_PDF_TOO_LARGE, message=_TOO_LARGE_MESSAGE,
        )) from None
    except (FormParserError, MultiPartException):
        raise _invalid_form() from None
    finally:
        parser.close_spools()


def _frontend_file(root: Path, path: str) -> Path | None:
    relative = path.removeprefix("/")
    parts = relative.split("/")
    if (relative.startswith("/") or parts[0].casefold() == "api" or any(char in relative for char in "\\:\0")
            or any(part.endswith((".", " ")) for part in parts)):
        return None

    try:
        candidate = (root / relative).resolve()
        if not candidate.is_relative_to(root):
            return None
        if candidate.is_file():
            return candidate
        index = (root / "index.html").resolve()
        return index if index.is_relative_to(root) and index.is_file() else None
    except (OSError, RuntimeError, ValueError):
        return None


def mount_frontend(app: FastAPI, dist_dir: Path) -> None:
    if not dist_dir.is_dir():
        return

    root = dist_dir.resolve()
    default = app.router.default

    async def frontend(scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["method"] in {"GET", "HEAD"}:
            path = await run_in_threadpool(_frontend_file, root, get_route_path(scope))
            if path is not None:
                await FileResponse(path)(scope, receive, send)
                return
        await default(scope, receive, send)

    app.router.default = frontend
