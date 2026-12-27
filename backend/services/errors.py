from __future__ import annotations

import httpx
from openai import OpenAIError
from sarvamai.core.api_error import ApiError
from sqlalchemy.exc import SQLAlchemyError

# Explicit typed exception tuples so we never swallow KeyboardInterrupt, SystemExit,
# SyntaxError, AttributeError, or unexpected programming bugs behind bare `except Exception`.
UPSTREAM_ERRORS = (
    ApiError,
    OpenAIError,
    httpx.HTTPError,
    RuntimeError,
    ValueError,
    KeyError,
    TypeError,
    OSError,
)
DB_ERRORS = (SQLAlchemyError, ValueError, RuntimeError)
PARSE_ERRORS = (ValueError, TypeError, KeyError)
BUFFER_ERRORS = (OSError, ValueError, BufferError)
