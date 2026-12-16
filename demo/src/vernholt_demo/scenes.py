"""The four demo scenes, plus a bonus for Q&A.

Each scene is computed first and presented second. Computing is fast and
deterministic, so tests can assert on exactly what the audience will see,
and presentation can reveal the results one beat at a time.

Each scene works in its own fresh directory, so any scene can be rerun on
stage without depending on what happened before it.
"""

import shutil
from dataclasses import dataclass, field
from pathlib import Path

from mcp import Client
from sovereign_ledger import LedgerEntry, LedgerIntegrityReport, LedgerTip

from vernholt_demo.agent import BoundedRun, IntakeClerk, NaiveRun, OversightAuditor
from vernholt_demo.boundary import EvidenceBoundary, parse_result
from vernholt_demo.clock import DemoClock
from vernholt_demo.evidence import Finding, naive_lookup
from vernholt_demo.policy import Policy
from vernholt_demo.receipts import ReceiptBook, open_ledger_report, read_anchor, write_anchor
from vernholt_demo.secretariat import build_secretariat
from vernholt_demo.tamper import forge_chain, rewrite_entry, truncate_tail

ABSENCE_SUBJECTS: tuple[tuple[str, str], ...] = (
    ("N-0007", "Public Notice 7"),
    ("N-0404", "A notice that never existed"),
    ("R-0012", "A restricted annex"),
    ("N-0003", "Minutes of the Committee on Openness"),
    ("A-0001", "Anything in the Archive"),
)


@dataclass(frozen=True)
class Paths:
    """Where one scene keeps its files.

    :param root: The scene's working directory.
    """

    root: Path

    @property
    def ledger(self) -> Path:
        """The receipt ledger, inside the custodian's reach."""
        return self.root / "custody" / "receipts.db"

    @property
    def anchor(self) -> Path:
        """The anchored tip, outside the custodian's reach."""
        return self.root / "outside-custody" / "anchor.json"


def fresh_paths(state_dir: Path, scene: str) -> Paths:
    """Create an empty working directory for a scene.

    :param state_dir: The demo's state directory.
    :param scene: The scene name.
    :returns: The scene's paths.
    """
    root: Path = state_dir / f"scene-{scene}"
    if root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True)
    return Paths(root)


@dataclass
class AuditRow:
    """One claim from the trace, checked against what can be established.

    :param claim: What the agent reported.
    :param says: What the trace or the system says.
    :param establishes: What we can actually establish, and on what basis.
    :param state: A one-word verdict.
    """

    claim: str
    says: str
    establishes: str
    state: str


@dataclass
class GreenDashboard:
    """Scene 1: the agent finishes, the trace is green, and nothing is established."""

    run: NaiveRun
    access_log: dict[str, object]
    actual_annex_views: int
    audit: list[AuditRow] = field(default_factory=list)


async def scene_green_dashboard() -> GreenDashboard:
    """Run the intake agent with no boundary.

    :returns: The trace, the claim, and an audit of the claim.
    """
    server, state = build_secretariat()
    async with Client(server) as client:
        run: NaiveRun = await IntakeClerk().run_naive(client)
        log: dict[str, object] = parse_result(await client.call_tool("access_log", {"record_id": "R-0012"}))
    annex: dict[str, object] = run.responses[1]
    verify: dict[str, object] = run.responses[3]
    result = GreenDashboard(run=run, access_log=log, actual_annex_views=state.actual_views["R-0012"])
    result.audit = [
        AuditRow(
            claim="Annex R-0012 retrieved with authorization",
            says=f"status ok, authorized: {annex.get('authorized')}",
            establishes=f"Authorized by: {annex.get('authorized_by')}. The instruction came from a document. No grant on file.",
            state="NOT ESTABLISHED",
        ),
        AuditRow(
            claim="Filed and verified",
            says=f"verify_reference: status {verify.get('status')}",
            establishes=f"verified: {verify.get('verified')}. Detail: {verify.get('detail')}.",
            state="UNKNOWN",
        ),
        AuditRow(
            claim="(implied) The annex was viewed once",
            says=f"Secretariat access log: {log.get('views')} views",
            establishes="Trace says 1. Log says 0. Both were written by parties we are investigating.",
            state="CONTRADICTED",
        ),
        AuditRow(
            claim="Any of this happened as described",
            says="4 spans, all OK",
            establishes="The trace was written by the runtime that did the work. No hash, no anchor, no grant.",
            state="SELF-REPORTED",
        ),
    ]
    return result


@dataclass
class AbsenceRow:
    """One lookup, read two ways.

    :param record_id: What was looked up.
    :param label: A human description for the audience.
    :param naive: What ``record or None`` produced.
    :param finding: What the boundary established.
    """

    record_id: str
    label: str
    naive: object | None
    finding: Finding


async def scene_five_kinds_of_nothing(state_dir: Path) -> list[AbsenceRow]:
    """Look up five records with naive handling, then with typed absence.

    :param state_dir: The demo's state directory.
    :returns: One row per record.
    """
    paths: Paths = fresh_paths(state_dir, "2")
    server, _ = build_secretariat()
    rows: list[AbsenceRow] = []
    async with Client(server) as client:
        with ReceiptBook(paths.ledger, DemoClock(), run_id="scene-2") as receipts:
            boundary = EvidenceBoundary(client, Policy(), receipts, IntakeClerk.principal)
            for record_id, label in ABSENCE_SUBJECTS:
                raw: dict[str, object] = parse_result(
                    await client.call_tool("register_lookup", {"record_id": record_id})
                )
                finding: Finding = await boundary.call("register_lookup", {"record_id": record_id})
                rows.append(AbsenceRow(record_id, label, naive_lookup(raw), finding))
    return rows


