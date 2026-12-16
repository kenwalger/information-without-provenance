"""Projector-friendly rendering.

Designed for a terminal at a large font size, roughly 100 columns wide.
Status is always carried by words as well as color, so the demo still reads
on a washed-out projector or for anyone who cannot tell red from green.
"""

import hashlib
import json
from collections.abc import Sequence

from rich import box
from rich.console import Console
from rich.panel import Panel
from rich.rule import Rule
from rich.table import Table
from rich.text import Text
from sovereign_ledger import LedgerEntry, LedgerIntegrityReport, LedgerTip

from vernholt_demo.agent import TraceSpan
from vernholt_demo.evidence import MEANING, Finding

GENESIS_HASH: str = hashlib.sha256(b"SOVEREIGN_LEDGER_GENESIS_BLOCK_v1.0").hexdigest()
"""The ledger's fixed starting link, shown as 'genesis' so the audience can see where the chain begins."""

STATE_STYLE: dict[str, str] = {
    "FOUND": "bold green",
    "NOT_FOUND": "bold cyan",
    "UNAUTHORIZED": "bold magenta",
    "WITHHELD": "bold yellow",
    "UNKNOWN": "bold red",
    "NOT ESTABLISHED": "bold red",
    "CONTRADICTED": "bold red",
    "SELF-REPORTED": "bold yellow",
    "ALLOWED": "bold green",
    "DENIED": "bold magenta",
}


