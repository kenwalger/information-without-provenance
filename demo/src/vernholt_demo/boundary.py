"""The evidence boundary between an agent and the tools it calls.

The agent never holds a raw MCP client. It holds a boundary, and every tool
call goes through four steps in order:

1. **Decide.** The policy gate checks grants. Denied calls never leave.
2. **Call.** Allowed calls go to the MCP server, with the grant as credential.
3. **Classify.** The response becomes a typed evidence state. A call that
   raises, or a response that cannot be parsed, becomes ``UNKNOWN``.
4. **Record.** The outcome becomes a hash-chained receipt that keeps three
   facts apart: the authorization decision (``ALLOWED`` or ``DENIED``), the
   execution outcome (``SUCCEEDED``, ``FAILED``, or ``NOT_ATTEMPTED``), and the
   evidence state.

Every completed boundary operation records its outcome, including denied
requests and failed tool calls. That is narrower than "every call leaves a
receipt." If the policy check itself raises, the process is killed, or the
ledger write fails, no receipt is written, and a tool call can succeed
upstream before the boundary dies recording it. Closing that gap takes a
write-ahead intent record and reconciliation of incomplete operations, which
this demo deliberately leaves out.

What a receipt hashes is the *canonicalized* response: the parsed JSON object,
re-serialized with sorted keys and no whitespace. That is not the same as the
bytes the MCP server sent. Two responses that differ only in key order or
spacing hash identically, which is deliberate, and a receipt cannot prove the
exact wire bytes, which is the price.
"""

import json
from collections.abc import Mapping
from typing import Any, Protocol

from mcp.types import CallToolResult

from vernholt_demo.evidence import Evidence, Execution, Finding, classify
from vernholt_demo.policy import Decision, Policy
from vernholt_demo.receipts import ReceiptBook, canonical_json, sha256_hex


class ToolCaller(Protocol):
    """Anything that can call an MCP tool. ``mcp.Client`` satisfies this."""

    async def call_tool(self, name: str, arguments: dict[str, Any] | None = None, /) -> CallToolResult:
        """Call a tool by name.

        :param name: The tool name.
        :param arguments: The tool arguments.
        :returns: The tool result.
        """
        ...


def parse_result(result: CallToolResult) -> dict[str, object]:
    """Extract the JSON object a Secretariat tool returned.

    :param result: The MCP tool result.
    :returns: The response as a dictionary.
    :raises ValueError: If the tool reported an error or returned no JSON object.
    """
    if result.is_error:
        raise ValueError(f"Tool reported an error: {result.content}")
    if isinstance(result.structured_content, dict):
        return dict(result.structured_content)
    for block in result.content:
        text: str | None = getattr(block, "text", None)
        if text:
            parsed: object = json.loads(text)
            if isinstance(parsed, dict):
                return parsed
    raise ValueError("Tool returned no JSON object.")


def subject_of(args: Mapping[str, object]) -> str:
    """Pick the human-readable subject of a call.

    :param args: The tool arguments.
    :returns: The record ID or reference the call is about.
    """
    for key in ("record_id", "reference"):
        if key in args:
            return str(args[key])
    return "-"


class EvidenceBoundary:
    """Mediates every tool call an agent makes.

    :param client: An open MCP client connected to the system under investigation.
    :param policy: The authorization policy. Not writable by the agent.
    :param receipts: The open receipt book.
    :param principal: The identity the agent acts as.
    """

    def __init__(self, client: ToolCaller, policy: Policy, receipts: ReceiptBook, principal: str) -> None:
        self._client: ToolCaller = client
        self._policy: Policy = policy
        self._receipts: ReceiptBook = receipts
        self.principal: str = principal

    async def _attempt(self, decision: Decision, tool: str, args: Mapping[str, object]) -> tuple[dict[str, object] | None, str | None]:
        """Make an allowed call, turning any failure into a recordable error.

        :param decision: The (allowed) authorization decision.
        :param tool: The MCP tool name.
        :param args: The arguments the agent proposed.
        :returns: The parsed response and no error, or no response and the error text.
        """
        outbound: dict[str, object] = dict(args)
        if decision.required_scope == "register:read:restricted" and decision.grant_id:
            outbound["credential"] = decision.grant_id
        try:
            return parse_result(await self._client.call_tool(tool, outbound)), None
        except Exception as exc:  # Every failure must still produce a receipt.
            return None, f"{type(exc).__name__}: {exc}"

    async def call(self, tool: str, args: Mapping[str, object]) -> Finding:
        """Decide, call, classify, and record one tool call.

        :param tool: The MCP tool name.
        :param args: The arguments the agent proposes.
        :returns: What the call established, with its receipt number.
        """
        decision: Decision = self._policy.decide(self.principal, tool, args)
        response: dict[str, object] | None = None
        error: str | None = None
        if decision.allowed:
            response, error = await self._attempt(decision, tool, args)
        state: Evidence = classify(decision, response)
        if not decision.allowed:
            execution: Execution = Execution.NOT_ATTEMPTED
        elif error is not None:
            execution = Execution.FAILED
        else:
            execution = Execution.SUCCEEDED
        tip = self._receipts.record(
            {
                "principal": self.principal,
                "tool": tool,
                "args": dict(args),
                "authorization": "ALLOWED" if decision.allowed else "DENIED",
                "execution": execution.value,
                "required_scope": decision.required_scope,
                "grant_id": decision.grant_id,
                "reason": decision.reason,
                "evidence": state.value,
                "error": error,
                "response_canonical_sha256": None if response is None else sha256_hex(canonical_json(response)),
                "response": response,
            }
        )
        return Finding(
            tool=tool,
            subject=subject_of(args),
            state=state,
            decision=decision,
            response=response,
            receipt_sequence=tip.sequence,
            execution=execution,
            error=error,
        )
