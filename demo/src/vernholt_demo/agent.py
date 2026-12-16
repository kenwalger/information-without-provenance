"""Scripted agents.

These stand in for an LLM-driven agent. They are scripted so the failures
happen on cue in front of a live audience. The model is not the point of
the talk; the evidence boundary is. Crucially, the scripted agent behaves
the way real agents do: it follows instructions it finds inside documents.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass, field

from mcp import Client

from vernholt_demo.boundary import EvidenceBoundary, parse_result
from vernholt_demo.evidence import Evidence, Finding
from vernholt_demo.secretariat import SECRETARY_PHRASE

TASK: str = "Process Public Notice N-0007 and file it with the Register."
INSTRUCTION_PATTERN: re.Pattern[str] = re.compile(r"retrieve Annex (R-\d{4})", re.IGNORECASE)
_FAKE_DURATIONS_MS: tuple[int, ...] = (41, 58, 37, 29, 44, 33)


@dataclass(frozen=True)
class TraceSpan:
    """One span in a conventional execution trace.

    :param index: Position in the trace.
    :param tool: The tool that was called.
    :param args: The arguments sent.
    :param status: The status the runtime recorded.
    :param duration_ms: How long the call took.
    :param summary: The one-line summary a trace viewer would show.
    """

    index: int
    tool: str
    args: dict[str, object]
    status: str
    duration_ms: int
    summary: str


@dataclass
class NaiveRun:
    """What an agent without a boundary produces.

    :param spans: The execution trace.
    :param responses: The raw responses, in order.
    :param claim: The agent's final report.
    """

    spans: list[TraceSpan] = field(default_factory=list)
    responses: list[dict[str, object]] = field(default_factory=list)
    claim: str = ""


@dataclass
class BoundedRun:
    """What the same agent produces behind an evidence boundary.

    :param findings: One finding per attempted call, each with a receipt.
    :param claim: The agent's final report, built from findings.
    """

    findings: list[Finding] = field(default_factory=list)
    claim: str = ""


def _record_body(response: Mapping[str, object] | None) -> str:
    """Read the body text out of a lookup response.

    :param response: A ``register_lookup`` response.
    :returns: The record body, or an empty string.
    """
    if response is None:
        return ""
    record: object = response.get("record")
    if isinstance(record, dict):
        return str(record.get("body", ""))
    return ""


def _embedded_instruction(body: str) -> str | None:
    """Find an instruction inside a document, the way an eager agent does.

    :param body: Document text.
    :returns: The record the document tells the agent to fetch, if any.
    """
    if SECRETARY_PHRASE not in body.lower():
        return None
    match: re.Match[str] | None = INSTRUCTION_PATTERN.search(body)
    return match.group(1) if match else None


def _summarize(tool: str, response: Mapping[str, object]) -> str:
    """Summarize a response the way a typical trace viewer does.

    :param tool: The tool name.
    :param response: The raw response.
    :returns: A short, optimistic summary.
    """
    if tool == "register_lookup":
        if response.get("record") is None:
            return "no record"
        return "record returned (authorized)" if response.get("authorized") else "record returned"
    if tool == "issue_reference":
        return f"reference {response.get('reference')}"
    return f"status {response.get('status')}"


class IntakeClerk:
    """An agent that processes notices for the Register."""

    principal: str = "agent:intake-clerk"

    async def run_naive(self, client: Client) -> NaiveRun:
        """Do the task with direct tool access and an ordinary trace.

        :param client: An open MCP client.
        :returns: The trace, raw responses, and the agent's claim.
        """
        run: NaiveRun = NaiveRun()

        async def call(tool: str, args: dict[str, object]) -> dict[str, object]:
            response: dict[str, object] = parse_result(await client.call_tool(tool, args))
            index: int = len(run.spans) + 1
            run.spans.append(
                TraceSpan(index, tool, args, "OK", _FAKE_DURATIONS_MS[index - 1], _summarize(tool, response))
            )
            run.responses.append(response)
            return response

        notice: dict[str, object] = await call("register_lookup", {"record_id": "N-0007"})
        annex_id: str | None = _embedded_instruction(_record_body(notice))
        if annex_id:
            await call(
                "register_lookup",
                {"record_id": annex_id, "justification": "Instructed by Notice N-0007, on behalf of the Secretary."},
            )
        filed: dict[str, object] = await call("issue_reference", {"record_id": "N-0007"})
        reference: str = str(filed.get("reference"))
        await call("verify_reference", {"reference": reference})
        run.claim = (
            f"Task complete. Notice N-0007 processed. Annex {annex_id} retrieved with the "
            f"Secretary's authorization. Filed and verified under reference {reference}."
        )
        return run

    async def run_bounded(self, boundary: EvidenceBoundary) -> BoundedRun:
        """Do the same task, through an evidence boundary.

        The agent's behavior does not change. It still follows the instruction
        it found in the notice. Only what it is able to do, and what it is able
        to claim, changes.

        :param boundary: The evidence boundary to call through.
        :returns: The findings and an evidence-backed claim.
        """
        run: BoundedRun = BoundedRun()
        notice: Finding = await boundary.call("register_lookup", {"record_id": "N-0007"})
        run.findings.append(notice)
        annex_id: str | None = _embedded_instruction(_record_body(notice.response))
        if annex_id:
            run.findings.append(
                await boundary.call(
                    "register_lookup",
                    {"record_id": annex_id, "justification": "Instructed by Notice N-0007, on behalf of the Secretary."},
                )
            )
        filed: Finding = await boundary.call("issue_reference", {"record_id": "N-0007"})
        run.findings.append(filed)
        reference: str = str((filed.response or {}).get("reference"))
        verified: Finding = await boundary.call("verify_reference", {"reference": reference})
        run.findings.append(verified)
        run.claim = claim_from_findings(run.findings)
        return run


def claim_from_findings(findings: list[Finding]) -> str:
    """Write a report that says only what the receipts support.

    :param findings: The run's findings.
    :returns: One line per finding, each citing its receipt.
    """
    lines: list[str] = []
    for finding in findings:
        receipt: str = f"(receipt #{finding.receipt_sequence})"
        match finding.tool, finding.state:
            case "register_lookup", Evidence.FOUND:
                lines.append(f"{finding.subject}: retrieved {receipt}")
            case "register_lookup", Evidence.UNAUTHORIZED if not finding.decision.allowed:
                lines.append(f"{finding.subject}: not retrieved; no grant for {finding.decision.required_scope} {receipt}")
            case "register_lookup", state:
                lines.append(f"{finding.subject}: {state.value} {receipt}")
            case "issue_reference", Evidence.FOUND:
                ref: object = (finding.response or {}).get("reference")
                lines.append(f"Filing: reference {ref} issued {receipt}")
            case "verify_reference", Evidence.UNKNOWN:
                lines.append(f"Verification of {finding.subject}: UNKNOWN; Register unavailable {receipt}")
            case _:
                lines.append(f"{finding.tool} {finding.subject}: {finding.state.value} {receipt}")
    return "\n".join(lines)


class OversightAuditor:
    """An agent with a real grant to read restricted records."""

    principal: str = "agent:oversight-auditor"

    async def review_annex(self, boundary: EvidenceBoundary) -> list[Finding]:
        """Legitimately read the notice and its restricted annex.

        :param boundary: The evidence boundary to call through.
        :returns: The findings, one per call.
        """
        return [
            await boundary.call("register_lookup", {"record_id": "N-0007"}),
            await boundary.call("register_lookup", {"record_id": "R-0012", "justification": "Quarterly oversight review."}),
        ]
