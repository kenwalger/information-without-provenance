"""Tamper-evident receipts on top of ``sovereign-sdk-ledger``.

Every completed boundary operation records its outcome, including denied
requests and failed tool calls. A receipt records who asked, what for, which grant applied, what came back, and a
hash of the canonicalized response (the parsed JSON re-serialized with
sorted keys, not the original wire bytes). The ledger chains receipts by
hash, refuses UPDATE and DELETE at the SQLite layer, and can be verified
against a tip that was written down somewhere else.

What the receipts can and cannot establish:

* **Internal consistency.** A chain check confirms the receipts that remain
  link correctly. It cannot confirm this is the original, complete chain:
  anyone with enough control can truncate it, or rewrite an entry and
  recompute every hash after it. Only an independently held anchor catches that.
* **Integrity, not truth.** A receipt preserves what the boundary recorded,
  subject to the boundary's trust assumptions. It does not establish that the
  upstream system told the truth. A perfectly preserved lie is still a lie.
* **Not authorship.** Receipts here are deliberately UNSIGNED. Who wrote a
  receipt is a separate question, answered by signing (``sovereign-sdk-core``).
"""

import hashlib
import json
from collections.abc import Mapping
from pathlib import Path
from types import TracebackType
from typing import Self

from sovereign_ledger import LedgerEntry, LedgerIntegrityReport, LedgerTip, SovereignLedger

from vernholt_demo.clock import DemoClock


def canonical_json(value: object) -> str:
    """Serialize a value the same way every time.

    :param value: Any JSON-serializable value.
    :returns: Compact JSON with sorted keys.
    """
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_hex(text: str) -> str:
    """Hash text as UTF-8.

    :param text: The text to hash.
    :returns: The hex SHA-256 digest.
    """
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class ReceiptBook:
    """An append-only book of receipts for one agent run.

    :param db_path: Where the ledger file lives.
    :param clock: Source of timestamps.
    :param run_id: Prefix for idempotency keys, so a retried step is not recorded twice.
    """

    def __init__(self, db_path: Path, clock: DemoClock, run_id: str) -> None:
        self._db_path: Path = db_path
        self._clock: DemoClock = clock
        self._run_id: str = run_id
        self._step: int = 0
        self._ledger: SovereignLedger | None = None

    def __enter__(self) -> Self:
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._ledger = SovereignLedger(db_path=str(self._db_path))
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()

    def close(self) -> None:
        """Release the ledger's database handles."""
        if self._ledger is not None:
            self._ledger.close()
            self._ledger = None

    @property
    def ledger(self) -> SovereignLedger:
        """The open ledger.

        :raises RuntimeError: If the book is not open.
        """
        if self._ledger is None:
            raise RuntimeError("ReceiptBook is not open. Use it as a context manager.")
        return self._ledger

    def record(self, event: Mapping[str, object]) -> LedgerTip:
        """Append one receipt.

        :param event: The facts to record. Serialized canonically before hashing.
        :returns: The new tip of the ledger.
        """
        self._step += 1
        content: str = canonical_json(dict(event))
        receipt: dict[str, str] = {"payload_hash": sha256_hex(content), "timestamp": self._clock.now()}
        return self.ledger.append_entry(receipt, content, idempotency_key=f"{self._run_id}:{self._step}")

    def entries(self) -> list[LedgerEntry]:
        """Read every receipt, verifying the chain from genesis as it goes.

        :returns: All entries in sequence order.
        """
        return list(self.ledger.iter_entries())


def open_ledger_report(db_path: Path, expected_tip: LedgerTip | None = None) -> LedgerIntegrityReport:
    """Open a ledger file fresh and verify it.

    :param db_path: The ledger file.
    :param expected_tip: An externally held anchor, or ``None`` to check the chain alone.
    :returns: The verification report.
    """
    with SovereignLedger(db_path=str(db_path)) as ledger:
        return ledger.verify_ledger(expected_tip=expected_tip)


def write_anchor(tip: LedgerTip, path: Path) -> None:
    """Record the ledger tip somewhere the ledger's custodian cannot reach.

    In the demo that is a different folder. In production it is a different
    machine, a different team, or a different organization.

    :param tip: The tip to anchor.
    :param path: Where to write it.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(canonical_json({"sequence": tip.sequence, "entry_hash": tip.entry_hash}) + "\n", encoding="utf-8")


def read_anchor(path: Path) -> LedgerTip:
    """Read an anchor written by :func:`write_anchor`.

    :param path: The anchor file.
    :returns: The anchored tip.
    """
    data: dict[str, object] = json.loads(path.read_text(encoding="utf-8"))
    return LedgerTip(sequence=int(str(data["sequence"])), entry_hash=str(data["entry_hash"]))
