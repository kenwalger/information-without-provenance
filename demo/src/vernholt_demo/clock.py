"""A deterministic clock.

Receipts hash their timestamps. A wall clock would give every rehearsal a
different set of hashes, which makes recordings, slides, and tests drift
apart. The demo clock starts at the meetup's start time and advances by a
fixed step on every read.
"""

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

DEMO_START: datetime = datetime(2027, 2, 24, 3, 0, 0, tzinfo=UTC)
"""Tuesday, February 23, 2027, 7:00 p.m. Pacific, expressed in UTC."""


@dataclass
class DemoClock:
    """Monotonic, repeatable timestamps.

    :param start: The first timestamp the clock returns.
    :param step: How far the clock advances after each read.
    """

    start: datetime = DEMO_START
    step: timedelta = timedelta(seconds=7)
    _ticks: int = field(default=0, init=False)

    def now(self) -> str:
        """Return the next timestamp and advance the clock.

        :returns: An ISO 8601 timestamp with a UTC offset.
        """
        moment: datetime = self.start + self.step * self._ticks
        self._ticks += 1
        return moment.isoformat()
