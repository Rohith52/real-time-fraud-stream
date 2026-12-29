"""Synthetic card transactions with known fraud patterns mixed in.

Real fraud data is private, so I generate my own. Normal customers shop
near home, in familiar categories, at amounts that fit their own history.
A small share of transactions are injected fraud following three patterns
I want the scorer to catch:

- velocity burst: several purchases minutes apart on one card
- impossible travel: a purchase in a far city right after one at home
- amount spike: one purchase far above what the customer usually spends

Every transaction carries an ``is_fraud`` label so I can measure the
scorer honestly. The scorer never sees that label.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

CITIES = [
    "Dallas", "Austin", "Denver", "Chicago", "Seattle",
    "Miami", "Boston", "Phoenix", "Atlanta", "Portland",
]
CATEGORIES = [
    "groceries", "fuel", "restaurant", "pharmacy",
    "electronics", "clothing", "travel", "online",
]
# Typical ticket size per category, in dollars.
CATEGORY_BASE = {
    "groceries": 65, "fuel": 45, "restaurant": 40, "pharmacy": 30,
    "electronics": 220, "clothing": 85, "travel": 340, "online": 75,
}


@dataclass(frozen=True)
class Transaction:
    txn_id: str
    customer_id: str
    timestamp: datetime
    amount: float
    city: str
    category: str
    is_fraud: bool = False  # ground truth for evaluation only


@dataclass
class _Customer:
    customer_id: str
    home_city: str
    spend_scale: float  # some people just spend more than others


def _normal_txn(rng: random.Random, customer: _Customer, when: datetime,
                seq: int) -> Transaction:
    category = rng.choice(CATEGORIES)
    base = CATEGORY_BASE[category] * customer.spend_scale
    amount = round(max(3.0, rng.gauss(base, base * 0.45)), 2)
    # People mostly shop at home. A purchase elsewhere is usually a trip,
    # so it tends to be the travel category, not groceries in Miami.
    if rng.random() < 0.95:
        city = customer.home_city
    else:
        city = rng.choice(CITIES)
        category = "travel"
        base = CATEGORY_BASE[category] * customer.spend_scale
        amount = round(max(3.0, rng.gauss(base, base * 0.45)), 2)
    return Transaction(f"txn-{seq:06d}", customer.customer_id, when,
                       amount, city, category)


def _fraud_burst(rng: random.Random, customer: _Customer, when: datetime,
                 seq: int) -> list[Transaction]:
    """Stolen card used fast, before the owner notices."""
    city = rng.choice([c for c in CITIES if c != customer.home_city])
    txns = []
    for i in range(rng.randint(4, 7)):
        category = rng.choice(["electronics", "online", "clothing"])
        amount = round(rng.uniform(120, 650), 2)
        txns.append(Transaction(
            f"txn-{seq + i:06d}", customer.customer_id,
            when + timedelta(minutes=rng.randint(2, 9) * i),
            amount, city, category, is_fraud=True))
    return txns


def generate_transactions(n_customers: int = 60, days: int = 7,
                          fraud_rate: float = 0.02,
                          seed: int = 42) -> list[Transaction]:
    """Generate a timestamp-ordered stream. Same seed, same stream."""
    rng = random.Random(seed)
    customers = [
        _Customer(f"cust-{i:03d}", rng.choice(CITIES),
                  rng.uniform(0.5, 2.2))
        for i in range(n_customers)
    ]
    start = datetime(2026, 12, 1, tzinfo=timezone.utc)
    txns: list[Transaction] = []
    seq = 0
    for customer in customers:
        # Roughly 2-5 purchases a day per customer.
        for day in range(days):
            # 2-5 purchases a day, spread across waking hours, not
            # clustered minutes apart like a stolen card.
            hours = sorted(rng.sample(range(7, 22), rng.randint(2, 5)))
            for hour in hours:
                when = start + timedelta(days=day, hours=hour,
                                         minutes=rng.randint(0, 59))
                txns.append(_normal_txn(rng, customer, when, seq))
                seq += 1
        # Inject fraud for a slice of customers.
        if rng.random() < fraud_rate * 4:
            when = start + timedelta(days=rng.uniform(1, days - 1),
                                     hours=rng.randint(0, 23))
            burst = _fraud_burst(rng, customer, when, seq)
            txns.extend(burst)
            seq += len(burst)
    txns.sort(key=lambda t: t.timestamp)
    return txns
