"""API errors and the JSON error format shared by every endpoint.

{"error": {"code": "NO_SEAT", "message": "..."}}
"""

import logging

from flask import Flask, jsonify
from werkzeug.exceptions import HTTPException

logger = logging.getLogger(__name__)


class ApiError(Exception):
    """Raise anywhere in a request to return an error response."""

    status = 400
    code = "BAD_REQUEST"

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class InvalidJson(ApiError):
    status, code = 400, "INVALID_JSON"


class InvalidParameter(ApiError):
    status, code = 422, "INVALID_PARAMETER"


class NotFound(ApiError):
    status, code = 404, "NOT_FOUND"


class NoSeat(ApiError):
    status, code = 409, "NO_SEAT"


class NoPreference(ApiError):
    status, code = 409, "NO_PREFERENCE"


class NoAdjacentSeats(ApiError):
    status, code = 409, "NO_ADJACENT_SEATS"


class AlreadyCancelled(ApiError):
    status, code = 409, "ALREADY_CANCELLED"


def error_body(code: str, message: str) -> dict:
    return {"error": {"code": code, "message": message}}


def register_error_handlers(app: Flask) -> None:
    @app.errorhandler(ApiError)
    def handle_api_error(e: ApiError):
        return jsonify(error_body(e.code, e.message)), e.status

    @app.errorhandler(HTTPException)
    def handle_http_error(e: HTTPException):
        # Unknown path / wrong method etc. still answer with the JSON error format
        code = "NOT_FOUND" if e.code == 404 else e.name.upper().replace(" ", "_")
        return jsonify(error_body(code, e.description or e.name)), e.code

    @app.errorhandler(Exception)
    def handle_unexpected(e: Exception):
        logger.exception("unhandled error")
        return jsonify(error_body("INTERNAL_ERROR", "internal server error")), 500
