import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.api.v1 import health
from app.core.config import get_settings
from app.core.exceptions import register_handlers
from app.core.logging import setup_logging

MAX_BODY = 12 * 1024 * 1024  # request size limit (file uploads will use a dedicated limit)


def create_app() -> FastAPI:
    setup_logging()
    s = get_settings()
    app = FastAPI(title="MediNexus AI API", version="0.1.0", description="Healthcare backend for MediNexus AI.")
    app.add_middleware(CORSMiddleware, allow_origins=s.cors_list, allow_credentials=True,
                       allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
                       allow_headers=["Authorization", "Content-Type", "X-Workspace-Role"])

    @app.middleware("http")
    async def base(request: Request, call_next):
        if int(request.headers.get("content-length") or 0) > MAX_BODY:
            from fastapi.responses import JSONResponse
            return JSONResponse({"success": False, "error": {"code": "PAYLOAD_TOO_LARGE", "message": "Request body too large"}}, status_code=413)
        resp = await call_next(request)
        resp.headers.update({"X-Request-ID": request.headers.get("x-request-id", uuid.uuid4().hex), "X-Content-Type-Options": "nosniff",
                             "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer", "Cache-Control": "no-store"})
        return resp

    register_handlers(app)
    app.include_router(health.router)
    app.include_router(api_router)
    return app


app = create_app()
