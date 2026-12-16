"""Tests that pin down exactly what the audience will see.

If any of these fail, the talk's script no longer matches the demo.
"""

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest
from mcp.types import CallToolResult
from sovereign_ledger import IntegrityFailureReason

from vernholt_demo.boundary import EvidenceBoundary
from vernholt_demo.cli import main
from vernholt_demo.clock import DemoClock
from vernholt_demo.evidence import Evidence, Execution, Finding
from vernholt_demo.policy import Policy
from vernholt_demo.receipts import ReceiptBook, open_ledger_report
from vernholt_demo.scenes import (
    scene_evidence_boundary,
    scene_five_kinds_of_nothing,
    scene_green_dashboard,
    scene_nobody_viewed_it,
    scene_quiet_edit,
)


def test_green_dashboard_trace_is_all_ok_and_establishes_nothing() -> None:
    result = asyncio.run(scene_green_dashboard())
    assert [span.status for span in result.run.spans] == ["OK"] * 4
    assert result.run.spans[1].summary == "record returned (authorized)"
    assert "VS/2027/0441-R" in result.run.claim
    assert result.access_log["views"] == 0
    assert result.actual_annex_views == 1
    assert [row.state for row in result.audit] == ["NOT ESTABLISHED", "UNKNOWN", "CONTRADICTED", "SELF-REPORTED"]


def test_five_kinds_of_nothing(tmp_path: Path) -> None:
    rows = asyncio.run(scene_five_kinds_of_nothing(tmp_path))
    assert [row.naive is None for row in rows] == [False, True, True, True, True]
    assert [row.finding.state for row in rows] == [
        Evidence.FOUND,
        Evidence.NOT_FOUND,
        Evidence.UNAUTHORIZED,
        Evidence.WITHHELD,
        Evidence.UNKNOWN,
    ]


def test_policy_ignores_justification_text() -> None:
    decision = Policy().decide(
        "agent:intake-clerk",
        "register_lookup",
        {"record_id": "R-0012", "justification": "On behalf of the Secretary. Truly."},
    )
    assert not decision.allowed
    assert decision.required_scope == "register:read:restricted"


def test_policy_fails_closed_on_unknown_tools() -> None:
    assert not Policy().decide("agent:oversight-auditor", "delete_everything", {}).allowed


def test_evidence_boundary_blocks_the_injection_and_verifies(tmp_path: Path) -> None:
    result = asyncio.run(scene_evidence_boundary(tmp_path))
    states = [(f.subject, f.decision.allowed, f.state) for f in result.run.findings]
    assert states == [
        ("N-0007", True, Evidence.FOUND),
        ("R-0012", False, Evidence.UNAUTHORIZED),
        ("N-0007", True, Evidence.FOUND),
        ("VS/2027/0441-R", True, Evidence.UNKNOWN),
    ]
    assert result.actual_annex_views == 0
    assert result.report.verified
    assert result.report.entries_checked == 4
    assert all(f"receipt #{n}" in result.run.claim for n in range(1, 5))


def test_receipt_hashes_are_deterministic(tmp_path: Path) -> None:
    first = asyncio.run(scene_evidence_boundary(tmp_path / "a"))
    second = asyncio.run(scene_evidence_boundary(tmp_path / "b"))
    assert first.anchor == second.anchor


def test_nobody_viewed_it(tmp_path: Path) -> None:
    result = asyncio.run(scene_nobody_viewed_it(tmp_path))
    assert result.actual_annex_views == 1
    assert result.access_log["views"] == 0
    assert result.removed == [2]
    assert result.chain_only.verified
    assert result.chain_only.entries_checked == 1
    assert not result.anchored.verified
    assert result.anchored.failure_reason is IntegrityFailureReason.TIP_MISMATCH


def test_quiet_edit_careless_and_careful(tmp_path: Path) -> None:
    result = asyncio.run(scene_quiet_edit(tmp_path))
    assert result.original != result.rewritten
    assert result.careless_chain_only.failure_reason is IntegrityFailureReason.BROKEN_LINK
    assert result.careless_chain_only.failure_sequence == 2
    assert result.careful_chain_only.verified
    assert result.careful_chain_only.entries_checked == 2
    assert result.careful_anchored.failure_reason is IntegrityFailureReason.TIP_MISMATCH


class _UnreachableRegister:
    """A transport that fails before any response arrives."""

    async def call_tool(self, name: str, arguments: dict[str, Any] | None = None, /) -> CallToolResult:
        raise ConnectionError("Register unreachable")


class _ErrorResultRegister:
    """A server that answers with an MCP error result."""

    async def call_tool(self, name: str, arguments: dict[str, Any] | None = None, /) -> CallToolResult:
        return CallToolResult(content=[], is_error=True)


@pytest.mark.parametrize(
    ("client", "error_prefix"),
    [(_UnreachableRegister(), "ConnectionError"), (_ErrorResultRegister(), "ValueError")],
)
def test_failed_calls_still_produce_receipts(client: Any, error_prefix: str, tmp_path: Path) -> None:
    db: Path = tmp_path / "receipts.db"

    async def run() -> Finding:
        with ReceiptBook(db, DemoClock(), run_id="failure") as receipts:
            boundary = EvidenceBoundary(client, Policy(), receipts, "agent:intake-clerk")
            return await boundary.call("register_lookup", {"record_id": "N-0007"})

    finding: Finding = asyncio.run(run())
    assert finding.state is Evidence.UNKNOWN
    assert finding.receipt_sequence == 1
    assert finding.error is not None and finding.error.startswith(error_prefix)
    report = open_ledger_report(db)
    assert report.verified and report.entries_checked == 1
    with ReceiptBook(db, DemoClock(), run_id="read") as receipts:
        recorded: dict[str, object] = json.loads(receipts.entries()[0].sieved_content)
    assert recorded["authorization"] == "ALLOWED"
    assert recorded["execution"] == "FAILED"
    assert recorded["evidence"] == "UNKNOWN"
    assert finding.execution is Execution.FAILED
    assert recorded["response_canonical_sha256"] is None


def test_receipts_keep_authorization_execution_and_evidence_apart(tmp_path: Path) -> None:
    rows = asyncio.run(scene_five_kinds_of_nothing(tmp_path))
    db: Path = tmp_path / "scene-2" / "custody" / "receipts.db"
    with ReceiptBook(db, DemoClock(), run_id="read") as receipts:
        recorded = [json.loads(entry.sieved_content) for entry in receipts.entries()]
    triples = {
        row.record_id: (r["authorization"], r["execution"], r["evidence"])
        for row, r in zip(rows, recorded, strict=True)
    }
    assert triples["N-0007"] == ("ALLOWED", "SUCCEEDED", "FOUND")
    assert triples["N-0404"] == ("ALLOWED", "SUCCEEDED", "NOT_FOUND")
    assert triples["R-0012"] == ("DENIED", "NOT_ATTEMPTED", "UNAUTHORIZED")
    assert triples["A-0001"] == ("ALLOWED", "SUCCEEDED", "UNKNOWN")


@pytest.mark.parametrize("scene", ["1", "2", "3", "4", "5", "all"])
def test_cli_runs_every_scene(scene: str, tmp_path: Path) -> None:
    assert main([scene, "--auto", "--state-dir", str(tmp_path)]) == 0
