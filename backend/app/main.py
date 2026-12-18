import asyncio
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pymongo.errors import PyMongoError
from starlette.exceptions import HTTPException

from app.api.v1.accounts import router as accounts_router
from app.api.v1.consents import router as consents_router
from app.api.v1.conversations import router as conversations_router
from app.api.v1.dashboards import router as dashboards_router
from app.api.v1.documents import router as documents_router
from app.api.v1.health_information import router as health_information_router
from app.api.v1.speech import router as speech_router
from app.core.config import ROOT, Settings
from app.db.bootstrap import schema_ready
from app.db.connection import is_ready, make_client
from app.services.providers import MockProviders
from app.services.rag.consent import external_chat_configured
from app.services.speech.consent import configured as speech_configured
from app.services.speech.providers import MockSttAdapter, MockTtsAdapter
from app.workers.local import run_local_worker


def create_app(settings: Settings | None = None) -> FastAPI:
    config = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.db_client = make_client(config)
        app.state.db = app.state.db_client[config.mongodb_database]
        app.state.settings = config
        app.state.upload_slots = asyncio.Semaphore(2)
        app.state.providers = MockProviders()
        app.state.speech_stt_provider = MockSttAdapter()
        app.state.speech_tts_provider = MockTtsAdapter()
        worker = (asyncio.create_task(run_local_worker(app.state.db, config))
                  if config.local_worker_enabled else None)
        try:
            yield
        finally:
            if worker:
                worker.cancel()
                with suppress(asyncio.CancelledError):
                    await worker
            await app.state.db_client.close()

    app = FastAPI(title='ClearReport — private synthetic runtime', version='0.6.0', lifespan=lifespan,
                  docs_url=None if config.serve_frontend else '/docs',
                  redoc_url=None if config.serve_frontend else '/redoc',
                  openapi_url=None if config.serve_frontend else '/openapi.json')
    app.include_router(accounts_router)
    app.include_router(documents_router)
    app.include_router(conversations_router)
    app.include_router(consents_router)
    app.include_router(dashboards_router)
    app.include_router(speech_router)
    app.include_router(health_information_router)
    app.add_middleware(
        CORSMiddleware, allow_origins=config.allowed_origins,
        allow_credentials=True, allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Content-Type", "X-CSRF-Token", "Idempotency-Key"],
    )
    if config.serve_frontend:
        app.add_middleware(TrustedHostMiddleware, allowed_hosts=['127.0.0.1', 'localhost', '[::1]'])

    @app.middleware("http")
    async def secure_response(request: Request, call_next):
        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            if request.headers.get("Origin") not in config.allowed_origins:
                return JSONResponse(status_code=403, content={"error": {"code": "ORIGIN_REJECTED"}},
                                    headers={"Cache-Control": "no-store"})
            maximum = (config.max_upload_mb * 1024 * 1024 + 65536
                       if request.url.path.endswith("/documents") else
                       5 * 1024 * 1024 + 65536
                       if request.url.path.endswith("/voice/transcribe") else 65536)
            chunks, total = [], 0
            async for chunk in request.stream():
                total += len(chunk)
                if total > maximum:
                    return JSONResponse(status_code=413, content={"error": {"code": "REQUEST_TOO_LARGE"}})
                chunks.append(chunk)
            request._body = b"".join(chunks)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers['X-Frame-Options'] = 'DENY'
        response.headers['Permissions-Policy'] = 'camera=(), geolocation=(), microphone=(self)'
        if config.serve_frontend:
            response.headers.setdefault('Content-Security-Policy',
                "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                "img-src 'self' data: blob:; media-src 'self' blob:; connect-src 'self'; "
                "object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        return response

    @app.exception_handler(Exception)
    async def unexpected_error(request: Request, error: Exception):
        return JSONResponse(status_code=500, content={"error": {"code": "INTERNAL_ERROR"}},
                            headers={"Cache-Control": "no-store"})

    @app.exception_handler(HTTPException)
    async def expected_error(request: Request, error: HTTPException):
        detail = error.detail if isinstance(error.detail, dict) else {"code": "NOT_FOUND" if error.status_code == 404 else "REQUEST_REJECTED"}
        return JSONResponse(status_code=error.status_code, content={"error": detail})

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, error: RequestValidationError):
        return JSONResponse(status_code=422, content={"error": {"code": "INVALID_REQUEST"}})

    @app.exception_handler(PyMongoError)
    async def database_error(request: Request, error: PyMongoError):
        return JSONResponse(status_code=503, content={"error": {"code": "DATABASE_UNAVAILABLE"}})

    @app.get("/api/v1/health/live")
    async def live():
        return {'status': 'ok', 'phase': 6, 'provider_mode': config.provider_mode, 'synthetic_only': True,
                'capabilities': {'groq_chat': external_chat_configured(config),
                                 'sarvam_stt': speech_configured(config, 'stt'),
                                 'sarvam_tts': speech_configured(config, 'tts')}}

    @app.get("/api/v1/health/ready")
    async def ready(request: Request):
        if not await is_ready(request.app.state.db_client):
            return JSONResponse(status_code=503, content={"error": {"code": "DATABASE_UNAVAILABLE"}})
        if not await schema_ready(request.app.state.db):
            return JSONResponse(status_code=503, content={"error": {"code": "DATABASE_SETUP_REQUIRED"}})
        return {"status": "ready", "scope": "synthetic_development"}

    if config.serve_frontend:
        build = ROOT / 'frontend' / 'dist'
        if not (build / 'index.html').is_file():
            raise RuntimeError('Build the frontend before starting the private runtime')
        app.mount('/', StaticFiles(directory=build, html=True), name='frontend')
    return app
