"""Native and enhanced submissions to services declared on a page."""

import json
import re
from dataclasses import dataclass, replace
from urllib.parse import parse_qsl

from .transport import make_response, make_route


@dataclass(frozen=True)
class Invalid:
    """A deliberately public validation message returned by a service."""

    field: str
    message: str


@dataclass(frozen=True)
class Redirect:
    """A local destination for a successful service call."""

    location: str


def local_redirect(location):
    """Accept only root-relative, header-safe URL references."""
    url = str(location)
    if not re.fullmatch(r"/(?!/)[!-~]*", url) or "\\" in url:
        raise ValueError("redirect: expected a local URL")
    return Redirect(url)


def validation_error(field, message):
    """Convert explicitly public Scheme strings at the host boundary."""
    return Invalid(str(field), str(message))


def _read_fields(incoming):
    """Read one UTF-8 value per successful control, including empty strings."""
    body = incoming.body.decode("utf-8")
    if re.search(r"%(?![a-fA-F0-9]{2})", body):
        raise ValueError("Malformed form escape")
    pairs = parse_qsl(
        body,
        keep_blank_values=True,
        strict_parsing=True,
        errors="strict",
        max_num_fields=1024,
    )
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate field")
    return fields


def form_route(path, actions, render):
    """Bind only the page's explicitly referenced form services.

    Args:
        path: Page route, including any path parameters.
        actions: Service names, ordered field names and Scheme callbacks.
        render: Render a native response with local feedback.
    """
    services = {}
    for name, names, invoke in actions:
        keys = tuple(map(str, names))
        if "__rr_action" in keys:
            raise ValueError("form: __rr_action is reserved")
        services[str(name)] = keys, invoke

    def dispatch(incoming):
        request = incoming.request
        headers = request.headers
        origin = f"{request.url.scheme}://{request.url.netloc}"
        if headers.getlist("origin") != [origin]:
            return make_response(403, [], "Expected same-origin form")
        types = headers.getlist("content-type")
        if len(types) != 1 or not re.fullmatch(
            r"application/x-www-form-urlencoded(?:;\s*charset=utf-8)?", types[0], re.I
        ):
            return make_response(415, [], "Expected URL-encoded form")
        try:
            fields = _read_fields(incoming)
            action = fields.pop("__rr_action")
            keys, invoke = services[action]
            if set(fields) != set(keys):
                raise ValueError("Wrong fields")
        except (ValueError, KeyError):
            return make_response(400, [], "Invalid form fields")

        enhanced = headers.get("accept") == "application/json"
        status, field = 200, ""
        try:
            result = invoke(*(fields[key] for key in keys))
            if isinstance(result, Redirect):
                headers = [("cache-control", "no-store")]
                if enhanced:
                    return make_response(
                        200,
                        headers + [("content-type", "application/json")],
                        json.dumps({"redirect": result.location}),
                    )
                return make_response(303, headers + [("location", result.location)], "")
            if isinstance(result, Invalid):
                if result.field not in keys:
                    raise ValueError("Unknown field")
                status, field, message = 422, result.field, result.message
            else:
                message = str(result)
        except Exception:
            status, message = 500, "Submission failed."
        if enhanced:
            return make_response(
                status,
                [("content-type", "application/json"), ("cache-control", "no-store")],
                json.dumps({"message": message, "field": field}),
            )
        state = {200: "success", 422: "invalid", 500: "error"}[status]
        page = render(
            incoming,
            action,
            state,
            field,
            message,
            lambda key: fields.get(str(key), False),
        )
        return replace(
            page,
            status=status,
            headers=page.headers + ((b"cache-control", b"no-store"),),
        )

    return make_route("POST", path, dispatch)
