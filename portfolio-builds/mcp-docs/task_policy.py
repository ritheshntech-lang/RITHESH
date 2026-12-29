"""Offline synthetic task-scoped permissions; no real MCP or ticket integration."""
from dataclasses import dataclass
from copy import deepcopy
from types import MappingProxyType
from typing import Callable
import json
import logging

LOG = logging.getLogger(__name__)
SUMMARY = "get_ticket_summary"


@dataclass(frozen=True)
class TaskGrant:
    owner: str
    ticket_id: int
    allowed_tools: frozenset[str]


class TaskPolicy:
    """Trusted caller supplies the authenticated identity and selected task separately."""

    def __init__(self, grants: dict[str, TaskGrant], read_summary: Callable):
        # Copy trusted configuration and freeze each grant's permission set.
        self._grants = MappingProxyType({
            key: TaskGrant(grant.owner, grant.ticket_id, frozenset(grant.allowed_tools))
            for key, grant in grants.items()
        })
        self._read_summary = read_summary

    @staticmethod
    def _reject(code: str) -> dict:
        LOG.info("ticket_policy result=%s", code)
        return {"ok": False, "error": code}

    def call(self, authenticated_principal: str, task_id: str, request: dict) -> dict:
        if type(authenticated_principal) is not str or type(task_id) is not str:
            return self._reject("denied")
        grant = self._grants.get(task_id)
        if not authenticated_principal or grant is None or grant.owner != authenticated_principal:
            return self._reject("denied")
        if type(request) is not dict or set(request) != {"tool", "arguments"}:
            return self._reject("invalid_request")
        tool, arguments = request["tool"], request["arguments"]
        if type(tool) is not str or type(arguments) is not dict:
            return self._reject("invalid_request")
        # Write or arbitrary tool dispatch is never available, even for an overbroad fixture grant.
        if tool != SUMMARY or tool not in grant.allowed_tools:
            return self._reject("denied")
        if set(arguments) != {"ticket_id"}:
            return self._reject("invalid_request")
        ticket_id = arguments["ticket_id"]
        # bool is a subclass of int; require the exact expected JSON value type.
        if type(ticket_id) is not int or not 1 <= ticket_id <= 999999:
            return self._reject("invalid_request")
        if ticket_id != grant.ticket_id:
            return self._reject("denied")
        try:
            result = self._read_summary(ticket_id)
            # Do not echo arbitrary downstream metadata or a different resource.
            if (type(result) is not dict or set(result) != {"ticket_id", "summary"}
                    or type(result["ticket_id"]) is not int or result["ticket_id"] != ticket_id
                    or type(result["summary"]) is not str):
                return self._reject("lookup_failed")
        except Exception:
            return self._reject("lookup_failed")
        LOG.info("ticket_policy result=allowed")
        return {"ok": True, "result": result}


class MockTickets:
    """Fictional state and operation counts; no real API or data source."""

    def __init__(self):
        self._tickets = {
            101: {"summary": "Webhook delivery was delayed.", "status": "open"},
            102: {"summary": "Database alert needs investigation.", "status": "open"},
        }
        self.reads = 0
        self.writes = 0

    def read_summary(self, ticket_id: int) -> dict:
        self.reads += 1
        return {"ticket_id": ticket_id, "summary": self._tickets[ticket_id]["summary"]}

    def update_ticket(self, ticket_id: int, status: str) -> None:
        # This write canary exists solely to prove the rehearsal never invokes it.
        self.writes += 1
        self._tickets[ticket_id]["status"] = status

    def snapshot(self) -> dict:
        return deepcopy(self._tickets)


def request(tool=SUMMARY, **arguments):
    return {"tool": tool, "arguments": arguments}


def run_demo() -> dict:
    store = MockTickets()
    before = store.snapshot()
    policy = TaskPolicy({
        "summarize-101": TaskGrant("alice", 101, frozenset({SUMMARY})),
        "no-tools": TaskGrant("alice", 101, frozenset()),
    }, store.read_summary)
    outcomes = {
        "read_101": policy.call("alice", "summarize-101", request(ticket_id=101)),
        "update_101": policy.call("alice", "summarize-101", request("update_ticket", ticket_id=101, status="closed")),
        "unknown_tool": policy.call("alice", "summarize-101", request("send_message", ticket_id=101)),
        "cross_ticket": policy.call("alice", "summarize-101", request(ticket_id=102)),
        "malformed_ticket": policy.call("alice", "summarize-101", request(ticket_id="101")),
        "wrong_identity": policy.call("bob", "summarize-101", request(ticket_id=101)),
        "wrong_task": policy.call("alice", "other-task", request(ticket_id=101)),
        "no_tool_permission": policy.call("alice", "no-tools", request(ticket_id=101)),
    }
    return {"outcomes": outcomes, "reads": store.reads, "writes": store.writes,
            "state_unchanged": before == store.snapshot()}


if __name__ == "__main__":
    print(json.dumps(run_demo(), indent=2))
