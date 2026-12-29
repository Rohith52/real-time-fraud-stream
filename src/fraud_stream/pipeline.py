"""Stream transactions through the scorer and collect alerts.

This mimics the shape of a real streaming job (Kafka/Flink style) with
plain Python: events arrive in timestamp order, each is scored against
per-customer state, and alerts come out the other side. Swapping the
generator for a Kafka consumer later would not change the scorer.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from .generator import Transaction
from .scorer import CustomerState, score_transaction


@dataclass(frozen=True)
class Alert:
    txn: Transaction
    score: int
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class StreamSummary:
    processed: int
    alerts: int
    fraud_total: int
    fraud_caught: int
    false_alarms: int

    @property
    def recall(self) -> float:
        return self.fraud_caught / self.fraud_total if self.fraud_total else 0.0

    @property
    def precision(self) -> float:
        return (self.fraud_caught / self.alerts) if self.alerts else 0.0


def run_stream(txns: list[Transaction]) -> tuple[list[Alert], StreamSummary]:
    states: dict[str, CustomerState] = defaultdict(CustomerState)
    alerts: list[Alert] = []
    for txn in txns:
        score = score_transaction(txn, states[txn.customer_id])
        if score.is_alert:
            alerts.append(Alert(txn, score.value, score.reasons))
    fraud_total = sum(1 for t in txns if t.is_fraud)
    caught = sum(1 for a in alerts if a.txn.is_fraud)
    summary = StreamSummary(
        processed=len(txns), alerts=len(alerts),
        fraud_total=fraud_total, fraud_caught=caught,
        false_alarms=len(alerts) - caught)
    return alerts, summary
