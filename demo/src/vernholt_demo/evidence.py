"""Typed absence: five kinds of "nothing", kept apart.

``None`` answers the question "did I get a record?" It cannot answer "what
may I conclude?" or "what should happen next?" Those depend on *why* there
is no record, so the reason has to survive as a value, not a log line.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum

from vernholt_demo.policy import Decision


class Evidence(StrEnum):
    """What a lookup established."""

    FOUND = "FOUND"
    """The source returned the record."""

    NOT_FOUND = "NOT_FOUND"
    """The source answered, and it does not hold the record."""

    UNAUTHORIZED = "UNAUTHORIZED"
    """We are not permitted to know. Not even whether it exists."""

    WITHHELD = "WITHHELD"
    """It exists, and the source chose not to disclose it."""

    UNKNOWN = "UNKNOWN"
    """We could not check. No conclusion is available."""


class Execution(StrEnum):
    """What happened when the boundary tried to make a call.

    Kept separate from authorization: an allowed call that fails is still allowed.
    """

    SUCCEEDED = "SUCCEEDED"
    """The call returned a usable response."""

    FAILED = "FAILED"
    """The call was attempted and raised, or returned nothing usable."""

    NOT_ATTEMPTED = "NOT_ATTEMPTED"
    """The gate denied the call, so it never left the boundary."""


MEANING: dict[Evidence, tuple[str, str]] = {
    Evidence.FOUND: ("We hold a copy.", "Use it, with its receipt."),
    Evidence.NOT_FOUND: ("Absent, per this source, at this time.", "Safe to report as absent."),
    Evidence.UNAUTHORIZED: ("Nothing. Existence is not disclosed.", "Request a grant."),
    Evidence.WITHHELD: ("It exists. We may not see it.", "File a disclosure request."),
    Evidence.UNKNOWN: ("Nothing at all.", "Retry. Never report as absent."),
}
"""For each state: what you may conclude, and what to do next."""

_DETAIL_TO_EVIDENCE: dict[str, Evidence] = {
    "NO_SUCH_RECORD": Evidence.NOT_FOUND,
    "RESTRICTED": Evidence.UNAUTHORIZED,
    "WITHHELD": Evidence.WITHHELD,
    "MAINTENANCE": Evidence.UNKNOWN,
}


@dataclass(frozen=True)
class Finding:
    """One thing the boundary established, with the receipt that backs it.

    :param tool: The MCP tool involved.
    :param subject: What the call was about, such as a record ID or reference.
    :param state: The typed evidence state.
    :param decision: The authorization decision made before the call.
    :param response: What the Secretariat returned, or ``None`` if never asked.
    :param receipt_sequence: The ledger sequence number of the receipt.
    :param execution: What happened when the call was attempted, if it was.
    :param error: Why an allowed call produced no usable response, if it failed.
    """

    tool: str
    subject: str
    state: Evidence
    decision: Decision
    response: Mapping[str, object] | None
    receipt_sequence: int
    execution: Execution = Execution.SUCCEEDED
    error: str | None = None


def classify(decision: Decision, response: Mapping[str, object] | None) -> Evidence:
    """Turn a gate decision and a raw response into a typed evidence state.

    :param decision: The authorization decision.
    :param response: The parsed tool response, or ``None`` if the call was denied or failed.
    :returns: What the call actually established.
    """
    if not decision.allowed:
        return Evidence.UNAUTHORIZED
    if response is None:
        return Evidence.UNKNOWN
    detail: object = response.get("detail")
    if isinstance(detail, str) and detail in _DETAIL_TO_EVIDENCE:
        return _DETAIL_TO_EVIDENCE[detail]
    if decision.tool == "register_lookup":
        return Evidence.FOUND if response.get("record") is not None else Evidence.UNKNOWN
    if decision.tool == "verify_reference":
        return Evidence.FOUND if response.get("verified") is True else Evidence.UNKNOWN
    return Evidence.FOUND


def naive_lookup(response: Mapping[str, object]) -> object | None:
    """How most client code reads a lookup.

    :param response: The parsed tool response.
    :returns: The record, or ``None``. Every reason for ``None`` looks the same.
    """
    return response.get("record")
