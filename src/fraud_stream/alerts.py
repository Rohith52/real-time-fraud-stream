"""Turn raw alerts into a queue a reviewer can actually work through.

An alert list in stream order is fine for a demo printout, but an analyst
works highest risk first and needs the reasons next to each transaction,
not buried in a log. This module writes that queue as CSV (opens in any
spreadsheet) and counts which rules are firing most, which is the first
thing I would check before tuning a threshold.

The ground-truth ``is_fraud`` label is deliberately left out of the CSV:
a reviewer would not have it, and including it would make the queue look
smarter than the scorer is.
"""

from __future__ import annotations

import csv
import re
from collections import Counter
from pathlib import Path

from .pipeline import Alert

CSV_FIELDS = [
    "priority", "timestamp", "customer_id", "txn_id", "amount",
    "category", "city", "score", "reasons",
]


def priority_queue(alerts: list[Alert]) -> list[Alert]:
    """Highest score first; ties go to the earliest transaction."""
    return sorted(alerts, key=lambda a: (-a.score, a.txn.timestamp))


def reason_counts(alerts: list[Alert]) -> Counter:
    """How often each rule fired, most common first.

    Reasons are written for humans ("4 purchases within an hour"), so I
    bucket them by the rule they came from instead of counting exact
    strings.
    """
    counts: Counter = Counter()
    for alert in alerts:
        for reason in alert.reasons:
            counts[_rule_name(reason)] += 1
    return counts


def _rule_name(reason: str) -> str:
    if "within an hour" in reason:
        return "velocity"
    if "within 3 hours" in reason:
        return "impossible travel"
    if "typical" in reason:
        return "amount spike"
    if "usually" in reason:
        return "away from usual city"
    if re.search(r" at \d{2}:00$", reason):
        return "large night purchase"
    return "other"


def write_alerts_csv(alerts: list[Alert], path: str | Path) -> Path:
    """Write the priority queue to ``path`` and return the path."""
    path = Path(path)
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for rank, alert in enumerate(priority_queue(alerts), start=1):
            txn = alert.txn
            writer.writerow({
                "priority": rank,
                "timestamp": txn.timestamp.isoformat(),
                "customer_id": txn.customer_id,
                "txn_id": txn.txn_id,
                "amount": f"{txn.amount:.2f}",
                "category": txn.category,
                "city": txn.city,
                "score": alert.score,
                "reasons": "; ".join(alert.reasons),
            })
    return path
