"""CSV contract for directed, timestamped events."""

import csv
from pathlib import Path

HEADER = ("event_id", "src", "dst", "ts")
Event = tuple[int, int, int, int]


def read_events(path: Path) -> list[Event]:
    """Keep repeated messages but reject repeated identifiers."""
    events = []
    seen = set()
    with path.open(encoding="utf-8", newline="") as stream:
        rows = csv.reader(stream)
        if next(rows, None) != list(HEADER):
            raise ValueError(f"{path}: expected header {','.join(HEADER)}")
        for line, row in enumerate(rows, 2):
            try:
                event_id, src, dst, ts = map(int, row)
            except ValueError as exc:
                raise ValueError(f"{path}:{line}: expected four integers") from exc
            if event_id in seen:
                raise ValueError(f"{path}:{line}: duplicate event_id {event_id}")
            seen.add(event_id)
            events.append((event_id, src, dst, ts))
    return events
