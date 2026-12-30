"""HTTP framing for explicitly registered Scheme services."""

import json
import re

from .forms import Invalid, Redirect
from .transport import make_response, make_route


def service_name(name):
    """Validate a Scheme identifier before using it as a literal URL segment."""
    if not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_-]*", str(name)):
        raise ValueError("define-service: expected an ASCII service identifier")
    return str(name)


def _valid(value, depth=0):
    """Limit JSON to the Scheme codec's scalar and array representation."""
    if depth > 32:
        return False
    if isinstance(value, list):
        if not value or value[0] not in ("list", "vector", "record"):
            return False
        start = 1
        if value[0] == "record":
            if len(value) < 2 or not isinstance(value[1], str):
                return False
            value[1].encode("utf-8")
            start = 2
        return all(_valid(item, depth + 1) for item in value[start:])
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


def service_route(name, arity, decode, procedure):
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
                or not all(map(_valid, args))
            ):
                return _reply(400, '"Invalid arguments"')
            args = [
                decode(json.dumps(arg, ensure_ascii=False))
                if isinstance(arg, list)
                else arg
                for arg in args
            ]
        except Exception:
            return _reply(400, '"Invalid JSON"')
        try:
            result = procedure(*args)
            if isinstance(result, Redirect):
                return _reply(200, json.dumps(result.location))
            if isinstance(result, Invalid):
                return _reply(422, json.dumps(result.message))
            return _reply(200, result)
        except Exception:
            # Never expose server exceptions or Scheme irritants to callers.
            return _reply(500, '"Service failed"')

    return make_route("POST", "/_rpc/" + service_name(name), dispatch)
