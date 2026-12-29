"""Real-time fraud stream: synthetic transactions scored as they arrive."""

from .alerts import priority_queue, reason_counts, write_alerts_csv
from .evaluate import ThresholdResult, score_stream, threshold_sweep
from .generator import Transaction, generate_transactions
from .pipeline import Alert, StreamSummary, run_stream
from .scorer import Score, score_transaction

__all__ = [
    "Alert",
    "Score",
    "StreamSummary",
    "ThresholdResult",
    "Transaction",
    "generate_transactions",
    "priority_queue",
    "reason_counts",
    "run_stream",
    "score_stream",
    "score_transaction",
    "threshold_sweep",
    "write_alerts_csv",
]
