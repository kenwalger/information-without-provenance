"""The Secretariat takes custody of the problem.

These functions simulate someone with filesystem access to the ledger, the
kind of access a database administrator, a compromised host, or a very
committed Deputy Registrar has. The ledger's SQL triggers stop casual
UPDATE and DELETE statements, so the tamperer drops the triggers first.

Three kinds of tampering, in rising order of care:

* :func:`truncate_tail` deletes the newest receipts. The chain that remains
  is internally consistent.
* :func:`rewrite_entry` edits a receipt in place. The chain breaks at the
  next receipt, so a chain-only check notices.
* :func:`forge_chain` edits a receipt and recomputes every hash after it.
  The result is internally consistent again.

Nothing here prevents tampering. The point is that a chain check establishes
internal consistency only. Telling an authentic chain from a consistent one
takes a reference held outside the custodian's reach.
"""

import os
import sqlite3
from pathlib import Path

from sovereign_ledger import LedgerEntry, SovereignLedger

from vernholt_demo.receipts import sha256_hex

_TRIGGERS: tuple[str, ...] = ("prevent_update_forensic_ledger", "prevent_delete_forensic_ledger")
_SQLITE_SIDECARS: tuple[str, ...] = ("-wal", "-shm", "-journal")


def _without_custody(db_path: Path) -> sqlite3.Connection:
    """Open the ledger file directly and remove its Write-Side Custody triggers.

    :param db_path: The ledger file. The ledger must be closed first.
    :returns: A raw connection with the triggers gone.
    """
    conn: sqlite3.Connection = sqlite3.connect(db_path)
    for trigger in _TRIGGERS:
        conn.execute(f"DROP TRIGGER IF EXISTS {trigger}")
    return conn


def truncate_tail(db_path: Path, count: int = 1) -> list[int]:
    """Delete the most recent receipts.

    The remaining chain still links correctly from genesis, so a chain-only
    check passes. Only an anchor held elsewhere notices.

    :param db_path: The ledger file. The ledger must be closed first.
    :param count: How many receipts to remove from the end.
    :returns: The sequence numbers removed.
    """
    with _without_custody(db_path) as conn:
        rows: list[tuple[int]] = conn.execute(
            "SELECT id FROM forensic_ledger ORDER BY id DESC LIMIT ?", (count,)
        ).fetchall()
        removed: list[int] = [row[0] for row in rows]
        conn.executemany("DELETE FROM forensic_ledger WHERE id = ?", [(seq,) for seq in removed])
    conn.close()
    return sorted(removed)


def rewrite_entry(db_path: Path, sequence: int, new_content: str) -> None:
    """Carelessly change what a receipt says.

    The edited entry no longer hashes to the value its successor recorded,
    so the chain breaks and even a check without an anchor notices.

    :param db_path: The ledger file. The ledger must be closed first.
    :param sequence: The receipt to edit.
    :param new_content: The replacement content.
    """
    with _without_custody(db_path) as conn:
        conn.execute("UPDATE forensic_ledger SET sieved_content = ? WHERE id = ?", (new_content, sequence))
    conn.close()


def forge_chain(db_path: Path, sequence: int, new_content: str) -> None:
    """Carefully change what a receipt says, and recompute everything after it.

    Reads every receipt, swaps in the new content, and appends the whole
    history to a fresh ledger with the original timestamps, using nothing but
    the ledger's public API. The fresh file then replaces the original. Every
    link is valid, so a chain-only check passes. The tip hash is different,
    so a check against an outside anchor fails.

    :param db_path: The ledger file. The ledger must be closed first.
    :param sequence: The receipt to change.
    :param new_content: The replacement content.
    """
    with SovereignLedger(db_path=str(db_path)) as ledger:
        entries: list[LedgerEntry] = list(ledger.iter_entries())
    forged: Path = db_path.with_name(f"{db_path.stem}.forged{db_path.suffix}")
    with SovereignLedger(db_path=str(forged)) as ledger:
        for entry in entries:
            content: str = new_content if entry.sequence == sequence else entry.sieved_content
            ledger.append_entry(
                {"payload_hash": sha256_hex(content), "timestamp": entry.timestamp},
                content,
                idempotency_key=f"forged:{entry.sequence}",
            )
    for suffix in _SQLITE_SIDECARS:
        Path(f"{db_path}{suffix}").unlink(missing_ok=True)
        Path(f"{forged}{suffix}").unlink(missing_ok=True)
    os.replace(forged, db_path)
