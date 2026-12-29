# Real-Time Fraud Stream

When a card is stolen, the thief usually spends fast, in a place the
owner is not, on things the owner does not normally buy. The bank has
seconds to decide whether to flag each purchase, and it has to explain
the flag to the analyst who reviews it.

This project is my small version of that system. A generator produces a
week of synthetic card transactions with known fraud mixed in, and a
rule-based scorer judges each transaction as it arrives, using only that
customer's history so far. Every alert lists the reasons it fired.

## Why synthetic data, and why rules first

Real fraud data is private, so I generate my own and keep the ground
truth labels for evaluation. The scorer never sees the labels. That
lets me report recall and precision honestly instead of just showing
alerts that look plausible.

I started with rules instead of a model because each alert can say
exactly why it fired: "4 purchases within an hour", "$646 in Austin,
usually Portland". A model can come later and has to beat this baseline
on the same labeled stream to earn its place.

## How it works

- `src/fraud_stream/generator.py` — 60 customers with a home city and
  their own spending level. Normal purchases happen near home, in waking
  hours, spread through the day. Injected fraud is a burst: 4-7
  purchases minutes apart in another city. Same seed, same stream.
- `src/fraud_stream/scorer.py` — per-customer state (recent timestamps,
  amounts by category, usual city) and five rules: velocity, amount
  spike versus the customer's own category median, impossible travel,
  spending away from the usual city, and large night purchases. Travel
  bookings are exempt from the city rules, because the city on a flight
  purchase is the destination, and a first flight should not look like
  fraud just for being expensive.
- `src/fraud_stream/pipeline.py` — feeds transactions in timestamp
  order through the scorer and collects alerts, the same shape a Kafka
  consumer would have. Swapping the generator for a real stream would
  not change the scorer.
- `src/fraud_stream/evaluate.py` — scores the stream once and reports
  what every alert threshold would have done, so the cutoff is a
  measured trade-off instead of a guess. That sweep is why the live
  threshold is 50 and not 60: at 50 it caught more fraud with the same
  number of false alarms on every seed I tried. Dropping to 40 catches
  a little more and floods the queue, which is the trade-off in the
  other direction.
- `src/fraud_stream/alerts.py` — turns alerts into a reviewer queue:
  highest score first, written to `alerts.csv` with the reasons next to
  each transaction, plus a count of which rules fired most. The
  ground-truth label stays out of the CSV, because a reviewer would
  not have it.

## Run it

No installs, standard library only, Python 3.10+.

```bash
python3 scripts/run_demo.py
python3 -m unittest discover -s tests -v
```

Current demo output (seed 42, one week):

```
Processed 1,440 transactions, 19 alerts
Fraud in stream: 22, caught: 16 (recall 73%), false alarms: 3 (precision 84%)

Reviewer queue written to alerts.csv (highest score first)
Rules firing: velocity x16, away from usual city x15, amount spike x5, large night purchase x4, impossible travel x3
```

## Honest limitations

- The fraud is my own invention, so the numbers above measure how well
  the rules catch the patterns I imagined, not real fraud. A thief who
  spends slowly, near the owner's home, at normal amounts would mostly
  slip through, and the first purchase of a burst often looks normal
  until the next ones arrive.
- State lives in memory in one process. A real system would need the
  per-customer state in something like Redis or a stream processor's
  state store, with a plan for late and out-of-order events.
- One threshold for everyone, picked on my own synthetic seeds. Real
  systems tune by customer segment and by how much analyst review
  time costs, and would re-tune as fraud patterns move.

## Next

- A simple model (logistic regression on the same features) compared
  against the rules on the same stream.
- Kafka producer/consumer version, keeping the scorer unchanged.
