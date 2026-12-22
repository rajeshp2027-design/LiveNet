"""Simple access control for actions that change state.

- If LIVENET_ADMIN_TOKEN is set: callers must send header X-Admin-Token.
- If not set: only requests from this computer (localhost) are accepted.
Read-only endpoints are not restricted.
"""
import hmac
from functools import wraps

from flask import current_app, jsonify, request

LOCAL_ADDRESSES = {"127.0.0.1", "::1"}


def require_admin(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        token = current_app.config.get("ADMIN_TOKEN")
        if token:
            supplied = request.headers.get("X-Admin-Token", "")
            if not hmac.compare_digest(supplied.encode(), token.encode()):
                return jsonify(error="Admin token missing or incorrect."), 403
        elif request.remote_addr not in LOCAL_ADDRESSES:
            return jsonify(
                error="This action is only allowed from the computer running LiveNet."
            ), 403
        return view(*args, **kwargs)

    return wrapper