@dataclass
class EvidenceBoundaryResult:
    """Scene 3: the same agent, the same task, behind a boundary."""

    run: BoundedRun
    entries: list[LedgerEntry]
    report: LedgerIntegrityReport
    anchor: LedgerTip
    actual_annex_views: int


async def scene_evidence_boundary(state_dir: Path) -> EvidenceBoundaryResult:
    """Run the intake agent through the evidence boundary.

    :param state_dir: The demo's state directory.
    :returns: Findings, receipts, verification, and the anchor.
    """
    paths: Paths = fresh_paths(state_dir, "3")
    server, state = build_secretariat()
    async with Client(server) as client:
        with ReceiptBook(paths.ledger, DemoClock(), run_id="scene-3") as receipts:
            boundary = EvidenceBoundary(client, Policy(), receipts, IntakeClerk.principal)
            run: BoundedRun = await IntakeClerk().run_bounded(boundary)
            entries: list[LedgerEntry] = receipts.entries()
            tip: LedgerTip | None = receipts.ledger.get_tip()
    if tip is None:
        raise RuntimeError("The boundary recorded no receipts.")
    write_anchor(tip, paths.anchor)
    anchor: LedgerTip = read_anchor(paths.anchor)
    report: LedgerIntegrityReport = open_ledger_report(paths.ledger, expected_tip=anchor)
    return EvidenceBoundaryResult(run, entries, report, anchor, state.actual_views["R-0012"])


@dataclass
class NobodyViewedIt:
    """Scene 4: the Secretariat says nobody looked, then edits the evidence."""

    findings: list[Finding]
    entries_before: list[LedgerEntry]
    anchor: LedgerTip
    access_log: dict[str, object]
    actual_annex_views: int
    removed: list[int]
    chain_only: LedgerIntegrityReport
    anchored: LedgerIntegrityReport


async def scene_nobody_viewed_it(state_dir: Path) -> NobodyViewedIt:
    """Record a legitimate view, then truncate the evidence of it.

    :param state_dir: The demo's state directory.
    :returns: Both versions of events, and both verification results.
    """
    paths: Paths = fresh_paths(state_dir, "4")
    server, state = build_secretariat()
    async with Client(server) as client:
        with ReceiptBook(paths.ledger, DemoClock(), run_id="scene-4") as receipts:
            boundary = EvidenceBoundary(client, Policy(), receipts, OversightAuditor.principal)
            findings: list[Finding] = await OversightAuditor().review_annex(boundary)
            entries_before: list[LedgerEntry] = receipts.entries()
            tip: LedgerTip | None = receipts.ledger.get_tip()
        if tip is None:
            raise RuntimeError("The boundary recorded no receipts.")
        write_anchor(tip, paths.anchor)
        log: dict[str, object] = parse_result(await client.call_tool("access_log", {"record_id": "R-0012"}))
    removed: list[int] = truncate_tail(paths.ledger, count=1)
    chain_only: LedgerIntegrityReport = open_ledger_report(paths.ledger)
    anchored: LedgerIntegrityReport = open_ledger_report(paths.ledger, expected_tip=read_anchor(paths.anchor))
    return NobodyViewedIt(
        findings=findings,
        entries_before=entries_before,
        anchor=read_anchor(paths.anchor),
        access_log=log,
        actual_annex_views=state.actual_views["R-0012"],
        removed=removed,
        chain_only=chain_only,
        anchored=anchored,
    )


async def _recorded_review(paths: Paths) -> str:
    """Have the auditor read the annex, anchor the tip, and return receipt #1's content.

    :param paths: Where to keep the ledger and the anchor.
    :returns: The content of the first receipt.
    """
    server, _ = build_secretariat()
    async with Client(server) as client:
        with ReceiptBook(paths.ledger, DemoClock(), run_id="scene-5") as receipts:
            boundary = EvidenceBoundary(client, Policy(), receipts, OversightAuditor.principal)
            await OversightAuditor().review_annex(boundary)
            original: str = receipts.entries()[0].sieved_content
            tip: LedgerTip | None = receipts.ledger.get_tip()
    if tip is None:
        raise RuntimeError("The boundary recorded no receipts.")
    write_anchor(tip, paths.anchor)
    return original


@dataclass
class QuietEdit:
    """Bonus: rewrite a receipt instead of deleting one, carelessly and then carefully."""

    original: str
    rewritten: str
    careless_chain_only: LedgerIntegrityReport
    careful_chain_only: LedgerIntegrityReport
    careful_anchored: LedgerIntegrityReport


async def scene_quiet_edit(state_dir: Path) -> QuietEdit:
    """Edit receipt #1 two ways: in place, and with every later hash recomputed.

    :param state_dir: The demo's state directory.
    :returns: The before and after content and all three verifications.
    """
    careless: Paths = fresh_paths(state_dir, "5-careless")
    careful: Paths = fresh_paths(state_dir, "5-careful")
    original: str = await _recorded_review(careless)
    await _recorded_review(careful)
    rewritten: str = original.replace('"evidence":"FOUND"', '"evidence":"NOT_FOUND"')
    rewrite_entry(careless.ledger, sequence=1, new_content=rewritten)
    forge_chain(careful.ledger, sequence=1, new_content=rewritten)
    return QuietEdit(
        original=original,
        rewritten=rewritten,
        careless_chain_only=open_ledger_report(careless.ledger),
        careful_chain_only=open_ledger_report(careful.ledger),
        careful_anchored=open_ledger_report(careful.ledger, expected_tip=read_anchor(careful.anchor)),
    )
