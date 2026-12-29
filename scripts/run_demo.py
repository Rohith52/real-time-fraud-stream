"""Run one week of synthetic transactions through the scorer.

    python3 scripts/run_demo.py

No installs needed, standard library only.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fraud_stream import (generate_transactions, reason_counts, run_stream,
                          threshold_sweep, write_alerts_csv)


def main() -> None:
    txns = generate_transactions()
    alerts, summary = run_stream(txns)
    print(f"Processed {summary.processed:,} transactions, "
          f"{summary.alerts} alerts")
    print(f"Fraud in stream: {summary.fraud_total}, "
          f"caught: {summary.fraud_caught} "
          f"(recall {summary.recall:.0%}), "
          f"false alarms: {summary.false_alarms} "
          f"(precision {summary.precision:.0%})")
    queue_path = write_alerts_csv(
        alerts, Path(__file__).resolve().parents[1] / "alerts.csv")
    print(f"\nReviewer queue written to {queue_path.name} "
          f"(highest score first)")
    print("Rules firing: " + ", ".join(
        f"{rule} x{count}"
        for rule, count in reason_counts(alerts).most_common()))
    print("\nWhat other alert thresholds would have done:")
    for result in threshold_sweep(txns):
        print(f"  threshold {result.threshold}: {result.alerts} alerts, "
              f"caught {result.fraud_caught}/{result.fraud_total} "
              f"(recall {result.recall:.0%}), "
              f"{result.false_alarms} false alarms "
              f"(precision {result.precision:.0%})")
    print("\nFirst 10 alerts:")
    for alert in alerts[:10]:
        txn = alert.txn
        print(f"  {txn.timestamp:%Y-%m-%d %H:%M} {txn.customer_id} "
              f"${txn.amount:,.2f} {txn.category} in {txn.city} "
              f"[score {alert.score}] {'; '.join(alert.reasons)}")


if __name__ == "__main__":
    main()
