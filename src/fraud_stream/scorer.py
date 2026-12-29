"""Rule-based scoring, one transaction at a time.

I started with rules instead of a model on purpose: each alert can say
exactly why it fired, which is what an analyst reviewing the alert
actually needs. A model can come later and be compared against this
baseline using the generator's labels.

State is kept per customer: recent timestamps (for velocity), past
amounts (for spikes), and cities seen (for impossible travel).
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass, field
from datetime import timedelta

from .generator import Transaction

# 50, not 60: the threshold sweep in evaluate.py showed 50 catches
# more fraud at the same false-alarm count on every seed I tried.
ALERT_THRESHOLD = 50


@dataclass
class CustomerState:
    timestamps: list = field(default_factory=list)
    amounts: list = field(default_factory=list)
    amounts_by_category: dict = field(default_factory=dict)
    cities: set = field(default_factory=set)
    city_counts: dict = field(default_factory=dict)
    last_city: str | None = None
    last_time: object = None


@dataclass(frozen=True)
class Score:
    value: int  # 0-100
    reasons: tuple[str, ...]

    @property
    def is_alert(self) -> bool:
        return self.value >= ALERT_THRESHOLD


def score_transaction(txn: Transaction, state: CustomerState) -> Score:
    """Score against the customer's history, then fold txn into state."""
    points = 0
    reasons: list[str] = []

    # Velocity: many purchases inside one hour.
    recent = [t for t in state.timestamps
              if txn.timestamp - t <= timedelta(hours=1)]
    if len(recent) >= 3:
        points += 60
        reasons.append(f"{len(recent) + 1} purchases within an hour")
    elif len(recent) == 2:
        points += 30
        reasons.append("3 purchases within an hour")

    # Amount spike versus this customer's own median for the category.
    # A $340 flight is normal; $340 of pharmacy is not. Fall back to the
    # overall median when the category is new to this customer.
    history = state.amounts_by_category.get(txn.category, [])
    if len(history) >= 3:
        median = statistics.median(history)
        spike = txn.amount > max(3.5 * median, median + 250)
    elif len(state.amounts) >= 5:
        # New category for this customer: only flag a truly large ticket,
        # so a first flight does not look like fraud just for being a flight.
        median = statistics.median(state.amounts)
        spike = txn.amount >= 400 and txn.amount > 6 * median
    else:
        median, spike = 0, False
    if spike:
        points += 40
        reasons.append(f"${txn.amount:,.0f} vs typical ${median:,.0f}")

    # Impossible travel: different city less than 3 hours after the last.
    if (txn.category != "travel" and state.last_city
            and state.last_city != txn.city
            and txn.timestamp - state.last_time <= timedelta(hours=3)):
        points += 35
        reasons.append(
            f"{state.last_city} then {txn.city} within 3 hours")

    # Spending away from the customer's usual city. Travel bookings are
    # exempt: the city on a flight purchase is the destination.
    if len(state.timestamps) >= 5 and txn.category != "travel":
        usual_city = max(state.city_counts, key=state.city_counts.get)
        if txn.city != usual_city and txn.amount >= 120:
            points += 25
            reasons.append(
                f"${txn.amount:,.0f} in {txn.city}, usually {usual_city}")

    # Large purchase in the middle of the night. Travel bookings are
    # exempt here too: people book flights at odd hours, and the amount
    # spike rule already watches the price.
    if (txn.category != "travel" and txn.timestamp.hour < 5
            and txn.amount >= 150):
        points += 15
        reasons.append(f"${txn.amount:,.0f} at {txn.timestamp.hour:02d}:00")

    state.timestamps.append(txn.timestamp)
    state.amounts.append(txn.amount)
    state.amounts_by_category.setdefault(txn.category, []).append(txn.amount)
    state.cities.add(txn.city)
    state.city_counts[txn.city] = state.city_counts.get(txn.city, 0) + 1
    state.last_city = txn.city
    state.last_time = txn.timestamp
    return Score(min(points, 100), tuple(reasons))
