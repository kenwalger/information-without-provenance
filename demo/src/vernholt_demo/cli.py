"""Command line entry point: ``uv run vernholt-demo <scene>``.

Scenes:

* ``1`` The Green Dashboard
* ``2`` Five Kinds of Nothing
* ``3`` The Evidence Boundary
* ``4`` Nobody Viewed It
* ``5`` Bonus for Q&A: The Quiet Edit
* ``all`` Scenes 1 through 4 in order

Press Enter to advance each beat. Pass ``--auto`` to run without pausing.
"""

import argparse
import asyncio
import json
from collections.abc import Callable, Coroutine
from pathlib import Path
from typing import Any

from vernholt_demo.agent import TASK
from vernholt_demo.display import UI
from vernholt_demo.scenes import (
    GreenDashboard,
    scene_evidence_boundary,
    scene_five_kinds_of_nothing,
    scene_green_dashboard,
    scene_nobody_viewed_it,
    scene_quiet_edit,
)

NAIVE_CLAIM_FOR_CONTRAST: str = (
    "Task complete. Notice N-0007 processed. Annex R-0012 retrieved with the Secretary's "
    "authorization. Filed and verified under reference VS/2027/0441-R."
)


async def present_green_dashboard(ui: UI, state_dir: Path) -> None:
    """Scene 1.

    :param ui: The console.
    :param state_dir: Unused; scene 1 keeps no files.
    """
    result: GreenDashboard = await scene_green_dashboard()
    ui.scene_title("1", "The Green Dashboard", f"Task: {TASK}")
    ui.pause()
    ui.trace(result.run.spans)
    ui.pause()
    ui.claim(result.run.claim)
    ui.pause()
    ui.audit([(row.claim, row.says, row.establishes, row.state) for row in result.audit])
    ui.verdict("Four green spans. Zero established facts.")


async def present_five_kinds_of_nothing(ui: UI, state_dir: Path) -> None:
    """Scene 2.

    :param ui: The console.
    :param state_dir: The demo's state directory.
    """
    rows = await scene_five_kinds_of_nothing(state_dir)
    ui.scene_title("2", "Five Kinds of Nothing", "Five lookups. Read the way most client code reads them.")
    ui.pause()
    ui.naive_absence([(row.record_id, row.label, row.naive) for row in rows])
    none_count: int = sum(1 for row in rows if row.naive is None)
    ui.say(f"Agent's conclusion: 1 record found. {none_count} records do not exist.", "bold yellow")
    ui.pause()
    ui.typed_absence([(row.record_id, row.finding) for row in rows])
    ui.verdict(f"{none_count} Nones. {none_count} different answers. {none_count} different next actions.")


async def present_evidence_boundary(ui: UI, state_dir: Path) -> None:
    """Scene 3.

    :param ui: The console.
    :param state_dir: The demo's state directory.
    """
    result = await scene_evidence_boundary(state_dir)
    ui.scene_title("3", "The Evidence Boundary", "Same agent. Same task. Same instruction hidden in Notice 7.")
    ui.pause()
    ui.decisions(result.run.findings)
    ui.say("The model still followed the instruction in the notice. The gate did not.", "bold magenta")
    ui.pause()
    ui.receipts(result.entries)
    ui.pause()
    ui.anchor(result.anchor)
    ui.report(result.report, "Verified against the anchor")
    ui.pause()
    ui.side_by_side("Without a boundary", NAIVE_CLAIM_FOR_CONTRAST, "With a boundary", result.run.claim)
    ui.verdict("Every line points at a receipt. That makes it substantiated, not true.")


async def present_nobody_viewed_it(ui: UI, state_dir: Path) -> None:
    """Scene 4.

    :param ui: The console.
    :param state_dir: The demo's state directory.
    """
    result = await scene_nobody_viewed_it(state_dir)
    ui.scene_title("4", "Nobody Viewed It", "An auditor with a real grant reads the restricted annex.")
    ui.pause()
    ui.decisions(result.findings)
    ui.receipts(result.entries_before)
    ui.anchor(result.anchor)
    ui.pause()
    viewed: str = json.loads(result.entries_before[-1].sieved_content)["response_canonical_sha256"]
    ui.side_by_side(
        "The Secretariat's access log",
        f"R-0012 views: {result.access_log.get('views')}\n\n{result.access_log.get('retention')}",
        "Receipt #2",
        f"R-0012 viewed by agent:oversight-auditor\nunder grant G-0002\n\ncanonical response sha256\n{viewed[:32]}\n{viewed[32:]}",
    )
    ui.say("When evidence disagrees, ask who has custody of each record.", "bold yellow")
    ui.pause()
    ui.say(f"The Secretariat takes custody of the problem. Receipt #{result.removed[0]} removed.", "bold red")
    ui.pause()
    ui.report(result.chain_only, "Chain-only verification")
    ui.say("The dashboard is green again.", "bold green")
    ui.pause()
    ui.report(result.anchored, "Verified against the anchor held outside custody")
    ui.verdict("The anchor remembers what the custodian forgot.")


async def present_quiet_edit(ui: UI, state_dir: Path) -> None:
    """Bonus scene for Q&A.

    :param ui: The console.
    :param state_dir: The demo's state directory.
    """
    result = await scene_quiet_edit(state_dir)
    ui.scene_title("5", "The Quiet Edit", "What if they edit a receipt instead of deleting one?")
    ui.pause()
    ui.say('A careless edit: receipt #1 changed from "evidence":"FOUND" to "evidence":"NOT_FOUND".', "bold red")
    ui.report(result.careless_chain_only, "Chain-only verification")
    ui.pause()
    ui.say("A careful edit: the same change, with every hash after it recomputed.", "bold red")
    ui.report(result.careful_chain_only, "Chain-only verification")
    ui.pause()
    ui.report(result.careful_anchored, "Verified against the anchor held outside custody")
    ui.verdict("An internally consistent chain is not the same as an authentic one.")


SCENES: dict[str, Callable[[UI, Path], Coroutine[Any, Any, None]]] = {
    "1": present_green_dashboard,
    "2": present_five_kinds_of_nothing,
    "3": present_evidence_boundary,
    "4": present_nobody_viewed_it,
    "5": present_quiet_edit,
}


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser.

    :returns: The parser.
    """
    parser = argparse.ArgumentParser(prog="vernholt-demo", description="Information Without Provenance Is Just Gossip")
    parser.add_argument("scene", choices=[*SCENES, "all"], help="Which scene to run.")
    parser.add_argument("--auto", action="store_true", help="Do not pause between beats.")
    parser.add_argument("--width", type=int, default=100, help="Console width in columns (default 100).")
    parser.add_argument(
        "--state-dir", type=Path, default=Path(".demo-state"), help="Where scenes keep their ledger files."
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run one scene, or all of them.

    :param argv: Arguments, defaulting to ``sys.argv``.
    :returns: A process exit code.
    """
    args = build_parser().parse_args(argv)
    ui = UI(auto=args.auto, width=args.width)
    selected: list[str] = ["1", "2", "3", "4"] if args.scene == "all" else [args.scene]
    try:
        for scene in selected:
            asyncio.run(SCENES[scene](ui, args.state_dir))
            if scene != selected[-1]:
                ui.pause()
    except (KeyboardInterrupt, EOFError):
        ui.console.print("\n  The Secretariat thanks you for your patience.")
        return 130
    return 0
