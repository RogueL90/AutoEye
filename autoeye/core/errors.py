"""Uniform JSON errors: {"error": {code, message, retryable, fields?, request_id}}."""

import contextvars
import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

log = logging.getLogger("autoeye.api")
request_id_var: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="")

_STATUS_CODES = {
    400: "bad_request",
    401: "unauthenticated",
    403: "forbidden",
    404: "not_found",
    405: "method_not_allowed",
    409: "conflict",
    410: "gone",
    413: "too_large",
    415: "unsupported_media_type",
    416: "range_not_satisfiable",
    422: "validation_failed",
    429: "rate_limited",
    503: "unavailable",
    507: "insufficient_storage",
}
_RETRYABLE = {429, 503, 507}


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, *, retryable: bool | None = None,
                 fields: dict | None = None, headers: dict | None = None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.retryable = status in _RETRYABLE if retryable is None else retryable
        self.fields = fields
        self.headers = headers or {}


def not_found(what: str = "Not found") -> ApiError:
    return ApiError(404, "not_found", what)


def feature_pending(feature: str) -> ApiError:
    return ApiError(503, "feature_pending", f"{feature} is not available in this build yet.", retryable=False)


def body(code: str, message: str, retryable: bool, fields: dict | None = None) -> dict:
    err = {"code": code, "message": message, "retryable": retryable, "request_id": request_id_var.get()}
    if fields:
        err["fields"] = fields
    return {"error": err}


def response(err: ApiError) -> JSONResponse:
    return JSONResponse(
        body(err.code, err.message, err.retryable, err.fields),
        status_code=err.status,
        headers=err.headers,
    )


def install(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api_error(_: Request, err: ApiError):
        return response(err)

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(_: Request, err: StarletteHTTPException):
        code = _STATUS_CODES.get(err.status_code, "error")
        headers = getattr(err, "headers", None)
        if isinstance(err.detail, dict) and "code" in err.detail:  # domain problem(...) details
            d = err.detail
            return response(ApiError(err.status_code, str(d["code"]), str(d.get("message", code)),
                                     retryable=bool(d.get("retryable", False)), headers=headers))
        message = err.detail if isinstance(err.detail, str) else code.replace("_", " ")
        return response(ApiError(err.status_code, code, message, headers=headers))

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, err: RequestValidationError):
        fields = {}
        for e in err.errors():
            loc = ".".join(str(p) for p in e.get("loc", ())[1:]) or "body"
            fields[loc] = e.get("msg", "invalid")
        return response(ApiError(422, "validation_failed", "Request did not match the contract.", fields=fields))

    @app.exception_handler(Exception)
    async def _unexpected(_: Request, err: Exception):
        log.exception("unhandled error request_id=%s", request_id_var.get())
        return response(ApiError(500, "internal", "Unexpected server error.", retryable=True))