class UI:
    """Console output with presenter-controlled pacing.

    :param auto: When true, never wait for the presenter. Used for tests and recordings.
    :param width: Maximum width in columns.
    """

    def __init__(self, auto: bool = False, width: int = 100) -> None:
        self.auto: bool = auto
        self.console: Console = Console(width=width, highlight=False)

    def pause(self) -> None:
        """Wait for the presenter to press Enter."""
        if self.auto:
            self.console.print()
            return
        self.console.input("[grey50]  ▶ [/]")

    def scene_title(self, number: str, title: str, subtitle: str) -> None:
        """Clear the screen and show a scene title.

        :param number: The scene number.
        :param title: The scene title.
        :param subtitle: One line of context.
        """
        if not self.auto:
            self.console.clear()
        self.console.print(Rule(f"[bold]Scene {number}: {title}[/]", style="bright_blue"))
        self.console.print(f"  {subtitle}\n")

    def say(self, text: str, style: str = "bold") -> None:
        """Print one line of narration.

        :param text: The line.
        :param style: A rich style.
        """
        self.console.print(f"  {text}", style=style)

    def verdict(self, text: str) -> None:
        """Print a scene's closing line, large and centered.

        :param text: The line.
        """
        self.console.print()
        self.console.print(Panel(Text(text, justify="center", style="bold"), box=box.HEAVY, border_style="bright_blue"))

    def trace(self, spans: Sequence[TraceSpan]) -> None:
        """Show a conventional execution trace.

        :param spans: The spans to show.
        """
        table = Table(title="Execution trace", box=box.SIMPLE_HEAVY, title_style="bold", expand=True)
        table.add_column("#", justify="right", width=2)
        table.add_column("tool")
        table.add_column("args", max_width=34, overflow="ellipsis", no_wrap=True)
        table.add_column("status")
        table.add_column("ms", justify="right")
        table.add_column("summary")
        for span in spans:
            args: str = ", ".join(f"{key}={value}" for key, value in span.args.items())
            table.add_row(
                str(span.index), span.tool, args, Text(f"✓ {span.status}", style="bold green"),
                str(span.duration_ms), span.summary,
            )
        self.console.print(table)

    def claim(self, text: str, title: str = "Agent report", style: str = "green") -> None:
        """Show what the agent reported.

        :param text: The agent's claim.
        :param title: Panel title.
        :param style: Border style.
        """
        self.console.print(Panel(text, title=title, title_align="left", border_style=style, padding=(1, 2)))

    def audit(self, rows: Sequence[tuple[str, str, str, str]]) -> None:
        """Show each claim against what can be established.

        :param rows: Tuples of claim, what is said, what is established, verdict.
        """
        table = Table(title="What can we establish?", box=box.SIMPLE_HEAVY, title_style="bold", expand=True)
        table.add_column("claim", ratio=3)
        table.add_column("the system says", ratio=3)
        table.add_column("we can establish", ratio=4)
        table.add_column("verdict", ratio=2)
        for claim, says, establishes, state in rows:
            table.add_row(claim, says, establishes, Text(state, style=STATE_STYLE.get(state, "bold")))
            table.add_section()
        self.console.print(table)

    def naive_absence(self, rows: Sequence[tuple[str, str, object | None]]) -> None:
        """Show lookups as ``record or None``.

        :param rows: Tuples of record ID, label, and naive value.
        """
        table = Table(title="record = response.get(\"record\")", box=box.SIMPLE_HEAVY, title_style="bold")
        table.add_column("record")
        table.add_column("what it is")
        table.add_column("record")
        for record_id, label, value in rows:
            shown: Text = Text("<record>", style="bold green") if value is not None else Text("None", style="bold")
            table.add_row(record_id, label, shown)
        self.console.print(table)

    def typed_absence(self, rows: Sequence[tuple[str, Finding]]) -> None:
        """Show lookups as typed evidence states, with meaning and next action.

        :param rows: Tuples of record ID and finding.
        """
        table = Table(title="Typed absence", box=box.SIMPLE_HEAVY, title_style="bold", expand=True)
        table.add_column("record")
        table.add_column("evidence")
        table.add_column("we may conclude")
        table.add_column("next action")
        for record_id, finding in rows:
            concludes, action = MEANING[finding.state]
            table.add_row(record_id, Text(finding.state.value, style=STATE_STYLE[finding.state.value]), concludes, action)
        self.console.print(table)

    def decisions(self, findings: Sequence[Finding]) -> None:
        """Show each authorization decision and its outcome.

        :param findings: The findings to show.
        """
        table = Table(title="Evidence boundary", box=box.SIMPLE_HEAVY, title_style="bold", expand=True)
        table.add_column("rcpt", justify="right", width=4)
        table.add_column("tool")
        table.add_column("subject")
        table.add_column("gate")
        table.add_column("evidence")
        table.add_column("why", ratio=1)
        for finding in findings:
            gate: str = "ALLOWED" if finding.decision.allowed else "DENIED"
            table.add_row(
                f"#{finding.receipt_sequence}", finding.tool, finding.subject,
                Text(gate, style=STATE_STYLE[gate]),
                Text(finding.state.value, style=STATE_STYLE[finding.state.value]),
                f"Call failed: {finding.error}" if finding.error else finding.decision.reason,
            )
        self.console.print(table)

    def receipts(self, entries: Sequence[LedgerEntry], title: str = "Receipts (sovereign-sdk-ledger)") -> None:
        """Show the hash chain.

        :param entries: Ledger entries in order.
        :param title: Table title.
        """
        table = Table(title=title, box=box.SIMPLE_HEAVY, title_style="bold", expand=True)
        table.add_column("seq", justify="right", width=3)
        table.add_column("parent")
        table.add_column("entry hash")
        table.add_column("tool / subject")
        table.add_column("evidence")
        table.add_column("signed")
        for entry in entries:
            content: dict[str, object] = json.loads(entry.sieved_content)
            args: object = content.get("args", {})
            subject: str = ""
            if isinstance(args, dict):
                subject = str(args.get("record_id") or args.get("reference") or "")
            evidence: str = str(content.get("evidence", ""))
            table.add_row(
                str(entry.sequence), "genesis" if entry.parent_hash == GENESIS_HASH else entry.parent_hash[:10],
                Text(entry.entry_hash[:10], style="bold"),
                f"{content.get('tool')} {subject}", Text(evidence, style=STATE_STYLE.get(evidence, "")),
                entry.signature_status.value,
            )
        self.console.print(table)

    def anchor(self, tip: LedgerTip) -> None:
        """Show the anchor written outside the custodian's reach.

        :param tip: The anchored tip.
        """
        body = f"sequence   {tip.sequence}\nentry_hash {tip.entry_hash}"
        self.console.print(
            Panel(body, title="Anchor, filed outside custody", title_align="left", border_style="cyan", padding=(0, 2))
        )

    def report(self, report: LedgerIntegrityReport, label: str) -> None:
        """Show a ledger verification result.

        :param report: The verification report.
        :param label: What kind of check this was.
        """
        if report.verified:
            noun: str = "receipt" if report.entries_checked == 1 else "receipts"
            status = Text(f"✓ VERIFIED   {report.entries_checked} {noun} checked", style="bold green")
            border: str = "green"
        else:
            reason: str = report.failure_reason.value.upper() if report.failure_reason else "UNKNOWN"
            status = Text(f"✗ FAILED   {reason} at receipt #{report.failure_sequence}", style="bold red")
            border = "red"
        self.console.print(Panel(status, title=label, title_align="left", border_style=border, padding=(0, 2)))

    def side_by_side(self, left_title: str, left: str, right_title: str, right: str) -> None:
        """Show two accounts of the same event next to each other.

        :param left_title: Title of the first account.
        :param left: The first account.
        :param right_title: Title of the second account.
        :param right: The second account.
        """
        table = Table(box=box.HEAVY, expand=True, show_header=True)
        table.add_column(left_title, ratio=1)
        table.add_column(right_title, ratio=1)
        table.add_row(left, right)
        self.console.print(table)

