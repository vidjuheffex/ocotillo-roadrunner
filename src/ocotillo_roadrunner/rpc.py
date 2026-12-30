"""HTTP framing for explicitly registered Scheme services."""

import json
import re

from .transport import make_response, make_route


def service_name(name):
    """Validate a Scheme identifier before using it as a literal URL segment."""
    if not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_-]*", str(name)):
        raise ValueError("define-service: expected an ASCII service identifier")
    return str(name)


def _scalar(value):
    if isinstance(value, str):
        value.encode("utf-8")
        return True
    return type(value) is bool or type(value) is int and abs(value) < 2**53


def _reply(status, body):
    return make_response(
        status,
        [
            ("content-type", "application/json"),
            ("cache-control", "no-store"),
            ("x-content-type-options", "nosniff"),
        ],
        body,
    )


def service_route(name, arity, procedure):
    """Bind a single POST endpoint without dynamic name lookup or evaluation."""

    def dispatch(incoming):
        headers = incoming.request.headers
        if headers.getlist("content-type") != ["application/json"]:
            return _reply(415, '"Expected application/json"')
        try:
            args = json.loads(incoming.body.decode("utf-8"))
            if (
                not isinstance(args, list)
                or len(args) != arity
                or not all(map(_scalar, args))
            ):
                return _reply(400, '"Invalid arguments"')
        except (ValueError, RecursionError):
            return _reply(400, '"Invalid JSON"')
        try:
            return _reply(200, procedure(*args))
        except Exception:
            # Never expose server exceptions or Scheme irritants to callers.
            return _reply(500, '"Service failed"')

    return make_route("POST", "/_rpc/" + service_name(name), dispatch)
