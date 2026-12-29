import csv
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fraud_stream import (generate_transactions, priority_queue,
                          reason_counts, run_stream, score_transaction,
                          threshold_sweep, write_alerts_csv)
from fraud_stream.generator import Transaction
from fraud_stream.pipeline import Alert
from fraud_stream.scorer import CustomerState

T0 = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)


def txn(minutes=0, amount=50.0, city="Dallas", customer="cust-001",
        category="groceries"):
    return Transaction("txn-x", customer, T0 + timedelta(minutes=minutes),
                       amount, city, category)


class GeneratorTests(unittest.TestCase):
    def test_deterministic_and_sorted(self):
        a = generate_transactions(seed=7)
        b = generate_transactions(seed=7)
        self.assertEqual([t.txn_id for t in a], [t.txn_id for t in b])
        self.assertEqual(a, sorted(a, key=lambda t: t.timestamp))
        self.assertTrue(any(t.is_fraud for t in a))


class ScorerTests(unittest.TestCase):
    def test_normal_history_does_not_alert(self):
        state = CustomerState()
        for i in range(8):
            score = score_transaction(txn(minutes=i * 60 * 5), state)
        self.assertFalse(score.is_alert)

    def test_velocity_burst_alerts(self):
        state = CustomerState()
        scores = [score_transaction(
            txn(minutes=i * 5, amount=300, city="Miami",
                category="electronics"), state) for i in range(5)]
        self.assertTrue(scores[-1].is_alert)
        self.assertTrue(any("within an hour" in r
                            for r in scores[-1].reasons))

    def test_amount_spike_scores(self):
        state = CustomerState()
        for i in range(6):
            score_transaction(txn(minutes=i * 60 * 6, amount=40), state)
        score = score_transaction(txn(minutes=60 * 40, amount=900), state)
        self.assertTrue(any("typical" in r for r in score.reasons))

    def test_impossible_travel_scores(self):
        state = CustomerState()
        score_transaction(txn(city="Dallas"), state)
        score = score_transaction(
            txn(minutes=30, city="Seattle", amount=250,
                category="electronics"), state)
        self.assertTrue(any("within 3 hours" in r for r in score.reasons))

    def test_travel_booking_is_not_impossible_travel(self):
        state = CustomerState()
        for i in range(6):
            score_transaction(txn(minutes=i * 60 * 6), state)
        score = score_transaction(
            txn(minutes=60 * 40, city="Miami", amount=450,
                category="travel"), state)
        self.assertFalse(score.is_alert)


class PipelineTests(unittest.TestCase):
    def test_catches_fraud_without_alert_storm(self):
        txns = generate_transactions()
        alerts, summary = run_stream(txns)
        self.assertEqual(summary.processed, len(txns))
        self.assertGreater(summary.fraud_total, 0)
        self.assertGreater(summary.fraud_caught, 0)
        self.assertLess(summary.alerts, summary.processed * 0.05)


class AlertQueueTests(unittest.TestCase):
    def _alerts(self):
        return [
            Alert(txn(minutes=30), 60, ("3 purchases within an hour",)),
            Alert(txn(minutes=0), 90, ("$646 in Austin, usually Portland",)),
            Alert(txn(minutes=10), 90, ("$900 vs typical $40",)),
        ]

    def test_priority_queue_is_highest_score_first(self):
        queue = priority_queue(self._alerts())
        self.assertEqual([a.score for a in queue], [90, 90, 60])
        self.assertLess(queue[0].txn.timestamp, queue[1].txn.timestamp)

    def test_reason_counts_buckets_by_rule(self):
        counts = reason_counts(self._alerts())
        self.assertEqual(counts["velocity"], 1)
        self.assertEqual(counts["away from usual city"], 1)
        self.assertEqual(counts["amount spike"], 1)
        self.assertNotIn("other", counts)

    def test_csv_queue_hides_ground_truth_label(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write_alerts_csv(self._alerts(), Path(tmp) / "q.csv")
            with path.open() as handle:
                rows = list(csv.DictReader(handle))
        self.assertEqual([r["priority"] for r in rows], ["1", "2", "3"])
        self.assertEqual(rows[0]["score"], "90")
        self.assertNotIn("is_fraud", rows[0])


class ThresholdSweepTests(unittest.TestCase):
    def test_alerts_shrink_as_threshold_rises(self):
        results = threshold_sweep(generate_transactions())
        alerts = [r.alerts for r in results]
        self.assertEqual(alerts, sorted(alerts, reverse=True))
        self.assertGreater(results[0].alerts, results[-1].alerts)

    def test_sweep_at_live_threshold_matches_pipeline(self):
        txns = generate_transactions()
        _, summary = run_stream(txns)
        live = [r for r in threshold_sweep(txns) if r.threshold == 50][0]
        self.assertEqual(live.alerts, summary.alerts)
        self.assertEqual(live.fraud_caught, summary.fraud_caught)
        self.assertEqual(live.false_alarms, summary.false_alarms)

    def test_lower_threshold_catches_more_at_same_false_alarms(self):
        # The finding that moved the live threshold from 60 to 50.
        by_threshold = {r.threshold: r
                        for r in threshold_sweep(generate_transactions())}
        self.assertGreater(by_threshold[50].fraud_caught,
                           by_threshold[60].fraud_caught)
        self.assertEqual(by_threshold[50].false_alarms,
                         by_threshold[60].false_alarms)


if __name__ == "__main__":
    unittest.main()
