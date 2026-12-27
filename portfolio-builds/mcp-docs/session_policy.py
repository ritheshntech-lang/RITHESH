"""Synthetic session-owner policy rehearsal; no authentication or HTTP transport.

The authenticated principal is supplied separately by a trusted test harness,
never from the model/tool payload. The original MCP stdio server is unchanged.
"""
from dataclasses import dataclass
import logging
from types import MappingProxyType
from typing import Callable
import re

from catalog import get_endpoint

LOG = logging.getLogger(__name__)


@dataclass(frozen=True)
class Session:
    owner: str
    readable_versions: frozenset[str]


class SessionPolicy:
    def __init__(self, sessions: dict[str, Session], lookup: Callable = get_endpoint):
        self._sessions = MappingProxyType(dict(sessions))
        self._lookup = lookup

    @staticmethod
    def _reject(code: str) -> dict:
        # Do not include caller arguments, session IDs, exception details, or credentials.
        LOG.info("docs_policy result=%s", code)
        return {"ok": False, "error": code}

    def call(self, authenticated_principal: str, session_id: str, request: dict) -> dict:
        """Invoke only the fixed read-only endpoint lookup after policy checks."""
        if type(authenticated_principal) is not str or type(session_id) is not str:
            return self._reject("denied")
        session = self._sessions.get(session_id)
        if not authenticated_principal or session is None or session.owner != authenticated_principal:
            return self._reject("denied")
        # A model cannot supply an identity or choose an arbitrary tool.
        if type(request) is not dict or set(request) != {"method", "path"}:
            return self._reject("invalid_request")
        method, path = request["method"], request["path"]
        if type(method) is not str or type(path) is not str or method not in {"GET", "POST"} or len(path) > 120:
            return self._reject("invalid_request")
        match = re.fullmatch(r"/(v[12])/(?:orders(?:/\{id\})?|status)", path)
        if not match:
            return self._reject("invalid_request")
        if match.group(1) not in session.readable_versions:
            return self._reject("denied")
        # v1 deprecation records may reference v2, so authorize the cross-version
        # metadata scope too, before consulting the catalog.
        if match.group(1) == "v1" and "v2" not in session.readable_versions:
            return self._reject("denied")
        try:
            result = self._lookup(method, path)
        except Exception:
            return self._reject("lookup_failed")
        LOG.info("docs_policy result=allowed")
        return {"ok": True, "result": result}
