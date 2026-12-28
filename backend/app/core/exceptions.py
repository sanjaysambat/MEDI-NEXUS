import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

log = logging.getLogger("medinexus")


class AppError(Exception):
    def __init__(self, code: str, message: str, status: int = 400):
        self.code, self.message, self.status = code, message, status


def NotFound(what: str = "Resource") -> AppError:  # noqa: N802
    return AppError("RESOURCE_NOT_FOUND", f"{what} was not found", 404)


def Forbidden(msg: str = "You do not have permission to perform this action") -> AppError:  # noqa: N802
    return AppError("FORBIDDEN", msg, 403)


def Unauthorized(msg: str = "Authentication required") -> AppError:  # noqa: N802
    return AppError("UNAUTHORIZED", msg, 401)


def _body(code: str, message: str, details: object = None) -> dict:
    err: dict = {"code": code, "message": message}
    if details is not None:
        err["details"] = details
    return {"success": False, "error": err}


def register_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app(_: Request, e: AppError) -> JSONResponse:
        return JSONResponse(_body(e.code, e.message), status_code=e.status)

    @app.exception_handler(RequestValidationError)
    async def _val(_: Request, e: RequestValidationError) -> JSONResponse:
        details = [{"field": ".".join(map(str, x["loc"][1:])), "message": x["msg"]} for x in e.errors()]
        return JSONResponse(_body("VALIDATION_ERROR", "Invalid request data", details), status_code=422)

    @app.exception_handler(Exception)
    async def _any(_: Request, e: Exception) -> JSONResponse:
        log.exception("unhandled error")  # stack trace only in logs
        return JSONResponse(_body("INTERNAL_ERROR", "Something went wrong"), status_code=500)
