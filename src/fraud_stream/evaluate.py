"""Pick the alert threshold with numbers instead of a guess.

The scorer gives every transaction a score, but only scores at or above
ALERT_THRESHOLD become alerts. Where that line sits is a real trade-off:
lower catches more fraud and buries reviewers in false alarms, higher
keeps the queue short and lets more fraud through.

Scoring does not depend on the threshold -- state is folded in the same
way either way -- so one pass over the stream is enough to report what
every threshold would have done.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from .generator import Transaction
from .scorer import CustomerState, score_transaction


@dataclass(frozen=True)
class ThresholdResult:
    threshold: int
    alerts: int
    fraud_caught: int
    false_alarms: int
    fraud_total: int

    @property
    def recall(self) -> float:
        return self.fraud_caught / self.fraud_total if self.fraud_total else 0.0

    @property
    def precision(self) -> float:
        return self.fraud_caught / self.alerts if self.alerts else 0.0


def score_stream(txns: list[Transaction]) -> list[tuple[Transaction, int]]:
    """Score every transaction once, in arrival order."""
    states: dict[str, CustomerState] = defaultdict(CustomerState)
    return [(txn, score_transaction(txn, states[txn.customer_id]).value)
            for txn in txns]


def threshold_sweep(
        txns: list[Transaction],
        thresholds: tuple[int, ...] = (40, 50, 60, 70, 80, 90),
) -> list[ThresholdResult]:
    scored = score_stream(txns)
    fraud_total = sum(1 for txn in txns if txn.is_fraud)
    results = []
    for threshold in thresholds:
        flagged = [txn for txn, value in scored if value >= threshold]
        caught = sum(1 for txn in flagged if txn.is_fraud)
        results.append(ThresholdResult(
            threshold=threshold, alerts=len(flagged), fraud_caught=caught,
            false_alarms=len(flagged) - caught, fraud_total=fraud_total))
    return results
